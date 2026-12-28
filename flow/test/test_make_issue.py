#!/usr/bin/env python3
"""`make <step>_issue` archives a flow step as a reproducible: makeIssue.py.

The unit tests call makeIssue's functions with the tools they would run
mocked. The end-to-end tests run makeIssue.py as the flow's Makefile runs
it, from the flow directory, on a stub flow: a scripts directory with the
step's script, a platform and a design. The archive is unpacked elsewhere
and its run-me script run with a stub openroad on PATH that records what
it can read from where run-me started it. Nothing beyond bash, tar and
gzip needs to be installed.
"""

import os
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile
import textwrap
import unittest
from unittest import mock

UTILS_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "util")
MAKE_ISSUE = os.path.join(UTILS_DIR, "makeIssue.py")

sys.path.insert(0, UTILS_DIR)
import makeIssue  # noqa: E402

STEP = "detail_place"
TAG = "test"
NICKNAME = "stub"
PLATFORM = "stubpdk"
VARIANT = "base"
FLOW_NAME = f"{NICKNAME}-{PLATFORM}-{VARIANT}"

FAKE_OPENROAD = textwrap.dedent("""\
    #!/usr/bin/env bash
    # Records the script it was given, whether that script and the step's
    # input are readable from where run-me started it, and its arguments.
    script="${@: -1}"
    {
      echo "args=$*"
      echo "script=$script"
      echo "run_cmd=${RUN_CMD-unset}"
      [ -r "$script" ] && echo "script_readable=1" || echo "script_readable=0"
      [ -r "$RESULTS_DIR/3_place.odb" ] && echo "input_readable=1" \\
        || echo "input_readable=0"
    } > "$OPENROAD_REPORT"
    """)


