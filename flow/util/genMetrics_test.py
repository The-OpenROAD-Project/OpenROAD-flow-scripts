#!/usr/bin/env python3

import contextlib
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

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

    # Every non-commented `$(call do-step,<stem>,...)` writes
    # $(LOG_DIR)/<stem>.log via flow.sh. `1_3_floorplan_to_place` is a
    # standalone shortcut target, not part of `all`.
    stems = set(re.findall(r"^[^#\n]*\$\(call do-step,([^,\s]+),", text, re.MULTILINE))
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
        recipe_logs = re.findall(
            r"^\t[^#\n]*\$\(LOG_DIR\)/([A-Za-z0-9_]+\.log)",
            match.group(0),
            re.MULTILINE,
        )
        if not recipe_logs:
            raise AssertionError(f"No $(LOG_DIR)/*.log in {target} recipe")
        logs.update(recipe_logs)

    return logs


class StageLogExtractionTests(unittest.TestCase):
    """Verifies genMetrics.STAGE_LOG_FILES stays in sync with flow/Makefile
    and extracts runtime metrics from the Makefile's stage log filenames."""

    def test_stage_log_files_match_makefile(self):
        makefile_path = os.path.join(
            os.path.dirname(os.path.realpath(__file__)), "..", "Makefile"
        )
        if not os.path.isfile(makefile_path):
            self.skipTest("flow/Makefile not present in test environment")

        makefile_logs = _makefile_stage_logs(makefile_path)
        self.assertEqual(
            {name for _, name in genMetrics.STAGE_LOG_FILES},
            makefile_logs,
        )
        prefixes = [prefix for prefix, _ in genMetrics.STAGE_LOG_FILES]
        self.assertEqual(len(prefixes), len(set(prefixes)))

    def test_extracts_detailedroute_stage_log(self):
        with tempfile.TemporaryDirectory() as tmp:
            logs_dir = os.path.join(tmp, "logs")
            reports_dir = os.path.join(tmp, "reports")
            results_dir = os.path.join(tmp, "results")
            os.makedirs(logs_dir)
            os.makedirs(reports_dir)
            os.makedirs(results_dir)
            with open(os.path.join(results_dir, "2_floorplan.sdc"), "w") as f:
                f.write("create_clock -name clk -period 10.0\n")
            with open(os.path.join(logs_dir, "5_2_route.log"), "w") as f:
                f.write(
                    "Elapsed time: 1:23.45[h:]min:sec. "
                    "CPU time: user 80.50 sys 1.25 (98%). "
                    "Peak memory: 512000KB.\n"
                )

            output_path = os.path.join(reports_dir, "metadata.json")
            with (
                mock.patch.dict(os.environ),
                mock.patch.object(
                    genMetrics, "check_output", return_value=b"v2.0 0123456789\n"
                ),
                contextlib.redirect_stdout(io.StringIO()),
            ):
                os.environ.pop("PLATFORM_DIR", None)
                genMetrics.extract_metrics(
                    tmp,
                    "nangate45",
                    "gcd",
                    "base",
                    output_path,
                    False,
                    logs_dir,
                    reports_dir,
                    results_dir,
                )

            with open(output_path) as f:
                metrics = json.load(f)

        self.assertEqual(metrics.get("detailedroute__runtime__total"), "1:23.45")
        self.assertAlmostEqual(metrics["detailedroute__elapsed_seconds"], 83.45)
        self.assertAlmostEqual(metrics["detailedroute__cpu__total"], 80.5)
        self.assertAlmostEqual(metrics["detailedroute__mem__peak"], 512000.0)
        self.assertAlmostEqual(metrics["total_elapsed_seconds"], 83.45)


if __name__ == "__main__":
    unittest.main()
