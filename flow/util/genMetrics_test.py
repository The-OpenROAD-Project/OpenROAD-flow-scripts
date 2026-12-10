#!/usr/bin/env python3

import contextlib
import io
import json
import os
import re
import shutil
import stat
import subprocess
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.realpath(__file__)))

import genMetrics


class OpenroadBinaryTests(unittest.TestCase):
    """The version is asked of the binary, not of a wrapper in front of
    it: gdb's banner is not a version, and perf record would overwrite
    perf.data with a profile of the query."""

    def binary(self, openroad_exe):
        saved = os.environ.get("OPENROAD_EXE")
        try:
            if openroad_exe is None:
                os.environ.pop("OPENROAD_EXE", None)
            else:
                os.environ["OPENROAD_EXE"] = openroad_exe
            return genMetrics.openroad_binary()
        finally:
            if saved is None:
                os.environ.pop("OPENROAD_EXE", None)
            else:
                os.environ["OPENROAD_EXE"] = saved

    def test_a_path_is_the_binary(self):
        self.assertEqual(self.binary("/opt/or/bin/openroad"), "/opt/or/bin/openroad")

    def test_unset_is_openroad_on_path(self):
        self.assertEqual(self.binary(None), "openroad")

    def test_the_binary_is_the_last_word_after_a_wrapper(self):
        for wrapped in (
            "valgrind /opt/or/bin/openroad",
            "perf record -g -- /opt/or/bin/openroad",
            "gdb -batch -ex run -ex 'thread apply all bt' --args /opt/or/bin/openroad",
        ):
            with self.subTest(wrapped):
                self.assertEqual(self.binary(wrapped), "/opt/or/bin/openroad")


class GitHeadCommitTests(unittest.TestCase):
    """Tests git_head_commit()'s fallback behavior so commit metadata
    extraction degrades gracefully instead of raising."""

    def test_returns_descriptive_string_when_git_not_on_path(self):
        """Nix builds and hermetic Bazel sandboxes can lack git; the
        helper must report that distinctly rather than masquerading as
        'not a git repo'."""
        self.assertEqual(genMetrics.git_head_commit(None, "/tmp"), "git not on PATH")

    def test_returns_na_when_folder_is_not_a_directory(self):
        """An unset/misconfigured PLATFORM_DIR must not let subprocess
        raise FileNotFoundError on cwd."""
        self.assertEqual(
            genMetrics.git_head_commit("/usr/bin/git", "/no/such/directory/orfs-test"),
            "N/A",
        )


class ShutilWhichGitConsistencyTests(unittest.TestCase):
    """Cross-checks shutil.which("git") against actually invoking git, so
    we catch any environment (e.g. a stripped Nix sandbox) where the two
    disagree and the PATH probe would give the wrong answer."""

    def test_which_matches_git_version(self):
        which_result = shutil.which("git")
        try:
            output = subprocess.check_output(
                ["git", "--version"], stderr=subprocess.STDOUT, text=True
            )
        except FileNotFoundError:
            self.assertIsNone(
                which_result,
                "shutil.which found git but invoking it raised FileNotFoundError",
            )
            return

        self.assertIsNotNone(
            which_result,
            "git --version succeeded but shutil.which returned None",
        )
        self.assertTrue(output.startswith("git version "), output)


class ShutilWhichMissingCommandTests(unittest.TestCase):
    """Validates shutil.which() returns None for a non-existent command.
    This is the primitive git_head_commit() relies on at the call site;
    if it ever returned a bogus path (in Nix, in a Bazel sandbox,
    anywhere) the missing-git branch would never fire."""

    BOGUS_CMD = "orfs-genmetrics-no-such-command-xyzzy"

    def test_which_returns_none_for_missing_command(self):
        self.assertIsNone(shutil.which(self.BOGUS_CMD))

    def test_invoking_missing_command_raises_file_not_found(self):
        with self.assertRaises(FileNotFoundError):
            subprocess.check_call([self.BOGUS_CMD])