class StubFlow:
    """A flow directory with one step, a platform and a design, in a
    temporary directory that is removed with cleanup()."""

    def __init__(self):
        self.tmp_dir = tempfile.TemporaryDirectory()
        self.tmp = self.tmp_dir.name
        # FLOW_HOME/.. is the ORFS root, which the vars files spell
        # ${FLOW_HOME}/..; a WORK_HOME in self.tmp is outside it, as a CI
        # workspace is.
        self.flow = os.path.join(self.tmp, "orfs", "flow")
        self.scripts = os.path.join(self.flow, "scripts")
        self.platform_dir = os.path.join(self.flow, "platforms", PLATFORM)
        self.design_dir = os.path.join(self.flow, "designs", PLATFORM, NICKNAME)
        self.design_config = os.path.join(self.design_dir, "config.mk")
        for path, text in [
            (os.path.join(self.scripts, STEP + ".tcl"), "puts step\n"),
            (os.path.join(self.platform_dir, "config.mk"), "\n"),
            (os.path.join(self.platform_dir, "pdn.tcl"), "\n"),
            (self.design_config, "\n"),
        ]:
            self.write(path, text)

        self.bin = os.path.join(self.tmp, "bin")
        self.write(os.path.join(self.bin, "openroad"), FAKE_OPENROAD)
        os.chmod(os.path.join(self.bin, "openroad"), 0o755)

    def cleanup(self):
        self.tmp_dir.cleanup()

    @staticmethod
    def write(path, text):
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w") as f:
            f.write(text)

    def flow_dirs(self, work_home):
        return {
            name: f"{work_home}/{name.lower()}/{PLATFORM}/{NICKNAME}/{VARIANT}"
            for name in ["LOG_DIR", "OBJECTS_DIR", "REPORTS_DIR", "RESULTS_DIR"]
        }

    def make_issue(self, work_home, step=STEP, **extra):
        """Runs makeIssue.py as `make <step>_issue` does and returns the
        archive's path."""
        dirs = self.flow_dirs(work_home)
        for path in dirs.values():
            os.makedirs(os.path.join(self.flow, path), exist_ok=True)
        self.write(os.path.join(self.flow, dirs["RESULTS_DIR"], "3_place.odb"), "")

        variables = dict(
            dirs,
            DESIGN_NICKNAME=NICKNAME,
            PLATFORM=PLATFORM,
            FLOW_VARIANT=VARIANT,
            PLATFORM_DIR=self.platform_dir,
            DESIGN_DIR=self.design_dir,
            DESIGN_CONFIG=self.design_config,
            SCRIPTS_DIR=self.scripts,
            UTILS_DIR=UTILS_DIR,
            WORK_HOME=work_home,
        )
        variables.update(extra)
        env = dict(
            os.environ,
            FLOW_HOME=self.flow,
            ISSUE_TAG=TAG,
            ISSUE_VARIABLES="\n".join(f"{k}={v}" for k, v in variables.items()),
            **variables,
        )
        result = subprocess.run(
            [sys.executable, MAKE_ISSUE, f"{work_home}/{step}"],
            cwd=self.flow,
            env=env,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            universal_newlines=True,
        )
        if result.returncode != 0:
            raise AssertionError(f"makeIssue.py failed:\n{result.stdout}")
        return os.path.join(self.flow, work_home, f"{step}_{TAG}.tar.gz")

    def unpack(self, archive, step=STEP):
        """Unpacks the archive away from the flow; returns its root."""
        unpacked = os.path.join(self.tmp, "unpacked")
        shutil.rmtree(unpacked, ignore_errors=True)
        with tarfile.open(archive) as tar:
            tar.extractall(unpacked)
        return os.path.join(unpacked, f"{step}_{TAG}")

    @staticmethod
    def members(archive):
        with tarfile.open(archive) as tar:
            return [m.name for m in tar.getmembers()]

    @staticmethod
    def find(root, name):
        found = [
            os.path.join(d, name) for d, _, files in os.walk(root) if name in files
        ]
        if len(found) != 1:
            raise AssertionError(f"{len(found)} {name} in {root}")
        return found[0]

    def run_me(self, root):
        """Runs the unpacked archive's run-me script from elsewhere and
        returns what the stub openroad recorded."""
        report = os.path.join(self.tmp, "openroad_report")
        if os.path.exists(report):
            os.remove(report)
        env = dict(
            os.environ,
            PATH=self.bin + os.pathsep + os.environ["PATH"],
            OPENROAD_REPORT=report,
        )
        env.pop("FLOW_HOME", None)
        env.pop("PYTHON_EXE", None)
        env.pop("RUN_CMD", None)
        result = subprocess.run(
            [self.find(root, f"run-me-{FLOW_NAME}.sh")],
            cwd=self.tmp,
            env=env,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            universal_newlines=True,
        )
        if result.returncode != 0 or not os.path.exists(report):
            raise AssertionError(f"run-me did not start openroad:\n{result.stdout}")
        with open(report) as f:
            return dict(line.split("=", 1) for line in f.read().splitlines())


class StubFlowTestCase(unittest.TestCase):
    def setUp(self):
        self.stub = StubFlow()
        self.addCleanup(self.stub.cleanup)


class TestRunMe(StubFlowTestCase):
    """The archive's run-me runs the step from wherever it is unpacked."""

    def assert_runs(self, work_home):
        archive = self.stub.make_issue(work_home)
        recorded = self.stub.run_me(self.stub.unpack(archive))
        self.assertEqual(os.path.basename(recorded["script"]), STEP + ".tcl")
        self.assertEqual(recorded["script_readable"], "1", recorded)
        self.assertEqual(recorded["input_readable"], "1", recorded)

    def test_work_home_default(self):
        self.assert_runs(".")

    def test_work_home_absolute(self):
        self.assert_runs(os.path.join(self.stub.tmp, "work"))

    def test_work_home_relative(self):
        self.assert_runs("work/stub")

    def test_work_home_relative_through_a_symlink(self):
        """tar keeps WORK_HOME's spelling in the member names, so run-me
        follows the spelling, not the directory the link resolves to."""
        os.makedirs(os.path.join(self.stub.flow, "work", "real"))
        os.symlink(os.path.join("work", "real"), os.path.join(self.stub.flow, "link"))
        self.assert_runs("link")


