#!/usr/bin/env python3
"""Tests for etc/sync-bazel-version.sh."""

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

    def test_missing_openroad_version_fails(self):
        (self.repo / "tools/OpenROAD/.bazelversion").unlink()
        for args in ([], ["--check"]):
            res = self.run_script(*args)
            self.assertEqual(res.returncode, 1)
            self.assertIn("git submodule update --init tools/OpenROAD", res.stderr)

    def test_unknown_option_fails(self):
        self.assertEqual(self.run_script("--chekc").returncode, 2)


if __name__ == "__main__":
    unittest.main()
