#!/usr/bin/env python3
"""The Makefile includes DESIGN_CONFIG. When that file does not exist,
make stops with an error that names DESIGN_CONFIG, the path, and the
directory make runs in.

Without this check, GNU Make skips the missing include and stops later in
variables.mk with "PLATFORM variable not set", which hides the real cause.
Nothing is built.
"""

import os
import subprocess
import tempfile
import unittest

FLOW_DIR = os.path.realpath(
    os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
)


class TestMakeDesignConfig(unittest.TestCase):
    def setUp(self):
        tmp_dir = tempfile.TemporaryDirectory()
        self.addCleanup(tmp_dir.cleanup)
        self.work_home = os.path.join(tmp_dir.name, "work")
        self.env = dict(os.environ)
        for name in ("MAKEFLAGS", "DESIGN_CONFIG", "PLATFORM", "DESIGN_NAME"):
            self.env.pop(name, None)

    def make(self, design_config):
        return subprocess.run(
            [
                "make",
                "--no-print-directory",
                f"DESIGN_CONFIG={design_config}",
                f"WORK_HOME={self.work_home}",
                "print-DESIGN_NAME",
            ],
            cwd=FLOW_DIR,
            env=self.env,
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
        )

    def test_missing_design_config_names_the_file(self):
        missing = "./designs/nangate45/no-such-design/config.mk"
        result = self.make(missing)
        self.assertNotEqual(result.returncode, 0, result.stdout)
        self.assertIn(f"DESIGN_CONFIG file not found: {missing}", result.stderr)
        self.assertIn(FLOW_DIR, result.stderr)
        self.assertNotIn("PLATFORM variable not set", result.stderr)
        self.assertFalse(os.path.exists(self.work_home))

    def test_existing_design_config_is_read(self):
        result = self.make("./designs/nangate45/gcd/config.mk")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("DESIGN_NAME: gcd", result.stdout)


if __name__ == "__main__":
    unittest.main()