class TestOptions(StubFlowTestCase):
    def test_copy_issue_copies_the_archive(self):
        copies = os.path.join(self.stub.tmp, "copies")
        archive = self.stub.make_issue(".", COPY_ISSUE=copies)
        self.assertEqual(os.listdir(copies), [os.path.basename(archive)])

    def test_full_issue_archives_the_design_and_platform_directories(self):
        self.stub.write(os.path.join(self.stub.design_dir, "rtl.v"), "\n")
        members = self.stub.members(self.stub.make_issue(".", FULL_ISSUE="1"))
        self.assertIn(f"{STEP}_{TAG}/designs/{PLATFORM}/{NICKNAME}/rtl.v", members)

    def test_exclude_platform_drops_liberty_and_lef(self):
        for name in ["cells.lib", "cells.lef", "tech.tlef"]:
            self.stub.write(os.path.join(self.stub.platform_dir, name), "\n")
        # FULL_ISSUE archives the platform directory, so the liberty and
        # LEF files are in the archive until EXCLUDE_PLATFORM drops them.
        archive = self.stub.make_issue(".", EXCLUDE_PLATFORM="1", FULL_ISSUE="1")
        names = [os.path.basename(m) for m in self.stub.members(archive)]
        for name in ["cells.lib", "cells.lef", "tech.tlef"]:
            self.assertNotIn(name, names)
        self.assertIn("pdn.tcl", names)
        self.assertIn(f"run-me-{FLOW_NAME}.sh", names)


class TestCompressor(unittest.TestCase):
    def test_pigz_when_installed(self):
        with mock.patch("shutil.which", return_value="/usr/bin/pigz"):
            self.assertEqual(makeIssue.compressor(), "pigz")

    def test_gzip_otherwise(self):
        with mock.patch("shutil.which", return_value=None):
            self.assertEqual(makeIssue.compressor(), "gzip")


