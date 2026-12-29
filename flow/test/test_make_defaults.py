#!/usr/bin/env python3
"""The Makefile reads every variable's default from variables.yaml through
flow/scripts/defaults.py, run with PYTHON_EXE.

When defaults.py fails, as it does under a Python without PyYAML, make
stops with an error. It never goes on without the defaults: a step or a
`make vars` file would miss every variable that has one, and the stage
scripts read those variables without an existence check.

PyYAML is made missing by a planted yaml module that fails to import, in
front of the Python that runs this test. Nothing is built.
"""

import os
import subprocess
import sys
import tempfile
import unittest

FLOW_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
DESIGN_CONFIG = "designs/nangate45/gcd/config.mk"


class TestMakeDefaults(unittest.TestCase):
    def setUp(self):
        tmp_dir = tempfile.TemporaryDirectory()
        self.addCleanup(tmp_dir.cleanup)
        self.tmp = tmp_dir.name
        self.work_home = os.path.join(self.tmp, "work")
        self.env = dict(os.environ)
        for name in ("PYTHON_EXE", "MAKEFLAGS", "SEC_CHECK", "PYTHONPATH"):
            self.env.pop(name, None)

        no_yaml = os.path.join(self.tmp, "no_yaml")
        os.makedirs(no_yaml)
        with open(os.path.join(no_yaml, "yaml.py"), "w") as f:
            f.write("raise ModuleNotFoundError(\"No module named 'yaml'\")\n")
        self.python_without_yaml = os.path.join(self.tmp, "python-without-yaml")
        with open(self.python_without_yaml, "w") as f:
            f.write(f'#!/bin/sh\nPYTHONPATH="{no_yaml}" exec "{sys.executable}" "$@"\n')
        os.chmod(self.python_without_yaml, 0o755)

    def make(self, python_exe, *targets):
        return subprocess.run(
            [
                "make",
                "--no-print-directory",
                f"DESIGN_CONFIG={DESIGN_CONFIG}",
                f"WORK_HOME={self.work_home}",
                f"PYTHON_EXE={python_exe}",
                *targets,
            ],
            cwd=FLOW_DIR,
            env=self.env,
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
        )

    def test_defaults_reach_make(self):
        result = self.make(sys.executable, "KEPLER_FORMAL_EXE=", "print-SEC_CHECK")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("SEC_CHECK: 0", result.stdout.splitlines())

    def test_failed_defaults_stop_make(self):
        result = self.make(self.python_without_yaml, "print-SEC_CHECK")
        self.assertNotEqual(result.returncode, 0, result.stdout)
        self.assertIn("defaults.py failed", result.stderr)
        self.assertNotIn("SEC_CHECK:", result.stdout)

    def test_failed_defaults_write_no_vars(self):
        result = self.make(self.python_without_yaml, "vars")
        self.assertNotEqual(result.returncode, 0, result.stdout)
        self.assertIn("defaults.py failed", result.stderr)
        written = [
            os.path.join(root, name)
            for root, _, names in os.walk(self.work_home)
            for name in names
        ]
        self.assertEqual(written, [])


if __name__ == "__main__":
    unittest.main()
