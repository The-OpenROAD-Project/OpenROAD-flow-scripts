#!/usr/bin/env python3
"""Tests for etc/sync-bazel-version.sh."""

import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[2] / "etc" / "sync-bazel-version.sh"
PINS = [".bazelversion", "etc/yosys/.bazelversion", "etc/new-tool/.bazelversion"]


class TestSyncBazelVersion(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.repo = Path(tmp.name)
        for pin in PINS:
            self.write(pin, "9.3.2\n")
        shutil.copy2(SCRIPT, self.repo / "etc" / SCRIPT.name)
        subprocess.run(["git", "init", "-q"], cwd=self.repo, check=True)
        subprocess.run(["git", "add", "."], cwd=self.repo, check=True)
        self.write("tools/OpenROAD/.bazelversion", "9.3.2\n")

    def track(self, name):
        self.write(name, "")
        subprocess.run(["git", "add", name], cwd=self.repo, check=True)

    def write(self, name, text):
        path = self.repo / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)

    def run_script(self, *args):
        # Run from another folder: the script finds the repository itself.
        return subprocess.run(
            ["bash", str(self.repo / "etc" / SCRIPT.name), *args],
            cwd=self.repo / "etc",
            capture_output=True,
            text=True,
            check=False,
        )

    def test_check_passes_when_all_match(self):
        res = self.run_script("--check")
        self.assertEqual(res.returncode, 0, res.stderr)

    def test_check_names_each_different_file_and_changes_nothing(self):
        self.write(PINS[0], "8.6.0\n")
        self.write(PINS[2], "8.6.0\n")
        res = self.run_script("--check")
        self.assertEqual(res.returncode, 1)
        self.assertIn(f"ERROR: {PINS[0]} has Bazel 8.6.0", res.stderr)
        self.assertIn(f"ERROR: {PINS[2]} has Bazel 8.6.0", res.stderr)
        self.assertNotIn(PINS[1], res.stderr)
        self.assertEqual((self.repo / PINS[0]).read_text(), "8.6.0\n")

    def test_sync_copies_the_openroad_version(self):
        self.write("tools/OpenROAD/.bazelversion", "10.0.0\n")
        res = self.run_script()
        self.assertEqual(res.returncode, 0, res.stderr)
        for pin in PINS:
            self.assertEqual((self.repo / pin).read_text(), "10.0.0\n")
        self.assertEqual(self.run_script("--check").returncode, 0)

    def test_missing_or_blank_openroad_version_fails_and_changes_nothing(self):
        self.write("blank", "\n")
        (self.repo / "tools/OpenROAD/.bazelversion").unlink()
        for source in ([], ["--source", str(self.repo / "blank")]):
            for args in ([], ["--check"]):
                res = self.run_script(*args, *source)
                self.assertEqual(res.returncode, 1)
                self.assertIn("found no Bazel version", res.stderr)
        self.assertEqual((self.repo / PINS[0]).read_text(), "9.3.2\n")

    def test_deleted_required_file_fails_and_is_restored(self):
        self.track("etc/yosys/MODULE.bazel")
        for pin in PINS[:2]:
            subprocess.run(["git", "rm", "-qf", pin], cwd=self.repo, check=True)
            res = self.run_script("--check")
            self.assertEqual(res.returncode, 1)
            self.assertIn(f"ERROR: {pin} has Bazel (no version)", res.stderr)
            self.assertEqual(self.run_script().returncode, 0)
            self.assertEqual((self.repo / pin).read_text(), "9.3.2\n")

    def test_missing_final_newline_is_not_a_difference(self):
        self.write(PINS[0], "9.3.2")
        self.assertEqual(self.run_script("--check").returncode, 0)

    def test_source_replaces_the_submodule_file(self):
        (self.repo / "tools/OpenROAD/.bazelversion").unlink()
        source = self.repo / "downloaded"
        source.write_text("9.3.2\n")
        res = self.run_script("--check", "--source", str(source))
        self.assertEqual(res.returncode, 0, res.stderr)
        source.write_text("10.0.0\n")
        res = self.run_script("--check", "--source", str(source))
        self.assertEqual(res.returncode, 1)

    def test_exported_cdpath_is_ignored(self):
        with tempfile.TemporaryDirectory() as other:
            (Path(other) / "etc").mkdir()
            for cdpath in (".", other):
                res = subprocess.run(
                    ["bash", f"etc/{SCRIPT.name}", "--check"],
                    cwd=self.repo,
                    env={**os.environ, "CDPATH": cdpath},
                    capture_output=True,
                    text=True,
                    check=False,
                )
                self.assertEqual(res.returncode, 0, res.stderr)

    def test_bad_arguments_fail(self):
        for args in (["--chekc"], ["--check", "extra"], ["", "--check"], ["--source"]):
            self.assertEqual(self.run_script(*args).returncode, 2, args)


if __name__ == "__main__":
    unittest.main()