class TestFileVariables(StubFlowTestCase):
    """Every file a file variable names is archived on its own, whatever
    else is set (#914: DFF_LIB_FILE and LIB_FILES ran together into one
    name), and a variable may name several files or a glob
    (ADDITIONAL_FILES, #2060)."""

    def files(self, **variables):
        env = dict(
            variables,
            PLATFORM_DIR=self.stub.platform_dir,
            UTILS_DIR=UTILS_DIR,
        )
        return makeIssue.issue_files(env, "work/vars", "work/run-me.sh")

    def test_adjacent_variables_stay_separate(self):
        files = self.files(DFF_LIB_FILE="dff.lib", LIB_FILES="a.lib b.lib")
        for name in ["dff.lib", "a.lib", "b.lib"]:
            self.assertIn(name, files)

    def test_every_file_variable_is_archived(self):
        variables = {
            name: f"{name.lower()}.file" for name in makeIssue.file_variables()
        }
        files = self.files(**variables)
        for name, path in variables.items():
            self.assertIn(path, files, name)

    def test_other_variables_are_not_archived(self):
        self.assertNotIn("gcd.v", self.files(DESIGN_NAME="gcd.v"))

    def test_a_file_variable_needs_only_its_variables_yaml_entry(self):
        variables_yaml = os.path.join(self.stub.tmp, "variables.yaml")
        self.stub.write(
            variables_yaml,
            "NEW_FILE:\n  description: x\n  type: file\n"
            "NEW_NUMBER:\n  description: y\n  type: int\n",
        )
        with mock.patch.object(makeIssue, "VARIABLES_YAML", variables_yaml):
            files = self.files(NEW_FILE="new.file", NEW_NUMBER="new.number")
        self.assertIn("new.file", files)
        self.assertNotIn("new.number", files)

    def test_a_glob_names_the_files_it_matches(self):
        extra = os.path.join(self.stub.platform_dir, "extra")
        for name in ["a.v", "b.v"]:
            self.stub.write(os.path.join(extra, name), "\n")
        files = self.files(ADDITIONAL_FILES=f"{extra}/*.v")
        self.assertIn(os.path.join(extra, "a.v"), files)
        self.assertIn(os.path.join(extra, "b.v"), files)
        self.assertNotIn(f"{extra}/*.v", files)

    def test_the_issue_files_are_archived(self):
        files = self.files()
        for name in [
            "work/run-me.sh",
            "work/vars.sh",
            "work/vars.tcl",
            "work/vars.gdb",
        ]:
            self.assertIn(name, files)

    def test_exclude_platform_leaves_out_the_platform_files(self):
        """By where a file is, not by which variable names it: a design
        variable may name a platform file and a platform variable a file
        of the design's own."""
        platform_lib = os.path.join(self.stub.platform_dir, "cells.lib")
        platform_dff = os.path.join(self.stub.platform_dir, "dff.lib")
        macro_lef = os.path.join(self.stub.design_dir, "macro.lef")
        sdc = os.path.join(self.stub.design_dir, "constraint.sdc")
        files = self.files(
            EXCLUDE_PLATFORM="1",
            LIB_FILES=platform_lib,
            DFF_LIB_FILE=platform_dff,
            ADDITIONAL_LEFS=macro_lef,
            SDC_FILE=sdc,
        )
        self.assertNotIn(platform_lib, files)
        self.assertNotIn(platform_dff, files)
        self.assertIn(macro_lef, files)
        self.assertIn(sdc, files)
        self.assertFalse([f for f in files if f.startswith(self.stub.platform_dir)])

    def outside_platform(self):
        """The platform's files where a PDK installed outside PLATFORM_DIR
        has them, and a link to one of them inside it."""
        pdk = os.path.join(self.stub.tmp, "pdk")
        files = {
            name: os.path.join(pdk, name)
            for name in ["cells.lib.gz", "cells.cdl", "rcx.rules", "pdk.sdc"]
        }
        for path in files.values():
            self.stub.write(path, "\n")
        link = os.path.join(self.stub.platform_dir, "link.sdc")
        os.symlink(files["pdk.sdc"], link)
        return files, link

    def test_exclude_platform_leaves_out_the_platform_variables(self):
        """By name: a PDK may be installed outside PLATFORM_DIR, where
        only the variable says a file is the platform's."""
        outside, _ = self.outside_platform()
        files = self.files(
            EXCLUDE_PLATFORM="1",
            LIB_FILES=outside["cells.lib.gz"],
            CDL_FILE=outside["cells.cdl"],
            RCX_RULES=outside["rcx.rules"],
        )
        for path in outside.values():
            self.assertNotIn(path, files)

    def test_exclude_platform_leaves_out_a_link_in_the_platform(self):
        """A file in PLATFORM_DIR that is a link to somewhere else is
        the platform's, as much as a link from elsewhere into it."""
        outside, link = self.outside_platform()
        into = os.path.join(self.stub.design_dir, "into.sdc")
        self.stub.write(os.path.join(self.stub.platform_dir, "platform.sdc"), "\n")
        os.symlink(os.path.join(self.stub.platform_dir, "platform.sdc"), into)
        for sdc in [link, into]:
            self.assertEqual(
                [f for f in self.files(EXCLUDE_PLATFORM="1", SDC_FILE=sdc) if f == sdc],
                [],
            )

    def test_the_platform_variables_are_file_variables(self):
        platform = makeIssue.platform_file_variables()
        self.assertIn("LIB_FILES", platform)
        self.assertNotIn("SDC_FILE", platform)
        self.assertLessEqual(set(platform), set(makeIssue.file_variables()))

    def test_exclude_platform_end_to_end(self):
        outside, link = self.outside_platform()
        sdc = os.path.join(self.stub.design_dir, "constraint.sdc")
        self.stub.write(sdc, "\n")
        archive = self.stub.make_issue(
            ".",
            EXCLUDE_PLATFORM="1",
            LIB_FILES=outside["cells.lib.gz"],
            CDL_FILE=outside["cells.cdl"],
            RCX_RULES=outside["rcx.rules"],
            IO_CONSTRAINTS=link,
            SDC_FILE=sdc,
        )
        names = [os.path.basename(m) for m in self.stub.members(archive)]
        for name in list(outside) + ["link.sdc"]:
            self.assertNotIn(name, names)
        self.assertIn("constraint.sdc", names)

    def test_exclude_platform_keeps_the_design_lef(self):
        """In the finished archive: the platform's liberty and LEF files
        are dropped from it after it is written, the design's stay."""
        macro_lef = os.path.join(self.stub.design_dir, "macro.lef")
        platform_lef = os.path.join(self.stub.platform_dir, "cells.lef")
        merged_lib = os.path.join(
            self.stub.flow, self.stub.flow_dirs(".")["OBJECTS_DIR"], "lib", "merged.lib"
        )
        for path in [macro_lef, platform_lef, merged_lib]:
            self.stub.write(path, "\n")
        archive = self.stub.make_issue(
            ".",
            EXCLUDE_PLATFORM="1",
            FULL_ISSUE="1",
            ADDITIONAL_LEFS=f"{macro_lef} {platform_lef}",
        )
        members = self.stub.members(archive)
        self.assertEqual(
            [m for m in members if m.endswith((".lef", ".lib"))],
            [f"{STEP}_{TAG}/designs/{PLATFORM}/{NICKNAME}/macro.lef"],
        )

    def test_exclude_platform_leaves_out_the_flip_flop_liberty(self):
        """DFF_LIB_FILE names a liberty file of the platform's, wherever
        the platform keeps it."""
        dff = os.path.join(self.stub.tmp, "pdk", "dff.lib")
        self.stub.write(dff, "\n")
        archive = self.stub.make_issue(".", EXCLUDE_PLATFORM="1", DFF_LIB_FILE=dff)
        names = [os.path.basename(m) for m in self.stub.members(archive)]
        self.assertNotIn("dff.lib", names)

    def test_archived_end_to_end(self):
        lib = os.path.join(self.stub.platform_dir, "dff.lib")
        cells = os.path.join(self.stub.platform_dir, "cells.lib")
        for path in [lib, cells]:
            self.stub.write(path, "\n")
        names = [
            os.path.basename(m)
            for m in self.stub.members(
                self.stub.make_issue(".", DFF_LIB_FILE=lib, LIB_FILES=cells)
            )
        ]
        self.assertIn("dff.lib", names)
        self.assertIn("cells.lib", names)


