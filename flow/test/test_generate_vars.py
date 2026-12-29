#!/usr/bin/env python3
"""`make vars` and `make <step>_issue` write the flow's variables as vars
files that bash, Tcl and gdb source: generate_vars.py.

The tests call write_vars() with ISSUE_VARIABLES as the flow's Makefile
exports it, one NAME=value per line, and read the files it writes in a
temporary directory. Nothing needs to be installed.
"""

import os
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

UTILS_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "util")
GENERATE_VARS = os.path.join(UTILS_DIR, "generate_vars.py")

sys.path.insert(0, UTILS_DIR)
import generate_vars  # noqa: E402


class VarsTestCase(unittest.TestCase):
    """A flow directory, <tmp>/orfs/flow, and the vars files written
    from it."""

    def setUp(self):
        tmp_dir = tempfile.TemporaryDirectory()
        self.addCleanup(tmp_dir.cleanup)
        self.tmp = os.path.realpath(tmp_dir.name)
        self.orfs = os.path.join(self.tmp, "orfs")
        self.flow = os.path.join(self.orfs, "flow")
        os.makedirs(self.flow)
        self.basename = os.path.join(self.tmp, "vars")

    def env(self, issue_variables, **extra):
        return dict(extra, FLOW_HOME=self.flow, ISSUE_VARIABLES=issue_variables)

    def generate(self, issue_variables, **extra):
        """Writes the vars files and returns their lines by extension."""
        generate_vars.write_vars(self.basename, self.env(issue_variables, **extra))
        return self.read()

    def read(self):
        lines = {}
        for ext in ["sh", "tcl", "gdb"]:
            with open(f"{self.basename}.{ext}") as f:
                lines[ext] = f.read().splitlines()
        return lines


class TestVarsFiles(VarsTestCase):
    def test_each_variable_in_each_file(self):
        lines = self.generate("PLATFORM=nangate45\n DESIGN_NAME=gcd\n")
        self.assertIn('export PLATFORM="nangate45"', lines["sh"])
        self.assertIn('set env(PLATFORM) "nangate45"', lines["tcl"])
        self.assertIn("set env PLATFORM nangate45", lines["gdb"])
        self.assertIn('export DESIGN_NAME="gcd"', lines["sh"])

    def test_variables_in_make_order(self):
        lines = self.generate("B=1\nA=2\n")
        self.assertLess(
            lines["sh"].index('export B="1"'), lines["sh"].index('export A="2"')
        )

    def test_shell_file_sets_flow_home_first(self):
        self.assertEqual(
            self.generate("")["sh"][0], "export FLOW_HOME=${FLOW_HOME:-$(pwd)}"
        )

    def test_flow_home_and_issue_variables_are_required(self):
        with self.assertRaises(KeyError):
            generate_vars.write_vars(self.basename, {"ISSUE_VARIABLES": ""})
        with self.assertRaises(KeyError):
            generate_vars.write_vars(self.basename, {"FLOW_HOME": self.flow})

    def test_work_home_resolved_from_the_working_directory(self):
        with mock.patch.object(
            generate_vars.os.path, "realpath", side_effect=lambda p: p
        ) as realpath:
            generate_vars.write_vars(self.basename, self.env("A=1", WORK_HOME="w"))
        self.assertIn(mock.call("w"), realpath.call_args_list)
        self.assertIn(mock.call(self.flow), realpath.call_args_list)

    def test_run_cmd_default(self):
        lines = self.generate(
            f"SCRIPTS_DIR={self.flow}/scripts\nRUN_CMD=/host/run_cmd\n"
        )
        for ext in ["sh", "tcl", "gdb"]:
            self.assertNotIn("/host/run_cmd", "\n".join(lines[ext]), ext)
        self.assertLess(
            lines["sh"].index('export SCRIPTS_DIR="./scripts"'),
            lines["sh"].index(generate_vars.SH_FOOTER.strip()),
        )
        self.assertLess(
            lines["tcl"].index('set env(SCRIPTS_DIR) "./scripts"'),
            lines["tcl"].index(generate_vars.TCL_FOOTER.strip()),
        )

        env = dict(os.environ)
        env.pop("RUN_CMD", None)
        env.pop("PYTHON_EXE", None)
        cmd = [
            "bash",
            "-c",
            'source "$1" && printf "%s" "$RUN_CMD"',
            "_",
            f"{self.basename}.sh",
        ]
        result = subprocess.run(
            cmd,
            env=env,
            cwd=self.flow,
            capture_output=True,
            text=True,
            check=True,
        )
        self.assertEqual(result.stdout, "python3 ./scripts/run_command.py")

        env["RUN_CMD"] = "/custom/run_cmd"
        result = subprocess.run(
            cmd,
            env=env,
            cwd=self.flow,
            capture_output=True,
            text=True,
            check=True,
        )
        self.assertEqual(result.stdout, "/custom/run_cmd")


