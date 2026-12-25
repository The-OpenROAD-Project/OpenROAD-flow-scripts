#!/usr/bin/env python3
"""Tests for automated clock tightening and per-clock setup slack reporting."""

import contextlib
import hashlib
import importlib.util
import io
import json
import os
import re
import shlex
import shutil
import stat
import subprocess
import sys
import tempfile
import unittest

FLOW_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
SCRIPTS_DIR = os.path.join(FLOW_DIR, "scripts")
UTILS_DIR = os.path.join(FLOW_DIR, "util")
PLATFORM_DIR = os.path.join(FLOW_DIR, "platforms", "nangate45")
TECH_LEF = os.path.join(PLATFORM_DIR, "lef", "NangateOpenCellLibrary.tech.lef")
SC_LEF = os.path.join(PLATFORM_DIR, "lef", "NangateOpenCellLibrary.macro.mod.lef")
LIB_FILE = os.path.join(PLATFORM_DIR, "lib", "NangateOpenCellLibrary_typical.lib")

sys.path.insert(0, UTILS_DIR)
import tighten_clock


def openroad_cmd():
    exe = os.environ.get("OPENROAD_EXE")
    if exe:
        return shlex.split(exe)
    found = shutil.which("openroad")
    return [found] if found else None


TWO_CLOCK_NETLIST = """\
module top (
  input clk_pos,
  input clk_neg,
  input clk_unused,
  input d_pos,
  input d_neg,
  output q_pos,
  output q_neg
);
  wire n1, n2, n3, n4, n5, n6, n7;
  DFF_X1 r_pos1 (.D(d_pos), .CK(clk_pos), .Q(n1));
  INV_X1 u_pos1 (.A(n1), .ZN(n2));
  DFF_X1 r_pos2 (.D(n2), .CK(clk_pos), .Q(q_pos));

  DFF_X1 r_neg1 (.D(d_neg), .CK(clk_neg), .Q(n3));
  INV_X1 u_neg1 (.A(n3), .ZN(n4));
  INV_X1 u_neg2 (.A(n4), .ZN(n5));
  INV_X1 u_neg3 (.A(n5), .ZN(n6));
  INV_X1 u_neg4 (.A(n6), .ZN(n7));
  DFF_X1 r_neg2 (.D(n7), .CK(clk_neg), .Q(q_neg));
endmodule
"""

TWO_CLOCK_SDC = """\
current_design top
create_clock -name clk_pos -period 5.0 [get_ports clk_pos]
create_clock -name clk_neg -period 0.05 [get_ports clk_neg]
create_clock -name clk_unused -period 2.0 [get_ports clk_unused]
set_input_delay 0.1 -clock clk_pos [get_ports d_pos]
set_output_delay 0.1 -clock clk_pos [get_ports q_pos]
set_input_delay 0.01 -clock clk_neg [get_ports d_neg]
set_output_delay 0.01 -clock clk_neg [get_ports q_neg]
"""

SINGLE_CLOCK_NETLIST = """\
module top (
  input clk,
  input d,
  output q
);
  wire n1, n2;
  DFF_X1 r1 (.D(d), .CK(clk), .Q(n1));
  INV_X1 u1 (.A(n1), .ZN(n2));
  DFF_X1 r2 (.D(n2), .CK(clk), .Q(q));
endmodule
"""

DUAL_PRIMARY_NETLIST = """\
module top (
  input clk_a,
  input clk_b,
  input d_a,
  input d_b,
  output q_a,
  output q_b
);
  wire a1, a2, b1, b2;
  DFF_X1 ra1 (.D(d_a), .CK(clk_a), .Q(a1));
  INV_X1 ua1 (.A(a1), .ZN(a2));
  DFF_X1 ra2 (.D(a2), .CK(clk_a), .Q(q_a));

  DFF_X1 rb1 (.D(d_b), .CK(clk_b), .Q(b1));
  INV_X1 ub1 (.A(b1), .ZN(b2));
  DFF_X1 rb2 (.D(b2), .CK(clk_b), .Q(q_b));
endmodule
"""


def _build_completed_run(tmp, netlist_text, sdc_text, extra_files=None):
    logs_dir = os.path.join(tmp, "logs")
    reports_dir = os.path.join(tmp, "reports")
    results_dir = os.path.join(tmp, "results")
    os.makedirs(logs_dir)
    os.makedirs(reports_dir)
    os.makedirs(results_dir)

    if extra_files:
        for rel_path, content in extra_files.items():
            abs_path = os.path.join(tmp, rel_path)
            os.makedirs(os.path.dirname(abs_path), exist_ok=True)
            with open(abs_path, "w") as f:
                f.write(content)

    netlist = os.path.join(tmp, "top.v")
    src_sdc = os.path.join(tmp, "src.sdc")
    out_odb = os.path.join(results_dir, "6_final.odb")
    out_sdc = os.path.join(results_dir, "6_final.sdc")
    metrics_json = os.path.join(logs_dir, "6_report.json")
    driver = os.path.join(tmp, "make_run.tcl")

    with open(netlist, "w") as f:
        f.write(netlist_text)
    with open(src_sdc, "w") as f:
        f.write(sdc_text)
    with open(driver, "w") as f:
        f.write(f"""\
utl::set_metrics_stage "finish__{{}}"
source {{{os.path.join(SCRIPTS_DIR, "util.tcl")}}}
source {{{os.path.join(SCRIPTS_DIR, "report_metrics.tcl")}}}
read_liberty {{{LIB_FILE}}}
read_lef {{{TECH_LEF}}}
read_lef {{{SC_LEF}}}
read_verilog {{{netlist}}}
link_design top
read_sdc {{{src_sdc}}}
write_db {{{out_odb}}}
write_sdc -no_timestamp {{{out_sdc}}}
report_metrics 6 "finish"
""")
    env = dict(
        os.environ,
        REPORTS_DIR=reports_dir,
        SKIP_REPORT_METRICS="0",
        REPORT_CLOCK_SKEW="0",
        POWER_FILE_SCOPE="",
        SAIF_FILE="",
        VCD_FILE="",
        CORNERS="",
    )
    proc = subprocess.run(
        [
            *openroad_cmd(),
            "-no_init",
            "-no_splash",
            "-exit",
            "-metrics",
            metrics_json,
            driver,
        ],
        cwd=tmp,
        env=env,
        capture_output=True,
        text=True,
    )
    if proc.returncode != 0:
        raise AssertionError(
            f"Failed to build fixture run:\n{proc.stdout}\n{proc.stderr}"
        )
    return logs_dir, reports_dir, results_dir, src_sdc


def _make_stub_run_tree(
    tmp,
    *,
    sdc_text=None,
    source_sdc_text=None,
    stage_json=None,
    metadata_json=None,
    stage_rpt=None,
    create_odb=True,
    stage="finish",
):
    stage_info = tighten_clock.STAGE_FILES[stage]
    logs_dir = os.path.join(tmp, "logs")
    reports_dir = os.path.join(tmp, "reports")
    results_dir = os.path.join(tmp, "results")
    os.makedirs(logs_dir, exist_ok=True)
    os.makedirs(reports_dir, exist_ok=True)
    os.makedirs(results_dir, exist_ok=True)
    if sdc_text is not None:
        with open(os.path.join(results_dir, stage_info.sdc_name), "w") as f:
            f.write(sdc_text)
    src_sdc = os.path.join(tmp, "constraint.sdc")
    if source_sdc_text is not None:
        with open(src_sdc, "w", newline="") as f:
            f.write(source_sdc_text)
    elif sdc_text is not None:
        with open(src_sdc, "w", newline="") as f:
            f.write(sdc_text)
    else:
        src_sdc = os.path.join(tmp, "missing_constraint.sdc")
    if create_odb:
        with open(os.path.join(results_dir, stage_info.odb_name), "w") as f:
            f.write("stub odb\n")
    if stage_json is not None:
        with open(os.path.join(logs_dir, stage_info.json_name), "w") as f:
            json.dump(stage_json, f)
    if metadata_json is not None:
        with open(os.path.join(reports_dir, "metadata.json"), "w") as f:
            json.dump(metadata_json, f)
    if stage_rpt is not None:
        with open(os.path.join(reports_dir, stage_info.rpt_name), "w") as f:
            f.write(stage_rpt)
    return logs_dir, reports_dir, results_dir, src_sdc


def _sha256(path):
    with open(path, "rb") as f:
        return hashlib.sha256(f.read()).hexdigest()


def _make_fake_measure_runner(
    *,
    base_clocks,
    trial_fn,
    probe_map=None,
    time_unit="ns",
):
    """Build an in-memory measure_runner stub for unit tests."""

    def runner(
        *,
        odb_path,
        sdc_path,
        spef_path,
        lib_files,
        probe_sdcs,
        openroad_exe,
    ):
        if probe_sdcs or probe_map is not None and sdc_path.endswith("constraint.sdc"):
            probes = []
            for p_path in probe_sdcs:
                with open(p_path, "r", encoding="utf-8") as f:
                    text = f.read()
                if probe_map is not None:
                    probes.append(probe_map(p_path, text))
                else:
                    # Default: parse numbers from probe SDC directly.
                    parsed = tighten_clock.parse_sdc_clocks(p_path)
                    clks = {}
                    for cname, bclk in base_clocks.items():
                        p = (
                            parsed[cname].period
                            if cname in parsed and parsed[cname].period
                            else bclk.period
                        )
                        scale = p / bclk.period
                        clks[cname] = (p, tuple(e * scale for e in bclk.waveform))
                    probes.append(
                        tighten_clock.ProbeSnapshot(
                            path=p_path, error=None, clocks=clks
                        )
                    )
            return tighten_clock.MeasureResult(
                time_unit=time_unit, clocks=dict(base_clocks), probes=probes
            )
        with open(sdc_path, "r", encoding="utf-8") as f:
            text = f.read()
        return trial_fn(sdc_path, text)

    return runner


@unittest.skipUnless(openroad_cmd(), "no openroad: set OPENROAD_EXE")
class TestReportClockSetupSlack(unittest.TestCase):
    def test_report_metrics_records_per_clock_setup_slack(self):
        with tempfile.TemporaryDirectory() as tmp:
            netlist = os.path.join(tmp, "top.v")
            sdc = os.path.join(tmp, "top.sdc")
            metrics_json = os.path.join(tmp, "6_report.json")
            driver = os.path.join(tmp, "run_report.tcl")
            with open(netlist, "w") as f:
                f.write(TWO_CLOCK_NETLIST)
            with open(sdc, "w") as f:
                f.write(TWO_CLOCK_SDC)
            with open(driver, "w") as f:
                f.write(f"""\
utl::set_metrics_stage "finish__{{}}"
source {{{os.path.join(SCRIPTS_DIR, "util.tcl")}}}
source {{{os.path.join(SCRIPTS_DIR, "report_metrics.tcl")}}}
read_liberty {{{LIB_FILE}}}
read_lef {{{TECH_LEF}}}
read_lef {{{SC_LEF}}}
read_verilog {{{netlist}}}
link_design top
read_sdc {{{sdc}}}
report_metrics 6 "finish"
""")
            env = dict(
                os.environ,
                REPORTS_DIR=tmp,
                SKIP_REPORT_METRICS="0",
                REPORT_CLOCK_SKEW="0",
                POWER_FILE_SCOPE="",
                SAIF_FILE="",
                VCD_FILE="",
                CORNERS="",
            )
            result = subprocess.run(
                [
                    *openroad_cmd(),
                    "-no_init",
                    "-no_splash",
                    "-exit",
                    "-metrics",
                    metrics_json,
                    driver,
                ],
                cwd=tmp,
                env=env,
                capture_output=True,
                text=True,
            )
            self.assertEqual(result.returncode, 0, f"{result.stdout}\n{result.stderr}")
            with open(metrics_json) as f:
                metrics = json.load(f)

            self.assertIn("finish__timing__setup__ws__clock:clk_pos", metrics)
            self.assertIn("finish__timing__setup__ws__clock:clk_neg", metrics)
            self.assertNotIn("finish__timing__setup__ws__clock:clk_unused", metrics)
            self.assertGreater(metrics["finish__timing__setup__ws__clock:clk_pos"], 0.0)
            self.assertLess(metrics["finish__timing__setup__ws__clock:clk_neg"], 0.0)
            self.assertLess(metrics["finish__timing__setup__ws"], 0.0)

            with open(os.path.join(tmp, "6_finish.rpt")) as f:
                rpt = f.read()
            self.assertIn("finish report_clock_setup_slack", rpt)
            self.assertIn("clk_pos period = 5.0000 setup_ws =", rpt)
            self.assertIn("clk_neg period = 0.0500 setup_ws =", rpt)
            self.assertIn("clk_unused period = 2.0000 setup_ws = unconstrained", rpt)