class TestFileVariableNames(unittest.TestCase):
    """Which flow variables name files is said once, in variables.yaml
    (`type: file`), and each of them is a variable the flow reads. A flow
    variable that is renamed or retired takes its entry with it
    (SYNTH_NETLIST_FILES #2899, PRE_GLOBAL_ROUTE_TCL #3333,
    MACRO_PLACEMENT_TCL #3469, GLOBAL_CONNECT_TCL #4785); a name left
    behind silently archives nothing."""

    FLOW = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
    SOURCES = [".tcl", ".mk", ".py", ".sh", ".yaml", ".cfg"]
    # where the names are listed rather than read
    LISTS = ["makeIssue.py", "variables.yaml"]

    def flow_text(self):
        texts = []
        for top in ["scripts", "util", "platforms", "Makefile"]:
            top = os.path.join(self.FLOW, top)
            paths = (
                [top]
                if os.path.isfile(top)
                else [os.path.join(d, f) for d, _, fs in os.walk(top) for f in fs]
            )
            for path in paths:
                if os.path.basename(path) in self.LISTS:
                    continue
                if path != top and os.path.splitext(path)[1] not in self.SOURCES:
                    continue
                with open(path, errors="replace") as f:
                    texts.append(f.read())
        return "\n".join(texts)

    def test_there_are_file_variables(self):
        self.assertIn("VERILOG_FILES", makeIssue.file_variables())

    def read_names(self):
        """The names the flow reads: those its sources spell out, the
        hooks `source_step_tcl PRE CTS` composes (PRE_CTS_TCL), and
        ADDITIONAL_FILES, which only make issue reads."""
        text = self.flow_text()
        hooks = re.findall(r"source_step_tcl\s+(\w+)\s+(\w+)", text)
        return text, {f"{kind}_{step}_TCL" for kind, step in hooks} | {
            "ADDITIONAL_FILES"
        }

    def test_every_file_variable_is_read_by_the_flow(self):
        text, names = self.read_names()
        unread = [
            name
            for name in makeIssue.file_variables()
            if name not in names and not re.search(r"\b" + name + r"\b", text)
        ]
        self.assertEqual(unread, [])