def _makefile_stage_logs(makefile_path):
    """Parse flow/Makefile for every stage log file produced by `make all`."""
    with open(makefile_path) as f:
        text = f.read()

    # Every `$(call do-step,<stem>,...)` writes $(LOG_DIR)/<stem>.log via flow.sh.
    # `1_3_floorplan_to_place` is a standalone shortcut target, not part of `all`.
    stems = set(re.findall(r"\$\(call do-step,([^,\s]+),", text))
    stems.discard("1_3_floorplan_to_place")
    logs = {f"{stem}.log" for stem in stems}

    # The three non-`do-step` recipes executed by `make all`.
    for target in ("do-yosys-canonicalize", "do-yosys", "do-gds-merged"):
        match = re.search(
            rf"^{re.escape(target)}:.*?\n(?:\t.*\n)+",
            text,
            re.MULTILINE,
        )
        if match is None:
            raise AssertionError(f"Target {target} not found in {makefile_path}")
        recipe_logs = re.findall(r"\$\(LOG_DIR\)/([A-Za-z0-9_]+\.log)", match.group(0))
        if not recipe_logs:
            raise AssertionError(f"No $(LOG_DIR)/*.log in {target} recipe")
        logs.update(recipe_logs)

    return logs


class StageLogExtractionTests(unittest.TestCase):
    """Verifies genMetrics.extract_metrics() picks up every stage log file
    that flow/Makefile writes, keeps metric key prefixes stable, and does
    not emit duplicate-tag overwrites."""

    YOSYS_STAGES = (
        ("synth_canonicalize", "1_1_yosys_canonicalize.log"),
        ("synth", "1_2_yosys.log"),
        ("synth_odb", "1_synth.log"),
        ("floorplan", "2_1_floorplan.log"),
        ("floorplan_macro", "2_2_floorplan_macro.log"),
        ("floorplan_tap", "2_3_floorplan_tapcell.log"),
        ("floorplan_pdn", "2_4_floorplan_pdn.log"),
        ("globalplace_skip_io", "3_1_place_gp_skip_io.log"),
        ("globalplace_io", "3_2_place_iop.log"),
        ("globalplace", "3_3_place_gp.log"),
        ("placeopt", "3_4_place_resized.log"),
        ("detailedplace", "3_5_place_dp.log"),
        ("cts", "4_1_cts.log"),
        ("globalroute", "5_1_grt.log"),
        ("detailedroute", "5_2_route.log"),
        ("fillcell", "5_3_fillcell.log"),
        ("finish_fill", "6_1_fill.log"),
        ("finish", "6_report.log"),
        ("finish_merge", "6_1_merge.log"),
    )

    def setUp(self):
        self.tmp_dir = tempfile.TemporaryDirectory()
        self.logs_dir = os.path.join(self.tmp_dir.name, "logs")
        self.reports_dir = os.path.join(self.tmp_dir.name, "reports")
        self.results_dir = os.path.join(self.tmp_dir.name, "results")
        os.makedirs(self.logs_dir)
        os.makedirs(self.reports_dir)
        os.makedirs(self.results_dir)
        with open(os.path.join(self.results_dir, "2_floorplan.sdc"), "w") as f:
            f.write("create_clock -name clk -period 10.0\n")

        self.stub_openroad = os.path.join(self.tmp_dir.name, "openroad")
        with open(self.stub_openroad, "w") as f:
            f.write('#!/bin/sh\necho "v2.0 0123456789"\n')
        os.chmod(self.stub_openroad, os.stat(self.stub_openroad).st_mode | stat.S_IXUSR)

        self._saved_openroad = os.environ.get("OPENROAD_EXE")
        self._saved_platform_dir = os.environ.get("PLATFORM_DIR")
        os.environ["OPENROAD_EXE"] = self.stub_openroad
        os.environ.pop("PLATFORM_DIR", None)

    def tearDown(self):
        if self._saved_openroad is None:
            os.environ.pop("OPENROAD_EXE", None)
        else:
            os.environ["OPENROAD_EXE"] = self._saved_openroad
        if self._saved_platform_dir is None:
            os.environ.pop("PLATFORM_DIR", None)
        else:
            os.environ["PLATFORM_DIR"] = self._saved_platform_dir
        self.tmp_dir.cleanup()

    def _write_stage_log(self, filename, seconds, cpu, mem_kb, extra=""):
        mins, secs = divmod(seconds, 60)
        line = (
            f"Elapsed time: {int(mins)}:{secs:05.2f}[h:]min:sec. "
            f"CPU time: user {cpu:.2f} sys 0.10 (100%). "
            f"Peak memory: {mem_kb}KB.\n"
        )
        with open(os.path.join(self.logs_dir, filename), "w") as f:
            if extra:
                f.write(extra)
            f.write(line)

    def _run_extract(self):
        output_path = os.path.join(self.reports_dir, "metadata.json")
        stdout = io.StringIO()
        with contextlib.redirect_stdout(stdout):
            genMetrics.extract_metrics(
                self.tmp_dir.name,
                "nangate45",
                "gcd",
                "base",
                output_path,
                False,
                self.logs_dir,
                self.reports_dir,
                self.results_dir,
            )
        with open(output_path) as f:
            return json.load(f), stdout.getvalue()

    def test_extracts_all_makefile_stage_logs_without_overwrites(self):
        expected_total = 0.0
        expected_by_prefix = {}
        for idx, (prefix, log_name) in enumerate(self.YOSYS_STAGES, start=1):
            seconds = float(idx) + 0.25
            cpu = float(idx) * 1.5
            mem_kb = 100000 + idx * 1000
            extra = (
                "[INFO FLW-0001] Clock clk slack 0.50\n"
                if log_name == "5_1_grt.log"
                else ""
            )
            self._write_stage_log(log_name, seconds, cpu, mem_kb, extra=extra)
            expected_total += seconds
            expected_by_prefix[prefix] = (seconds, cpu, float(mem_kb))

        metrics, stdout = self._run_extract()

        for prefix, (seconds, cpu, mem_kb) in expected_by_prefix.items():
            with self.subTest(prefix=prefix):
                self.assertIn(f"{prefix}__runtime__total", metrics)
                self.assertAlmostEqual(metrics[f"{prefix}__elapsed_seconds"], seconds)
                self.assertAlmostEqual(metrics[f"{prefix}__cpu__total"], cpu)
                self.assertAlmostEqual(metrics[f"{prefix}__mem__peak"], mem_kb)

        self.assertAlmostEqual(metrics["total_elapsed_seconds"], expected_total)
        self.assertNotIn("[WARN] Overwriting Tag", stdout)

    def test_synth_use_syn_maps_1_synth_log_to_synth(self):
        self._write_stage_log("1_synth.log", 12.5, 24.0, 250000)
        self._write_stage_log("2_1_floorplan.log", 3.5, 3.0, 150000)

        metrics, stdout = self._run_extract()

        self.assertNotIn("[WARN] Overwriting Tag", stdout)
        self.assertAlmostEqual(metrics["synth__elapsed_seconds"], 12.5)
        self.assertAlmostEqual(metrics["synth__cpu__total"], 24.0)
        self.assertAlmostEqual(metrics["synth__mem__peak"], 250000.0)
        self.assertNotIn("synth_odb__runtime__total", metrics)
        self.assertNotIn("synth_canonicalize__runtime__total", metrics)
        self.assertAlmostEqual(metrics["total_elapsed_seconds"], 16.0)

    def test_stage_log_files_match_makefile(self):
        makefile_path = os.path.join(
            os.path.dirname(os.path.realpath(__file__)), "..", "Makefile"
        )
        if not os.path.isfile(makefile_path):
            self.skipTest("flow/Makefile not present in test environment")

        makefile_logs = _makefile_stage_logs(makefile_path)
        expected_mems = {}
        for idx, log_name in enumerate(sorted(makefile_logs), start=1):
            mem_kb = 200000 + idx * 100
            extra = (
                "[INFO FLW-0001] Clock clk slack 0.50\n"
                if log_name == "5_1_grt.log"
                else ""
            )
            self._write_stage_log(log_name, float(idx), float(idx), mem_kb, extra=extra)
            expected_mems[log_name] = float(mem_kb)

        metrics, stdout = self._run_extract()

        extracted_mems = {
            value for key, value in metrics.items() if key.endswith("__mem__peak")
        }
        missing_logs = sorted(
            log_name
            for log_name, mem_kb in expected_mems.items()
            if mem_kb not in extracted_mems
        )
        self.assertEqual(missing_logs, [])
        self.assertEqual(extracted_mems, set(expected_mems.values()))
        self.assertNotIn("[WARN] Overwriting Tag", stdout)

        self.assertEqual(
            {name for _, name in genMetrics.STAGE_LOG_FILES},
            makefile_logs,
        )
        prefixes = [prefix for prefix, _ in genMetrics.STAGE_LOG_FILES]
        self.assertEqual(len(prefixes), len(set(prefixes)))


if __name__ == "__main__":
    unittest.main()