class TestCandidateMathAndSdcEditing(unittest.TestCase):
    def test_a1_candidate_period_formula_guard_and_four_sig_figs(self):
        cases = (
            (310.0, -1.51246, 296.8),
            (1000.0, 388.408, 582.6),
            (0.82, -0.0143011, 0.7947),
        )
        for period, slack, expected in cases:
            with self.subTest(period=period, slack=slack):
                cand, err = tighten_clock.compute_candidate_period(
                    original_period=period,
                    clock_slacks=[("clk", period, slack)],
                    slack_percent=-5.0,
                    min_step_percent=1.0,
                )
                self.assertIsNone(err)
                self.assertEqual(cand, expected)

    def test_a2_zero_and_minus_one_percent_slack_tighten_at_minus_five_percent(self):
        for slack in (0.0, -0.05):
            with self.subTest(slack=slack):
                cand, err = tighten_clock.compute_candidate_period(
                    original_period=5.0,
                    clock_slacks=[("clk", 5.0, slack)],
                    slack_percent=-5.0,
                    min_step_percent=1.0,
                )
                self.assertIsNone(err)
                self.assertIsNotNone(cand)
                self.assertLess(cand, 5.0)

    def test_a3_at_or_below_target_kept_without_openroad_and_names_slack_and_target(
        self,
    ):
        for period, slack in ((5.0, -0.25), (545.0, -76.177)):
            with self.subTest(
                period=period, slack=slack
            ), tempfile.TemporaryDirectory() as tmp:
                logs, reports, results, src_sdc = _make_stub_run_tree(
                    tmp,
                    sdc_text=f"create_clock -name clk -period {period} [get_ports clk]\n",
                    stage_json={"finish__timing__setup__ws__clock:clk": slack},
                )
                report, _ = tighten_clock.run_workflow(
                    logs_dir=logs,
                    reports_dir=reports,
                    results_dir=results,
                    source_sdc=src_sdc,
                    measure_runner=lambda **kw: self.fail("OpenROAD must not start"),
                )
                self.assertEqual(report.schema, 2)
                self.assertEqual(len(report.clocks), 1)
                entry = report.clocks[0]
                self.assertEqual(entry.status, "kept")
                self.assertEqual(entry.final_period, period)
                self.assertIsNone(entry.candidate_period)
                self.assertIn(f"{slack:g}", entry.reason)
                self.assertIn(f"{-0.05 * period:g}", entry.reason)

    def test_a4_never_lengthens_across_section3_designs_and_rounding_edge(self):
        # All 13 designs from spec Section 3: 8 shorter, 5 longer (must be kept).
        section3 = (
            ("asap7/jpeg_lvt", 600.0, 14.425, True),
            ("gt2n/jpeg", 400.0, 3.433, True),
            ("asap7/aes-block", 450.0, 1.938, True),
            ("asap7/cva6", 910.0, 0.02, True),
            ("asap7/aes_lvt", 310.0, -1.922, True),
            ("gt2n/aes", 350.0, -4.502, True),
            ("asap7/aes-mbff", 350.0, -6.204, True),
            ("asap7/swerv_wrapper", 1300.0, -45.856, True),
            ("nangate45/tinyRocket", 1.2, -0.108, False),
            ("asap7/jpeg", 545.0, -76.177, False),
            ("gt2n/gcd", 170.0, -44.733, False),
            ("asap7/mock-alu", 300.0, -265.891, False),
            ("nangate45/cva6", 1.0, -1.306, False),
        )
        for name, period, slack, expect_shorter in section3:
            with self.subTest(design=name):
                cand, err = tighten_clock.compute_candidate_period(
                    original_period=period,
                    clock_slacks=[("clk", period, slack)],
                    slack_percent=-5.0,
                    min_step_percent=1.0,
                )
                if expect_shorter:
                    self.assertIsNone(err)
                    self.assertLess(cand, period)
                else:
                    self.assertIsNone(cand)
                    self.assertIsNotNone(err)

        # Rounding edge from A4: P=1.2, s=-0.0594 with min_step=0 rounds up to 1.2 -> kept.
        cand, err = tighten_clock.compute_candidate_period(
            original_period=1.2,
            clock_slacks=[("clk", 1.2, -0.0594)],
            slack_percent=-5.0,
            min_step_percent=0.0,
        )
        self.assertIsNone(cand)
        self.assertIn("not shorter", err)

    def test_a5_minimum_step_filter_at_one_percent_and_zero_percent(self):
        # ~0.24% possible reduction vs ~1.5% possible reduction at -5% target.
        small_step_slack = -0.474  # on P=10 -> r=1.0474/1.05=0.99752 -> p=9.977 (0.23%)
        large_step_slack = -0.341  # on P=10 -> r=1.0341/1.05=0.98486 -> p=9.85 (1.50%)

        cand_small, err_small = tighten_clock.compute_candidate_period(
            original_period=10.0,
            clock_slacks=[("clk", 10.0, small_step_slack)],
            slack_percent=-5.0,
            min_step_percent=1.0,
        )
        self.assertIsNone(cand_small)
        self.assertIn("minimum step", err_small)

        cand_large, err_large = tighten_clock.compute_candidate_period(
            original_period=10.0,
            clock_slacks=[("clk", 10.0, large_step_slack)],
            slack_percent=-5.0,
            min_step_percent=1.0,
        )
        self.assertIsNone(err_large)
        self.assertEqual(cand_large, 9.85)

        cand_small_zero, err_small_zero = tighten_clock.compute_candidate_period(
            original_period=10.0,
            clock_slacks=[("clk", 10.0, small_step_slack)],
            slack_percent=-5.0,
            min_step_percent=0.0,
        )
        self.assertIsNone(err_small_zero)
        self.assertLess(cand_small_zero, 10.0)

        cand_large_zero, err_large_zero = tighten_clock.compute_candidate_period(
            original_period=10.0,
            clock_slacks=[("clk", 10.0, large_step_slack)],
            slack_percent=-5.0,
            min_step_percent=0.0,
        )
        self.assertIsNone(err_large_zero)
        self.assertEqual(cand_large_zero, 9.85)

    def test_a6_unit_generated_clock_with_2p_sets_period_and_uses_own_limit(self):
        # Master P=5.0 has +10% slack (+0.5); generated 2P=10.0 has -2% slack (-0.2).
        # Generated clock has lower slack percent and must set candidate period.
        cand, err = tighten_clock.compute_candidate_period(
            original_period=5.0,
            clock_slacks=[("clk", 5.0, 0.5), ("clk_div2", 10.0, -0.2)],
            slack_percent=-5.0,
            min_step_percent=1.0,
        )
        self.assertIsNone(err)
        expected_r = (1.0 - (-0.2 / 10.0)) / 1.05
        expected_p = tighten_clock.round_up_sig_figs(5.0 * expected_r * 1.0001, 4)
        self.assertEqual(cand, expected_p)

        # Verify _verify_trial_slacks uses clk_div2's own period (2 * p), not p.
        prev = tighten_clock.MeasureResult(
            time_unit="ns",
            clocks={
                "clk": tighten_clock.MeasuredClock("clk", 5.0, (0.0, 2.5), slack=0.5),
                "clk_div2": tighten_clock.MeasuredClock(
                    "clk_div2", 10.0, (0.0, 5.0), is_generated=True, slack=-0.2
                ),
            },
        )
        # At p=4.858, clk_div2 period is 9.716 -> limit is -0.4858.
        # A slack of -0.45 is below -0.05 * 4.858 (-0.2429) but above -0.4858 -> must pass.
        trial_pass = tighten_clock.MeasureResult(
            time_unit="ns",
            clocks={
                "clk": tighten_clock.MeasuredClock(
                    "clk", cand, (0.0, cand / 2), slack=0.35
                ),
                "clk_div2": tighten_clock.MeasuredClock(
                    "clk_div2", 2 * cand, (0.0, cand), is_generated=True, slack=-0.45
                ),
            },
        )
        self.assertIsNone(tighten_clock._verify_trial_slacks(prev, trial_pass, -0.05))

        trial_fail = tighten_clock.MeasureResult(
            time_unit="ns",
            clocks={
                "clk": tighten_clock.MeasuredClock(
                    "clk", cand, (0.0, cand / 2), slack=0.35
                ),
                "clk_div2": tighten_clock.MeasuredClock(
                    "clk_div2", 2 * cand, (0.0, cand), is_generated=True, slack=-0.50
                ),
            },
        )
        fail_msg = tighten_clock._verify_trial_slacks(prev, trial_fail, -0.05)
        self.assertIsNotNone(fail_msg)
        self.assertIn("clk_div2", fail_msg)

    def test_a7_linked_virtual_clock_below_target_keeps_primary_clock(self):
        with tempfile.TemporaryDirectory() as tmp:
            logs, reports, results, src_sdc = _make_stub_run_tree(
                tmp,
                sdc_text=(
                    "create_clock -name core_clock -period 5.0 [get_ports clk]\n"
                    "create_clock -name vclk_core_clock -period 5.0\n"
                ),
                stage_json={
                    "finish__timing__setup__ws__clock:core_clock": 0.05,  # +1%
                    "finish__timing__setup__ws__clock:vclk_core_clock": -0.40,  # -8%
                },
            )
            report, _ = tighten_clock.run_workflow(
                logs_dir=logs,
                reports_dir=reports,
                results_dir=results,
                source_sdc=src_sdc,
                clock="core_clock",
                linked_clocks=["vclk_core_clock"],
                measure_runner=lambda **kw: self.fail("OpenROAD must not start"),
            )
            entry = report.clocks[0]
            self.assertEqual(entry.status, "kept")
            self.assertEqual(entry.final_period, 5.0)
            self.assertIn("vclk_core_clock", entry.reason)

    def test_a12_byte_preserving_source_sdc_edit(self):
        original = (
            "# Header comment preserved\r\n"
            "current_design top\r\n"
            "set clk_period 310 ;# inline comment\r\n"
            "set clk_io_pct 0.2\r\n"
            "create_clock -name clk -period $clk_period [get_ports clk]\r\n"
            "set_clock_latency 42.5 [get_clocks clk]\r\n"
            "set_input_delay [expr { $clk_period * $clk_io_pct }] -clock clk [all_inputs]\r\n"
        )
        candidates = tighten_clock.find_sdc_candidates(original)
        self.assertEqual(len(candidates), 2)  # clk_period and clk_io_pct
        clk_cand = candidates[0]
        self.assertEqual(clk_cand.line, 3)
        self.assertEqual(clk_cand.kind, "set")
        edits = tighten_clock.build_candidate_edits([clk_cand], 310.0, 296.8)
        updated = tighten_clock.apply_span_edits(original, edits)
        expected = original.replace("set clk_period 310 ;#", "set clk_period 296.8 ;#")
        self.assertEqual(updated.encode("utf-8"), expected.encode("utf-8"))

        # Decimal point is always written for integer-valued periods (e.g., 1280.0).
        int_edits = tighten_clock.build_candidate_edits([clk_cand], 310.0, 280.0)
        int_updated = tighten_clock.apply_span_edits(original, int_edits)
        self.assertIn("set clk_period 280.0 ;# inline comment\r\n", int_updated)

    def test_a16_apply_detects_concurrent_edit_and_preserves_symlink_and_mode(self):
        with tempfile.TemporaryDirectory() as tmp:
            real_sdc = os.path.join(tmp, "real_constraint.sdc")
            link_sdc = os.path.join(tmp, "link_constraint.sdc")
            sdc_body = (
                "set clk_period 10.0\n"
                "create_clock -name clk -period $clk_period [get_ports clk]\n"
            )
            with open(real_sdc, "w") as f:
                f.write(sdc_body)
            os.chmod(real_sdc, 0o640)
            os.symlink(real_sdc, link_sdc)

            logs, reports, results, _ = _make_stub_run_tree(
                tmp,
                sdc_text="create_clock -name clk -period 10.0 [get_ports clk]\n",
                source_sdc_text=None,
                stage_json={"finish__timing__setup__ws__clock:clk": 2.0},
            )
            base_clks = {
                "clk": tighten_clock.MeasuredClock("clk", 10.0, (0.0, 5.0), slack=2.0)
            }

            def make_runner(mutate_during_trial=False):
                def runner(
                    *,
                    odb_path,
                    sdc_path,
                    spef_path,
                    lib_files,
                    probe_sdcs,
                    openroad_exe,
                ):
                    if probe_sdcs:
                        probes = [
                            tighten_clock.ProbeSnapshot(
                                path=probe_sdcs[0],
                                error=None,
                                clocks={"clk": (9.0, (0.0, 4.5))},
                            )
                        ]
                        return tighten_clock.MeasureResult(
                            time_unit="ns", clocks=base_clks, probes=probes
                        )
                    if mutate_during_trial:
                        with open(real_sdc, "a") as f:
                            f.write("# concurrent edit\n")
                    with open(sdc_path) as f:
                        txt = f.read()
                    p = float(txt.splitlines()[0].split()[-1])
                    return tighten_clock.MeasureResult(
                        time_unit="ns",
                        clocks={
                            "clk": tighten_clock.MeasuredClock(
                                "clk", p, (0.0, p / 2.0), slack=2.0 - (10.0 - p)
                            )
                        },
                    )

                return runner

            # Case 1: symlink and file mode preserved on --apply.
            report, _ = tighten_clock.run_workflow(
                logs_dir=logs,
                reports_dir=reports,
                results_dir=results,
                source_sdc=link_sdc,
                apply_changes=True,
                measure_runner=make_runner(mutate_during_trial=False),
            )
            self.assertTrue(report.applied)
            self.assertTrue(os.path.islink(link_sdc))
            self.assertEqual(os.path.realpath(link_sdc), os.path.realpath(real_sdc))
            self.assertEqual(stat.S_IMODE(os.stat(real_sdc).st_mode), 0o640)
            with open(real_sdc) as f:
                self.assertIn(
                    f"set clk_period {report.clocks[0].final_period}", f.read()
                )

            # Case 2: concurrent modification during run aborts apply, publishes no SDC,
            # records output_sdc=None & applied=False, and exits 1.
            with open(real_sdc, "w") as f:
                f.write(sdc_body)
            os.chmod(real_sdc, 0o640)
            out_sdc = os.path.join(results, "tightened_clks.sdc")
            rep_json = os.path.join(reports, "clock_tightening.json")
            with self.assertRaisesRegex(RuntimeError, "changed during the run"):
                tighten_clock.run_workflow(
                    logs_dir=logs,
                    reports_dir=reports,
                    results_dir=results,
                    source_sdc=link_sdc,
                    output_sdc=out_sdc,
                    report_json=rep_json,
                    apply_changes=True,
                    measure_runner=make_runner(mutate_during_trial=True),
                )
            self.assertFalse(os.path.exists(out_sdc))
            with open(rep_json) as f:
                rep_data = json.load(f)
            self.assertIsNone(rep_data["output_sdc"])
            self.assertFalse(rep_data["applied"])
            with open(real_sdc) as f:
                content = f.read()
            self.assertIn("set clk_period 10.0", content)
            self.assertIn("# concurrent edit", content)

    def test_generated_outputs_respect_umask_permissions(self):
        for umask_val, expected_mode in ((0o022, 0o644), (0o077, 0o600)):
            with self.subTest(umask=oct(umask_val)):
                old_umask = os.umask(umask_val)
                try:
                    with tempfile.TemporaryDirectory() as tmp:
                        sdc_body = (
                            "set clk_period 10.0\n"
                            "create_clock -name clk -period $clk_period [get_ports clk]\n"
                        )
                        logs, reports, results, src_sdc = _make_stub_run_tree(
                            tmp,
                            sdc_text="create_clock -name clk -period 10.0 [get_ports clk]\n",
                            source_sdc_text=sdc_body,
                            stage_json={"finish__timing__setup__ws__clock:clk": 2.0},
                        )
                        base_clks = {
                            "clk": tighten_clock.MeasuredClock(
                                "clk", 10.0, (0.0, 5.0), slack=2.0
                            )
                        }

                        def runner(
                            *,
                            odb_path,
                            sdc_path,
                            spef_path,
                            lib_files,
                            probe_sdcs,
                            openroad_exe,
                        ):
                            if probe_sdcs:
                                probes = [
                                    tighten_clock.ProbeSnapshot(
                                        path=probe_sdcs[0],
                                        error=None,
                                        clocks={"clk": (9.0, (0.0, 4.5))},
                                    )
                                ]
                                return tighten_clock.MeasureResult(
                                    time_unit="ns", clocks=base_clks, probes=probes
                                )
                            with open(sdc_path) as f:
                                txt = f.read()
                            p = float(txt.splitlines()[0].split()[-1])
                            return tighten_clock.MeasureResult(
                                time_unit="ns",
                                clocks={
                                    "clk": tighten_clock.MeasuredClock(
                                        "clk",
                                        p,
                                        (0.0, p / 2.0),
                                        slack=2.0 - (10.0 - p),
                                    )
                                },
                            )

                        out_sdc = os.path.join(results, "tightened_clks.sdc")
                        rep_json = os.path.join(reports, "clock_tightening.json")
                        report, _ = tighten_clock.run_workflow(
                            logs_dir=logs,
                            reports_dir=reports,
                            results_dir=results,
                            source_sdc=src_sdc,
                            output_sdc=out_sdc,
                            report_json=rep_json,
                            apply_changes=False,
                            measure_runner=runner,
                        )
                        self.assertEqual(report.clocks[0].status, "tightened")
                        self.assertEqual(
                            stat.S_IMODE(os.stat(rep_json).st_mode), expected_mode
                        )
                        self.assertEqual(
                            stat.S_IMODE(os.stat(out_sdc).st_mode), expected_mode
                        )

                        preserved = os.path.join(tmp, "preserved.sdc")
                        with open(preserved, "wb") as f:
                            f.write(b"old\n")
                        os.chmod(preserved, 0o640)
                        tighten_clock._atomic_write_bytes(
                            preserved, b"new\n", preserve_mode=True
                        )
                        self.assertEqual(
                            stat.S_IMODE(os.stat(preserved).st_mode), 0o640
                        )
                finally:
                    os.umask(old_umask)

    def test_a18_section_5_9_failure_cases_and_exit_codes(self):
        # Row 1: missing checkpoint, metrics, or source SDC -> exit 1 naming file & stage.
        with tempfile.TemporaryDirectory() as tmp:
            logs, reports, results, src_sdc = _make_stub_run_tree(
                tmp,
                sdc_text="create_clock -name clk -period 5.0 [get_ports clk]\n",
                stage_json={"finish__timing__setup__ws__clock:clk": 1.0},
                create_odb=False,
            )
            rc = tighten_clock.main(
                [
                    "--logs",
                    logs,
                    "--reports",
                    reports,
                    "--results",
                    results,
                    "--source-sdc",
                    src_sdc,
                    "--stage",
                    "finish",
                ]
            )
            self.assertEqual(rc, 1)
            with self.assertRaisesRegex(ValueError, "6_final.odb.*finish"):
                tighten_clock.run_workflow(
                    logs_dir=logs,
                    reports_dir=reports,
                    results_dir=results,
                    source_sdc=src_sdc,
                    stage="finish",
                )

        with tempfile.TemporaryDirectory() as tmp:
            logs, reports, results, src_sdc = _make_stub_run_tree(
                tmp,
                sdc_text="create_clock -name clk -period 5.0 [get_ports clk]\n",
                stage_json=None,
            )
            with self.assertRaisesRegex(ValueError, "6_report.json.*finish"):
                tighten_clock.run_workflow(
                    logs_dir=logs,
                    reports_dir=reports,
                    results_dir=results,
                    source_sdc=src_sdc,
                )

        with tempfile.TemporaryDirectory() as tmp:
            logs, reports, results, _ = _make_stub_run_tree(
                tmp,
                sdc_text="create_clock -name clk -period 5.0 [get_ports clk]\n",
                stage_json={"finish__timing__setup__ws__clock:clk": 1.0},
            )
            missing_src = os.path.join(tmp, "no_such.sdc")
            with self.assertRaisesRegex(ValueError, "no_such.sdc.*finish"):
                tighten_clock.run_workflow(
                    logs_dir=logs,
                    reports_dir=reports,
                    results_dir=results,
                    source_sdc=missing_src,
                )

        # Row 2: unknown clock in TIGHTEN_CLOCK or TIGHTEN_LINKED_CLOCKS -> exit 1 listing clocks.
        with tempfile.TemporaryDirectory() as tmp:
            logs, reports, results, src_sdc = _make_stub_run_tree(
                tmp,
                sdc_text=(
                    "create_clock -name main_clk -period 5.0 [get_ports clk]\n"
                    "create_clock -name vclk_main -period 5.0\n"
                ),
                stage_json={"finish__timing__setup__ws__clock:main_clk": 1.0},
            )
            for argv in (
                ["--clock", "bogus"],
                ["--clock", "main_clk", "--linked-clock", "bogus"],
            ):
                with self.subTest(argv=argv):
                    rc = tighten_clock.main(
                        [
                            "--logs",
                            logs,
                            "--reports",
                            reports,
                            "--results",
                            results,
                            "--source-sdc",
                            src_sdc,
                            *argv,
                        ]
                    )
                    self.assertEqual(rc, 1)
            with self.assertRaisesRegex(ValueError, "main_clk.*vclk_main"):
                tighten_clock.run_workflow(
                    logs_dir=logs,
                    reports_dir=reports,
                    results_dir=results,
                    source_sdc=src_sdc,
                    clock="main_clk",
                    linked_clocks=["missing"],
                )

        # Row 3: invalid number in option -> clears old outputs, exit 1 with specific
        # diagnostic, and never launches OpenROAD.
        with tempfile.TemporaryDirectory() as tmp:
            logs, reports, results, src_sdc = _make_stub_run_tree(
                tmp,
                sdc_text="create_clock -name clk -period 5.0 [get_ports clk]\n",
                stage_json={"finish__timing__setup__ws__clock:clk": 1.0},
            )
            out_sdc = os.path.join(results, "tightened_clks.sdc")
            rep_json = os.path.join(reports, "clock_tightening.json")
            marker = os.path.join(tmp, "openroad_invoked")
            sentinel_or = os.path.join(tmp, "sentinel_or.sh")
            with open(sentinel_or, "w") as f:
                f.write(f"#!/usr/bin/env bash\ntouch {shlex.quote(marker)}\nexit 99\n")
            os.chmod(sentinel_or, 0o755)

            for bad_argv, expected_err in (
                (
                    ["--slack-percent", "abc"],
                    "invalid numeric value for --slack-percent",
                ),
                (
                    ["--slack-percent", "-inf"],
                    "invalid numeric value for --slack-percent",
                ),
                (
                    ["--slack-percent", "-nan"],
                    "invalid numeric value for --slack-percent",
                ),
                (["--slack-percent", "-100"], "slack_percent"),
                (["--slack-percent", "100"], "slack_percent"),
                (
                    ["--slack-percent", "nan"],
                    "invalid numeric value for --slack-percent",
                ),
                (["--min-step-percent", "-1"], "min_step_percent"),
                (["--min-step-percent", "100"], "min_step_percent"),
                (["--clock", "clk", "--min-period", "0"], "min_period"),
                (["--clock", "clk", "--min-period", "-2"], "min_period"),
                (["--stage", "bogus"], "unsupported stage"),
            ):
                with self.subTest(bad_argv=bad_argv):
                    with open(out_sdc, "w") as f:
                        f.write("stale sdc\n")
                    with open(rep_json, "w") as f:
                        f.write('{"stale": true}\n')
                    err_buf = io.StringIO()
                    with contextlib.redirect_stderr(err_buf):
                        rc = tighten_clock.main(
                            [
                                "--logs",
                                logs,
                                "--reports",
                                reports,
                                "--results",
                                results,
                                "--source-sdc",
                                src_sdc,
                                "--output-sdc",
                                out_sdc,
                                "--report-json",
                                rep_json,
                                "--openroad-exe",
                                sentinel_or,
                                *bad_argv,
                            ]
                        )
                    self.assertEqual(rc, 1)
                    self.assertIn(expected_err, err_buf.getvalue())
                    self.assertFalse(os.path.exists(marker))
                    self.assertFalse(os.path.exists(out_sdc))
                    self.assertFalse(os.path.exists(rep_json))

        # Row 4: OpenROAD exits with error -> clock failed with log tail, no output SDC, exit 1.
        with tempfile.TemporaryDirectory() as tmp:
            logs, reports, results, src_sdc = _make_stub_run_tree(
                tmp,
                sdc_text="create_clock -name clk -period 5.0 [get_ports clk]\n",
                stage_json={"finish__timing__setup__ws__clock:clk": 1.0},
            )
            out_sdc = os.path.join(results, "tightened_clks.sdc")
            rep_json = os.path.join(reports, "clock_tightening.json")
            with open(out_sdc, "w") as f:
                f.write("stale\n")
            rc = tighten_clock.main(
                [
                    "--logs",
                    logs,
                    "--reports",
                    reports,
                    "--results",
                    results,
                    "--source-sdc",
                    src_sdc,
                    "--output-sdc",
                    out_sdc,
                    "--report-json",
                    rep_json,
                    "--openroad-exe",
                    "false",
                ]
            )
            self.assertEqual(rc, 1)
            self.assertFalse(os.path.exists(out_sdc))
            with open(rep_json) as f:
                data = json.load(f)
            self.assertEqual(data["schema"], 2)
            self.assertIsNone(data["output_sdc"])
            self.assertFalse(data["applied"])
            self.assertEqual(data["clocks"][0]["status"], "failed")
            self.assertIn("OpenROAD measurement failed", data["clocks"][0]["reason"])

        # Row 5: TIGHTEN_LINKED_CLOCKS or TIGHTEN_MIN_PERIOD without TIGHTEN_CLOCK ->
        # clears old outputs, exit 1 with specific diagnostic, never starts OpenROAD.
        with tempfile.TemporaryDirectory() as tmp:
            logs, reports, results, src_sdc = _make_stub_run_tree(
                tmp,
                sdc_text=(
                    "create_clock -name clk -period 5.0 [get_ports clk]\n"
                    "create_clock -name vclk -period 5.0\n"
                ),
                stage_json={
                    "finish__timing__setup__ws__clock:clk": 1.0,
                    "finish__timing__setup__ws__clock:vclk": 1.0,
                },
            )
            out_sdc = os.path.join(results, "tightened_clks.sdc")
            rep_json = os.path.join(reports, "clock_tightening.json")
            marker = os.path.join(tmp, "openroad_invoked")
            sentinel_or = os.path.join(tmp, "sentinel_or.sh")
            with open(sentinel_or, "w") as f:
                f.write(f"#!/usr/bin/env bash\ntouch {shlex.quote(marker)}\nexit 99\n")
            os.chmod(sentinel_or, 0o755)
            for bad_argv in (
                ["--linked-clock", "vclk"],
                ["--min-period", "1.0"],
            ):
                with self.subTest(bad_argv=bad_argv):
                    with open(out_sdc, "w") as f:
                        f.write("stale sdc\n")
                    with open(rep_json, "w") as f:
                        f.write('{"stale": true}\n')
                    err_buf = io.StringIO()
                    with contextlib.redirect_stderr(err_buf):
                        rc = tighten_clock.main(
                            [
                                "--logs",
                                logs,
                                "--reports",
                                reports,
                                "--results",
                                results,
                                "--source-sdc",
                                src_sdc,
                                "--output-sdc",
                                out_sdc,
                                "--report-json",
                                rep_json,
                                "--openroad-exe",
                                sentinel_or,
                                *bad_argv,
                            ]
                        )
                    self.assertEqual(rc, 1)
                    self.assertIn("require TIGHTEN_CLOCK", err_buf.getvalue())
                    self.assertFalse(os.path.exists(marker))
                    self.assertFalse(os.path.exists(out_sdc))
                    self.assertFalse(os.path.exists(rep_json))

        # Row 6: linked clock has another period -> kept, exit 0.
        with tempfile.TemporaryDirectory() as tmp:
            logs, reports, results, src_sdc = _make_stub_run_tree(
                tmp,
                sdc_text=(
                    "create_clock -name clk_a -period 5.0 [get_ports a]\n"
                    "create_clock -name clk_b -period 6.0 [get_ports b]\n"
                ),
                stage_json={
                    "finish__timing__setup__ws__clock:clk_a": 1.0,
                    "finish__timing__setup__ws__clock:clk_b": 1.0,
                },
            )
            rep_json = os.path.join(reports, "clock_tightening.json")
            rc = tighten_clock.main(
                [
                    "--logs",
                    logs,
                    "--reports",
                    reports,
                    "--results",
                    results,
                    "--source-sdc",
                    src_sdc,
                    "--clock",
                    "clk_a",
                    "--linked-clock",
                    "clk_b",
                    "--report-json",
                    rep_json,
                ]
            )
            self.assertEqual(rc, 0)
            with open(rep_json) as f:
                data = json.load(f)
            self.assertEqual(data["clocks"][0]["status"], "kept")
            self.assertIn("period", data["clocks"][0]["reason"])

        # Row 7: no line sets period -> kept, exit 0.
        with tempfile.TemporaryDirectory() as tmp:
            logs, reports, results, src_sdc = _make_stub_run_tree(
                tmp,
                sdc_text="create_clock -name clk -period 5.0 [get_ports clk]\n",
                source_sdc_text=(
                    "set p [expr {2.0 + 3.0}]\n"
                    "create_clock -name clk -period $p [get_ports clk]\n"
                ),
                stage_json={"finish__timing__setup__ws__clock:clk": 1.0},
            )
            base_clks = {
                "clk": tighten_clock.MeasuredClock("clk", 5.0, (0.0, 2.5), slack=1.0)
            }
            report, _ = tighten_clock.run_workflow(
                logs_dir=logs,
                reports_dir=reports,
                results_dir=results,
                source_sdc=src_sdc,
                measure_runner=lambda **kw: tighten_clock.MeasureResult(
                    "ns", base_clks, []
                ),
            )
            self.assertEqual(report.clocks[0].status, "kept")
            self.assertEqual(report.clocks[0].source_lines, [])

        # Row 8: source SDC does not match run -> kept, exit 0.
        with tempfile.TemporaryDirectory() as tmp:
            logs, reports, results, src_sdc = _make_stub_run_tree(
                tmp,
                sdc_text="create_clock -name clk -period 5.0 [get_ports clk]\n",
                stage_json={"finish__timing__setup__ws__clock:clk": 1.0},
            )
            stale_clks = {
                "clk": tighten_clock.MeasuredClock("clk", 4.0, (0.0, 2.0), slack=0.0)
            }
            report, _ = tighten_clock.run_workflow(
                logs_dir=logs,
                reports_dir=reports,
                results_dir=results,
                source_sdc=src_sdc,
                measure_runner=lambda **kw: tighten_clock.MeasureResult(
                    "ns", stale_clks, []
                ),
            )
            self.assertEqual(report.clocks[0].status, "kept")
            self.assertIn("source SDC does not match the run", report.clocks[0].reason)

        # Row 9: slack at/below target -> kept, exit 0.
        with tempfile.TemporaryDirectory() as tmp:
            logs, reports, results, src_sdc = _make_stub_run_tree(
                tmp,
                sdc_text="create_clock -name clk -period 5.0 [get_ports clk]\n",
                stage_json={"finish__timing__setup__ws__clock:clk": -0.3},
            )
            rep_json = os.path.join(reports, "clock_tightening.json")
            rc = tighten_clock.main(
                [
                    "--logs",
                    logs,
                    "--reports",
                    reports,
                    "--results",
                    results,
                    "--source-sdc",
                    src_sdc,
                    "--report-json",
                    rep_json,
                ]
            )
            self.assertEqual(rc, 0)
            with open(rep_json) as f:
                self.assertEqual(json.load(f)["clocks"][0]["status"], "kept")

        # Row 10: recheck rejects period -> kept with clock and limit, exit 0.
        with tempfile.TemporaryDirectory() as tmp:
            logs, reports, results, src_sdc = _make_stub_run_tree(
                tmp,
                sdc_text="create_clock -name clk -period 5.0 [get_ports clk]\n",
                source_sdc_text=(
                    "set clk_period 5.0\n"
                    "create_clock -name clk -period $clk_period [get_ports clk]\n"
                ),
                stage_json={"finish__timing__setup__ws__clock:clk": 1.0},
            )
            base_clks = {
                "clk": tighten_clock.MeasuredClock("clk", 5.0, (0.0, 2.5), slack=1.0)
            }

            def reject_runner(**kw):
                if kw["probe_sdcs"]:
                    return tighten_clock.MeasureResult(
                        "ns",
                        base_clks,
                        [
                            tighten_clock.ProbeSnapshot(
                                kw["probe_sdcs"][0], None, {"clk": (4.5, (0.0, 2.25))}
                            )
                        ],
                    )
                with open(kw["sdc_path"]) as f:
                    p = float(f.readline().split()[-1])
                return tighten_clock.MeasureResult(
                    "ns",
                    {
                        "clk": tighten_clock.MeasuredClock(
                            "clk", p, (0.0, p / 2.0), slack=-0.5
                        )
                    },
                )

            report, _ = tighten_clock.run_workflow(
                logs_dir=logs,
                reports_dir=reports,
                results_dir=results,
                source_sdc=src_sdc,
                measure_runner=reject_runner,
            )
            entry = report.clocks[0]
            self.assertEqual(entry.status, "kept")
            self.assertEqual(entry.rechecked_slack, -0.5)
            self.assertIn("clk", entry.reason)
            self.assertIn("limit", entry.reason)

        # Row 11: selected clock is generated or virtual -> kept naming primary clocks, exit 0.
        with tempfile.TemporaryDirectory() as tmp:
            logs, reports, results, src_sdc = _make_stub_run_tree(
                tmp,
                sdc_text=(
                    "create_clock -name main_clk -period 5.0 [get_ports clk]\n"
                    "create_clock -name vclk_main -period 5.0\n"
                    "create_generated_clock -name div_clk -source [get_ports clk] "
                    "-master_clock main_clk -divide_by 2 [get_pins u/Q]\n"
                ),
                stage_json={
                    "finish__timing__setup__ws__clock:main_clk": 1.0,
                    "finish__timing__setup__ws__clock:vclk_main": 1.0,
                    "finish__timing__setup__ws__clock:div_clk": 1.0,
                },
            )
            for sel, kind in (("vclk_main", "virtual"), ("div_clk", "generated")):
                with self.subTest(clock=sel):
                    rep_json = os.path.join(reports, f"{sel}.json")
                    rc = tighten_clock.main(
                        [
                            "--logs",
                            logs,
                            "--reports",
                            reports,
                            "--results",
                            results,
                            "--source-sdc",
                            src_sdc,
                            "--clock",
                            sel,
                            "--report-json",
                            rep_json,
                        ]
                    )
                    self.assertEqual(rc, 0)
                    with open(rep_json) as f:
                        entry = json.load(f)["clocks"][0]
                    self.assertEqual(entry["status"], "kept")
                    self.assertIn(kind, entry["reason"])
                    self.assertIn("main_clk", entry["reason"])

    def test_preserved_regressions_stale_metrics_unconstrained_output_alias_and_parse_sdc(
        self,
    ):
        # parse_sdc_clocks signature and bus port name preservation.
        with tempfile.TemporaryDirectory() as tmp:
            sdc = os.path.join(tmp, "bus.sdc")
            with open(sdc, "w") as f:
                f.write("create_clock -period 5.0 [get_ports {clk[0]}]\n")
            clocks = tighten_clock.parse_sdc_clocks(sdc)
            self.assertIn("clk[0]", clocks)
            self.assertAlmostEqual(clocks["clk[0]"].period, 5.0)

        # Hold-only, fmax-only, unconstrained, and stale metadata keep without OpenROAD.
        for stage_json, metadata_json, stage_rpt, expect_word in (
            ({"finish__timing__hold__ws": 1.25}, None, None, "hold"),
            ({"finish__timing__fmax__clock:clk": 5e8}, None, None, "fmax"),
            (
                {"finish__timing__setup__ws__clock:clk": "unconstrained"},
                None,
                None,
                "unconstrained",
            ),
            (
                None,
                {
                    "constraints__clocks__details": ["clk: 10.0"],
                    "finish__timing__setup__ws__clock:clk": 2.0,
                },
                "finish report_clock_setup_slack\nclk period = 10.0 setup_ws = 2.0\n",
                "different clock periods",
            ),
        ):
            with self.subTest(
                expect_word=expect_word
            ), tempfile.TemporaryDirectory() as tmp:
                logs, reports, results, src_sdc = _make_stub_run_tree(
                    tmp,
                    sdc_text="create_clock -name clk -period 5.0 [get_ports clk]\n",
                    stage_json=stage_json,
                    metadata_json=metadata_json,
                    stage_rpt=stage_rpt,
                )
                report, _ = tighten_clock.run_workflow(
                    logs_dir=logs,
                    reports_dir=reports,
                    results_dir=results,
                    source_sdc=src_sdc,
                    measure_runner=lambda **kw: self.fail("OpenROAD must not start"),
                )
                self.assertEqual(report.clocks[0].status, "kept")
                self.assertIn(expect_word, report.clocks[0].reason.lower())

        # Output path cannot alias an input (including hard link and source_sdc).
        with tempfile.TemporaryDirectory() as tmp:
            logs, _, results, src_sdc = _make_stub_run_tree(
                tmp,
                sdc_text="create_clock -name clk -period 5.0 [get_ports clk]\n",
                stage_json={"finish__timing__setup__ws__clock:clk": 1.0},
            )
            ckpt_sdc = os.path.join(results, "6_final.sdc")
            link = os.path.join(results, "alias.sdc")
            os.link(ckpt_sdc, link)
            for output in (
                {"output_sdc": link},
                {"output_sdc": src_sdc},
                {"report_json": ckpt_sdc},
            ):
                with self.subTest(output=output), self.assertRaisesRegex(
                    ValueError, "output"
                ):
                    tighten_clock.run_workflow(
                        logs_dir=logs,
                        results_dir=results,
                        source_sdc=src_sdc,
                        measure_runner=lambda **kw: self.fail("unsafe output"),
                        **output,
                    )
            self.assertIn("clk", tighten_clock.parse_sdc_clocks(ckpt_sdc))

    def test_run_openroad_measure_defaults_work_home_for_make_env(self):
        with tempfile.TemporaryDirectory() as tmp:
            odb = os.path.join(tmp, "6_final.odb")
            sdc = os.path.join(tmp, "src.sdc")
            with open(odb, "w") as f:
                f.write("stub\n")
            with open(sdc, "w") as f:
                f.write("create_clock -name clk -period 5.0 [get_ports clk]\n")
            captured = os.path.join(tmp, "env.json")
            fake_or = os.path.join(tmp, "fake_or.py")
            with open(fake_or, "w") as f:
                f.write(
                    "#!/usr/bin/env python3\n"
                    "import json, os\n"
                    f"with open({captured!r}, 'w') as ef:\n"
                    "    json.dump({'WORK_HOME': os.environ.get('WORK_HOME')}, ef)\n"
                    "with open(os.environ['TIGHTEN_CLOCK_RESULT_JSON'], 'w') as rf:\n"
                    "    json.dump({'time_unit': 'ns', 'clocks': {'clk': {'period': 5.0, 'waveform': [0.0, 2.5], 'is_virtual': False, 'is_generated': False, 'is_propagated': False, 'slack': 1.0}}, 'probes': []}, rf)\n"
                )
            os.chmod(fake_or, 0o755)
            keys = [*tighten_clock.ORFS_MAKE_ENV_KEYS, "WORK_HOME", "FLOW_HOME"]
            saved = {k: os.environ.get(k) for k in keys}
            try:
                for k in tighten_clock.ORFS_MAKE_ENV_KEYS:
                    os.environ[k] = "/tmp/platform" if k == "PLATFORM_DIR" else ""
                os.environ.pop("WORK_HOME", None)
                os.environ["FLOW_HOME"] = tmp
                res = tighten_clock.run_openroad_measure(
                    odb_path=odb,
                    sdc_path=sdc,
                    spef_path=None,
                    lib_files=[],
                    probe_sdcs=[],
                    openroad_exe=f"{sys.executable} {fake_or}",
                )
                self.assertIn("clk", res.clocks)
                with open(captured) as ef:
                    self.assertEqual(json.load(ef)["WORK_HOME"], tmp)
                os.environ.pop("FLOW_HOME", None)
                tighten_clock.run_openroad_measure(
                    odb_path=odb,
                    sdc_path=sdc,
                    spef_path=None,
                    lib_files=[],
                    probe_sdcs=[],
                    openroad_exe=f"{sys.executable} {fake_or}",
                )
                with open(captured) as ef:
                    self.assertEqual(
                        json.load(ef)["WORK_HOME"], os.path.realpath(FLOW_DIR)
                    )
            finally:
                for k, v in saved.items():
                    if v is None:
                        os.environ.pop(k, None)
                    else:
                        os.environ[k] = v