class TestRunMeScript(StubFlowTestCase):
    """The run-me script runs the step's tool on the step's script from
    the unpacked archive: the script is found through the archive's own
    SCRIPTS_DIR, not the path of the flow that made it (#1410), it is
    named after the step and not after the WORK_HOME path makeIssue is
    given (#3466), openroad gets the flow's thread count (#3870), and a
    synthesis step runs yosys, not openroad (#4129)."""

    SCRIPTS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "scripts")

    def text(self, yosys, **env):
        return makeIssue.run_me_text(env, "cts", "/abs/work/vars-x", yosys)

    def test_script_found_through_the_archive_scripts_dir(self):
        text = self.text(False)
        self.assertIn("${SCRIPTS_DIR}/cts.tcl", text)
        self.assertNotIn(self.SCRIPTS, text)

    def test_vars_sourced_next_to_run_me(self):
        text = self.text(False)
        self.assertIn('cd "$(dirname "$0")"', text)
        self.assertIn("source ./vars-x.sh", text)
        self.assertNotIn("/abs/work", text)

    def test_openroad_threads(self):
        self.assertIn("-threads 8 ", self.text(False, NUM_CORES="8"))
        self.assertIn("-threads 1 ", self.text(False))

    def test_gdb_on_request(self):
        self.assertIn("gdb --args openroad", self.text(False))

    def test_yosys_step_runs_yosys(self):
        text = self.text(True, YOSYS_FLAGS="-v 3")
        self.assertIn("yosys -v 3 -c ${SCRIPTS_DIR}/cts.tcl", text)
        self.assertNotIn("openroad", text)

    def test_the_flow_scripts_pick_their_tool(self):
        def tool(script):
            path = os.path.join(self.SCRIPTS, script + ".tcl")
            return "yosys" if makeIssue.is_yosys_step(path) else "openroad"

        for script in ["synth", "synth_canonicalize"]:
            self.assertEqual(tool(script), "yosys", script)
        for script in ["floorplan", "global_place", "cts", "global_route"]:
            self.assertEqual(tool(script), "openroad", script)

    def test_step_named_after_the_target_not_its_path(self):
        archive = self.stub.make_issue(os.path.join(self.stub.tmp, "work"))
        recorded = self.stub.run_me(self.stub.unpack(archive))
        self.assertEqual(os.path.basename(recorded["script"]), STEP + ".tcl")
        self.assertTrue(recorded["script"].startswith("./scripts/"), recorded)


