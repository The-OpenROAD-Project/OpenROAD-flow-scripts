#!/usr/bin/env python3
"""OPENROAD_EXE is a command, not only a path: a wrapper such as a debugger
or a profiler goes in front of the binary in it, as in
`make OPENROAD_EXE="gdb --args openroad" ...`.

The wrapped command passes the flow's check, and every rule runs it as
given: at the top level, through a sub-make, and in the generated
open_/gui_/web_ rules. The wrapper runs once per call, never twice.
GDB and VALGRIND are not switches: a debugger goes in OPENROAD_EXE.

The tools are stubbed: `openroad` and the wrapper only log their argv, so
make runs in well under a second and needs nothing installed.
"""

import os
import subprocess
import sys
import tempfile
import unittest

FLOW_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
DESIGN_CONFIG = "designs/nangate45/gcd/config.mk"


class TestOpenroadExe(unittest.TestCase):
    def setUp(self):
        self.tmp_dir = tempfile.TemporaryDirectory()
        tmp = self.tmp_dir.name
        self.log = os.path.join(tmp, "argv.log")
        self.openroad = self.script("openroad", 'echo "openroad $*" >> "$ARGV_LOG"\n')
        self.wrapper = self.script(
            "wrapper", 'echo "wrapper $1" >> "$ARGV_LOG"\nexec "$@"\n'
        )
        self.work_home = os.path.join(tmp, "work")
        self.env = dict(os.environ, ARGV_LOG=self.log)
        for name in ("OPENROAD_EXE", "YOSYS_EXE", "GDB", "VALGRIND", "MAKEFLAGS"):
            self.env.pop(name, None)

    def tearDown(self):
        self.tmp_dir.cleanup()

    def script(self, name, body):
        path = os.path.join(self.tmp_dir.name, name)
        with open(path, "w") as f:
            f.write("#!/usr/bin/env bash\n" + body)
        os.chmod(path, 0o755)
        return path

    def make(self, target, *args, env=None):
        if os.path.exists(self.log):
            os.remove(self.log)
        result = subprocess.run(
            [
                "./make",
                "--no-print-directory",
                f"DESIGN_CONFIG={DESIGN_CONFIG}",
                f"WORK_HOME={self.work_home}",
                "FLOW_VARIANT=openroad_exe",
                *args,
                target,
            ],
            cwd=FLOW_DIR,
            env=dict(self.env, **(env or {})),
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
        )
        calls = []
        if os.path.exists(self.log):
            with open(self.log) as f:
                calls = f.read().splitlines()
        return result, calls

    def wrapped(self):
        return f"{self.wrapper} {self.openroad}"

    def assert_wrapped_once(self, result, calls):
        output = result.stdout + result.stderr
        self.assertEqual(result.returncode, 0, output)
        self.assertNotIn("binary operator expected", output)
        # the wrapper ran once, on the binary, and the binary ran once
        self.assertEqual(len(calls), 2, calls)
        self.assertEqual(calls[0], f"wrapper {self.openroad}")
        self.assertTrue(calls[1].startswith("openroad "), calls)
        return calls[1]

    def test_wrapped_command_passes_the_check(self):
        for how in ("command line", "environment"):
            with self.subTest(how):
                if how == "command line":
                    result, _ = self.make(
                        "check-openroad", f"OPENROAD_EXE={self.wrapped()}"
                    )
                else:
                    result, _ = self.make(
                        "check-openroad", env={"OPENROAD_EXE": self.wrapped()}
                    )
                self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_missing_program_fails_the_check(self):
        missing = os.path.join(self.tmp_dir.name, "no-such-wrapper")
        result, _ = self.make(
            "check-openroad", f"OPENROAD_EXE={missing} {self.openroad}"
        )
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("not found or not executable", result.stdout)

    def test_wrapped_yosys_passes_the_check(self):
        yosys = self.script("yosys", "true\n")
        result, _ = self.make("check-yosys", f"YOSYS_EXE={self.wrapper} {yosys}")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_quoted_paths_pass_the_check(self):
        # the shell splits the command, so a quoted path with spaces in it
        # is one program, as the executable or as the wrapper
        spaced = os.path.join(self.tmp_dir.name, "with space")
        os.makedirs(spaced)
        openroad = os.path.join(spaced, "openroad")
        yosys = os.path.join(spaced, "yosys")
        wrapper = os.path.join(spaced, "wrapper")
        for link, target in ((openroad, self.openroad), (wrapper, self.wrapper)):
            os.symlink(target, link)
        os.symlink(self.script("yosys", "true\n"), yosys)
        for check, variable, binary in (
            ("check-openroad", "OPENROAD_EXE", openroad),
            ("check-yosys", "YOSYS_EXE", yosys),
        ):
            for command in (f"'{binary}'", f"'{wrapper}' '{binary}'"):
                with self.subTest(check=check, command=command):
                    result, _ = self.make(check, f"{variable}={command}")
                    self.assertEqual(
                        result.returncode, 0, result.stdout + result.stderr
                    )
                    missing = command.replace("with space", "no such")
                    result, _ = self.make(check, f"{variable}={missing}")
                    self.assertNotEqual(result.returncode, 0)

    def test_quoted_path_runs(self):
        # the recipe runs the quoted path the check accepted
        spaced = os.path.join(self.tmp_dir.name, "with space")
        os.makedirs(spaced)
        wrapper = os.path.join(spaced, "wrapper")
        os.symlink(self.wrapper, wrapper)
        result, calls = self.make(
            "command", f"OPENROAD_EXE='{wrapper}' {self.openroad}"
        )
        self.assert_wrapped_once(result, calls)

    def test_top_level_rule_runs_the_command_once(self):
        for how in ("command line", "environment"):
            with self.subTest(how):
                if how == "command line":
                    args, env = [f"OPENROAD_EXE={self.wrapped()}"], None
                else:
                    args, env = [], {"OPENROAD_EXE": self.wrapped()}
                call = self.assert_wrapped_once(*self.make("command", *args, env=env))
                self.assertIn("-no_init", call)

    def test_sub_make_runs_the_command_once(self):
        for how in ("command line", "environment"):
            with self.subTest(how):
                if how == "command line":
                    args, env = [f"OPENROAD_EXE={self.wrapped()}"], None
                else:
                    args, env = [], {"OPENROAD_EXE": self.wrapped()}
                call = self.assert_wrapped_once(
                    *self.make("test-unset-and-make-command", *args, env=env)
                )
                self.assertIn("-no_init", call)

    def test_generated_rules_run_the_command(self):
        # open_/gui_/web_ rules are generated for each result on disk
        result, _ = self.make("print-RESULTS_DIR")
        results_dir = result.stdout.split("RESULTS_DIR: ")[1].strip()
        os.makedirs(results_dir)
        open(os.path.join(results_dir, "2_floorplan.odb"), "w").close()
        for target, flag in (
            ("open_floorplan", "-no_init"),
            ("gui_floorplan", "-gui"),
            ("web_floorplan", "-web"),
        ):
            with self.subTest(target):
                call = self.assert_wrapped_once(
                    *self.make(target, f"OPENROAD_EXE={self.wrapped()}")
                )
                self.assertIn(flag, call.split())
                self.assertTrue(call.endswith("open.tcl"), call)

    def test_synth_sh_keeps_a_quoted_wrapper_argument_whole(self):
        # YOSYS_EXE="wrapper -ex 'two words' yosys": synth.sh hands the
        # wrapper the quoted argument as one argument, both times it runs it.
        tmp = self.tmp_dir.name
        wrapper = self.script(
            "argv", 'printf "%s|" "$@" >> "$ARGV_LOG"\necho >> "$ARGV_LOG"\n'
        )
        scripts = os.path.join(FLOW_DIR, "scripts")
        env = dict(
            self.env,
            RESULTS_DIR=os.path.join(tmp, "results"),
            LOG_DIR=os.path.join(tmp, "logs"),
            REPORTS_DIR=os.path.join(tmp, "reports"),
            OBJECTS_DIR=os.path.join(tmp, "objects"),
            SCRIPTS_DIR=scripts,
            UTILS_DIR=os.path.join(FLOW_DIR, "util"),
            PYTHON_EXE=sys.executable,
            YOSYS_EXE=f"{wrapper} -ex 'two words' yosys",
            YOSYS_FLAGS="-v 3",
        )
        result = subprocess.run(
            [
                "bash",
                os.path.join(scripts, "synth.sh"),
                "synth.tcl",
                os.path.join(tmp, "logs", "1_2_yosys.log"),
            ],
            cwd=tmp,
            env=env,
            capture_output=True,
            text=True,
        )
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        with open(self.log) as f:
            calls = f.read().splitlines()
        self.assertEqual(
            calls,
            ["-ex|two words|yosys|-V|", "-ex|two words|yosys|-v|3|-c|synth.tcl|"],
        )

    def test_gdb_and_valgrind_are_not_switches(self):
        # a debugger or valgrind goes in OPENROAD_EXE; GDB and VALGRIND
        # set to anything leave the command as it is
        env = {"OPENROAD_EXE": self.openroad}
        for target in ("command", "test-unset-and-make-command"):
            expected, expected_calls = self.make(target, env=env)
            self.assertEqual(expected.returncode, 0, expected.stderr)
            self.assertEqual(len(expected_calls), 1, expected_calls)
            for switch in ("GDB=1", "VALGRIND=1"):
                with self.subTest(target=target, switch=switch):
                    result, calls = self.make(target, switch, env=env)
                    self.assertEqual(result.returncode, 0, result.stderr)
                    self.assertEqual(result.stdout, expected.stdout)
                    self.assertEqual(calls, expected_calls)

    def test_vars_leave_out_the_check_function(self):
        # command_is_valid is a make function the check uses, not a flow
        # variable: make vars writes no entry for it
        result, _ = self.make("vars", env={"OPENROAD_EXE": self.openroad})
        self.assertEqual(result.returncode, 0, result.stderr)
        objects = os.path.join(
            self.work_home, "objects", "nangate45", "gcd", "openroad_exe"
        )
        for ext in ("sh", "tcl", "gdb"):
            with self.subTest(ext=ext):
                with open(os.path.join(objects, f"vars.{ext}")) as f:
                    found = "command_is_valid" in f.read()
                self.assertFalse(found, f"vars.{ext} has a command_is_valid entry")


if __name__ == "__main__":
    unittest.main()