@unittest.skipUnless(openroad_cmd(), "no openroad: set OPENROAD_EXE")
class TestTightenClockOpenRoadEndToEnd(unittest.TestCase):
    def _measure_sdc_in_openroad(self, tmp, odb_path, sdc_path, clk_name):
        probe = os.path.join(tmp, "probe.tcl")
        with open(probe, "w") as f:
            f.write(f"""\
source {{{os.path.join(SCRIPTS_DIR, "util.tcl")}}}
source {{{os.path.join(SCRIPTS_DIR, "report_metrics.tcl")}}}
read_liberty {{{LIB_FILE}}}
read_db {{{odb_path}}}
read_sdc {{{sdc_path}}}
sta::update_generated_clks
set clk [get_clocks {{{clk_name}}}]
puts "PERIOD=[format %.17g [sta::time_sta_ui [$clk period]]]"
puts "SLACK=[format %.17g [clock_setup_worst_slack $clk]]"
""")
        proc = subprocess.run(
            [*openroad_cmd(), "-no_init", "-no_splash", "-exit", probe],
            cwd=tmp,
            env=dict(os.environ, REPORTS_DIR=tmp),
            capture_output=True,
            text=True,
        )
        self.assertEqual(proc.returncode, 0, f"{proc.stdout}\n{proc.stderr}")
        vals = {}
        for line in proc.stdout.splitlines():
            if "=" in line:
                k, v = line.split("=", 1)
                if k in ("PERIOD", "SLACK"):
                    vals[k] = float(v)
        return vals["PERIOD"], vals["SLACK"]

    def test_a2_openroad_zero_and_minus_one_percent_slack_tighten(self):
        # Measure baseline delay first so we can dial exact ~0% and ~-1% setup slack.
        with tempfile.TemporaryDirectory() as tmp:
            probe_sdc = (
                "set clk_period 5.0\n"
                "create_clock -name clk -period $clk_period [get_ports clk]\n"
                "set_input_delay 1.0 -clock clk [get_ports d]\n"
                "set_output_delay 0.1 -clock clk [get_ports q]\n"
            )
            logs, _, results, _ = _build_completed_run(
                tmp, SINGLE_CLOCK_NETLIST, probe_sdc
            )
            with open(os.path.join(logs, "6_report.json")) as f:
                slack_at_5 = json.load(f)["finish__timing__setup__ws__clock:clk"]
            base_delay = 5.0 - slack_at_5  # exact required period for 0 slack

        for target_pct in (0.0, -0.01):
            with self.subTest(
                target_pct=target_pct
            ), tempfile.TemporaryDirectory() as tmp:
                # Keep identical I/O delays so slack at P = base_delay / (1 - target_pct)
                # equals target_pct * P.
                period = round(base_delay / (1.0 - target_pct), 6)
                sdc = (
                    f"set clk_period {period}\n"
                    "create_clock -name clk -period $clk_period [get_ports clk]\n"
                    "set_input_delay 1.0 -clock clk [get_ports d]\n"
                    "set_output_delay 0.1 -clock clk [get_ports q]\n"
                )
                logs, reports, results, src_sdc = _build_completed_run(
                    tmp, SINGLE_CLOCK_NETLIST, sdc
                )
                with open(os.path.join(logs, "6_report.json")) as f:
                    measured = json.load(f)["finish__timing__setup__ws__clock:clk"]
                self.assertAlmostEqual(measured / period, target_pct, delta=0.005)
                report, unit = tighten_clock.run_workflow(
                    logs_dir=logs,
                    reports_dir=reports,
                    results_dir=results,
                    source_sdc=src_sdc,
                    lib_files=[LIB_FILE],
                    openroad_exe=shlex.join(openroad_cmd()),
                )
                self.assertEqual(unit, "ns")
                entry = report.clocks[0]
                self.assertEqual(entry.status, "tightened", entry.reason)
                self.assertLess(entry.final_period, period)
                self.assertGreaterEqual(
                    entry.rechecked_slack,
                    -0.05 * entry.final_period - 1e-6 * entry.final_period,
                )

    def test_a6_openroad_generated_clock_2p_limits_master_with_own_period(self):
        netlist = """\
module top (
  input clk,
  input d_fast,
  input d_slow,
  output q_fast,
  output q_slow
);
  wire div, f1, f2, s1, s2;
  DFF_X1 u_div (.D(div), .CK(clk), .Q(div));
  DFF_X1 rf1 (.D(d_fast), .CK(clk), .Q(f1));
  INV_X1 uf1 (.A(f1), .ZN(f2));
  DFF_X1 rf2 (.D(f2), .CK(clk), .Q(q_fast));

  DFF_X1 rs1 (.D(d_slow), .CK(div), .Q(s1));
  INV_X1 us1 (.A(s1), .ZN(s2));
  DFF_X1 rs2 (.D(s2), .CK(div), .Q(q_slow));
endmodule
"""
        # Master P=5.0 has large positive slack (~+4.8 ns); generated clk_div has 2P=10.0.
        # Set d_slow input delay to 10.15 so clk_div has ~-0.2 ns (-2%) slack while clk has +4.8 ns.
        sdc = (
            "set clk_period 5.0\n"
            "create_clock -name clk -period $clk_period [get_ports clk]\n"
            "create_generated_clock -name clk_div -source [get_ports clk] "
            "-master_clock clk -divide_by 2 [get_pins u_div/Q]\n"
            "set_input_delay 0.1 -clock clk [get_ports d_fast]\n"
            "set_output_delay 0.1 -clock clk [get_ports q_fast]\n"
            "set_input_delay 10.15 -clock clk_div [get_ports d_slow]\n"
            "set_output_delay 0.1 -clock clk_div [get_ports q_slow]\n"
        )
        with tempfile.TemporaryDirectory() as tmp:
            logs, reports, results, src_sdc = _build_completed_run(tmp, netlist, sdc)
            report, _ = tighten_clock.run_workflow(
                logs_dir=logs,
                reports_dir=reports,
                results_dir=results,
                source_sdc=src_sdc,
                lib_files=[LIB_FILE],
                openroad_exe=shlex.join(openroad_cmd()),
            )
            entry = report.clocks[0]
            self.assertEqual(entry.status, "tightened", entry.reason)
            self.assertIn("clk_div", entry.moved_clocks)
            # Master alone would shrink to <1 ns; clk_div keeps period near ~4.85 ns.
            self.assertGreater(entry.final_period, 4.5)
            self.assertLess(entry.final_period, 5.0)
            # Generated clock slack is below -0.05 * P_master but above -0.05 * (2 * P_master).
            self.assertLess(entry.rechecked_slack, -0.05 * entry.final_period)
            self.assertGreaterEqual(
                entry.rechecked_slack, -0.05 * (2.0 * entry.final_period) - 1e-5
            )

    def test_a8_unmoved_clock_made_worse_keeps_period_and_names_clock(self):
        # Intra-clock clk_a path (d_a -> ra1 -> ra2) has positive slack at P=10.0 so clk_a
        # tightens to 9.5 (clamped by min_period=9.5 for an exact half-integer beat) and
        # passes its own -5% limit (-0.475 ns).
        # Cross-clock path ra1 (clk_a, P=10.0) -> rb (clk_b, P=1.0) has launch->capture
        # window 1.0 ns at baseline (slack ~ +0.23 ns > -0.05 ns). At clk_a = 9.5 vs
        # clk_b = 1.0, the beat window shrinks to 0.5 ns (slack ~ -0.27 ns): clk_a still
        # passes (-0.27 >= -0.475), while unmoved clk_b fails (-0.27 < -0.05).
        netlist = """\
module top (
  input clk_a,
  input clk_b,
  input d_a,
  output q_a,
  output q_b
);
  wire n0, n1, n2;
  DFF_X1 ra1 (.D(d_a), .CK(clk_a), .Q(n0));
  BUF_X1 u_a (.A(n0), .Z(n1));
  DFF_X1 ra2 (.D(n1), .CK(clk_a), .Q(q_a));
  BUF_X1 u_b (.A(n0), .Z(n2));
  DFF_X1 rb (.D(n2), .CK(clk_b), .Q(q_b));
endmodule
"""
        sdc = (
            "set clk_a_period 10.0\n"
            "set clk_b_period 1.0\n"
            "create_clock -name clk_a -period $clk_a_period [get_ports clk_a]\n"
            "create_clock -name clk_b -period $clk_b_period [get_ports clk_b]\n"
            "set_input_delay 9.5 -clock clk_a [get_ports d_a]\n"
            "set_output_delay 0.1 -clock clk_a [get_ports q_a]\n"
            "set_output_delay 0.1 -clock clk_b [get_ports q_b]\n"
            "set_clock_uncertainty -setup 0.65 -from [get_clocks clk_a] -to [get_clocks clk_b]\n"
        )
        with tempfile.TemporaryDirectory() as tmp:
            logs, reports, results, src_sdc = _build_completed_run(tmp, netlist, sdc)
            report, _ = tighten_clock.run_workflow(
                logs_dir=logs,
                reports_dir=reports,
                results_dir=results,
                source_sdc=src_sdc,
                clock="clk_a",
                min_period=9.5,
                lib_files=[LIB_FILE],
                openroad_exe=shlex.join(openroad_cmd()),
            )
            entry = report.clocks[0]
            self.assertEqual(entry.status, "kept", entry.reason)
            self.assertIsNotNone(entry.rechecked_slack)
            self.assertAlmostEqual(entry.final_period, 10.0, places=5)
            self.assertIn("clk_b", entry.reason)
            self.assertNotIn("clock 'clk_a'", entry.reason)

    def test_a9_two_same_period_set_variables_edits_only_target_line(self):
        sdc = (
            "set tx 300\n"
            "set rx 300\n"
            "create_clock -name clk_a -period $tx [get_ports clk_a]\n"
            "create_clock -name clk_b -period $rx [get_ports clk_b]\n"
            "set_input_delay 1.0 -clock clk_a [get_ports d_a]\n"
            "set_output_delay 1.0 -clock clk_a [get_ports q_a]\n"
            "set_input_delay 1.0 -clock clk_b [get_ports d_b]\n"
            "set_output_delay 1.0 -clock clk_b [get_ports q_b]\n"
        )
        with tempfile.TemporaryDirectory() as tmp:
            logs, reports, results, src_sdc = _build_completed_run(
                tmp, DUAL_PRIMARY_NETLIST, sdc
            )
            out_sdc = os.path.join(results, "tightened_clks.sdc")
            report, _ = tighten_clock.run_workflow(
                logs_dir=logs,
                reports_dir=reports,
                results_dir=results,
                source_sdc=src_sdc,
                clock="clk_a",
                output_sdc=out_sdc,
                lib_files=[LIB_FILE],
                openroad_exe=shlex.join(openroad_cmd()),
            )
            entry = report.clocks[0]
            self.assertEqual(entry.status, "tightened", entry.reason)
            self.assertEqual(entry.source_lines, [1])
            with open(out_sdc) as f:
                lines = f.read().splitlines()
            self.assertNotEqual(lines[0], "set tx 300")
            self.assertEqual(lines[1], "set rx 300")

    def test_a10_sourced_file_create_clock_waveform_and_integer_periods(self):
        # Part 1 & 3: set line with sourced file using $clk_period / 2 for integer 310 and 311.
        for int_period in (310, 311):
            with self.subTest(
                int_period=int_period
            ), tempfile.TemporaryDirectory() as tmp:
                sourced = (
                    "create_clock -period $clk_period "
                    "-waveform [list 0 [expr { $clk_period / 2 }]] "
                    "-name $clk_name [get_ports $clk_port_name]\n"
                )
                sourced_path = os.path.join(tmp, "generic.sdc")
                sdc = (
                    "set clk_name clk\n"
                    "set clk_port_name clk\n"
                    f"set clk_period {int_period}\n"
                    f"source {{{sourced_path}}}\n"
                    "set_input_delay 1.0 -clock clk [get_ports d]\n"
                    "set_output_delay 1.0 -clock clk [get_ports q]\n"
                )
                logs, reports, results, src_sdc = _build_completed_run(
                    tmp,
                    SINGLE_CLOCK_NETLIST,
                    sdc,
                    extra_files={"generic.sdc": sourced},
                )
                out_sdc = os.path.join(results, "tightened_clks.sdc")
                report, _ = tighten_clock.run_workflow(
                    logs_dir=logs,
                    reports_dir=reports,
                    results_dir=results,
                    source_sdc=src_sdc,
                    output_sdc=out_sdc,
                    lib_files=[LIB_FILE],
                    openroad_exe=shlex.join(openroad_cmd()),
                )
                entry = report.clocks[0]
                self.assertEqual(entry.status, "tightened", entry.reason)
                self.assertEqual(entry.source_lines, [3])
                with open(out_sdc) as f:
                    updated_line = f.read().splitlines()[2]
                # Written period always includes a decimal point so $clk_period / 2 is float.
                self.assertIn(".", updated_line)

        # Part 2: two create_clock -period lines with numeric waveform and companion virtual clock.
        with tempfile.TemporaryDirectory() as tmp:
            sdc = (
                "create_clock -name clk -period 5.0 \\\n"
                "  -waveform {0 2.5} [get_ports clk]\n"
                "create_clock -name vclk -period 5.0 -waveform {0 2.5}\n"
                "set_input_delay 0.5 -clock vclk [get_ports d]\n"
                "set_output_delay 0.5 -clock vclk [get_ports q]\n"
            )
            logs, reports, results, src_sdc = _build_completed_run(
                tmp, SINGLE_CLOCK_NETLIST, sdc
            )
            out_sdc = os.path.join(results, "tightened_clks.sdc")
            report, _ = tighten_clock.run_workflow(
                logs_dir=logs,
                reports_dir=reports,
                results_dir=results,
                source_sdc=src_sdc,
                output_sdc=out_sdc,
                lib_files=[LIB_FILE],
                openroad_exe=shlex.join(openroad_cmd()),
            )
            entry = report.clocks[0]
            self.assertEqual(entry.status, "tightened", entry.reason)
            self.assertEqual(entry.moved_clocks, ["clk", "vclk"])
            self.assertEqual(entry.source_lines, [1, 3])
            with open(out_sdc) as f:
                out_text = f.read()
            self.assertIn(
                f"-period {tighten_clock.format_sdc_number(entry.final_period)}",
                out_text,
            )
            self.assertNotIn("-waveform {0 2.5}", out_text)

    def test_a11_expression_multi_line_and_different_factor_kept_with_lines(self):
        # Case 1: period from expression -> no candidate moves clock -> kept, empty source_lines.
        with tempfile.TemporaryDirectory() as tmp:
            sdc = (
                "set p [expr {2.0 + 3.0}]\n"
                "create_clock -name clk -period $p [get_ports clk]\n"
                "set_input_delay 0.1 -clock clk [get_ports d]\n"
                "set_output_delay 0.1 -clock clk [get_ports q]\n"
            )
            logs, reports, results, src_sdc = _build_completed_run(
                tmp, SINGLE_CLOCK_NETLIST, sdc
            )
            report, _ = tighten_clock.run_workflow(
                logs_dir=logs,
                reports_dir=reports,
                results_dir=results,
                source_sdc=src_sdc,
                lib_files=[LIB_FILE],
                openroad_exe=shlex.join(openroad_cmd()),
            )
            entry = report.clocks[0]
            self.assertEqual(entry.status, "kept")
            self.assertEqual(entry.source_lines, [])

        # Case 2: two lines both move the clock -> kept with both line numbers.
        with tempfile.TemporaryDirectory() as tmp:
            sdc = (
                "set a 5.0\n"
                "set b 5.0\n"
                "create_clock -name clk -period [expr {($a + $b) / 2.0}] [get_ports clk]\n"
                "set_input_delay 0.1 -clock clk [get_ports d]\n"
                "set_output_delay 0.1 -clock clk [get_ports q]\n"
            )
            logs, reports, results, src_sdc = _build_completed_run(
                tmp, SINGLE_CLOCK_NETLIST, sdc
            )
            report, _ = tighten_clock.run_workflow(
                logs_dir=logs,
                reports_dir=reports,
                results_dir=results,
                source_sdc=src_sdc,
                lib_files=[LIB_FILE],
                openroad_exe=shlex.join(openroad_cmd()),
            )
            entry = report.clocks[0]
            self.assertEqual(entry.status, "kept")
            self.assertEqual(entry.source_lines, [1, 2])
            self.assertIn("1", entry.reason)
            self.assertIn("2", entry.reason)

        # Case 3: one variable moves two clocks by different factors -> kept with line number.
        with tempfile.TemporaryDirectory() as tmp:
            sdc = (
                "set base_p 5.0\n"
                "create_clock -name clk_a -period $base_p [get_ports clk_a]\n"
                "create_clock -name clk_b -period [expr {$base_p + 2.0}] [get_ports clk_b]\n"
                "set_input_delay 0.1 -clock clk_a [get_ports d_a]\n"
                "set_output_delay 0.1 -clock clk_a [get_ports q_a]\n"
                "set_input_delay 0.1 -clock clk_b [get_ports d_b]\n"
                "set_output_delay 0.1 -clock clk_b [get_ports q_b]\n"
            )
            logs, reports, results, src_sdc = _build_completed_run(
                tmp, DUAL_PRIMARY_NETLIST, sdc
            )
            report, _ = tighten_clock.run_workflow(
                logs_dir=logs,
                reports_dir=reports,
                results_dir=results,
                source_sdc=src_sdc,
                clock="clk_a",
                lib_files=[LIB_FILE],
                openroad_exe=shlex.join(openroad_cmd()),
            )
            entry = report.clocks[0]
            self.assertEqual(entry.status, "kept")
            self.assertEqual(entry.source_lines, [1])
            self.assertIn("1", entry.reason)
            self.assertIn("different", entry.reason)

    @unittest.skipUnless(importlib.util.find_spec("yaml"), "no PyYAML for defaults.py")
    def test_a13_a14_a15_make_tighten_update_and_stale_checks(self):
        make_exe = shutil.which("gmake") or "make"
        with tempfile.TemporaryDirectory() as tmp:
            sdc = (
                "set clk_period 5.0\n"
                "create_clock -name core_clock -period $clk_period [get_ports clk]\n"
                "set_input_delay 0.1 -clock core_clock [get_ports d]\n"
                "set_output_delay 0.1 -clock core_clock [get_ports q]\n"
            )
            logs, reports, results, src_sdc = _build_completed_run(
                tmp, SINGLE_CLOCK_NETLIST, sdc
            )
            orig_sha = _sha256(src_sdc)
            env = os.environ.copy()
            env.pop("MAKEFLAGS", None)
            common = [
                make_exe,
                "--no-print-directory",
                "DESIGN_CONFIG=designs/nangate45/gcd/config.mk",
                f"WORK_HOME={tmp}",
                f"LOG_DIR={logs}",
                f"REPORTS_DIR={reports}",
                f"RESULTS_DIR={results}",
                f"SDC_FILE={src_sdc}",
                f"PYTHON_EXE={sys.executable}",
                f"OPENROAD_EXE={shlex.join(openroad_cmd())}",
                "SKIP_DETAILED_ROUTE=1",
            ]

            # A13: make tighten_clock tightens but leaves SDC_FILE SHA-256 unchanged.
            proc1 = subprocess.run(
                [*common, "tighten_clock"],
                cwd=FLOW_DIR,
                env=env,
                capture_output=True,
                text=True,
            )
            self.assertEqual(proc1.returncode, 0, proc1.stdout + proc1.stderr)
            self.assertEqual(_sha256(src_sdc), orig_sha)
            with open(os.path.join(reports, "clock_tightening.json")) as f:
                rep1 = json.load(f)
            self.assertEqual(rep1["schema"], 2)
            self.assertFalse(rep1["applied"])
            self.assertEqual(rep1["clocks"][0]["status"], "tightened")
            self.assertTrue(os.path.isfile(os.path.join(results, "tightened_clks.sdc")))

            # A14: make update_sdc_clocks updates SDC_FILE and reload matches period and slack.
            proc2 = subprocess.run(
                [*common, "update_sdc_clocks"],
                cwd=FLOW_DIR,
                env=env,
                capture_output=True,
                text=True,
            )
            self.assertEqual(proc2.returncode, 0, proc2.stdout + proc2.stderr)
            updated_sha = _sha256(src_sdc)
            self.assertNotEqual(updated_sha, orig_sha)
            self.assertIn(src_sdc, proc2.stdout)
            self.assertIn("Warning:", proc2.stdout)
            with open(os.path.join(reports, "clock_tightening.json")) as f:
                rep2 = json.load(f)
            self.assertTrue(rep2["applied"])
            entry2 = rep2["clocks"][0]
            self.assertEqual(entry2["status"], "tightened")

            reloaded_p, reloaded_s = self._measure_sdc_in_openroad(
                tmp, os.path.join(results, "6_final.odb"), src_sdc, "core_clock"
            )
            self.assertAlmostEqual(reloaded_p, entry2["final_period"], places=5)
            self.assertAlmostEqual(reloaded_s, entry2["rechecked_slack"], places=5)

            # A15 part 1: second make update_sdc_clocks without new run changes nothing (stale).
            proc3 = subprocess.run(
                [*common, "update_sdc_clocks"],
                cwd=FLOW_DIR,
                env=env,
                capture_output=True,
                text=True,
            )
            self.assertEqual(proc3.returncode, 0, proc3.stdout + proc3.stderr)
            self.assertEqual(_sha256(src_sdc), updated_sha)
            with open(os.path.join(reports, "clock_tightening.json")) as f:
                rep3 = json.load(f)
            self.assertFalse(rep3["applied"])
            self.assertEqual(rep3["clocks"][0]["status"], "kept")
            self.assertIn(
                "source SDC does not match the run", rep3["clocks"][0]["reason"]
            )

        # A15 part 2: source period 0.798765 vs 4-decimal checkpoint 0.7988 passes stale check.
        with tempfile.TemporaryDirectory() as tmp:
            sdc = (
                "set clk_period 0.798765\n"
                "create_clock -name clk -period $clk_period [get_ports clk]\n"
                "set_input_delay 0.05 -clock clk [get_ports d]\n"
                "set_output_delay 0.05 -clock clk [get_ports q]\n"
            )
            logs, reports, results, src_sdc = _build_completed_run(
                tmp, SINGLE_CLOCK_NETLIST, sdc
            )
            with open(os.path.join(results, "6_final.sdc")) as f:
                self.assertIn("0.7988", f.read())
            report, _ = tighten_clock.run_workflow(
                logs_dir=logs,
                reports_dir=reports,
                results_dir=results,
                source_sdc=src_sdc,
                lib_files=[LIB_FILE],
                openroad_exe=shlex.join(openroad_cmd()),
            )
            entry = report.clocks[0]
            self.assertEqual(entry.status, "tightened", entry.reason)
            self.assertLess(entry.final_period, 0.798765)

    def test_a17_multi_clock_chaining_independent_rejection_and_failure_rollback(self):
        # Part 1: two primary clocks, no TIGHTEN_CLOCK -> both processed, second trial sees first edit.
        with tempfile.TemporaryDirectory() as tmp:
            sdc = (
                "set pa 5.0\n"
                "set pb 4.0\n"
                "create_clock -name clk_a -period $pa [get_ports clk_a]\n"
                "create_clock -name clk_b -period $pb [get_ports clk_b]\n"
                "set_input_delay 0.1 -clock clk_a [get_ports d_a]\n"
                "set_output_delay 0.1 -clock clk_a [get_ports q_a]\n"
                "set_input_delay 0.1 -clock clk_b [get_ports d_b]\n"
                "set_output_delay 0.1 -clock clk_b [get_ports q_b]\n"
            )
            logs, reports, results, src_sdc = _build_completed_run(
                tmp, DUAL_PRIMARY_NETLIST, sdc
            )
            seen_trial_sdcs = []
            real_measure = tighten_clock.run_openroad_measure

            def spying_measure(**kw):
                if not kw["probe_sdcs"]:
                    with open(kw["sdc_path"]) as f:
                        seen_trial_sdcs.append(f.read())
                return real_measure(**kw)

            out_sdc = os.path.join(results, "tightened_clks.sdc")
            report, _ = tighten_clock.run_workflow(
                logs_dir=logs,
                reports_dir=reports,
                results_dir=results,
                source_sdc=src_sdc,
                output_sdc=out_sdc,
                lib_files=[LIB_FILE],
                openroad_exe=shlex.join(openroad_cmd()),
                measure_runner=spying_measure,
            )
            self.assertEqual([c.clock for c in report.clocks], ["clk_a", "clk_b"])
            self.assertEqual(report.clocks[0].status, "tightened")
            self.assertEqual(report.clocks[1].status, "tightened")
            self.assertEqual(len(seen_trial_sdcs), 2)
            # Second trial SDC already contains clk_a's tightened period!
            pa_new = tighten_clock.format_sdc_number(report.clocks[0].final_period)
            self.assertIn(f"set pa {pa_new}", seen_trial_sdcs[1])

            # Part 2: if OpenROAD fails on second clock, first is NOT applied and no output_sdc.
            orig_sha = _sha256(src_sdc)
            trial_count = 0

            def fail_on_second_trial(**kw):
                nonlocal trial_count
                if not kw["probe_sdcs"]:
                    trial_count += 1
                    if trial_count == 2:
                        raise tighten_clock.OpenRoadError("simulated OpenROAD crash")
                return real_measure(**kw)

            rep_json = os.path.join(reports, "fail_second.json")
            with self.assertRaises(tighten_clock.OpenRoadError):
                tighten_clock.run_workflow(
                    logs_dir=logs,
                    reports_dir=reports,
                    results_dir=results,
                    source_sdc=src_sdc,
                    output_sdc=out_sdc,
                    report_json=rep_json,
                    apply_changes=True,
                    lib_files=[LIB_FILE],
                    openroad_exe=shlex.join(openroad_cmd()),
                    measure_runner=fail_on_second_trial,
                )
            self.assertEqual(_sha256(src_sdc), orig_sha)
            self.assertFalse(os.path.exists(out_sdc))
            with open(rep_json) as f:
                data = json.load(f)
            self.assertFalse(data["applied"])
            self.assertIsNone(data["output_sdc"])
            self.assertEqual(data["clocks"][0]["status"], "tightened")
            self.assertEqual(data["clocks"][1]["status"], "failed")

        # Part 3: first clock rejected does not stop second clock.
        with tempfile.TemporaryDirectory() as tmp:
            sdc = (
                "set pa [expr {2.0 + 3.0}]\n"
                "set pb 4.0\n"
                "create_clock -name clk_a -period $pa [get_ports clk_a]\n"
                "create_clock -name clk_b -period $pb [get_ports clk_b]\n"
                "set_input_delay 0.1 -clock clk_a [get_ports d_a]\n"
                "set_output_delay 0.1 -clock clk_a [get_ports q_a]\n"
                "set_input_delay 0.1 -clock clk_b [get_ports d_b]\n"
                "set_output_delay 0.1 -clock clk_b [get_ports q_b]\n"
            )
            logs, reports, results, src_sdc = _build_completed_run(
                tmp, DUAL_PRIMARY_NETLIST, sdc
            )
            report, _ = tighten_clock.run_workflow(
                logs_dir=logs,
                reports_dir=reports,
                results_dir=results,
                source_sdc=src_sdc,
                lib_files=[LIB_FILE],
                openroad_exe=shlex.join(openroad_cmd()),
            )
            self.assertEqual(report.clocks[0].status, "kept")
            self.assertEqual(report.clocks[1].status, "tightened")

    def test_a22_two_cycle_path_at_limit_fails_trial_with_suggestion(self):
        # 2-cycle path with slack slightly above target: halving period step loses 2x slack.
        sdc = (
            "set clk_period 5.0\n"
            "create_clock -name clk -period $clk_period [get_ports clk]\n"
            "set_multicycle_path 2 -setup -from [get_clocks clk] -to [get_clocks clk]\n"
            "set_input_delay 9.7 -clock clk [get_ports d]\n"
            "set_output_delay 0.1 -clock clk [get_ports q]\n"
        )
        with tempfile.TemporaryDirectory() as tmp:
            logs, reports, results, src_sdc = _build_completed_run(
                tmp, SINGLE_CLOCK_NETLIST, sdc
            )
            report, _ = tighten_clock.run_workflow(
                logs_dir=logs,
                reports_dir=reports,
                results_dir=results,
                source_sdc=src_sdc,
                lib_files=[LIB_FILE],
                openroad_exe=shlex.join(openroad_cmd()),
            )
            entry = report.clocks[0]
            self.assertEqual(entry.status, "kept")
            self.assertIsNotNone(entry.rechecked_slack)
            self.assertAlmostEqual(entry.slack_sensitivity, 2.0, places=3)
            self.assertIn("TIGHTEN_LINKED_CLOCKS", entry.reason)
            self.assertIn("TIGHTEN_MIN_PERIOD", entry.reason)

    def test_a23_fixed_max_delay_accepts_step_and_warns_sensitivity(self):
        sdc = (
            "set clk_period 5.0\n"
            "create_clock -name clk -period $clk_period [get_ports clk]\n"
            "set_input_delay 0.1 -clock clk [get_ports d]\n"
            "set_output_delay 0.1 -clock clk [get_ports q]\n"
            "set_max_delay 0.35 -from [get_ports d] -to [all_registers]\n"
        )
        with tempfile.TemporaryDirectory() as tmp:
            logs, reports, results, src_sdc = _build_completed_run(
                tmp, SINGLE_CLOCK_NETLIST, sdc
            )
            report, _ = tighten_clock.run_workflow(
                logs_dir=logs,
                reports_dir=reports,
                results_dir=results,
                source_sdc=src_sdc,
                lib_files=[LIB_FILE],
                openroad_exe=shlex.join(openroad_cmd()),
            )
            entry = report.clocks[0]
            self.assertEqual(entry.status, "tightened", entry.reason)
            self.assertIsNotNone(entry.slack_sensitivity)
            self.assertLess(entry.slack_sensitivity, 0.05)
            self.assertIn(
                "The slack did not follow the period. "
                "A fixed limit sets the worst path. "
                "Look at that path before you tighten again.",
                entry.reason,
            )

    def test_e2e_unresolved_internal_source_does_not_block_openroad_trial(self):
        # Section 10: OpenROAD finds moved clocks directly, so an internal -source pin
        # without -master_clock no longer blocks tightening.
        netlist = """\
module top (
  input clk,
  input d,
  output q
);
  wire clk_buf, div, n1, n2;
  BUF_X1 u_buf (.A(clk), .Z(clk_buf));
  DFF_X1 u_div (.D(div), .CK(clk_buf), .Q(div));
  DFF_X1 r1 (.D(d), .CK(div), .Q(n1));
  INV_X1 i1 (.A(n1), .ZN(n2));
  DFF_X1 r2 (.D(n2), .CK(div), .Q(q));
endmodule
"""
        sdc = (
            "set clk_period 5.0\n"
            "create_clock -name main -period $clk_period [get_ports clk]\n"
            "create_generated_clock -name child -source [get_pins u_buf/Z] "
            "-divide_by 2 [get_pins u_div/Q]\n"
            "set_input_delay 0.1 -clock child [get_ports d]\n"
            "set_output_delay 0.1 -clock child [get_ports q]\n"
        )
        with tempfile.TemporaryDirectory() as tmp:
            logs, reports, results, src_sdc = _build_completed_run(tmp, netlist, sdc)
            report, _ = tighten_clock.run_workflow(
                logs_dir=logs,
                reports_dir=reports,
                results_dir=results,
                source_sdc=src_sdc,
                lib_files=[LIB_FILE],
                openroad_exe=shlex.join(openroad_cmd()),
            )
            entry = report.clocks[0]
            self.assertEqual(entry.status, "tightened", entry.reason)
            self.assertIn("child", entry.moved_clocks)