class TestArchiveLayout(StubFlowTestCase):
    """Archive members are relative to the archive's root: files under
    FLOW_HOME lose its path, so a design outside the ORFS checkout works
    (#1410), and so do files under an absolute WORK_HOME, however it is
    spelled: through a symlink or with a trailing slash (#4274). A
    directory that only starts with WORK_HOME's name keeps its path
    (#4274)."""

    def root_entries(self, archive):
        prefix = f"{STEP}_{TAG}/"
        members = self.stub.members(archive)
        for member in members:
            self.assertTrue(member.startswith(prefix), member)
        return {os.path.normpath(m[len(prefix) :]).split("/")[0] for m in members}

    def assert_at_root(self, work_home, **extra):
        archive = self.stub.make_issue(work_home, **extra)
        entries = self.root_entries(archive)
        for entry in [
            "results_dir",
            "log_dir",
            f"run-me-{FLOW_NAME}.sh",
            f"vars-{FLOW_NAME}.sh",
            "scripts",
            "designs",
            "platforms",
        ]:
            self.assertIn(entry, entries)
        tmp_top = self.stub.tmp.strip("/").split("/")[0]
        self.assertNotIn(tmp_top, entries)
        return archive

    def test_flow_home_files(self):
        self.assert_at_root(".")

    def test_absolute_work_home(self):
        self.assert_at_root(os.path.join(self.stub.tmp, "work"))

    def test_absolute_work_home_with_trailing_slash(self):
        self.assert_at_root(os.path.join(self.stub.tmp, "work") + "/")

    def test_work_home_through_a_symlink(self):
        real = os.path.join(self.stub.tmp, "real_work")
        os.makedirs(real)
        link = os.path.join(self.stub.tmp, "work")
        os.symlink(real, link)
        self.assert_at_root(link)

    def test_a_sibling_of_work_home_keeps_its_path(self):
        work = os.path.join(self.stub.tmp, "work")
        sibling = os.path.join(self.stub.tmp, "work_other", "d.sdc")
        self.stub.write(sibling, "\n")
        archive = self.stub.make_issue(work, SDC_FILE=sibling)
        members = self.stub.members(archive)
        self.assertIn(f"{STEP}_{TAG}{sibling}", members)


class TestVarsFiles(StubFlowTestCase):
    """The archive's vars files run on another machine: python3 is the
    default PYTHON_EXE in both the shell and the Tcl vars (#4792), paths
    under an absolute WORK_HOME are relative to the archive's root while
    a directory that only starts with WORK_HOME's name keeps its path
    (#4274), and paths under a docker image's /workspace and /platforms
    are relative too (#3870). PRESERVE_PATHS keeps every path."""

    def vars_text(self, work_home, ext, **extra):
        root = self.stub.unpack(self.stub.make_issue(work_home, **extra))
        with open(self.stub.find(root, f"vars-{FLOW_NAME}.{ext}")) as f:
            return f.read()

    def test_python_exe_default(self):
        self.assertIn(
            "export PYTHON_EXE=${PYTHON_EXE:-python3}", self.vars_text(".", "sh")
        )
        self.assertIn("set env(PYTHON_EXE) python3", self.vars_text(".", "tcl"))

    def test_run_cmd_default(self):
        sh_text = self.vars_text(".", "sh", RUN_CMD="/host/run_cmd")
        tcl_text = self.vars_text(".", "tcl", RUN_CMD="/host/run_cmd")
        self.assertNotIn("/host/run_cmd", sh_text)
        self.assertNotIn("/host/run_cmd", tcl_text)
        self.assertIn(
            'export RUN_CMD="${RUN_CMD:-$PYTHON_EXE '
            '${SCRIPTS_DIR:-${FLOW_HOME}/scripts}/run_command.py}"',
            sh_text,
        )
        self.assertIn(
            "set env(RUN_CMD) [list $env(PYTHON_EXE) $env(SCRIPTS_DIR)/run_command.py]",
            tcl_text,
        )
        archive = self.stub.make_issue(".", RUN_CMD="/host/run_cmd")
        recorded = self.stub.run_me(self.stub.unpack(archive))
        self.assertEqual(recorded["run_cmd"], "python3 ./scripts/run_command.py")

    def test_work_home_paths_are_relative(self):
        work = os.path.join(self.stub.tmp, "work")
        text = self.vars_text(work, "sh", SIBLING=f"{work}_other/x")
        self.assertIn(
            f'export RESULTS_DIR="./results_dir/{PLATFORM}/{NICKNAME}/{VARIANT}"', text
        )
        self.assertIn(f'export SIBLING="{work}_other/x"', text)

    def test_docker_paths_are_relative(self):
        text = self.vars_text(".", "sh", DOCKER_FILE="/workspace/a /platforms/b")
        self.assertIn('export DOCKER_FILE="./workspace/a ./platforms/b"', text)

    def test_preserve_paths(self):
        work = os.path.join(self.stub.tmp, "work")
        text = self.vars_text(work, "sh", PRESERVE_PATHS="1")
        self.assertIn(f'export RESULTS_DIR="{work}/results_dir/', text)


