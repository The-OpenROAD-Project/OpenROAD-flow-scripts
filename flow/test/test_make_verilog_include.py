#!/usr/bin/env python3
"""A Verilog header in VERILOG_INCLUDE_DIRS is a synthesis input, as a
file in VERILOG_FILES is: changing one reruns synthesis instead of
leaving the old netlist in place.

Make's question mode asks whether the synthesis results are up to date.
Placeholder results newer than every input start out up to date;
changing a header found directly, nested, through a symlink, or through
a symlinked include directory makes them out of date. Nothing is built.
"""

import os
import subprocess
import sys
import tempfile
import time
import unittest

FLOW_DIR = os.path.realpath(
    os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
)

# Inputs for a Yosys flow and for the syn flow that are not under test.
EMPTY_INPUTS = (
    "LIB_FILES=",
    "WRAPPED_LIBS=",
    "LATCH_MAP_FILE=",
    "ADDER_MAP_FILE=",
    "DFF_LIB_FILE=",
    "SYNTH_NETLIST_FILES=",
    "TECH_LEF=",
    "SC_LEF=",
    "ADDITIONAL_LEFS=",
)


class TestMakeVerilogInclude(unittest.TestCase):
    def setUp(self):
        tmp_dir = tempfile.TemporaryDirectory()
        self.addCleanup(tmp_dir.cleanup)
        tmp = tmp_dir.name
        self.work_home = os.path.join(tmp, "work")
        design_dir = os.path.join(tmp, "design")
        self.inc_dir = os.path.join(design_dir, "inc")
        os.makedirs(os.path.join(self.inc_dir, "pkg"))
        self.verilog = self.write(os.path.join(design_dir, "t.v"), "")
        self.sdc = self.write(os.path.join(design_dir, "constraint.sdc"), "")
        self.header = self.write(
            os.path.join(self.inc_dir, "width.vh"), "`define WIDTH 4\n"
        )
        self.nested = self.write(
            os.path.join(self.inc_dir, "pkg", "depth.vh"), "`define DEPTH 2\n"
        )

        linked_target = self.write(os.path.join(tmp, "linked.vh"), "`define LINKED 1\n")
        self.linked_header = os.path.join(self.inc_dir, "linked.vh")
        os.symlink(linked_target, self.linked_header)

        linked_dir_target = os.path.join(tmp, "linked_inc")
        os.makedirs(linked_dir_target)
        self.linked_subdir_header = self.write(
            os.path.join(linked_dir_target, "sub.vh"), "`define SUB 1\n"
        )
        os.symlink(linked_dir_target, os.path.join(self.inc_dir, "linked"))

        self.inc_link = os.path.join(tmp, "inc-link")
        os.symlink(self.inc_dir, self.inc_link)

        self.config = os.path.join(design_dir, "config.mk")
        self.write_config(self.inc_dir)
        self.results = os.path.join(self.work_home, "results", "nangate45", "t", "base")
        self.result_time = time.time() - 10
        self.input_time = self.result_time - 100
        self.env = dict(os.environ)
        for name in (
            "MAKEFLAGS",
            "DESIGN_CONFIG",
            "PLATFORM",
            "DESIGN_NAME",
            "VERILOG_INCLUDE_DIRS",
            "FLOW_VARIANT",
            "WORK_HOME",
        ):
            self.env.pop(name, None)

    def write(self, path, contents):
        with open(path, "w") as f:
            f.write(contents)
        return path

    def write_config(self, include_dirs):
        self.write(
            self.config,
            f"""\
export DESIGN_NAME = t
export PLATFORM = nangate45
export VERILOG_FILES = {self.verilog}
export VERILOG_INCLUDE_DIRS = {include_dirs}
export SDC_FILE = {self.sdc}
""",
        )

    def make(self, *args):
        return subprocess.run(
            [
                "make",
                "--no-print-directory",
                f"DESIGN_CONFIG={self.config}",
                f"WORK_HOME={self.work_home}",
                f"PYTHON_EXE={sys.executable}",
                *args,
            ],
            cwd=FLOW_DIR,
            env=self.env,
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
        )

    def place_result(self, name):
        path = os.path.join(self.results, name)
        os.makedirs(self.results, exist_ok=True)
        open(path, "w").close()
        os.utime(path, (self.result_time, self.result_time))
        return path

    def set_input_times(self):
        for path in (
            self.verilog,
            self.sdc,
            self.header,
            self.nested,
            self.linked_header,
            self.linked_subdir_header,
        ):
            os.utime(path, (self.input_time, self.input_time))

    def assert_header_reruns(self, target, *extra_inputs):
        for label, header in (
            ("include dir", self.header),
            ("nested", self.nested),
            ("symlinked header", self.linked_header),
            ("symlinked subdir", self.linked_subdir_header),
        ):
            with self.subTest(header=label):
                self.place_result(os.path.basename(target))
                self.set_input_times()
                result = self.make("-q", *EMPTY_INPUTS, *extra_inputs, target)
                self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

                os.utime(header, None)
                result = self.make("-q", *EMPTY_INPUTS, *extra_inputs, target)
                self.assertEqual(result.returncode, 1, result.stdout + result.stderr)

    def test_changed_header_reruns_yosys_synthesis(self):
        target = os.path.join(self.results, "1_1_yosys_canonicalize.rtlil")
        self.assert_header_reruns(target)

    def test_changed_header_reruns_from_symlinked_include_dir(self):
        self.write_config(self.inc_link)
        target = os.path.join(self.results, "1_1_yosys_canonicalize.rtlil")
        self.assert_header_reruns(target)

    def test_changed_header_reruns_syn_synthesis(self):
        target = os.path.join(self.results, "1_synth.odb")
        sdc = self.place_result("1_synth.sdc")
        os.utime(sdc, (self.result_time, self.result_time))
        log_dir = os.path.join(self.work_home, "logs", "nangate45", "t", "base")
        os.makedirs(log_dir, exist_ok=True)
        log = self.write(os.path.join(log_dir, "write_binary_libs.log"), "")
        os.utime(log, (self.result_time, self.result_time))
        self.assert_header_reruns(target, "SYNTH_USE_SYN=1")


if __name__ == "__main__":
    unittest.main()