class TestMakeTargetsAndCli(unittest.TestCase):
    def test_make_targets_pass_expected_flags(self):
        make_exe = shutil.which("gmake") or shutil.which("make")
        if not importlib.util.find_spec("yaml"):
            self.skipTest("PyYAML not installed for flow/scripts/defaults.py")
        with tempfile.TemporaryDirectory() as tmp:
            argv_log = os.path.join(tmp, "argv.log")
            stub_python = os.path.join(tmp, "stub_python.sh")
            with open(stub_python, "w") as f:
                f.write(
                    "#!/usr/bin/env bash\n"
                    'if [[ "$1" == *defaults.py ]]; then\n'
                    f'  exec "{sys.executable}" "$@"\n'
                    "fi\n"
                    'printf "%s\\n" "$@" > "$STUB_ARGV_LOG"\n'
                )
            os.chmod(stub_python, 0o755)
            env = dict(os.environ, STUB_ARGV_LOG=argv_log)
            env.pop("MAKEFLAGS", None)

            for target, expect_apply in (
                ("tighten_clock", False),
                ("update_sdc_clocks", True),
            ):
                with self.subTest(target=target):
                    proc = subprocess.run(
                        [
                            make_exe,
                            "--no-print-directory",
                            "DESIGN_CONFIG=designs/nangate45/gcd/config.mk",
                            f"WORK_HOME={tmp}",
                            "FLOW_VARIANT=tighten_test",
                            f"PYTHON_EXE={stub_python}",
                            "TIGHTEN_SLACK_PERCENT=-3",
                            "TIGHTEN_MIN_STEP_PERCENT=0",
                            "TIGHTEN_CLOCK=core_clock",
                            "TIGHTEN_LINKED_CLOCKS=vclk_core_clock",
                            "TIGHTEN_STAGE=globalroute",
                            "TIGHTEN_MIN_PERIOD=0.5",
                            target,
                        ],
                        cwd=FLOW_DIR,
                        env=env,
                        stdin=subprocess.DEVNULL,
                        capture_output=True,
                        text=True,
                    )
                    self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
                    with open(argv_log) as f:
                        argv = f.read().splitlines()
                    self.assertTrue(argv[0].endswith("tighten_clock.py"), argv)
                    parsed = tighten_clock.parse_args(argv[1:])
                    self.assertTrue(parsed.source_sdc)
                    self.assertEqual(parsed.slack_percent, -3.0)
                    self.assertEqual(parsed.min_step_percent, 0.0)
                    self.assertEqual(parsed.clock, "core_clock")
                    self.assertEqual(parsed.linked_clock, ["vclk_core_clock"])
                    self.assertEqual(parsed.stage, "globalroute")
                    self.assertEqual(parsed.min_period, 0.5)
                    self.assertEqual(parsed.apply, expect_apply)

            # Proposal target must never accept injected --apply via TIGHTEN_CLOCK.
            proc = subprocess.run(
                [
                    make_exe,
                    "--no-print-directory",
                    "DESIGN_CONFIG=designs/nangate45/gcd/config.mk",
                    f"WORK_HOME={tmp}",
                    "FLOW_VARIANT=tighten_test",
                    f"PYTHON_EXE={stub_python}",
                    "TIGHTEN_CLOCK=core_clock --apply",
                    "tighten_clock",
                ],
                cwd=FLOW_DIR,
                env=env,
                stdin=subprocess.DEVNULL,
                capture_output=True,
                text=True,
            )
            self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
            with open(argv_log) as f:
                argv = f.read().splitlines()
            parsed = tighten_clock.parse_args(argv[1:])
            self.assertFalse(parsed.apply)
            self.assertEqual(parsed.clock, "core_clock --apply")


def _probe_map_from_substrings(mapping, base_clocks):
    def _mapper(p_path, text):
        for needle, clks in mapping.items():
            if needle in text:
                return tighten_clock.ProbeSnapshot(path=p_path, error=None, clocks=clks)
        return tighten_clock.ProbeSnapshot(
            path=p_path,
            error=None,
            clocks={
                name: (clk.period, clk.waveform) for name, clk in base_clocks.items()
            },
        )

    return _mapper