class TestLeftOut(VarsTestCase):
    """The vars hold the flow's and the design's variables, not make's own
    or the machine's, which mean nothing elsewhere: make's step and copy
    macros (#1240, #1231) and its other internals, commands, executables,
    the shell and search paths (#1303), names that are not shell names
    (#1303, #1331), FLOW_HOME, which the shell file sets once from where
    it is sourced (#1380), the newline macro (#1386), and CURDIR and the
    GUI switches (#1410). Variables named *_DIR stay (#1331)."""

    LEFT_OUT = [
        "do-step",
        "do-copy",
        "get_variables",
        "UNSET_VARIABLES_NAMES",
        "MAKE",
        "MAKEFLAGS",
        "MAKEFILE_LIST",
        "OPENROAD_EXE",
        "YOSYS_EXE",
        "KEPLER_FORMAL_EXE",
        "OPENROAD_CMD",
        "RUN_CMD",
        "TIME_CMD",
        "SHELL",
        "HOME",
        "PWD",
        "LD_LIBRARY_PATH",
        "PATH",
        "NPROC",
        "NUM_CORES",
        "FLOW_HOME",
        "\\n",
        "CURDIR",
        "OPEN_GUI",
        "OPEN_GUI_SHORTCUT",
        "COMMAND_LINE_ARGS",
        "a.b",
        "1ST",
    ]

    def test_left_out(self):
        lines = self.generate("".join(f"{name}=x\n" for name in self.LEFT_OUT))
        for ext, header, footer in [("sh", 2, 1), ("tcl", 1, 1), ("gdb", 0, 0)]:
            end = len(lines[ext]) - footer
            self.assertEqual(lines[ext][header:end], [], ext)

    def test_dir_variables_stay(self):
        lines = self.generate("RESULTS_DIR=results\n")
        self.assertIn('export RESULTS_DIR="results"', lines["sh"])

    def test_flow_home_set_once(self):
        sh = self.generate(f"FLOW_HOME={self.flow}\n")["sh"]
        self.assertEqual([l for l in sh if "FLOW_HOME=" in l], [sh[0]])


class TestValues(VarsTestCase):
    """A value is written as make holds it: an empty one too, which make
    spells '' (#1336), one with '=' in it (#3292), and a list such as
    GND_NETS_VOLTAGES, a single quoted value in every file (#2673). The
    blanks make's foreach puts around each line are not part of it."""

    def test_empty_value(self):
        lines = self.generate("EMPTY=''\n BLANK= \n")
        for name in ["EMPTY", "BLANK"]:
            self.assertIn(f'export {name}=""', lines["sh"])
            self.assertIn(f'set env({name}) ""', lines["tcl"])
            self.assertIn(f"set env {name} ", lines["gdb"])

    def test_value_with_equals(self):
        lines = self.generate("SYNTH_ARGS=-flatten -abc9=1\n")
        self.assertIn('export SYNTH_ARGS="-flatten -abc9=1"', lines["sh"])

    def test_list_value(self):
        lines = self.generate("GND_NETS_VOLTAGES=VSS 0.0\n")
        self.assertIn('export GND_NETS_VOLTAGES="VSS 0.0"', lines["sh"])
        self.assertIn('set env(GND_NETS_VOLTAGES) "VSS 0.0"', lines["tcl"])
        self.assertIn("set env GND_NETS_VOLTAGES VSS 0.0", lines["gdb"])


class TestFlowHome(VarsTestCase):
    """The vars spell the flow's paths through FLOW_HOME, so that they
    work wherever the flow is: a path under FLOW_HOME and one under the
    ORFS root above it (#1331), wherever in the value it is (#1976), and
    each one of several (#2673). Tcl and gdb read FLOW_HOME from the
    environment (#1386). SCRIPTS_DIR is the scripts next to the vars
    files, which an issue archive carries (#2012)."""

    def test_flow_and_orfs_paths(self):
        lines = self.generate(
            f"VERILOG_FILES={self.flow}/designs/a.v {self.orfs}/tools/b.v\n"
            f"SYNTH_ARGS=-I{self.flow}/include\n"
        )
        self.assertIn(
            'export VERILOG_FILES="${FLOW_HOME}/designs/a.v ${FLOW_HOME}/../tools/b.v"',
            lines["sh"],
        )
        self.assertIn('export SYNTH_ARGS="-I${FLOW_HOME}/include"', lines["sh"])

    def test_tcl_and_gdb_read_flow_home_from_the_environment(self):
        lines = self.generate(f"LIBS={self.flow}/a.lib {self.flow}/b.lib\n")
        self.assertIn(
            'set env(LIBS) "$::env(FLOW_HOME)/a.lib $::env(FLOW_HOME)/b.lib"',
            lines["tcl"],
        )
        self.assertIn(
            'set env LIBS getenv("FLOW_HOME")/a.lib getenv("FLOW_HOME")/b.lib',
            lines["gdb"],
        )

    def test_scripts_dir_next_to_the_vars(self):
        lines = self.generate(f"SCRIPTS_DIR={self.flow}/scripts\n")
        self.assertIn('export SCRIPTS_DIR="./scripts"', lines["sh"])
        self.assertIn('set env(SCRIPTS_DIR) "./scripts"', lines["tcl"])


class TestWrittenAfresh(VarsTestCase):
    """`make vars` run again writes the files afresh: the .gdb file held
    every earlier run's variables too, and gdb set each one again from
    the oldest value to the newest."""

    def test_written_afresh(self):
        self.generate("A=old\n")
        lines = self.generate("A=new\n")
        for ext, line in [
            ("sh", 'export A="new"'),
            ("tcl", 'set env(A) "new"'),
            ("gdb", "set env A new"),
        ]:
            self.assertEqual(
                [l for l in lines[ext] if "A" in l and "PYTHON" not in l],
                [line],
                ext,
            )


class TestCommandLine(VarsTestCase):
    """The flow's Makefile runs it as `generate_vars.py <basename>` with
    the variables in its environment."""

    def run_script(self, *args, **env):
        return subprocess.run(
            [sys.executable, GENERATE_VARS] + list(args),
            env=dict(os.environ, **env),
            cwd=self.flow,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            universal_newlines=True,
        )

    def test_writes_the_files_from_the_environment(self):
        result = self.run_script(
            self.basename, FLOW_HOME=self.flow, ISSUE_VARIABLES="A=1\n"
        )
        self.assertEqual(result.returncode, 0, result.stdout)
        self.assertIn('export A="1"', self.read()["sh"])

    def test_usage(self):
        result = self.run_script()
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("usage", result.stdout)


if __name__ == "__main__":
    unittest.main()
