#!/usr/bin/env python3

import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

UTIL_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "util")
sys.path.append(UTIL_DIR)

import collectMetadata
from collectMetadata import Run

SCRIPT = os.path.join(UTIL_DIR, "collectMetadata.py")
GCD = Run("asap7", "gcd", "base")


class TestCollectMetadata(unittest.TestCase):
    def setUp(self):
        self.flow = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.flow)
        os.makedirs(os.path.join(self.flow, "reports"))

    def report(self, run=GCD, metadata=None, raw=None):
        path = run.path(os.path.join(self.flow, "reports"))
        os.makedirs(path, exist_ok=True)
        if metadata is not None:
            raw = json.dumps(metadata, ensure_ascii=False)
        if raw is not None:
            with open(os.path.join(path, "metadata.json"), "w", encoding="utf-8") as f:
                f.write(raw)
        return path

    def log(self, name, text="", run=GCD):
        path = run.path(os.path.join(self.flow, "logs"))
        os.makedirs(path, exist_ok=True)
        with open(os.path.join(path, name), "w", encoding="utf-8") as f:
            f.write(text)

    def collect(self):
        return collectMetadata.collect(self.flow)

    def run_script(self, output, flow=None, env=None):
        return subprocess.run(
            [
                sys.executable,
                SCRIPT,
                "--flowDir",
                flow or self.flow,
                "--output",
                output,
            ],
            capture_output=True,
            text=True,
            env=env,
        )

    def test_empty_reports_gives_an_empty_summary(self):
        self.assertEqual(
            self.collect(),
            {"collector_version": 1, "designs": [], "skipped": []},
        )

    def test_missing_reports_gives_an_empty_summary(self):
        os.rmdir(os.path.join(self.flow, "reports"))
        self.assertEqual(self.collect()["designs"], [])

    def test_missing_flow_dir_is_an_error(self):
        with self.assertRaises(NotADirectoryError):
            collectMetadata.collect(os.path.join(self.flow, "missing"))

    def test_unreadable_reports_tree_is_an_error(self):
        os.rmdir(os.path.join(self.flow, "reports"))
        with open(os.path.join(self.flow, "reports"), "w") as f:
            f.write("not a directory")
        with self.assertRaises(OSError):
            self.collect()

    def test_metrics_are_kept_verbatim(self):
        metadata = {
            "run__flow__design": "gcd",
            "finish__timing__setup__ws": -0.1,
            "globalroute__antenna_diodes_count": 3,
            "detailedroute__route__wirelength__iter:1": 7,
            "finish__power__total__units": "W",
        }
        self.report(metadata=metadata)
        (design,) = self.collect()["designs"]
        self.assertEqual(design["platform"], "asap7")
        self.assertEqual(design["design"], "gcd")
        self.assertEqual(design["variant"], "base")
        self.assertEqual(design["metrics"], metadata)

    def test_finite_metrics_have_no_non_finite_keys(self):
        self.report(metadata={"a": 1.5})
        (design,) = self.collect()["designs"]
        self.assertEqual(design["non_finite"], [])

    def test_non_finite_values_become_null_and_are_listed(self):
        self.report(raw='{"a": NaN, "b": 2, "c": Infinity, "d": -Infinity}')
        (design,) = self.collect()["designs"]
        self.assertEqual(design["metrics"], {"a": None, "b": 2, "c": None, "d": None})
        self.assertEqual(design["non_finite"], ["a", "c", "d"])

    def test_command_line_output_is_strict_json(self):
        self.report(raw='{"a": NaN}')
        output = os.path.join(self.flow, "summary.json")
        self.assertEqual(self.run_script(output).returncode, 0)

        def refuse(constant):
            raise ValueError(constant)

        with open(output) as f:
            summary = json.load(f, parse_constant=refuse)
        self.assertEqual(summary["designs"][0]["non_finite"], ["a"])

    def test_overflowing_number_is_non_finite(self):
        self.report(raw='{"a": 1e400}')
        (design,) = self.collect()["designs"]
        self.assertEqual(design["non_finite"], ["a"])

    def test_nested_non_finite_value_skips_the_design(self):
        self.report(raw='{"a": {"b": [1, NaN]}}')
        self.report(Run("asap7", "ibex", "base"), {"a": 1})
        summary = self.collect()
        self.assertEqual([d["design"] for d in summary["designs"]], ["ibex"])
        (skipped,) = summary["skipped"]
        self.assertIn("nested under a", skipped["error"])

    def test_broken_metadata_symlink_is_skipped(self):
        path = self.report()
        os.symlink("missing.json", os.path.join(path, "metadata.json"))
        summary = self.collect()
        self.assertEqual(summary["designs"], [])
        self.assertEqual(len(summary["skipped"]), 1)

    def test_utf8_is_read_in_a_c_locale(self):
        self.report(metadata={"units": "µm"})
        self.log("2_1_floorplan.log", "[ERROR IFP-0001] 5 µm too small\n")
        output = os.path.join(self.flow, "summary.json")
        env = dict(os.environ, LC_ALL="C", PYTHONUTF8="0", PYTHONCOERCECLOCALE="0")
        result = self.run_script(output, env=env)
        self.assertEqual(result.returncode, 0, result.stderr)
        with open(output, encoding="utf-8") as f:
            (design,) = json.load(f)["designs"]
        self.assertEqual(design["metrics"], {"units": "µm"})
        self.assertEqual(
            design["logs"]["first_error"], "[ERROR IFP-0001] 5 µm too small"
        )

    def test_designs_are_in_report_path_order(self):
        self.report(Run("sky130hd", "gcd", "base"), {})
        self.report(Run("asap7", "ibex", "base"), {})
        self.report(GCD, {})
        names = [(d["platform"], d["design"]) for d in self.collect()["designs"]]
        self.assertEqual(
            names, [("asap7", "gcd"), ("asap7", "ibex"), ("sky130hd", "gcd")]
        )

    def test_every_platform_is_reported(self):
        self.report(Run("sky130hd_fakestack", "gcd", "base"), {})
        self.report(Run("src", "gcd", "base"), {})
        self.assertEqual(len(self.collect()["designs"]), 2)

    def test_run_without_metadata_has_null_metrics(self):
        self.report()
        (design,) = self.collect()["designs"]
        self.assertIsNone(design["metrics"])

    def test_directories_at_other_depths_are_ignored(self):
        os.makedirs(os.path.join(self.flow, "reports", "asap7", "ibex"))
        os.makedirs(os.path.join(self.flow, "reports", "asap7", "gcd", "base", "x"))
        names = [(d["design"], d["variant"]) for d in self.collect()["designs"]]
        self.assertEqual(names, [("gcd", "base")])

    def test_symlinked_directories_are_not_followed(self):
        target = self.report()
        os.symlink(target, os.path.join(os.path.dirname(target), "linked"))
        names = [d["variant"] for d in self.collect()["designs"]]
        self.assertEqual(names, ["base"])

    def test_unreadable_metadata_is_skipped(self):
        self.report(raw="{not json")
        self.report(Run("asap7", "ibex", "base"), {"a": 1})
        summary = self.collect()
        self.assertEqual([d["design"] for d in summary["designs"]], ["ibex"])
        (skipped,) = summary["skipped"]
        self.assertEqual(skipped["design"], "gcd")
        self.assertTrue(skipped["error"])

    def test_metadata_that_is_not_an_object_is_skipped(self):
        self.report(raw="[1, 2]")
        summary = self.collect()
        self.assertEqual(summary["designs"], [])
        self.assertEqual(len(summary["skipped"]), 1)

    def test_no_logs(self):
        self.report(metadata={})
        (design,) = self.collect()["designs"]
        self.assertEqual(
            design["logs"],
            {"last_stage": None, "first_error": None, "crashed": False},
        )

    def test_unreadable_log_dir_is_an_error(self):
        self.report()
        os.makedirs(os.path.join(self.flow, "logs", "asap7", "gcd"))
        with open(GCD.path(os.path.join(self.flow, "logs")), "w") as f:
            f.write("not a directory")
        with self.assertRaises(OSError):
            self.collect()

    def test_last_stage_and_first_error_from_the_last_stage_back(self):
        self.report()
        self.log("1_2_yosys.log", "ERROR: early\n")
        self.log("3_3_place_gp.log", "ok\n")
        self.log(
            "5_1_grt.log",
            "info\n[ERROR GRT-0116] Global routing failed.\n[ERROR GRT-0001] x\n",
        )
        self.log("notes.txt", "[ERROR GRT-0002] no\n")
        (design,) = self.collect()["designs"]
        self.assertEqual(
            design["logs"],
            {
                "last_stage": "grt",
                "first_error": "[ERROR GRT-0116] Global routing failed.",
                "crashed": False,
            },
        )

    def test_error_found_in_an_earlier_stage(self):
        self.report()
        self.log("1_2_yosys.log", "ERROR: no top module\n")
        self.log("2_1_floorplan.log", "fine\n")
        (design,) = self.collect()["designs"]
        self.assertEqual(design["logs"]["last_stage"], "floorplan")
        self.assertEqual(design["logs"]["first_error"], "ERROR: no top module")

    def test_yosys_error_line_is_reported(self):
        self.report()
        self.log("1_2_yosys.log", "ERROR: Module `foo' referenced but not found.\n")
        (design,) = self.collect()["designs"]
        self.assertEqual(design["logs"]["last_stage"], "synth")
        self.assertEqual(
            design["logs"]["first_error"],
            "ERROR: Module `foo' referenced but not found.",
        )

    def test_long_error_line_is_kept_whole(self):
        line = "[ERROR DRT-0001] " + "x" * 2000
        self.report()
        self.log("5_2_route.log", line + "\n")
        (design,) = self.collect()["designs"]
        self.assertEqual(design["logs"]["first_error"], line)

    def test_signal_in_the_last_stage_log_is_a_crash(self):
        self.report()
        self.log("4_1_cts.log", "Signal 11 received\n")
        (design,) = self.collect()["designs"]
        self.assertEqual(design["logs"]["last_stage"], "cts")
        self.assertTrue(design["logs"]["crashed"])

    def test_signal_in_an_earlier_log_is_not_a_crash(self):
        self.report()
        self.log("4_1_cts.log", "Segmentation fault\n")
        self.log("5_2_route.log", "fine\n")
        (design,) = self.collect()["designs"]
        self.assertEqual(design["logs"]["last_stage"], "route")
        self.assertFalse(design["logs"]["crashed"])

    def test_logs_follow_the_makefile_order(self):
        cases = [
            ("1_2_yosys.log", "1_synth.log"),
            ("6_1_fill.log", "6_report.log"),
            ("6_1_merge.log", "6_drc.log"),
            ("5_3_fillcell.log", "6_1_fill.log"),
        ]
        for earlier, later in cases:
            with self.subTest(later=later):
                log_dir = os.path.join(self.flow, later)
                os.makedirs(log_dir)
                for name in (later, earlier):
                    open(os.path.join(log_dir, name), "w").close()
                self.assertEqual(collectMetadata.stage_logs(log_dir), [later, earlier])

    def test_macro_merge_logs_run_between_report_and_merge(self):
        log_dir = os.path.join(self.flow, "logs")
        os.makedirs(log_dir)
        names = [
            "6_1_fill.log",
            "6_report.log",
            "6_merge_macro_a_mod.log",
            "6_merge_macro_b_mod.log",
            "6_1_merge.log",
            "6_drc.log",
        ]
        for name in reversed(names):
            open(os.path.join(log_dir, name), "w").close()
        self.assertEqual(collectMetadata.stage_logs(log_dir), names[::-1])

    def test_crash_in_the_final_merge_is_found_after_macro_merges(self):
        self.report()
        self.log("6_1_fill.log", "fine\n")
        self.log("6_report.log", "fine\n")
        self.log("6_merge_macro_mod.log", "fine\n")
        self.log("6_1_merge.log", "Segmentation fault\n")
        (design,) = self.collect()["designs"]
        self.assertEqual(design["logs"]["last_stage"], "finish")
        self.assertTrue(design["logs"]["crashed"])

    def test_crash_in_a_late_unnumbered_step_is_found(self):
        self.report()
        self.log("6_1_fill.log", "fine\n")
        self.log("6_report.log", "Signal 6 received\n")
        (design,) = self.collect()["designs"]
        self.assertEqual(design["logs"]["last_stage"], "finish")
        self.assertTrue(design["logs"]["crashed"])

    def test_formal_check_logs_run_inside_their_step(self):
        cases = {
            "cts": [
                "3_5_place_dp.log",
                "4_rsz_lec_check.log",
                "4_rsz_lec.log",
                "4_1_cts.log",
            ],
            "finish": [
                "6_1_fill.log",
                "6_final_lec_check.log",
                "6_final_lec.log",
                "6_final_sec_check.log",
                "6_final_sec.log",
                "6_report.log",
                "6_merge_macro_mod.log",
                "6_1_merge.log",
            ],
        }
        for stage, names in cases.items():
            with self.subTest(stage=stage):
                log_dir = os.path.join(self.flow, stage)
                os.makedirs(log_dir)
                for name in names:
                    open(os.path.join(log_dir, name), "w").close()
                self.assertEqual(collectMetadata.stage_logs(log_dir)[0], names[-1])
                for name in names[:-1]:
                    self.assertLess(
                        collectMetadata.log_rank(name),
                        collectMetadata.log_rank(names[-1]),
                    )

    def test_crash_after_a_formal_check_is_found(self):
        cases = [
            ("4_rsz", "4_1_cts.log"),
            ("6_final", "6_report.log"),
        ]
        for step, enclosing in cases:
            with self.subTest(enclosing=enclosing):
                run = Run("asap7", "gcd", step)
                self.report(run=run)
                self.log(step + "_lec_check.log", "fine\n", run=run)
                self.log(step + "_lec.log", "fine\n", run=run)
                self.log(enclosing, "Signal 11 received\n", run=run)
                (design,) = [
                    d for d in self.collect()["designs"] if d["variant"] == step
                ]
                self.assertTrue(design["logs"]["crashed"])

    def test_unknown_stage_log_follows_the_known_logs_of_its_step(self):
        log_dir = os.path.join(self.flow, "logs")
        os.makedirs(log_dir)
        for name in ("6_9_extra.log", "6_lvs.log", "5_2_route.log"):
            open(os.path.join(log_dir, name), "w").close()
        self.assertEqual(
            collectMetadata.stage_logs(log_dir),
            ["6_9_extra.log", "6_lvs.log", "5_2_route.log"],
        )

    def test_entries_that_are_not_files_are_ignored(self):
        self.report()
        self.log("5_2_route.log", "fine\n")
        os.makedirs(
            os.path.join(GCD.path(os.path.join(self.flow, "logs")), "6_report.log")
        )
        (design,) = self.collect()["designs"]
        self.assertEqual(design["logs"]["last_stage"], "route")

    def test_stage_names(self):
        cases = {
            "1_1_yosys_canonicalize.log": "synth",
            "2_1_floorplan.log": "floorplan",
            "3_3_place_gp.log": "place",
            "4_1_cts.log": "cts",
            "5_1_grt.log": "grt",
            "5_2_route.log": "route",
            "5_3_fillcell.log": "route",
            "6_report.log": "finish",
            "6_1_merge.log": "finish",
            "7_unknown.log": None,
            "notes.log": None,
        }
        for name, stage in cases.items():
            with self.subTest(name=name):
                self.assertEqual(collectMetadata.stage_name(name), stage)

    def test_command_line_writes_the_file(self):
        self.report(metadata={"a": 1})
        output = os.path.join(self.flow, "out", "summary.json")
        os.makedirs(os.path.dirname(output))
        result = self.run_script(output)
        self.assertEqual(result.returncode, 0, result.stderr)
        with open(output) as f:
            summary = json.load(f)
        self.assertEqual(summary["designs"][0]["metrics"], {"a": 1})
        self.assertEqual(os.listdir(os.path.dirname(output)), ["summary.json"])

    def test_a_file_named_like_the_temporary_file_is_left_alone(self):
        output = os.path.join(self.flow, "summary.json")
        with open(output + ".tmp", "w") as f:
            f.write("keep\n")
        self.assertEqual(self.run_script(output).returncode, 0)
        with open(output + ".tmp") as f:
            self.assertEqual(f.read(), "keep\n")

    def test_failure_exits_non_zero_without_output(self):
        output = os.path.join(self.flow, "missing-dir", "summary.json")
        result = self.run_script(output)
        self.assertNotEqual(result.returncode, 0)
        self.assertFalse(os.path.exists(output))

    def test_missing_flow_dir_exits_non_zero_without_output(self):
        output = os.path.join(self.flow, "summary.json")
        result = self.run_script(output, flow=os.path.join(self.flow, "missing"))
        self.assertEqual(result.returncode, 1)
        self.assertIn("is not a directory", result.stderr)
        self.assertFalse(os.path.exists(output))

    def test_failure_removes_an_earlier_output(self):
        output = os.path.join(self.flow, "summary.json")
        with open(output, "w") as f:
            f.write("{}\n")
        result = self.run_script(output, flow=os.path.join(self.flow, "missing"))
        self.assertEqual(result.returncode, 1)
        self.assertFalse(os.path.exists(output))

    def test_failed_write_leaves_no_temporary_file(self):
        self.report(metadata={"a": 1})
        output = os.path.join(self.flow, "out", "summary.json")
        os.makedirs(os.path.dirname(output))

        def partial_dump(obj, f, **kwargs):
            f.write("{")
            raise OSError("disk full")

        with mock.patch.object(collectMetadata.json, "dump", partial_dump):
            code = collectMetadata.main(["--flowDir", self.flow, "--output", output])
        self.assertEqual(code, 1)
        self.assertEqual(os.listdir(os.path.dirname(output)), [])


if __name__ == "__main__":
    unittest.main()