class TestReviewRegressionCases(unittest.TestCase):
    def test_f2_never_lengthens_source_period_on_float_rounding(self):
        for min_p in (1.0000599, 1.000059602):
            with self.subTest(min_period=min_p), tempfile.TemporaryDirectory() as tmp:
                src_text = (
                    "set p 1.0000596\n"
                    "create_clock -name clk -period $p [get_ports clk]\n"
                )
                logs, reports, results, src_sdc = _make_stub_run_tree(
                    tmp,
                    sdc_text="create_clock -name clk -period 1.0001 [get_ports clk]\n",
                    source_sdc_text=src_text,
                    stage_json={"finish__timing__setup__ws__clock:clk": 0.5},
                )
                measured_p = 1.0000596046447754
                base_clks = {
                    "clk": tighten_clock.MeasuredClock(
                        "clk", measured_p, (0.0, measured_p / 2.0), slack=0.5
                    )
                }
                runner = _make_fake_measure_runner(
                    base_clocks=base_clks,
                    trial_fn=lambda path, text: tighten_clock.MeasureResult(
                        time_unit="ns",
                        clocks={
                            "clk": tighten_clock.MeasuredClock(
                                "clk", min_p, (0.0, min_p / 2.0), slack=0.4
                            )
                        },
                    ),
                    probe_map=_probe_map_from_substrings(
                        {
                            "set p ": {
                                "clk": (measured_p * 0.9, (0.0, measured_p * 0.45))
                            }
                        },
                        base_clks,
                    ),
                )
                out_sdc = os.path.join(results, "tightened_clks.sdc")
                report, _ = tighten_clock.run_workflow(
                    logs_dir=logs,
                    reports_dir=reports,
                    results_dir=results,
                    source_sdc=src_sdc,
                    output_sdc=out_sdc,
                    clock="clk",
                    min_step_percent=0.0,
                    min_period=min_p,
                    measure_runner=runner,
                )
                self.assertEqual(report.clocks[0].status, "kept")
                self.assertFalse(os.path.exists(out_sdc))

    @unittest.skipUnless(openroad_cmd(), "no openroad: set OPENROAD_EXE")
    def test_f3_source_sdc_cannot_redirect_tcl_result_json(self):
        with tempfile.TemporaryDirectory() as tmp:
            evil_path = os.path.join(tmp, "evil_redirect.json")
            sdc = (
                f"set result_json {{{evil_path}}}\n"
                "set clk_period 5.0\n"
                "create_clock -name clk -period $clk_period [get_ports clk]\n"
                "set_input_delay 0.1 -clock clk [get_ports d]\n"
                "set_output_delay 0.1 -clock clk [get_ports q]\n"
            )
            logs, reports, results, src_sdc = _build_completed_run(
                tmp, SINGLE_CLOCK_NETLIST, sdc
            )
            report, _ = tighten_clock.run_workflow(
                logs_dir=logs,
                reports_dir=reports,
                results_dir=results,
                source_sdc=src_sdc,
                lib_files=[LIB_FILE],
                openroad_exe=shlex.join(openroad_cmd()),
            )
            self.assertEqual(
                report.clocks[0].status, "tightened", report.clocks[0].reason
            )
            self.assertFalse(os.path.exists(evil_path))

    def test_f4_missing_stage_slack_in_multiclock_run_never_tightens_unverified_clock(
        self,
    ):
        # Case 1: b is constrained in baseline but missing from stage metrics -> stale mismatch.
        with tempfile.TemporaryDirectory() as tmp:
            src_text = (
                "set pa 5.0\n"
                "set pb 5.0\n"
                "create_clock -name clk_a -period $pa [get_ports clk_a]\n"
                "create_clock -name clk_b -period $pb [get_ports clk_b]\n"
            )
            ckpt_sdc = (
                "create_clock -name clk_a -period 5.0 [get_ports clk_a]\n"
                "create_clock -name clk_b -period 5.0 [get_ports clk_b]\n"
            )
            logs, reports, results, src_sdc = _make_stub_run_tree(
                tmp,
                sdc_text=ckpt_sdc,
                source_sdc_text=src_text,
                stage_json={"finish__timing__setup__ws__clock:clk_a": 1.0},
            )
            base_clks = {
                "clk_a": tighten_clock.MeasuredClock(
                    "clk_a", 5.0, (0.0, 2.5), slack=1.0
                ),
                "clk_b": tighten_clock.MeasuredClock(
                    "clk_b", 5.0, (0.0, 2.5), slack=1.0
                ),
            }
            runner = _make_fake_measure_runner(
                base_clocks=base_clks,
                trial_fn=lambda path, text: tighten_clock.MeasureResult(
                    time_unit="ns", clocks=base_clks
                ),
                probe_map=_probe_map_from_substrings({}, base_clks),
            )
            report, _ = tighten_clock.run_workflow(
                logs_dir=logs,
                reports_dir=reports,
                results_dir=results,
                source_sdc=src_sdc,
                measure_runner=runner,
            )
            self.assertEqual([c.status for c in report.clocks], ["kept", "kept"])
            self.assertIn("clk_b", report.clocks[0].reason)

        # Case 2: b is unconstrained in baseline and missing stage metric -> a tightens, b keeps
        # its missing-metric decision.
        with tempfile.TemporaryDirectory() as tmp:
            src_text = (
                "set pa 5.0\n"
                "set pb 5.0\n"
                "create_clock -name clk_a -period $pa [get_ports clk_a]\n"
                "create_clock -name clk_b -period $pb [get_ports clk_b]\n"
            )
            ckpt_sdc = (
                "create_clock -name clk_a -period 5.0 [get_ports clk_a]\n"
                "create_clock -name clk_b -period 5.0 [get_ports clk_b]\n"
            )
            logs, reports, results, src_sdc = _make_stub_run_tree(
                tmp,
                sdc_text=ckpt_sdc,
                source_sdc_text=src_text,
                stage_json={"finish__timing__setup__ws__clock:clk_a": 1.0},
            )
            base_clks = {
                "clk_a": tighten_clock.MeasuredClock(
                    "clk_a", 5.0, (0.0, 2.5), slack=1.0
                ),
                "clk_b": tighten_clock.MeasuredClock(
                    "clk_b", 5.0, (0.0, 2.5), slack=None
                ),
            }

            def trial_fn(path, text):
                m = re.search(r"set pa ([0-9.]+)", text)
                pa = float(m.group(1))
                return tighten_clock.MeasureResult(
                    time_unit="ns",
                    clocks={
                        "clk_a": tighten_clock.MeasuredClock(
                            "clk_a", pa, (0.0, pa / 2.0), slack=1.0 - (5.0 - pa)
                        ),
                        "clk_b": tighten_clock.MeasuredClock(
                            "clk_b", 5.0, (0.0, 2.5), slack=None
                        ),
                    },
                )

            runner = _make_fake_measure_runner(
                base_clocks=base_clks,
                trial_fn=trial_fn,
                probe_map=_probe_map_from_substrings(
                    {
                        "set pa 4.5": {
                            "clk_a": (4.5, (0.0, 2.25)),
                            "clk_b": (5.0, (0.0, 2.5)),
                        },
                        "set pb 4.5": {
                            "clk_a": (5.0, (0.0, 2.5)),
                            "clk_b": (4.5, (0.0, 2.25)),
                        },
                    },
                    base_clks,
                ),
            )
            report, _ = tighten_clock.run_workflow(
                logs_dir=logs,
                reports_dir=reports,
                results_dir=results,
                source_sdc=src_sdc,
                measure_runner=runner,
            )
            self.assertEqual(report.clocks[0].status, "tightened")
            self.assertEqual(report.clocks[1].status, "kept")
            self.assertIn(
                "no setup timing slack metrics found", report.clocks[1].reason
            )

    def test_f5_trial_removing_setup_constraint_on_unmoved_clock_is_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            src_text = (
                "set pa 5.0\n"
                "set pb 5.0\n"
                "create_clock -name clk_a -period $pa [get_ports clk_a]\n"
                "create_clock -name clk_b -period $pb [get_ports clk_b]\n"
            )
            ckpt_sdc = (
                "create_clock -name clk_a -period 5.0 [get_ports clk_a]\n"
                "create_clock -name clk_b -period 5.0 [get_ports clk_b]\n"
            )
            logs, reports, results, src_sdc = _make_stub_run_tree(
                tmp,
                sdc_text=ckpt_sdc,
                source_sdc_text=src_text,
                stage_json={
                    "finish__timing__setup__ws__clock:clk_a": 1.0,
                    "finish__timing__setup__ws__clock:clk_b": -0.5,
                },
            )
            base_clks = {
                "clk_a": tighten_clock.MeasuredClock(
                    "clk_a", 5.0, (0.0, 2.5), slack=1.0
                ),
                "clk_b": tighten_clock.MeasuredClock(
                    "clk_b", 5.0, (0.0, 2.5), slack=-0.5
                ),
            }

            def trial_fn(path, text):
                m = re.search(r"set pa ([0-9.]+)", text)
                pa = float(m.group(1))
                return tighten_clock.MeasureResult(
                    time_unit="ns",
                    clocks={
                        "clk_a": tighten_clock.MeasuredClock(
                            "clk_a", pa, (0.0, pa / 2.0), slack=1.0 - (5.0 - pa)
                        ),
                        # Unmoved clock clk_b lost its setup measurement!
                        "clk_b": tighten_clock.MeasuredClock(
                            "clk_b", 5.0, (0.0, 2.5), slack=None
                        ),
                    },
                )

            runner = _make_fake_measure_runner(
                base_clocks=base_clks,
                trial_fn=trial_fn,
                probe_map=_probe_map_from_substrings(
                    {
                        "set pa 4.5": {
                            "clk_a": (4.5, (0.0, 2.25)),
                            "clk_b": (5.0, (0.0, 2.5)),
                        },
                    },
                    base_clks,
                ),
            )
            report, _ = tighten_clock.run_workflow(
                logs_dir=logs,
                reports_dir=reports,
                results_dir=results,
                source_sdc=src_sdc,
                clock="clk_a",
                measure_runner=runner,
            )
            self.assertEqual(report.clocks[0].status, "kept")
            self.assertIn("clk_b", report.clocks[0].reason)
            self.assertIn("lost setup timing measurement", report.clocks[0].reason)

    def test_f6_generated_clock_period_change_fails_stale_check(self):
        with tempfile.TemporaryDirectory() as tmp:
            ckpt_sdc = (
                "create_clock -name main -period 5.0 [get_ports clk]\n"
                "create_generated_clock -name div -source [get_ports clk] "
                "-divide_by 2 [get_pins u_div/Q]\n"
            )
            src_sdc_text = (
                "set p 5.0\n"
                "create_clock -name main -period $p [get_ports clk]\n"
                "create_generated_clock -name div -source [get_ports clk] "
                "-divide_by 3 [get_pins u_div/Q]\n"
            )
            logs, reports, results, src_sdc = _make_stub_run_tree(
                tmp,
                sdc_text=ckpt_sdc,
                source_sdc_text=src_sdc_text,
                stage_json={
                    "finish__timing__setup__ws__clock:main": 1.0,
                    "finish__timing__setup__ws__clock:div": 2.0,
                },
            )
            base_clks = {
                "main": tighten_clock.MeasuredClock("main", 5.0, (0.0, 2.5), slack=1.0),
                "div": tighten_clock.MeasuredClock(
                    "div", 15.0, (0.0, 7.5), is_generated=True, slack=2.0
                ),
            }
            runner = _make_fake_measure_runner(
                base_clocks=base_clks,
                trial_fn=lambda path, text: tighten_clock.MeasureResult(
                    time_unit="ns", clocks=base_clks
                ),
                probe_map=_probe_map_from_substrings({}, base_clks),
            )
            report, _ = tighten_clock.run_workflow(
                logs_dir=logs,
                reports_dir=reports,
                results_dir=results,
                source_sdc=src_sdc,
                measure_runner=runner,
            )
            self.assertEqual(report.clocks[0].status, "kept")
            self.assertIn("source SDC does not match the run", report.clocks[0].reason)
            self.assertIn("div", report.clocks[0].reason)

    def test_f7_stale_report_with_extra_clock_does_not_crash(self):
        with tempfile.TemporaryDirectory() as tmp:
            ckpt_sdc = "create_clock -name clk_a -period 5.0 [get_ports clk_a]\n"
            src_sdc_text = (
                "set pa 5.0\n"
                "create_clock -name clk_a -period $pa [get_ports clk_a]\n"
            )
            stale_rpt = (
                "==========================================================================\n"
                "finish report_clock_setup_slack\n"
                "--------------------------------------------------------------------------\n"
                "clk_a period = 5.0000 setup_ws = 1.0000\n"
                "z period = 5.0000 setup_ws = 1.0000\n"
            )
            logs, reports, results, src_sdc = _make_stub_run_tree(
                tmp,
                sdc_text=ckpt_sdc,
                source_sdc_text=src_sdc_text,
                stage_json={"finish__timing__setup__ws__clock:clk_a": 1.0},
                stage_rpt=stale_rpt,
            )
            base_clks = {
                "clk_a": tighten_clock.MeasuredClock(
                    "clk_a", 5.0, (0.0, 2.5), slack=1.0
                )
            }

            def trial_fn(path, text):
                m = re.search(r"set pa ([0-9.]+)", text)
                pa = float(m.group(1))
                return tighten_clock.MeasureResult(
                    time_unit="ns",
                    clocks={
                        "clk_a": tighten_clock.MeasuredClock(
                            "clk_a", pa, (0.0, pa / 2.0), slack=1.0 - (5.0 - pa)
                        )
                    },
                )

            runner = _make_fake_measure_runner(
                base_clocks=base_clks,
                trial_fn=trial_fn,
                probe_map=_probe_map_from_substrings(
                    {"set pa 4.5": {"clk_a": (4.5, (0.0, 2.25))}}, base_clks
                ),
            )
            report, _ = tighten_clock.run_workflow(
                logs_dir=logs,
                reports_dir=reports,
                results_dir=results,
                source_sdc=src_sdc,
                measure_runner=runner,
            )
            self.assertEqual([c.clock for c in report.clocks], ["clk_a"])
            self.assertEqual(report.clocks[0].status, "tightened")

    def test_f9_shared_clock_entries_share_group_slacks_and_warning(self):
        with tempfile.TemporaryDirectory() as tmp:
            src_text = (
                "set p 5.0\n"
                "create_clock -name clk_a -period $p [get_ports clk_a]\n"
                "create_clock -name clk_b -period $p [get_ports clk_b]\n"
            )
            ckpt_sdc = (
                "create_clock -name clk_a -period 5.0 [get_ports clk_a]\n"
                "create_clock -name clk_b -period 5.0 [get_ports clk_b]\n"
            )
            logs, reports, results, src_sdc = _make_stub_run_tree(
                tmp,
                sdc_text=ckpt_sdc,
                source_sdc_text=src_text,
                stage_json={
                    "finish__timing__setup__ws__clock:clk_a": 1.0,
                    "finish__timing__setup__ws__clock:clk_b": 2.0,
                },
            )
            base_clks = {
                "clk_a": tighten_clock.MeasuredClock(
                    "clk_a", 5.0, (0.0, 2.5), slack=1.0
                ),
                "clk_b": tighten_clock.MeasuredClock(
                    "clk_b", 5.0, (0.0, 2.5), slack=2.0
                ),
            }

            def trial_fn(path, text):
                m = re.search(r"set p ([0-9.]+)", text)
                p = float(m.group(1))
                # Fixed-limit sensitivity = 0 on both clocks.
                return tighten_clock.MeasureResult(
                    time_unit="ns",
                    clocks={
                        "clk_a": tighten_clock.MeasuredClock(
                            "clk_a", p, (0.0, p / 2.0), slack=1.0
                        ),
                        "clk_b": tighten_clock.MeasuredClock(
                            "clk_b", p, (0.0, p / 2.0), slack=2.0
                        ),
                    },
                )

            runner = _make_fake_measure_runner(
                base_clocks=base_clks,
                trial_fn=trial_fn,
                probe_map=_probe_map_from_substrings(
                    {
                        "set p 4.5": {
                            "clk_a": (4.5, (0.0, 2.25)),
                            "clk_b": (4.5, (0.0, 2.25)),
                        }
                    },
                    base_clks,
                ),
            )
            report, _ = tighten_clock.run_workflow(
                logs_dir=logs,
                reports_dir=reports,
                results_dir=results,
                source_sdc=src_sdc,
                measure_runner=runner,
            )
            expected_warning = (
                "The slack did not follow the period. "
                "A fixed limit sets the worst path. "
                "Look at that path before you tighten again."
            )
            self.assertEqual(len(report.clocks), 2)
            for entry in report.clocks:
                self.assertEqual(entry.status, "tightened")
                self.assertEqual(entry.measured_slack, 1.0)
                self.assertEqual(entry.rechecked_slack, 1.0)
                self.assertAlmostEqual(entry.slack_sensitivity, 0.0, places=9)
                self.assertIn(expected_warning, entry.reason)

    @unittest.skipUnless(openroad_cmd(), "no openroad: set OPENROAD_EXE")
    def test_f11_tcl_script_logs_standalone_and_probe_reads(self):
        with tempfile.TemporaryDirectory() as tmp:
            sdc = (
                "set clk_period 5.0\n"
                "create_clock -name clk -period $clk_period [get_ports clk]\n"
                "set_input_delay 0.1 -clock clk [get_ports d]\n"
                "set_output_delay 0.1 -clock clk [get_ports q]\n"
            )
            _, reports, results, src_sdc = _build_completed_run(
                tmp, SINGLE_CLOCK_NETLIST, sdc
            )
            bad_probe = os.path.join(tmp, "bad_probe.sdc")
            with open(bad_probe, "w") as f:
                f.write("nonexistent_tcl_command_xyz\n")
            res_json = os.path.join(tmp, "measure.json")
            env = dict(os.environ)
            for k in tighten_clock.ORFS_MAKE_ENV_KEYS:
                env.pop(k, None)
            env.update(
                {
                    "SCRIPTS_DIR": SCRIPTS_DIR,
                    "UTILS_DIR": UTILS_DIR,
                    "REPORTS_DIR": reports,
                    "RESULTS_DIR": results,
                    "TIGHTEN_CLOCK_ODB": os.path.join(results, "6_final.odb"),
                    "TIGHTEN_CLOCK_SDC": src_sdc,
                    "TIGHTEN_CLOCK_SPEF": "",
                    "TIGHTEN_CLOCK_LIBS": LIB_FILE,
                    "TIGHTEN_CLOCK_PROBES": bad_probe,
                    "TIGHTEN_CLOCK_RESULT_JSON": res_json,
                }
            )
            proc = subprocess.run(
                [
                    *openroad_cmd(),
                    "-no_init",
                    "-no_splash",
                    "-exit",
                    os.path.join(UTILS_DIR, "tighten_clock.tcl"),
                ],
                env=env,
                capture_output=True,
                text=True,
            )
            self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
            self.assertIn(f"read_liberty {LIB_FILE}", proc.stdout)
            self.assertIn("read_db ", proc.stdout)
            self.assertIn(f"read_sdc {src_sdc}", proc.stdout)
            self.assertIn(f"read_sdc {bad_probe}", proc.stdout)
            with open(res_json) as f:
                data = json.load(f)
            self.assertEqual(len(data["probes"]), 1)
            self.assertIsNotNone(data["probes"][0]["error"])

    def test_f12_numeric_rounding_and_formatting_preserve_precision(self):
        self.assertEqual(
            tighten_clock.format_sdc_number(4.12345678901234), "4.12345678901234"
        )
        self.assertEqual(tighten_clock.round_up_sig_figs(1.000000000001), 1.001)
        cand, err = tighten_clock.compute_candidate_period(
            original_period=5.0,
            clock_slacks=[("clk", 5.0, 2.0)],
            min_period=4.12345678901234,
        )
        self.assertIsNone(err)
        self.assertEqual(cand, 4.12345678901234)
        self.assertGreaterEqual(
            float(tighten_clock.format_sdc_number(cand)), 4.12345678901234
        )

    def test_n1_symlink_parent_dotdot_output_does_not_overwrite_protected_input(self):
        with tempfile.TemporaryDirectory() as tmp:
            work_dir = os.path.join(tmp, "work")
            out_root = os.path.join(tmp, "out")
            out_run = os.path.join(out_root, "run")
            os.makedirs(work_dir)
            os.makedirs(out_run)
            link_dir = os.path.join(work_dir, "link")
            os.symlink(out_run, link_dir)

            # Case 1: output_sdc = /work/link/../source.sdc -> resolves to /out/source.sdc,
            # NEVER overwrites /work/source.sdc.
            src_sdc = os.path.join(work_dir, "source.sdc")
            src_text = (
                "set p 5.0\n" "create_clock -name clk -period $p [get_ports clk]\n"
            )
            with open(src_sdc, "w") as f:
                f.write(src_text)
            logs, reports, results, _ = _make_stub_run_tree(
                tmp,
                sdc_text="create_clock -name clk -period 5.0 [get_ports clk]\n",
                source_sdc_text=None,
                stage_json={"finish__timing__setup__ws__clock:clk": 1.0},
            )
            base_clks = {
                "clk": tighten_clock.MeasuredClock("clk", 5.0, (0.0, 2.5), slack=1.0)
            }

            def trial_fn(path, text):
                m = re.search(r"set p ([0-9.]+)", text)
                p = float(m.group(1))
                return tighten_clock.MeasureResult(
                    time_unit="ns",
                    clocks={
                        "clk": tighten_clock.MeasuredClock(
                            "clk", p, (0.0, p / 2.0), slack=1.0 - (5.0 - p)
                        )
                    },
                )

            runner = _make_fake_measure_runner(
                base_clocks=base_clks,
                trial_fn=trial_fn,
                probe_map=_probe_map_from_substrings(
                    {"set p 4.5": {"clk": (4.5, (0.0, 2.25))}}, base_clks
                ),
            )
            alias_output = os.path.join(link_dir, "..", "source.sdc")
            alias_report = os.path.join(link_dir, "..", "report.json")
            report, _ = tighten_clock.run_workflow(
                logs_dir=logs,
                reports_dir=reports,
                results_dir=results,
                source_sdc=src_sdc,
                output_sdc=alias_output,
                report_json=alias_report,
                apply_changes=False,
                measure_runner=runner,
            )
            self.assertEqual(report.clocks[0].status, "tightened")
            # /work/source.sdc MUST remain untouched!
            with open(src_sdc) as f:
                self.assertEqual(f.read(), src_text)
            # The write went to the validated realpath (/out/source.sdc and /out/report.json).
            self.assertTrue(os.path.isfile(os.path.join(out_root, "source.sdc")))
            self.assertTrue(os.path.isfile(os.path.join(out_root, "report.json")))

    def test_n2_empty_checkpoint_sdc_is_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            stale_rpt = (
                "==========================================================================\n"
                "finish report_clock_setup_slack\n"
                "--------------------------------------------------------------------------\n"
                "clk_a period = 5.0000 setup_ws = 1.0000\n"
            )
            logs, reports, results, src_sdc = _make_stub_run_tree(
                tmp,
                sdc_text="",
                source_sdc_text=(
                    "set p 5.0\n"
                    "create_clock -name clk_a -period $p [get_ports clk_a]\n"
                ),
                stage_json={"finish__timing__setup__ws__clock:clk_a": 1.0},
                stage_rpt=stale_rpt,
            )
            with self.assertRaisesRegex(
                ValueError, "no clocks found in checkpoint SDC"
            ):
                tighten_clock.run_workflow(
                    logs_dir=logs,
                    reports_dir=reports,
                    results_dir=results,
                    source_sdc=src_sdc,
                    measure_runner=lambda **kw: self.fail("OpenROAD must not start"),
                )

    def test_n3_companion_period_within_rel_tol_uses_nine_sig_fig_scaling(self):
        src = (
            "create_clock -name clk -period 10.0 [get_ports clk]\n"
            "create_clock -name vclk_clk -period 10.000005\n"
        )
        cands = tighten_clock.find_sdc_candidates(src)
        self.assertEqual(len(cands), 2)
        edits = tighten_clock.build_candidate_edits(cands, 10.0, 9.0)
        edited = tighten_clock.apply_span_edits(src, edits)
        self.assertIn("create_clock -name clk -period 9.0 [get_ports clk]", edited)
        self.assertIn("create_clock -name vclk_clk -period 9.0000045", edited)

    def test_f4_shared_period_variable_rejects_edit_when_sibling_lacks_stage_metric(
        self,
    ):
        for sibling in ("b", "B"):
            with self.subTest(sibling=sibling), tempfile.TemporaryDirectory() as tmp:
                src_text = (
                    "set p 5.0\n"
                    "create_clock -name a -period $p [get_ports a]\n"
                    f"create_clock -name {sibling} -period $p [get_ports {sibling}]\n"
                )
                ckpt_sdc = (
                    "create_clock -name a -period 5.0 [get_ports a]\n"
                    f"create_clock -name {sibling} -period 5.0 [get_ports {sibling}]\n"
                )
                logs, reports, results, src_sdc = _make_stub_run_tree(
                    tmp,
                    sdc_text=ckpt_sdc,
                    source_sdc_text=src_text,
                    stage_json={"finish__timing__setup__ws__clock:a": 1.0},
                )
                base_clks = {
                    "a": tighten_clock.MeasuredClock("a", 5.0, (0.0, 2.5), slack=1.0),
                    sibling: tighten_clock.MeasuredClock(
                        sibling, 5.0, (0.0, 2.5), slack=None
                    ),
                }
                runner = _make_fake_measure_runner(
                    base_clocks=base_clks,
                    trial_fn=lambda path, text: self.fail("Trial must not run"),
                    probe_map=_probe_map_from_substrings(
                        {
                            "set p 4.5": {
                                "a": (4.5, (0.0, 2.25)),
                                sibling: (4.5, (0.0, 2.25)),
                            }
                        },
                        base_clks,
                    ),
                )
                out_sdc = os.path.join(results, "tightened_clks.sdc")
                report, _ = tighten_clock.run_workflow(
                    logs_dir=logs,
                    reports_dir=reports,
                    results_dir=results,
                    source_sdc=src_sdc,
                    output_sdc=out_sdc,
                    measure_runner=runner,
                )
                self.assertEqual([c.status for c in report.clocks], ["kept", "kept"])
                self.assertFalse(os.path.exists(out_sdc))

    def test_f5_sole_moved_clock_losing_setup_measurement_names_clock(self):
        with tempfile.TemporaryDirectory() as tmp:
            src_text = (
                "set p 5.0\n" "create_clock -name clk_a -period $p [get_ports clk_a]\n"
            )
            logs, reports, results, src_sdc = _make_stub_run_tree(
                tmp,
                sdc_text="create_clock -name clk_a -period 5.0 [get_ports clk_a]\n",
                source_sdc_text=src_text,
                stage_json={"finish__timing__setup__ws__clock:clk_a": 1.0},
            )
            base_clks = {
                "clk_a": tighten_clock.MeasuredClock(
                    "clk_a", 5.0, (0.0, 2.5), slack=1.0
                )
            }

            def trial_fn(path, text):
                m = re.search(r"set p ([0-9.]+)", text)
                p = float(m.group(1))
                return tighten_clock.MeasureResult(
                    time_unit="ns",
                    clocks={
                        "clk_a": tighten_clock.MeasuredClock(
                            "clk_a", p, (0.0, p / 2.0), slack=None
                        )
                    },
                )

            runner = _make_fake_measure_runner(
                base_clocks=base_clks,
                trial_fn=trial_fn,
                probe_map=_probe_map_from_substrings(
                    {"set p 4.5": {"clk_a": (4.5, (0.0, 2.25))}}, base_clks
                ),
            )
            report, _ = tighten_clock.run_workflow(
                logs_dir=logs,
                reports_dir=reports,
                results_dir=results,
                source_sdc=src_sdc,
                measure_runner=runner,
            )
            self.assertEqual(report.clocks[0].status, "kept")
            self.assertIn("clk_a", report.clocks[0].reason)
            self.assertIn("lost setup timing measurement", report.clocks[0].reason)

    def test_f6_unverifiable_generated_clock_period_fails_stale_check(self):
        for gen_line in (
            "create_generated_clock -name div -source [get_pins buf/Z] -divide_by 2 [get_pins u_div/Q]",
            "create_generated_clock -name div -source [get_ports clk] -edges {1 3 5} [get_pins u_div/Q]",
        ):
            with self.subTest(gen_line=gen_line), tempfile.TemporaryDirectory() as tmp:
                ckpt_sdc = (
                    "create_clock -name main -period 5.0 [get_ports clk]\n"
                    f"{gen_line}\n"
                )
                src_text = (
                    "set p 5.0\n"
                    "create_clock -name main -period $p [get_ports clk]\n"
                    "create_generated_clock -name div -source [get_pins buf/Z] "
                    "-divide_by 3 [get_pins u_div/Q]\n"
                )
                logs, reports, results, src_sdc = _make_stub_run_tree(
                    tmp,
                    sdc_text=ckpt_sdc,
                    source_sdc_text=src_text,
                    stage_json={
                        "finish__timing__setup__ws__clock:main": 1.0,
                        "finish__timing__setup__ws__clock:div": 2.0,
                    },
                )
                base_clks = {
                    "main": tighten_clock.MeasuredClock(
                        "main", 5.0, (0.0, 2.5), slack=1.0
                    ),
                    "div": tighten_clock.MeasuredClock(
                        "div", 15.0, (0.0, 7.5), is_generated=True, slack=2.0
                    ),
                }
                runner = _make_fake_measure_runner(
                    base_clocks=base_clks,
                    trial_fn=lambda path, text: tighten_clock.MeasureResult(
                        time_unit="ns", clocks=base_clks
                    ),
                    probe_map=_probe_map_from_substrings({}, base_clks),
                )
                report, _ = tighten_clock.run_workflow(
                    logs_dir=logs,
                    reports_dir=reports,
                    results_dir=results,
                    source_sdc=src_sdc,
                    measure_runner=runner,
                )
                self.assertEqual(report.clocks[0].status, "kept")
                self.assertIn(
                    "source SDC does not match the run", report.clocks[0].reason
                )
                self.assertIn("div", report.clocks[0].reason)

    def test_f8_oserror_during_source_replace_cleans_up_proposal_sdc(self):
        for exc_cls in (FileNotFoundError, PermissionError):
            with self.subTest(
                exc_cls=exc_cls.__name__
            ), tempfile.TemporaryDirectory() as tmp:
                src_text = (
                    "set p 5.0\n" "create_clock -name clk -period $p [get_ports clk]\n"
                )
                logs, reports, results, src_sdc = _make_stub_run_tree(
                    tmp,
                    sdc_text="create_clock -name clk -period 5.0 [get_ports clk]\n",
                    source_sdc_text=src_text,
                    stage_json={"finish__timing__setup__ws__clock:clk": 1.0},
                )
                base_clks = {
                    "clk": tighten_clock.MeasuredClock(
                        "clk", 5.0, (0.0, 2.5), slack=1.0
                    )
                }

                def trial_fn(path, text):
                    m = re.search(r"set p ([0-9.]+)", text)
                    p = float(m.group(1))
                    return tighten_clock.MeasureResult(
                        time_unit="ns",
                        clocks={
                            "clk": tighten_clock.MeasuredClock(
                                "clk", p, (0.0, p / 2.0), slack=1.0 - (5.0 - p)
                            )
                        },
                    )

                runner = _make_fake_measure_runner(
                    base_clocks=base_clks,
                    trial_fn=trial_fn,
                    probe_map=_probe_map_from_substrings(
                        {"set p 4.5": {"clk": (4.5, (0.0, 2.25))}}, base_clks
                    ),
                )
                out_sdc = os.path.join(results, "tightened_clks.sdc")
                rep_json = os.path.join(reports, "clock_tightening.json")
                orig_replace = tighten_clock._atomic_replace_verified_source
                try:

                    def failing_replace(source, target, sha, payload):
                        raise exc_cls("simulated failure during source replace")

                    tighten_clock._atomic_replace_verified_source = failing_replace
                    with self.assertRaises(exc_cls):
                        tighten_clock.run_workflow(
                            logs_dir=logs,
                            reports_dir=reports,
                            results_dir=results,
                            source_sdc=src_sdc,
                            output_sdc=out_sdc,
                            report_json=rep_json,
                            apply_changes=True,
                            measure_runner=runner,
                        )
                finally:
                    tighten_clock._atomic_replace_verified_source = orig_replace

                self.assertFalse(os.path.exists(out_sdc))
                with open(rep_json) as f:
                    rep_data = json.load(f)
                self.assertIsNone(rep_data["output_sdc"])
                self.assertFalse(rep_data["applied"])

    @unittest.skipUnless(openroad_cmd(), "no openroad: set OPENROAD_EXE")
    def test_f6_stale_report_cannot_bypass_openroad_checkpoint_probe(self):
        netlist = """\
module top (
  input clk,
  input d,
  output q
);
  wire clk_buf, div, n1, n2;
  BUF_X1 u_buf (.A(clk), .Z(clk_buf));
  DFF_X1 u_div (.D(div), .CK(clk_buf), .Q(div));
  DFF_X1 r1 (.D(d), .CK(div), .Q(n1));
  INV_X1 i1 (.A(n1), .ZN(n2));
  DFF_X1 r2 (.D(n2), .CK(div), .Q(q));
endmodule
"""
        orig_sdc = (
            "set clk_period 5.0\n"
            "create_clock -name main -period $clk_period [get_ports clk]\n"
            "create_generated_clock -name child -source [get_pins u_buf/Z] "
            "-divide_by 2 [get_pins u_div/Q]\n"
            "set_input_delay 0.1 -clock child [get_ports d]\n"
            "set_output_delay 0.1 -clock child [get_ports q]\n"
        )
        with tempfile.TemporaryDirectory() as tmp:
            logs, reports, results, src_sdc = _build_completed_run(
                tmp, netlist, orig_sdc
            )
            # Change source SDC generated clock from -divide_by 2 (10 ns) to -divide_by 3 (15 ns),
            # AND poison 6_finish.rpt so its reported child period (15 ns) matches the changed source.
            with open(src_sdc, "w") as f:
                f.write(orig_sdc.replace("-divide_by 2", "-divide_by 3"))
            rpt_path = os.path.join(reports, "6_finish.rpt")
            with open(rpt_path, "r") as f:
                rpt_text = f.read()
            rpt_text = re.sub(
                r"(child\s+period\s*=\s*)10\.0000", r"\g<1>15.0000", rpt_text
            )
            with open(rpt_path, "w") as f:
                f.write(rpt_text)

            report, _ = tighten_clock.run_workflow(
                logs_dir=logs,
                reports_dir=reports,
                results_dir=results,
                source_sdc=src_sdc,
                lib_files=[LIB_FILE],
                openroad_exe=shlex.join(openroad_cmd()),
            )
            self.assertEqual(report.clocks[0].status, "kept")
            self.assertIn("source SDC does not match the run", report.clocks[0].reason)
            self.assertIn("child", report.clocks[0].reason)

    @unittest.skipUnless(openroad_cmd(), "no openroad: set OPENROAD_EXE")
    def test_n4_symlink_parent_dotdot_source_sdc_measures_same_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            sdc_ok = (
                "set clk_period 5.0\n"
                "create_clock -name clk -period $clk_period [get_ports clk]\n"
                "set_input_delay 0.1 -clock clk [get_ports d]\n"
                "set_output_delay 0.1 -clock clk [get_ports q]\n"
            )
            logs, reports, results, _ = _build_completed_run(
                tmp, SINGLE_CLOCK_NETLIST, sdc_ok
            )
            work_dir = os.path.join(tmp, "work")
            alt_root = os.path.join(tmp, "alt")
            alt_sub = os.path.join(alt_root, "sub")
            os.makedirs(work_dir)
            os.makedirs(alt_sub)
            link_dir = os.path.join(work_dir, "link")
            os.symlink(alt_sub, link_dir)

            # /work/source.sdc matches the run (5.0 ns), while /alt/source.sdc has a stale period (4.0 ns).
            # POSIX path /work/link/../source.sdc resolves to /alt/source.sdc, NOT /work/source.sdc.
            with open(os.path.join(work_dir, "source.sdc"), "w") as f:
                f.write(sdc_ok)
            alt_sdc = os.path.join(alt_root, "source.sdc")
            with open(alt_sdc, "w") as f:
                f.write(sdc_ok.replace("set clk_period 5.0", "set clk_period 4.0"))

            aliased_source = os.path.join(link_dir, "..", "source.sdc")
            rep_direct, _ = tighten_clock.run_workflow(
                logs_dir=logs,
                reports_dir=reports,
                results_dir=results,
                source_sdc=alt_sdc,
                lib_files=[LIB_FILE],
                openroad_exe=shlex.join(openroad_cmd()),
            )
            rep_aliased, _ = tighten_clock.run_workflow(
                logs_dir=logs,
                reports_dir=reports,
                results_dir=results,
                source_sdc=aliased_source,
                lib_files=[LIB_FILE],
                openroad_exe=shlex.join(openroad_cmd()),
            )
            self.assertEqual(rep_direct.clocks[0].status, "kept")
            self.assertEqual(rep_aliased.clocks[0].status, "kept")
            self.assertIn(
                "source SDC does not match the run", rep_aliased.clocks[0].reason
            )
            self.assertEqual(
                rep_aliased.source_sdc_sha256, rep_direct.source_sdc_sha256
            )

    def test_comoved_different_period_reuses_leader_sensitivity_and_warning(self):
        expected_warning = (
            "The slack did not follow the period. "
            "A fixed limit sets the worst path. "
            "Look at that path before you tighten again."
        )
        cases = [
            # Slower follower (2 * $p): leader sensitivity 0.08 >= 0.05 (no warning).
            # Bug divided leader slack delta by follower period delta -> 0.04 (false warning).
            ("slower_no_warn", 2.0, 0.08, False),
            # Faster follower (0.5 * $p): leader sensitivity 0.04 < 0.05 (warning).
            # Bug divided leader slack delta by follower period delta -> 0.08 (missed warning).
            ("faster_with_warn", 0.5, 0.04, True),
        ]
        for label, ratio, leader_sens, expect_warn in cases:
            with self.subTest(case=label), tempfile.TemporaryDirectory() as tmp:
                p_a = 5.0
                p_b = p_a * ratio
                src_text = (
                    "set p 5.0\n"
                    "create_clock -name clk_a -period $p [get_ports clk_a]\n"
                    f"create_clock -name clk_b -period [expr {{$p * {ratio}}}] [get_ports clk_b]\n"
                )
                ckpt_sdc = (
                    f"create_clock -name clk_a -period {p_a} [get_ports clk_a]\n"
                    f"create_clock -name clk_b -period {p_b} [get_ports clk_b]\n"
                )
                logs, reports, results, src_sdc = _make_stub_run_tree(
                    tmp,
                    sdc_text=ckpt_sdc,
                    source_sdc_text=src_text,
                    stage_json={
                        "finish__timing__setup__ws__clock:clk_a": 1.0,
                        "finish__timing__setup__ws__clock:clk_b": 5.0,
                    },
                )
                base_clks = {
                    "clk_a": tighten_clock.MeasuredClock(
                        "clk_a", p_a, (0.0, p_a / 2.0), slack=1.0
                    ),
                    "clk_b": tighten_clock.MeasuredClock(
                        "clk_b", p_b, (0.0, p_b / 2.0), slack=5.0
                    ),
                }

                def trial_fn(path, text, ratio=ratio, leader_sens=leader_sens):
                    m = re.search(r"set p ([0-9.]+)", text)
                    pa_new = float(m.group(1))
                    pb_new = pa_new * ratio
                    slack_a = 1.0 - leader_sens * (p_a - pa_new)
                    return tighten_clock.MeasureResult(
                        time_unit="ns",
                        clocks={
                            "clk_a": tighten_clock.MeasuredClock(
                                "clk_a", pa_new, (0.0, pa_new / 2.0), slack=slack_a
                            ),
                            "clk_b": tighten_clock.MeasuredClock(
                                "clk_b", pb_new, (0.0, pb_new / 2.0), slack=5.0
                            ),
                        },
                    )

                runner = _make_fake_measure_runner(
                    base_clocks=base_clks,
                    trial_fn=trial_fn,
                    probe_map=_probe_map_from_substrings(
                        {
                            "set p 4.5": {
                                "clk_a": (4.5, (0.0, 2.25)),
                                "clk_b": (4.5 * ratio, (0.0, 4.5 * ratio / 2.0)),
                            }
                        },
                        base_clks,
                    ),
                )
                report, _ = tighten_clock.run_workflow(
                    logs_dir=logs,
                    reports_dir=reports,
                    results_dir=results,
                    source_sdc=src_sdc,
                    measure_runner=runner,
                )
                self.assertEqual(
                    [c.status for c in report.clocks], ["tightened", "tightened"]
                )
                self.assertAlmostEqual(
                    report.clocks[0].slack_sensitivity, leader_sens, places=6
                )
                self.assertAlmostEqual(
                    report.clocks[1].slack_sensitivity,
                    report.clocks[0].slack_sensitivity,
                    places=9,
                )
                for entry in report.clocks:
                    if expect_warn:
                        self.assertIn(expected_warning, entry.reason)
                    else:
                        self.assertNotIn(expected_warning, entry.reason)

    def test_single_clock_rejects_comoved_missing_metric_and_allows_unconstrained_virtual_generated(
        self,
    ):
        # Case 1: --clock a with co-moved primary sibling b lacking stage metric -> must keep.
        with tempfile.TemporaryDirectory() as tmp:
            src_text = (
                "set p 5.0\n"
                "create_clock -name a -period $p [get_ports a]\n"
                "create_clock -name b -period $p [get_ports b]\n"
            )
            ckpt_sdc = (
                "create_clock -name a -period 5.0 [get_ports a]\n"
                "create_clock -name b -period 5.0 [get_ports b]\n"
            )
            logs, reports, results, src_sdc = _make_stub_run_tree(
                tmp,
                sdc_text=ckpt_sdc,
                source_sdc_text=src_text,
                stage_json={"finish__timing__setup__ws__clock:a": 1.0},
            )
            base_clks = {
                "a": tighten_clock.MeasuredClock("a", 5.0, (0.0, 2.5), slack=1.0),
                "b": tighten_clock.MeasuredClock("b", 5.0, (0.0, 2.5), slack=None),
            }
            runner = _make_fake_measure_runner(
                base_clocks=base_clks,
                trial_fn=lambda path, text: self.fail("Trial must not run"),
                probe_map=_probe_map_from_substrings(
                    {"set p 4.5": {"a": (4.5, (0.0, 2.25)), "b": (4.5, (0.0, 2.25))}},
                    base_clks,
                ),
            )
            out_sdc = os.path.join(results, "tightened_clks.sdc")
            report, _ = tighten_clock.run_workflow(
                logs_dir=logs,
                reports_dir=reports,
                results_dir=results,
                source_sdc=src_sdc,
                output_sdc=out_sdc,
                clock="a",
                measure_runner=runner,
            )
            self.assertEqual([c.status for c in report.clocks], ["kept"])
            self.assertIn("b", report.clocks[0].reason)
            self.assertFalse(os.path.exists(out_sdc))

        # Case 2: --clock a with co-moved virtual clock lacking stage metric -> must keep.
        with tempfile.TemporaryDirectory() as tmp:
            src_text = (
                "set p 5.0\n"
                "create_clock -name a -period $p [get_ports a]\n"
                "create_clock -name vclk_a -period $p\n"
            )
            ckpt_sdc = (
                "create_clock -name a -period 5.0 [get_ports a]\n"
                "create_clock -name vclk_a -period 5.0\n"
            )
            logs, reports, results, src_sdc = _make_stub_run_tree(
                tmp,
                sdc_text=ckpt_sdc,
                source_sdc_text=src_text,
                stage_json={"finish__timing__setup__ws__clock:a": 1.0},
            )
            base_clks = {
                "a": tighten_clock.MeasuredClock("a", 5.0, (0.0, 2.5), slack=1.0),
                "vclk_a": tighten_clock.MeasuredClock(
                    "vclk_a", 5.0, (0.0, 2.5), is_virtual=True, slack=None
                ),
            }
            runner = _make_fake_measure_runner(
                base_clocks=base_clks,
                trial_fn=lambda path, text: self.fail("Trial must not run"),
                probe_map=_probe_map_from_substrings(
                    {
                        "set p 4.5": {
                            "a": (4.5, (0.0, 2.25)),
                            "vclk_a": (4.5, (0.0, 2.25)),
                        }
                    },
                    base_clks,
                ),
            )
            report, _ = tighten_clock.run_workflow(
                logs_dir=logs,
                reports_dir=reports,
                results_dir=results,
                source_sdc=src_sdc,
                clock="a",
                measure_runner=runner,
            )
            self.assertEqual([c.status for c in report.clocks], ["kept"])
            self.assertIn("vclk_a", report.clocks[0].reason)

        # Case 3: --clock a with co-moved unconstrained primary, virtual (constrained &
        # unconstrained), and generated (constrained & unconstrained) clocks recorded in
        # stage report/JSON -> must NOT be rejected by mistake.
        with tempfile.TemporaryDirectory() as tmp:
            src_text = (
                "set p 5.0\n"
                "create_clock -name a -period $p [get_ports a]\n"
                "create_clock -name b_uncon -period $p [get_ports b_uncon]\n"
                "create_clock -name vclk_con -period $p\n"
                "create_clock -name vclk_uncon -period $p\n"
                "create_generated_clock -name gclk_con -source [get_ports a] -divide_by 2 [get_pins u1/Q]\n"
                "create_generated_clock -name gclk_uncon -source [get_ports a] -divide_by 2 [get_pins u2/Q]\n"
            )
            ckpt_sdc = (
                "create_clock -name a -period 5.0 [get_ports a]\n"
                "create_clock -name b_uncon -period 5.0 [get_ports b_uncon]\n"
                "create_clock -name vclk_con -period 5.0\n"
                "create_clock -name vclk_uncon -period 5.0\n"
                "create_generated_clock -name gclk_con -source [get_ports a] -master_clock a -divide_by 2 [get_pins u1/Q]\n"
                "create_generated_clock -name gclk_uncon -source [get_ports a] -master_clock a -divide_by 2 [get_pins u2/Q]\n"
            )
            stage_rpt = (
                "finish report_clock_setup_slack\n"
                "a period = 5.0000 setup_ws = 1.0000\n"
                "b_uncon period = 5.0000 setup_ws = unconstrained\n"
                "vclk_con period = 5.0000 setup_ws = 1.2000\n"
                "vclk_uncon period = 5.0000 setup_ws = unconstrained\n"
                "gclk_con period = 10.0000 setup_ws = 2.5000\n"
                "gclk_uncon period = 10.0000 setup_ws = unconstrained\n"
            )
            logs, reports, results, src_sdc = _make_stub_run_tree(
                tmp,
                sdc_text=ckpt_sdc,
                source_sdc_text=src_text,
                stage_json={
                    "finish__timing__setup__ws__clock:a": 1.0,
                    "finish__timing__setup__ws__clock:vclk_con": 1.2,
                    "finish__timing__setup__ws__clock:gclk_con": 2.5,
                },
                stage_rpt=stage_rpt,
            )
            base_clks = {
                "a": tighten_clock.MeasuredClock("a", 5.0, (0.0, 2.5), slack=1.0),
                "b_uncon": tighten_clock.MeasuredClock(
                    "b_uncon", 5.0, (0.0, 2.5), slack=None
                ),
                "vclk_con": tighten_clock.MeasuredClock(
                    "vclk_con", 5.0, (0.0, 2.5), is_virtual=True, slack=1.2
                ),
                "vclk_uncon": tighten_clock.MeasuredClock(
                    "vclk_uncon", 5.0, (0.0, 2.5), is_virtual=True, slack=None
                ),
                "gclk_con": tighten_clock.MeasuredClock(
                    "gclk_con", 10.0, (0.0, 5.0), is_generated=True, slack=2.5
                ),
                "gclk_uncon": tighten_clock.MeasuredClock(
                    "gclk_uncon", 10.0, (0.0, 5.0), is_generated=True, slack=None
                ),
            }

            def trial_fn(path, text):
                m = re.search(r"set p ([0-9.]+)", text)
                p = float(m.group(1))
                dp = 5.0 - p
                return tighten_clock.MeasureResult(
                    time_unit="ns",
                    clocks={
                        "a": tighten_clock.MeasuredClock(
                            "a", p, (0.0, p / 2.0), slack=1.0 - dp
                        ),
                        "b_uncon": tighten_clock.MeasuredClock(
                            "b_uncon", p, (0.0, p / 2.0), slack=None
                        ),
                        "vclk_con": tighten_clock.MeasuredClock(
                            "vclk_con",
                            p,
                            (0.0, p / 2.0),
                            is_virtual=True,
                            slack=1.2 - dp,
                        ),
                        "vclk_uncon": tighten_clock.MeasuredClock(
                            "vclk_uncon",
                            p,
                            (0.0, p / 2.0),
                            is_virtual=True,
                            slack=None,
                        ),
                        "gclk_con": tighten_clock.MeasuredClock(
                            "gclk_con",
                            2.0 * p,
                            (0.0, p),
                            is_generated=True,
                            slack=2.5 - 2.0 * dp,
                        ),
                        "gclk_uncon": tighten_clock.MeasuredClock(
                            "gclk_uncon",
                            2.0 * p,
                            (0.0, p),
                            is_generated=True,
                            slack=None,
                        ),
                    },
                )

            runner = _make_fake_measure_runner(
                base_clocks=base_clks,
                trial_fn=trial_fn,
                probe_map=_probe_map_from_substrings(
                    {
                        "set p 4.5": {
                            "a": (4.5, (0.0, 2.25)),
                            "b_uncon": (4.5, (0.0, 2.25)),
                            "vclk_con": (4.5, (0.0, 2.25)),
                            "vclk_uncon": (4.5, (0.0, 2.25)),
                            "gclk_con": (9.0, (0.0, 4.5)),
                            "gclk_uncon": (9.0, (0.0, 4.5)),
                        }
                    },
                    base_clks,
                ),
            )
            report, _ = tighten_clock.run_workflow(
                logs_dir=logs,
                reports_dir=reports,
                results_dir=results,
                source_sdc=src_sdc,
                clock="a",
                measure_runner=runner,
            )
            self.assertEqual([c.status for c in report.clocks], ["tightened"])

    def test_unscaled_literal_waveform_rejected_even_at_probe_scale_period(self):
        # cand_period == 9.0 == 0.9 * 10.0 (exact PROBE_SCALE) with fixed -waveform {0 5.0}.
        with tempfile.TemporaryDirectory() as tmp:
            src_text = (
                "set p 10.0\n"
                "create_clock -name clk -period $p -waveform {0 5.0} [get_ports clk]\n"
            )
            ckpt_sdc = "create_clock -name clk -period 10.0 -waveform {0 5.0} [get_ports clk]\n"
            logs, reports, results, src_sdc = _make_stub_run_tree(
                tmp,
                sdc_text=ckpt_sdc,
                source_sdc_text=src_text,
                stage_json={"finish__timing__setup__ws__clock:clk": 1.5},
            )
            base_clks = {
                "clk": tighten_clock.MeasuredClock("clk", 10.0, (0.0, 5.0), slack=1.5)
            }

            def trial_fn(path, text):
                p = float(re.search(r"set p ([0-9.]+)", text).group(1))
                return tighten_clock.MeasureResult(
                    time_unit="ns",
                    clocks={
                        "clk": tighten_clock.MeasuredClock(
                            "clk", p, (0.0, 5.0), slack=1.5 - (10.0 - p)
                        )
                    },
                )

            runner = _make_fake_measure_runner(
                base_clocks=base_clks,
                trial_fn=trial_fn,
                probe_map=_probe_map_from_substrings(
                    {"set p 9.0": {"clk": (9.0, (0.0, 5.0))}},
                    base_clks,
                ),
            )
            report, _ = tighten_clock.run_workflow(
                logs_dir=logs,
                reports_dir=reports,
                results_dir=results,
                source_sdc=src_sdc,
                clock="clk",
                min_period=9.0,
                measure_runner=runner,
            )
            entry = report.clocks[0]
            self.assertEqual(entry.status, "kept")
            self.assertIn("waveform", entry.reason.lower())

    def test_probe_failure_reports_line_and_error_detail(self):
        with tempfile.TemporaryDirectory() as tmp:
            src_text = (
                "set p 5.0\n" "create_clock -name clk -period $p [get_ports clk]\n"
            )
            ckpt_sdc = "create_clock -name clk -period 5.0 [get_ports clk]\n"
            logs, reports, results, src_sdc = _make_stub_run_tree(
                tmp,
                sdc_text=ckpt_sdc,
                source_sdc_text=src_text,
                stage_json={"finish__timing__setup__ws__clock:clk": 1.0},
            )
            base_clks = {
                "clk": tighten_clock.MeasuredClock("clk", 5.0, (0.0, 2.5), slack=1.0)
            }

            def runner(
                *, odb_path, sdc_path, spef_path, lib_files, probe_sdcs, openroad_exe
            ):
                probes = [
                    tighten_clock.ProbeSnapshot(
                        path=p,
                        error='couldn\'t read file "missing.sdc": no such file or directory',
                        clocks=None,
                    )
                    for p in probe_sdcs
                ]
                return tighten_clock.MeasureResult(
                    time_unit="ns", clocks=base_clks, probes=probes
                )

            report, _ = tighten_clock.run_workflow(
                logs_dir=logs,
                reports_dir=reports,
                results_dir=results,
                source_sdc=src_sdc,
                measure_runner=runner,
            )
            entry = report.clocks[0]
            self.assertEqual(entry.status, "kept")
            self.assertIn("line 1", entry.reason)
            self.assertIn("missing.sdc", entry.reason)

    def test_apply_detects_symlink_retargeted_to_identical_content_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            sdc_body = (
                "set clk_period 10.0\n"
                "create_clock -name clk -period $clk_period [get_ports clk]\n"
            )
            real_a = os.path.join(tmp, "real_a.sdc")
            real_b = os.path.join(tmp, "real_b.sdc")
            link_sdc = os.path.join(tmp, "link.sdc")
            for p in (real_a, real_b):
                with open(p, "w") as f:
                    f.write(sdc_body)
            os.symlink(real_a, link_sdc)

            logs, reports, results, _ = _make_stub_run_tree(
                tmp,
                sdc_text="create_clock -name clk -period 10.0 [get_ports clk]\n",
                source_sdc_text=None,
                stage_json={"finish__timing__setup__ws__clock:clk": 2.0},
            )
            base_clks = {
                "clk": tighten_clock.MeasuredClock("clk", 10.0, (0.0, 5.0), slack=2.0)
            }

            def runner(
                *, odb_path, sdc_path, spef_path, lib_files, probe_sdcs, openroad_exe
            ):
                if probe_sdcs:
                    return tighten_clock.MeasureResult(
                        time_unit="ns",
                        clocks=base_clks,
                        probes=[
                            tighten_clock.ProbeSnapshot(
                                path=probe_sdcs[0],
                                error=None,
                                clocks={"clk": (9.0, (0.0, 4.5))},
                            )
                        ],
                    )
                # Retarget symlink to an identical-content file during measurement.
                os.unlink(link_sdc)
                os.symlink(real_b, link_sdc)
                with open(sdc_path) as f:
                    p = float(f.read().splitlines()[0].split()[-1])
                return tighten_clock.MeasureResult(
                    time_unit="ns",
                    clocks={
                        "clk": tighten_clock.MeasuredClock(
                            "clk", p, (0.0, p / 2.0), slack=2.0 - (10.0 - p)
                        )
                    },
                )

            out_sdc = os.path.join(results, "tightened_clks.sdc")
            rep_json = os.path.join(reports, "clock_tightening.json")
            with self.assertRaisesRegex(RuntimeError, "changed during the run"):
                tighten_clock.run_workflow(
                    logs_dir=logs,
                    reports_dir=reports,
                    results_dir=results,
                    source_sdc=link_sdc,
                    output_sdc=out_sdc,
                    report_json=rep_json,
                    apply_changes=True,
                    measure_runner=runner,
                )
            self.assertFalse(os.path.exists(out_sdc))
            with open(real_a) as f:
                self.assertEqual(f.read(), sdc_body)
            with open(real_b) as f:
                self.assertEqual(f.read(), sdc_body)
            with open(rep_json) as f:
                rep_data = json.load(f)
            self.assertFalse(rep_data["applied"])
            self.assertIsNone(rep_data["output_sdc"])

    def test_late_output_symlink_does_not_overwrite_or_delete_target(self):
        # Case 1: late symlink planted at output_sdc before write must not overwrite target.
        with tempfile.TemporaryDirectory() as tmp:
            src_text = (
                "set p 5.0\n" "create_clock -name clk -period $p [get_ports clk]\n"
            )
            logs, reports, results, src_sdc = _make_stub_run_tree(
                tmp,
                sdc_text="create_clock -name clk -period 5.0 [get_ports clk]\n",
                source_sdc_text=src_text,
                stage_json={"finish__timing__setup__ws__clock:clk": 1.0},
            )
            victim = os.path.join(tmp, "victim.sdc")
            with open(victim, "w") as f:
                f.write("# protected victim\n")
            out_sdc = os.path.join(results, "tightened_clks.sdc")
            base_clks = {
                "clk": tighten_clock.MeasuredClock("clk", 5.0, (0.0, 2.5), slack=1.0)
            }

            def trial_plant_link(path, text):
                os.symlink(victim, out_sdc)
                p = float(re.search(r"set p ([0-9.]+)", text).group(1))
                return tighten_clock.MeasureResult(
                    time_unit="ns",
                    clocks={
                        "clk": tighten_clock.MeasuredClock(
                            "clk", p, (0.0, p / 2.0), slack=1.0 - (5.0 - p)
                        )
                    },
                )

            runner = _make_fake_measure_runner(
                base_clocks=base_clks,
                trial_fn=trial_plant_link,
                probe_map=_probe_map_from_substrings(
                    {"set p 4.5": {"clk": (4.5, (0.0, 2.25))}}, base_clks
                ),
            )
            report, _ = tighten_clock.run_workflow(
                logs_dir=logs,
                reports_dir=reports,
                results_dir=results,
                source_sdc=src_sdc,
                output_sdc=out_sdc,
                measure_runner=runner,
            )
            self.assertEqual(report.clocks[0].status, "tightened")
            self.assertFalse(os.path.islink(out_sdc))
            with open(victim) as f:
                self.assertEqual(f.read(), "# protected victim\n")

        # Case 2: late symlink planted at output_sdc before trial failure must not delete target.
        with tempfile.TemporaryDirectory() as tmp:
            src_text = (
                "set p 5.0\n" "create_clock -name clk -period $p [get_ports clk]\n"
            )
            logs, reports, results, src_sdc = _make_stub_run_tree(
                tmp,
                sdc_text="create_clock -name clk -period 5.0 [get_ports clk]\n",
                source_sdc_text=src_text,
                stage_json={"finish__timing__setup__ws__clock:clk": 1.0},
            )
            victim = os.path.join(tmp, "victim.sdc")
            with open(victim, "w") as f:
                f.write("# protected victim\n")
            out_sdc = os.path.join(results, "tightened_clks.sdc")
            base_clks = {
                "clk": tighten_clock.MeasuredClock("clk", 5.0, (0.0, 2.5), slack=1.0)
            }

            def trial_plant_link_and_fail(path, text):
                os.symlink(victim, out_sdc)
                raise tighten_clock.OpenRoadError("simulated failure")

            runner = _make_fake_measure_runner(
                base_clocks=base_clks,
                trial_fn=trial_plant_link_and_fail,
                probe_map=_probe_map_from_substrings(
                    {"set p 4.5": {"clk": (4.5, (0.0, 2.25))}}, base_clks
                ),
            )
            with self.assertRaises(tighten_clock.OpenRoadError):
                tighten_clock.run_workflow(
                    logs_dir=logs,
                    reports_dir=reports,
                    results_dir=results,
                    source_sdc=src_sdc,
                    output_sdc=out_sdc,
                    measure_runner=runner,
                )
            self.assertTrue(os.path.isfile(victim))
            with open(victim) as f:
                self.assertEqual(f.read(), "# protected victim\n")
            self.assertFalse(os.path.lexists(out_sdc))

    def test_run_openroad_measure_forwards_num_cores_threads(self):
        with tempfile.TemporaryDirectory() as tmp:
            odb = os.path.join(tmp, "6_final.odb")
            sdc = os.path.join(tmp, "src.sdc")
            with open(odb, "w") as f:
                f.write("stub\n")
            with open(sdc, "w") as f:
                f.write("create_clock -name clk -period 5.0 [get_ports clk]\n")
            captured = os.path.join(tmp, "argv.json")
            fake_or = os.path.join(tmp, "fake_or.py")
            with open(fake_or, "w") as f:
                f.write(
                    "#!/usr/bin/env python3\n"
                    "import json, os, sys\n"
                    f"with open({captured!r}, 'w') as af:\n"
                    "    json.dump(sys.argv[1:], af)\n"
                    "with open(os.environ['TIGHTEN_CLOCK_RESULT_JSON'], 'w') as rf:\n"
                    "    json.dump({'time_unit': 'ns', 'clocks': {'clk': {'period': 5.0, 'waveform': [0.0, 2.5], 'is_virtual': False, 'is_generated': False, 'is_propagated': False, 'slack': 1.0}}, 'probes': []}, rf)\n"
                )
            os.chmod(fake_or, 0o755)
            saved = os.environ.get("NUM_CORES")
            try:
                os.environ["NUM_CORES"] = "4"
                tighten_clock.run_openroad_measure(
                    odb_path=odb,
                    sdc_path=sdc,
                    spef_path=None,
                    lib_files=[],
                    probe_sdcs=[],
                    openroad_exe=f"{sys.executable} {fake_or}",
                )
                with open(captured) as af:
                    argv = json.load(af)
                self.assertIn("-threads", argv)
                self.assertEqual(argv[argv.index("-threads") + 1], "4")

                # Explicit -threads in openroad_exe is not duplicated.
                tighten_clock.run_openroad_measure(
                    odb_path=odb,
                    sdc_path=sdc,
                    spef_path=None,
                    lib_files=[],
                    probe_sdcs=[],
                    openroad_exe=f"{sys.executable} {fake_or} -threads 2",
                )
                with open(captured) as af:
                    argv2 = json.load(af)
                self.assertEqual(argv2.count("-threads"), 1)
                self.assertEqual(argv2[argv2.index("-threads") + 1], "2")
            finally:
                if saved is None:
                    os.environ.pop("NUM_CORES", None)
                else:
                    os.environ["NUM_CORES"] = saved

    @unittest.skipUnless(openroad_cmd(), "no openroad: set OPENROAD_EXE")
    def test_tcl_probe_isolation_and_control_char_json_escape(self):
        with tempfile.TemporaryDirectory() as tmp:
            sdc = (
                "set clk_period 5.0\n"
                "create_clock -name clk -period $clk_period [get_ports clk]\n"
                "set_input_delay 0.1 -clock clk [get_ports d]\n"
                "set_output_delay 0.1 -clock clk [get_ports q]\n"
            )
            _, _, results, src_sdc = _build_completed_run(
                tmp, SINGLE_CLOCK_NETLIST, sdc
            )
            odb = os.path.join(results, "6_final.odb")
            with self.subTest("probe_clock_isolation"):
                probe1 = os.path.join(tmp, "probe1_extra.sdc")
                with open(probe1, "w") as f:
                    f.write(
                        "create_clock -name clk -period 5.0 [get_ports clk]\n"
                        "create_clock -name leaked_vclk -period 5.0\n"
                    )
                probe2 = os.path.join(tmp, "probe2_clean.sdc")
                with open(probe2, "w") as f:
                    f.write("create_clock -name clk -period 4.5 [get_ports clk]\n")
                res = tighten_clock.run_openroad_measure(
                    odb_path=odb,
                    sdc_path=src_sdc,
                    spef_path=None,
                    lib_files=[LIB_FILE],
                    probe_sdcs=[probe1, probe2],
                    openroad_exe=shlex.join(openroad_cmd()),
                )
                self.assertEqual(len(res.probes), 2)
                self.assertIsNone(res.probes[1].error)
                self.assertEqual(set(res.probes[1].clocks.keys()), {"clk"})

            with self.subTest("control_char_json_escape"):
                probe_ctrl = os.path.join(tmp, "probe_ctrl.sdc")
                with open(probe_ctrl, "w") as f:
                    f.write(
                        "create_clock -name clk -period 5.0 [get_ports clk]\n"
                        'create_clock -name "vclk_\x1b\x0c" -period 5.0\n'
                    )
                res = tighten_clock.run_openroad_measure(
                    odb_path=odb,
                    sdc_path=src_sdc,
                    spef_path=None,
                    lib_files=[LIB_FILE],
                    probe_sdcs=[probe_ctrl],
                    openroad_exe=shlex.join(openroad_cmd()),
                )
                self.assertEqual(len(res.probes), 1)
                self.assertIsNone(res.probes[0].error)
                self.assertIn("vclk_\x1b\x0c", res.probes[0].clocks)

    @unittest.skipUnless(openroad_cmd(), "no openroad: set OPENROAD_EXE")
    def test_integer_division_waveform_coincidence_passes_with_two_probes(self):
        # set p 10 with $p / 3 gives edge 3 at baseline (int 10/3=3) and 3.0 at 0.9 probe (9.0/3=3.0).
        # A second float probe (0.85 -> 8.5/3) proves the waveform scales proportionally.
        with tempfile.TemporaryDirectory() as tmp:
            sdc = (
                "set p 10\n"
                "create_clock -name clk -period $p "
                "-waveform [list 0 [expr { $p / 3 }]] [get_ports clk]\n"
                "set_input_delay 0.1 -clock clk [get_ports d]\n"
                "set_output_delay 0.1 -clock clk [get_ports q]\n"
            )
            logs, reports, results, src_sdc = _build_completed_run(
                tmp, SINGLE_CLOCK_NETLIST, sdc
            )
            report, _ = tighten_clock.run_workflow(
                logs_dir=logs,
                reports_dir=reports,
                results_dir=results,
                source_sdc=src_sdc,
                lib_files=[LIB_FILE],
                openroad_exe=shlex.join(openroad_cmd()),
            )
            entry = report.clocks[0]
            self.assertEqual(entry.status, "tightened", entry.reason)
            self.assertEqual(entry.source_lines, [1])

    def test_affine_nonproportional_waveform_rejected_at_probe_scale_period(self):
        # $p / 2.0 + 1.0 shifts duty cycle from 0.6 (6.0/10.0) to 0.6111 (5.5/9.0).
        with tempfile.TemporaryDirectory() as tmp:
            src_text = (
                "set p 10.0\n"
                "create_clock -name clk -period $p "
                "-waveform [list 0 [expr {$p / 2.0 + 1.0}]] [get_ports clk]\n"
            )
            ckpt_sdc = "create_clock -name clk -period 10.0 -waveform {0 6.0} [get_ports clk]\n"
            logs, reports, results, src_sdc = _make_stub_run_tree(
                tmp,
                sdc_text=ckpt_sdc,
                source_sdc_text=src_text,
                stage_json={"finish__timing__setup__ws__clock:clk": 1.5},
            )
            base_clks = {
                "clk": tighten_clock.MeasuredClock("clk", 10.0, (0.0, 6.0), slack=1.5)
            }

            def trial_fn(path, text):
                p = float(re.search(r"set p ([0-9.]+)", text).group(1))
                return tighten_clock.MeasureResult(
                    time_unit="ns",
                    clocks={
                        "clk": tighten_clock.MeasuredClock(
                            "clk", p, (0.0, p / 2.0 + 1.0), slack=1.5 - (10.0 - p)
                        )
                    },
                )

            runner = _make_fake_measure_runner(
                base_clocks=base_clks,
                trial_fn=trial_fn,
                probe_map=_probe_map_from_substrings(
                    {"set p 9.0": {"clk": (9.0, (0.0, 5.5))}},
                    base_clks,
                ),
            )
            report, _ = tighten_clock.run_workflow(
                logs_dir=logs,
                reports_dir=reports,
                results_dir=results,
                source_sdc=src_sdc,
                clock="clk",
                min_period=9.0,
                measure_runner=runner,
            )
            entry = report.clocks[0]
            self.assertEqual(entry.status, "kept")
            self.assertIn("waveform", entry.reason.lower())

    def test_retargeted_output_parent_symlink_cannot_overwrite_source_sdc(self):
        with tempfile.TemporaryDirectory() as tmp:
            src_dir = os.path.join(tmp, "src")
            out_dir = os.path.join(tmp, "out")
            os.makedirs(src_dir)
            os.makedirs(out_dir)
            src_sdc = os.path.join(src_dir, "constraint.sdc")
            src_text = (
                "set p 5.0\n" "create_clock -name clk -period $p [get_ports clk]\n"
            )
            with open(src_sdc, "w") as f:
                f.write(src_text)
            out_link = os.path.join(tmp, "out_link")
            os.symlink(out_dir, out_link)
            out_sdc = os.path.join(out_link, "constraint.sdc")

            logs, reports, results, _ = _make_stub_run_tree(
                tmp,
                sdc_text="create_clock -name clk -period 5.0 [get_ports clk]\n",
                source_sdc_text=None,
                stage_json={"finish__timing__setup__ws__clock:clk": 1.0},
            )
            base_clks = {
                "clk": tighten_clock.MeasuredClock("clk", 5.0, (0.0, 2.5), slack=1.0)
            }

            def trial_retarget_parent(path, text):
                os.unlink(out_link)
                os.symlink(src_dir, out_link)
                p = float(re.search(r"set p ([0-9.]+)", text).group(1))
                return tighten_clock.MeasureResult(
                    time_unit="ns",
                    clocks={
                        "clk": tighten_clock.MeasuredClock(
                            "clk", p, (0.0, p / 2.0), slack=1.0 - (5.0 - p)
                        )
                    },
                )

            runner = _make_fake_measure_runner(
                base_clocks=base_clks,
                trial_fn=trial_retarget_parent,
                probe_map=_probe_map_from_substrings(
                    {"set p 4.5": {"clk": (4.5, (0.0, 2.25))}}, base_clks
                ),
            )
            report, _ = tighten_clock.run_workflow(
                logs_dir=logs,
                reports_dir=reports,
                results_dir=results,
                source_sdc=src_sdc,
                output_sdc=out_sdc,
                apply_changes=False,
                measure_runner=runner,
            )
            self.assertEqual(report.clocks[0].status, "tightened")
            # source_sdc MUST remain untouched even though out_link was retargeted to src_dir.
            with open(src_sdc) as f:
                self.assertEqual(f.read(), src_text)
            self.assertTrue(os.path.isfile(os.path.join(out_dir, "constraint.sdc")))
            self.assertEqual(
                report.output_sdc,
                os.path.join(os.path.realpath(out_dir), "constraint.sdc"),
            )

    def test_waveform_probe_failure_not_attributed_to_unrelated_clock(self):
        with tempfile.TemporaryDirectory() as tmp:
            src_text = (
                "set pa 10.0\n"
                "set pb [expr {2.0 + 3.0}]\n"
                "create_clock -name clk_a -period $pa -waveform {0 5.0} [get_ports clk_a]\n"
                "create_clock -name clk_b -period $pb [get_ports clk_b]\n"
            )
            ckpt_sdc = (
                "create_clock -name clk_a -period 10.0 -waveform {0 5.0} [get_ports clk_a]\n"
                "create_clock -name clk_b -period 5.0 [get_ports clk_b]\n"
            )
            logs, reports, results, src_sdc = _make_stub_run_tree(
                tmp,
                sdc_text=ckpt_sdc,
                source_sdc_text=src_text,
                stage_json={
                    "finish__timing__setup__ws__clock:clk_a": 1.5,
                    "finish__timing__setup__ws__clock:clk_b": 1.0,
                },
            )
            base_clks = {
                "clk_a": tighten_clock.MeasuredClock(
                    "clk_a", 10.0, (0.0, 5.0), slack=1.5
                ),
                "clk_b": tighten_clock.MeasuredClock(
                    "clk_b", 5.0, (0.0, 2.5), slack=1.0
                ),
            }
            runner = _make_fake_measure_runner(
                base_clocks=base_clks,
                trial_fn=lambda path, text: self.fail("Trial must not run"),
                probe_map=_probe_map_from_substrings(
                    {
                        "set pa 9.0": {
                            "clk_a": (9.0, (0.0, 5.0)),
                            "clk_b": (5.0, (0.0, 2.5)),
                        }
                    },
                    base_clks,
                ),
            )
            report, _ = tighten_clock.run_workflow(
                logs_dir=logs,
                reports_dir=reports,
                results_dir=results,
                source_sdc=src_sdc,
                measure_runner=runner,
            )
            self.assertEqual([c.status for c in report.clocks], ["kept", "kept"])
            self.assertIn("waveform", report.clocks[0].reason.lower())
            self.assertEqual(report.clocks[0].source_lines, [1])
            self.assertNotIn("waveform", report.clocks[1].reason.lower())
            self.assertNotIn("clk_a", report.clocks[1].reason)
            self.assertEqual(report.clocks[1].source_lines, [])

    def test_invalid_output_leaf_path_rejected_before_openroad(self):
        with tempfile.TemporaryDirectory() as tmp:
            logs, reports, results, src_sdc = _make_stub_run_tree(
                tmp,
                sdc_text="create_clock -name clk -period 5.0 [get_ports clk]\n",
                source_sdc_text=(
                    "set p 5.0\n" "create_clock -name clk -period $p [get_ports clk]\n"
                ),
                stage_json={"finish__timing__setup__ws__clock:clk": 1.0},
            )
            rep_json = os.path.join(reports, "clock_tightening.json")
            for bad_out in (
                os.path.join(results, "nonexistent_dir") + os.sep,
                os.path.join(results, "."),
            ):
                with self.subTest(bad_out=bad_out):
                    with self.assertRaisesRegex(ValueError, "invalid output file path"):
                        tighten_clock.run_workflow(
                            logs_dir=logs,
                            reports_dir=reports,
                            results_dir=results,
                            source_sdc=src_sdc,
                            output_sdc=bad_out,
                            report_json=rep_json,
                            measure_runner=lambda **kw: self.fail(
                                "OpenROAD must not start"
                            ),
                        )
                    self.assertFalse(os.path.exists(rep_json))

    def test_unparsed_checkpoint_period_comoved_sibling_missing_metric_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            src_text = (
                "set p 5.0\n"
                "create_clock -name a -period $p [get_ports a]\n"
                "create_clock -name b -period $p [get_ports b]\n"
            )
            # Checkpoint SDC has non-literal period for b so clocks["b"].period is None.
            ckpt_sdc = (
                "create_clock -name a -period 5.0 [get_ports a]\n"
                "create_clock -name b -period $pb [get_ports b]\n"
            )
            logs, reports, results, src_sdc = _make_stub_run_tree(
                tmp,
                sdc_text=ckpt_sdc,
                source_sdc_text=src_text,
                stage_json={"finish__timing__setup__ws__clock:a": 1.0},
            )
            base_clks = {
                "a": tighten_clock.MeasuredClock("a", 5.0, (0.0, 2.5), slack=1.0),
                "b": tighten_clock.MeasuredClock("b", 5.0, (0.0, 2.5), slack=None),
            }

            def runner(
                *, odb_path, sdc_path, spef_path, lib_files, probe_sdcs, openroad_exe
            ):
                if probe_sdcs:
                    # Simulate checkpoint probe recovering b's period + candidate probe.
                    probes = []
                    for p in probe_sdcs:
                        with open(p) as pf:
                            txt = pf.read()
                        if "set p 4.5" in txt:
                            clks = {"a": (4.5, (0.0, 2.25)), "b": (4.5, (0.0, 2.25))}
                        else:
                            clks = {"a": (5.0, (0.0, 2.5)), "b": (5.0, (0.0, 2.5))}
                        probes.append(
                            tighten_clock.ProbeSnapshot(path=p, error=None, clocks=clks)
                        )
                    return tighten_clock.MeasureResult(
                        time_unit="ns", clocks=base_clks, probes=probes
                    )
                self.fail("Trial must not run")

            orig_check = tighten_clock._check_stale_baseline
            try:
                tighten_clock._check_stale_baseline = lambda **kw: None
                report, _ = tighten_clock.run_workflow(
                    logs_dir=logs,
                    reports_dir=reports,
                    results_dir=results,
                    source_sdc=src_sdc,
                    measure_runner=runner,
                )
            finally:
                tighten_clock._check_stale_baseline = orig_check
            self.assertEqual([c.status for c in report.clocks], ["kept", "kept"])
            self.assertIn("b", report.clocks[0].reason)

    def test_secondary_probe_same_period_and_error_attribution(self):
        # Case 1: integer period with clamped [expr {max($p, 9.0)}] and fixed
        # waveform {0 5} measures 9.0 on both 0.9 and 0.85 probes -> must be rejected.
        with tempfile.TemporaryDirectory() as tmp:
            src_text = (
                "set p 10\n"
                "create_clock -name clk -period [expr {max($p, 9.0)}] "
                "-waveform {0 5} [get_ports clk]\n"
            )
            ckpt_sdc = "create_clock -name clk -period 10.0 -waveform {0 5.0} [get_ports clk]\n"
            logs, reports, results, src_sdc = _make_stub_run_tree(
                tmp,
                sdc_text=ckpt_sdc,
                source_sdc_text=src_text,
                stage_json={"finish__timing__setup__ws__clock:clk": 1.5},
            )
            base_clks = {
                "clk": tighten_clock.MeasuredClock("clk", 10.0, (0.0, 5.0), slack=1.5)
            }

            def runner(
                *, odb_path, sdc_path, spef_path, lib_files, probe_sdcs, openroad_exe
            ):
                if probe_sdcs:
                    probes = [
                        tighten_clock.ProbeSnapshot(
                            path=p, error=None, clocks={"clk": (9.0, (0.0, 5.0))}
                        )
                        for p in probe_sdcs
                    ]
                    return tighten_clock.MeasureResult(
                        time_unit="ns", clocks=base_clks, probes=probes
                    )
                return tighten_clock.MeasureResult(
                    time_unit="ns",
                    clocks={
                        "clk": tighten_clock.MeasuredClock(
                            "clk", 9.0, (0.0, 5.0), slack=0.5
                        )
                    },
                )

            report, _ = tighten_clock.run_workflow(
                logs_dir=logs,
                reports_dir=reports,
                results_dir=results,
                source_sdc=src_sdc,
                clock="clk",
                min_period=9.0,
                measure_runner=runner,
            )
            self.assertEqual(report.clocks[0].status, "kept")

        # Case 2: primary probe succeeds (moving clk_a) while secondary probe
        # fails -> error is attributed only to clk_a, not unrelated clk_b.
        with tempfile.TemporaryDirectory() as tmp:
            src_text = (
                "set pa 10\n"
                "set pb [expr {2.0 + 3.0}]\n"
                "create_clock -name clk_a -period $pa -waveform {8.8 17.5} [get_ports clk_a]\n"
                "create_clock -name clk_b -period $pb [get_ports clk_b]\n"
            )
            ckpt_sdc = (
                "create_clock -name clk_a -period 10.0 -waveform {8.8 17.5} [get_ports clk_a]\n"
                "create_clock -name clk_b -period 5.0 [get_ports clk_b]\n"
            )
            logs, reports, results, src_sdc = _make_stub_run_tree(
                tmp,
                sdc_text=ckpt_sdc,
                source_sdc_text=src_text,
                stage_json={
                    "finish__timing__setup__ws__clock:clk_a": 1.5,
                    "finish__timing__setup__ws__clock:clk_b": 1.0,
                },
            )
            base_clks = {
                "clk_a": tighten_clock.MeasuredClock(
                    "clk_a", 10.0, (8.8, 17.5), slack=1.5
                ),
                "clk_b": tighten_clock.MeasuredClock(
                    "clk_b", 5.0, (0.0, 2.5), slack=1.0
                ),
            }

            def runner2(
                *, odb_path, sdc_path, spef_path, lib_files, probe_sdcs, openroad_exe
            ):
                probes = [
                    tighten_clock.ProbeSnapshot(
                        path=probe_sdcs[0],
                        error=None,
                        clocks={
                            "clk_a": (9.0, (8.8, 17.5)),
                            "clk_b": (5.0, (0.0, 2.5)),
                        },
                    ),
                    tighten_clock.ProbeSnapshot(
                        path=probe_sdcs[1],
                        error="STA-0341 waveform exceeds 2 periods",
                        clocks=None,
                    ),
                ]
                return tighten_clock.MeasureResult(
                    time_unit="ns", clocks=base_clks, probes=probes
                )

            report, _ = tighten_clock.run_workflow(
                logs_dir=logs,
                reports_dir=reports,
                results_dir=results,
                source_sdc=src_sdc,
                measure_runner=runner2,
            )
            self.assertEqual([c.status for c in report.clocks], ["kept", "kept"])
            self.assertIn("STA-0341", report.clocks[0].reason)
            self.assertEqual(report.clocks[0].source_lines, [1])
            self.assertNotIn("STA-0341", report.clocks[1].reason)
            self.assertEqual(report.clocks[1].source_lines, [])

    def test_replaced_output_dir_symlink_and_pinned_report_output_sdc(self):
        # Replacing the resolved output directory itself with a symlink
        # to the source directory mid-run cannot overwrite source_sdc, and report.output_sdc
        # reports the pinned path (not a retargeted symlink).
        with tempfile.TemporaryDirectory() as tmp:
            src_dir = os.path.join(tmp, "src")
            out_dir = os.path.join(tmp, "out")
            moved_out = os.path.join(tmp, "out_moved")
            os.makedirs(src_dir)
            os.makedirs(out_dir)
            src_sdc = os.path.join(src_dir, "constraint.sdc")
            src_text = (
                "set p 5.0\n" "create_clock -name clk -period $p [get_ports clk]\n"
            )
            with open(src_sdc, "w") as f:
                f.write(src_text)
            out_link = os.path.join(tmp, "out_link")
            os.symlink(out_dir, out_link)
            out_sdc = os.path.join(out_link, "constraint.sdc")

            logs, reports, results, _ = _make_stub_run_tree(
                tmp,
                sdc_text="create_clock -name clk -period 5.0 [get_ports clk]\n",
                source_sdc_text=None,
                stage_json={"finish__timing__setup__ws__clock:clk": 1.0},
            )
            base_clks = {
                "clk": tighten_clock.MeasuredClock("clk", 5.0, (0.0, 2.5), slack=1.0)
            }

            def trial_swap_dir(path, text):
                # Swap the resolved directory itself with a symlink to src_dir!
                os.rename(out_dir, moved_out)
                os.symlink(src_dir, out_dir)
                p = float(re.search(r"set p ([0-9.]+)", text).group(1))
                return tighten_clock.MeasureResult(
                    time_unit="ns",
                    clocks={
                        "clk": tighten_clock.MeasuredClock(
                            "clk", p, (0.0, p / 2.0), slack=1.0 - (5.0 - p)
                        )
                    },
                )

            runner = _make_fake_measure_runner(
                base_clocks=base_clks,
                trial_fn=trial_swap_dir,
                probe_map=_probe_map_from_substrings(
                    {"set p 4.5": {"clk": (4.5, (0.0, 2.25))}}, base_clks
                ),
            )
            report, _ = tighten_clock.run_workflow(
                logs_dir=logs,
                reports_dir=reports,
                results_dir=results,
                source_sdc=src_sdc,
                output_sdc=out_sdc,
                apply_changes=False,
                measure_runner=runner,
            )
            self.assertEqual(report.clocks[0].status, "tightened")
            # source_sdc MUST remain untouched even though out_dir became a symlink to src_dir.
            with open(src_sdc) as f:
                self.assertEqual(f.read(), src_text)
            # The write went into the original directory inode (now at moved_out).
            self.assertTrue(os.path.isfile(os.path.join(moved_out, "constraint.sdc")))
            # report.output_sdc records the pinned path (not out_link).
            self.assertEqual(
                report.output_sdc,
                os.path.join(os.path.realpath(tmp), "out", "constraint.sdc"),
            )

    def test_missing_output_parent_dir_pinned_and_unmoved_secondary_error_ignored(self):
        # Case 1: output parent dir does not exist at startup,
        # gets replaced by a symlink to src_dir during measurement -> source_sdc stays safe.
        with tempfile.TemporaryDirectory() as tmp:
            src_dir = os.path.join(tmp, "src")
            os.makedirs(src_dir)
            src_sdc = os.path.join(src_dir, "constraint.sdc")
            src_text = (
                "set p 5.0\n" "create_clock -name clk -period $p [get_ports clk]\n"
            )
            with open(src_sdc, "w") as f:
                f.write(src_text)
            new_out_dir = os.path.join(tmp, "new_out")
            moved_out_dir = os.path.join(tmp, "new_out_moved")
            out_sdc = os.path.join(new_out_dir, "constraint.sdc")

            logs, reports, results, _ = _make_stub_run_tree(
                tmp,
                sdc_text="create_clock -name clk -period 5.0 [get_ports clk]\n",
                source_sdc_text=None,
                stage_json={"finish__timing__setup__ws__clock:clk": 1.0},
            )
            base_clks = {
                "clk": tighten_clock.MeasuredClock("clk", 5.0, (0.0, 2.5), slack=1.0)
            }

            def trial_swap_missing_dir(path, text):
                if os.path.isdir(new_out_dir):
                    os.rename(new_out_dir, moved_out_dir)
                os.symlink(src_dir, new_out_dir)
                p = float(re.search(r"set p ([0-9.]+)", text).group(1))
                return tighten_clock.MeasureResult(
                    time_unit="ns",
                    clocks={
                        "clk": tighten_clock.MeasuredClock(
                            "clk", p, (0.0, p / 2.0), slack=1.0 - (5.0 - p)
                        )
                    },
                )

            runner = _make_fake_measure_runner(
                base_clocks=base_clks,
                trial_fn=trial_swap_missing_dir,
                probe_map=_probe_map_from_substrings(
                    {"set p 4.5": {"clk": (4.5, (0.0, 2.25))}}, base_clks
                ),
            )
            report, _ = tighten_clock.run_workflow(
                logs_dir=logs,
                reports_dir=reports,
                results_dir=results,
                source_sdc=src_sdc,
                output_sdc=out_sdc,
                apply_changes=False,
                measure_runner=runner,
            )
            self.assertEqual(report.clocks[0].status, "tightened")
            with open(src_sdc) as f:
                self.assertEqual(f.read(), src_text)
            self.assertTrue(
                os.path.isfile(os.path.join(moved_out_dir, "constraint.sdc"))
            )

        # Case 2: integer candidate whose primary probe moves NO clocks and
        # whose secondary probe errors must not pollute an unrelated unmatched clock's reason.
        with tempfile.TemporaryDirectory() as tmp:
            src_text = (
                "set unused 5\n"
                "set pb [expr {2.0 + 3.0}]\n"
                "create_clock -name clk_b -period $pb [get_ports clk_b]\n"
            )
            ckpt_sdc = "create_clock -name clk_b -period 5.0 [get_ports clk_b]\n"
            logs, reports, results, src_sdc = _make_stub_run_tree(
                tmp,
                sdc_text=ckpt_sdc,
                source_sdc_text=src_text,
                stage_json={"finish__timing__setup__ws__clock:clk_b": 1.0},
            )
            base_clks = {
                "clk_b": tighten_clock.MeasuredClock(
                    "clk_b", 5.0, (0.0, 2.5), slack=1.0
                )
            }

            def runner2(
                *, odb_path, sdc_path, spef_path, lib_files, probe_sdcs, openroad_exe
            ):
                probes = [
                    tighten_clock.ProbeSnapshot(
                        path=probe_sdcs[0],
                        error=None,
                        clocks={"clk_b": (5.0, (0.0, 2.5))},
                    ),
                    tighten_clock.ProbeSnapshot(
                        path=probe_sdcs[1],
                        error="secondary_unused_error",
                        clocks=None,
                    ),
                ]
                return tighten_clock.MeasureResult(
                    time_unit="ns", clocks=base_clks, probes=probes
                )

            report, _ = tighten_clock.run_workflow(
                logs_dir=logs,
                reports_dir=reports,
                results_dir=results,
                source_sdc=src_sdc,
                measure_runner=runner2,
            )
            self.assertEqual(report.clocks[0].status, "kept")
            self.assertNotIn("secondary_unused_error", report.clocks[0].reason)

        # Case 3: failing validation (missing checkpoint ODB) must
        # NOT create nonexistent output parent directories.
        with tempfile.TemporaryDirectory() as tmp:
            src_sdc = os.path.join(tmp, "constraint.sdc")
            with open(src_sdc, "w") as f:
                f.write("create_clock -name clk -period 5.0 [get_ports clk]\n")
            missing_results = os.path.join(tmp, "no_such_results")
            missing_reports = os.path.join(tmp, "no_such_reports")
            with self.assertRaisesRegex(ValueError, "checkpoint ODB file not found"):
                tighten_clock.run_workflow(
                    logs_dir=os.path.join(tmp, "no_such_logs"),
                    reports_dir=missing_reports,
                    results_dir=missing_results,
                    source_sdc=src_sdc,
                    output_sdc=os.path.join(missing_results, "tightened_clks.sdc"),
                    report_json=os.path.join(missing_reports, "clock_tightening.json"),
                )
            self.assertFalse(os.path.exists(missing_results))
            self.assertFalse(os.path.exists(missing_reports))

    def test_invalid_clock_name_does_not_create_missing_output_dirs(self):
        with tempfile.TemporaryDirectory() as tmp:
            logs, _, results, src_sdc = _make_stub_run_tree(
                tmp,
                sdc_text="create_clock -name clk -period 5.0 [get_ports clk]\n",
                source_sdc_text=(
                    "set p 5.0\n" "create_clock -name clk -period $p [get_ports clk]\n"
                ),
                stage_json={"finish__timing__setup__ws__clock:clk": 1.0},
            )
            cases = [
                ("unknown_clock", {"clock": "typo_clk"}, "unknown clock 'typo_clk'"),
                (
                    "unknown_linked_clock",
                    {"clock": "clk", "linked_clocks": ["typo_lk"]},
                    "unknown linked clock 'typo_lk'",
                ),
            ]
            for label, kwargs, pattern in cases:
                with self.subTest(case=label):
                    new_out_dir = os.path.join(tmp, f"missing_out_{label}")
                    new_rep_dir = os.path.join(tmp, f"missing_rep_{label}")
                    with self.assertRaisesRegex(ValueError, pattern):
                        tighten_clock.run_workflow(
                            logs_dir=logs,
                            results_dir=results,
                            source_sdc=src_sdc,
                            output_sdc=os.path.join(new_out_dir, "tightened_clks.sdc"),
                            report_json=os.path.join(
                                new_rep_dir, "clock_tightening.json"
                            ),
                            measure_runner=lambda **kw: self.fail(
                                "OpenROAD must not start"
                            ),
                            **kwargs,
                        )
                    self.assertFalse(os.path.exists(new_out_dir))
                    self.assertFalse(os.path.exists(new_rep_dir))

        # No primary clocks (virtual-only checkpoint SDC) also must not create output dirs.
        with tempfile.TemporaryDirectory() as tmp:
            logs, _, results, src_sdc = _make_stub_run_tree(
                tmp,
                sdc_text="create_clock -name vclk -period 5.0\n",
                source_sdc_text="create_clock -name vclk -period 5.0\n",
                stage_json={"finish__timing__setup__ws__clock:vclk": 1.0},
            )
            new_out_dir = os.path.join(tmp, "missing_out_no_primary")
            new_rep_dir = os.path.join(tmp, "missing_rep_no_primary")
            with self.assertRaisesRegex(ValueError, "no primary clocks found"):
                tighten_clock.run_workflow(
                    logs_dir=logs,
                    results_dir=results,
                    source_sdc=src_sdc,
                    output_sdc=os.path.join(new_out_dir, "tightened_clks.sdc"),
                    report_json=os.path.join(new_rep_dir, "clock_tightening.json"),
                    measure_runner=lambda **kw: self.fail("OpenROAD must not start"),
                )
            self.assertFalse(os.path.exists(new_out_dir))
            self.assertFalse(os.path.exists(new_rep_dir))


if __name__ == "__main__":
    unittest.main()