class TestPlatformAndDesignFiles(StubFlowTestCase):
    """The platform's Tcl, SDC and .cfg files are archived, and only
    those it has (#2222); of the design and platform directories only the
    config files are, unless FULL_ISSUE asks for all of them (#1771),
    every platform config*.mk among them (#3870)."""

    def names(self, **extra):
        archive = self.stub.make_issue(".", **extra)
        return [os.path.basename(m) for m in self.stub.members(archive)]

    def test_platform_sdc_and_cfg(self):
        for name in ["constraints.sdc", "fill.cfg"]:
            self.stub.write(os.path.join(self.stub.platform_dir, name), "\n")
        names = self.names()
        for name in ["pdn.tcl", "constraints.sdc", "fill.cfg"]:
            self.assertIn(name, names)

    def test_no_glob_for_files_the_platform_does_not_have(self):
        globs = makeIssue.platform_globs(self.stub.platform_dir)
        self.assertEqual(globs, [f"{self.stub.platform_dir}/*.tcl"])

    def test_only_config_files_by_default(self):
        self.stub.write(os.path.join(self.stub.platform_dir, "config_extra.mk"), "\n")
        self.stub.write(os.path.join(self.stub.platform_dir, "cells.gds"), "\n")
        self.stub.write(os.path.join(self.stub.design_dir, "rtl.v"), "\n")
        names = self.names()
        self.assertIn("config.mk", names)
        self.assertIn("config_extra.mk", names)
        self.assertNotIn("cells.gds", names)
        self.assertNotIn("rtl.v", names)

    def test_full_issue_archives_everything(self):
        self.stub.write(os.path.join(self.stub.platform_dir, "cells.gds"), "\n")
        self.stub.write(os.path.join(self.stub.design_dir, "rtl.v"), "\n")
        names = self.names(FULL_ISSUE="1")
        self.assertIn("cells.gds", names)
        self.assertIn("rtl.v", names)


class TestExcludePlatformWorkHome(StubFlowTestCase):
    """EXCLUDE_PLATFORM drops the liberty and LEF files from the archive
    makeIssue writes in WORK_HOME, wherever WORK_HOME is."""

    def assert_excluded(self, work_home):
        for name in ["cells.lib", "cells.lef"]:
            self.stub.write(os.path.join(self.stub.platform_dir, name), "\n")
        archive = self.stub.make_issue(work_home, EXCLUDE_PLATFORM="1", FULL_ISSUE="1")
        names = [os.path.basename(m) for m in self.stub.members(archive)]
        self.assertNotIn("cells.lib", names)
        self.assertNotIn("cells.lef", names)
        self.assertIn("pdn.tcl", names)

    def test_work_home_default(self):
        self.assert_excluded(".")

    def test_work_home_absolute(self):
        self.assert_excluded(os.path.join(self.stub.tmp, "work"))

    def test_work_home_relative(self):
        self.assert_excluded("work/stub")


if __name__ == "__main__":
    unittest.main()
