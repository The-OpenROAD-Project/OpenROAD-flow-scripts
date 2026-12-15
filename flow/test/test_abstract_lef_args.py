#!/usr/bin/env python3
"""generate_abstract.tcl writes the abstract LEF with ABSTRACT_LEF_ARGS.

By default (variables.yaml) the abstract covers each layer the design has
shapes on with one obstruction over the block, as it always has.
`-bloat_factor 0` writes the shapes themselves as obstructions instead.

generate_abstract.tcl runs as is on a nangate45 design with no cells and
two stripes, on metal4 and metal2, side by side; load.tcl is replaced by one that
reads the database and the liberty, with a clock for the timing model.

Skipped when no openroad is available: OPENROAD_EXE or openroad on PATH.
"""

import os
import re
import shlex
import shutil
import subprocess
import tempfile
import unittest

import yaml

FLOW = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
SCRIPTS = os.path.join(FLOW, "scripts")
PLATFORM = os.path.join(FLOW, "platforms", "nangate45")
LEF = os.path.join(PLATFORM, "lef")
TECH_LEF = os.path.join(LEF, "NangateOpenCellLibrary.tech.lef")
SC_LEF = os.path.join(LEF, "NangateOpenCellLibrary.macro.mod.lef")
LIB = os.path.join(PLATFORM, "lib", "NangateOpenCellLibrary_typical.lib")
SITE = "FreePDK45_38x28_10R_NP_162NW_34O"

DESIGN = """\
module top (input clk, input a, output y);
  assign y = a;
endmodule
"""

# The design: a 20 x 20 um die, a metal4 stripe at x 4..6 um and a
# metal2 stripe at x 14..16 um, both y 2..18 um, in DBU (2000 a micron).
# The block's bounding box, x 4..16 um, is the cover of an occupied
# layer.
FLOORPLAN = f"""\
read_lef {{{TECH_LEF}}}
read_lef {{{SC_LEF}}}
read_verilog top.v
link_design top
initialize_floorplan -die_area {{0 0 20 20}} -core_area {{2 2 18 18}} \\
  -site {SITE}
set block [ord::get_db_block]
set net [odb::dbNet_create $block stripe]
$net setSpecial
set swire [odb::dbSWire_create $net ROUTED]
set tech [ord::get_db_tech]
odb::dbSBox_create $swire [$tech findLayer metal4] \\
  8000 4000 12000 36000 STRIPE
odb::dbSBox_create $swire [$tech findLayer metal2] \\
  28000 4000 32000 36000 STRIPE
write_db 2_1_floorplan.odb
"""

# In place of load.tcl: the database and the liberty, a clock, and no
# reports.
LOAD = f"""\
source {{{os.path.join(SCRIPTS, "util.tcl")}}}
proc load_design {{ design_file }} {{
  read_liberty {{{LIB}}}
  read_db $design_file
  create_clock -name clk -period 1 [get_ports clk]
}}
"""

# On top of the defaults in variables.yaml, which the Makefile exports and
# generate_abstract.tcl reads without guards (CORNERS, CDL_FILES, ...).
ENV = {
    "KEEP_VARS": "1",
    "DESIGN_NAME": "top",
    "ABSTRACT_SOURCE": "2_1_floorplan",
}


def openroad():
    """OPENROAD_EXE is a command, maybe with a wrapper, split as a shell would."""
    exe = os.environ.get("OPENROAD_EXE")
    if exe:
        return shlex.split(exe)
    exe = shutil.which("openroad")
    return [exe] if exe else None


def run(script, cwd, env):
    result = subprocess.run(
        openroad() + ["-no_init", "-no_splash", "-exit", script],
        cwd=cwd,
        env=env,
        capture_output=True,
        text=True,
    )
    if result.returncode != 0:
        raise AssertionError(
            f"openroad {script} exited with {result.returncode}\n"
            f"{result.stdout}{result.stderr}"
        )
    return result.stdout


def defaults():
    """The defaults the Makefile exports from variables.yaml (defaults.py)."""
    with open(os.path.join(SCRIPTS, "variables.yaml")) as f:
        variables = yaml.safe_load(f)
    return {
        name: str(value["default"])
        for name, value in variables.items()
        if value.get("default") is not None
    }


def default_args():
    return defaults()["ABSTRACT_LEF_ARGS"]


def obstructions(lef):
    """The RECTs of the OBS section, by layer, in microns."""
    obs = re.search(r"^\s*OBS\b(.*?)^\s*END\s*$", lef, re.S | re.M)
    rects = {}
    layer = None
    for line in obs.group(1).splitlines():
        words = line.replace(";", " ").split()
        if words[:1] == ["LAYER"]:
            layer = words[1]
        elif words[:1] == ["RECT"]:
            rects.setdefault(layer, []).append(tuple(float(w) for w in words[1:5]))
    return rects


@unittest.skipUnless(openroad(), "no openroad: set OPENROAD_EXE")
class AbstractLefArgsTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(cls.tmp.cleanup)
        cwd = cls.tmp.name
        stub = os.path.join(cwd, "scripts")
        os.mkdir(stub)
        with open(os.path.join(stub, "load.tcl"), "w") as f:
            f.write(LOAD)
        with open(os.path.join(cwd, "top.v"), "w") as f:
            f.write(DESIGN)
        with open(os.path.join(cwd, "floorplan.tcl"), "w") as f:
            f.write(FLOORPLAN)
        run("floorplan.tcl", cwd, os.environ)
        cls.lef = {}
        cls.log = {}
        for name, args in [("default", default_args()), ("exact", "-bloat_factor 0")]:
            results = os.path.join(cwd, name)
            os.mkdir(results)
            # The environment wins over the defaults, as with the
            # Makefile's ?=.
            env = {
                **defaults(),
                **os.environ,
                **ENV,
                "SCRIPTS_DIR": stub,
                "RESULTS_DIR": results,
                "REPORTS_DIR": results,
                "ABSTRACT_LEF_ARGS": args,
            }
            cls.log[name] = run(
                os.path.join(SCRIPTS, "generate_abstract.tcl"), cwd, env
            )
            with open(os.path.join(results, "top.lef")) as f:
                cls.lef[name] = f.read()

    def test_the_default_is_one_obstruction_over_the_block(self):
        self.assertEqual(default_args(), "-bloat_occupied_layers")
        self.assertEqual(
            obstructions(self.lef["default"])["metal4"], [(4.0, 2.0, 16.0, 18.0)]
        )

    def test_bloat_factor_0_obstructs_the_shapes_themselves(self):
        self.assertEqual(
            obstructions(self.lef["exact"])["metal4"], [(4.0, 2.0, 6.0, 18.0)]
        )

    def test_the_log_shows_the_arguments(self):
        self.assertIn("write_abstract_lef -bloat_occupied_layers", self.log["default"])
        self.assertIn("write_abstract_lef -bloat_factor 0", self.log["exact"])


if __name__ == "__main__":
    unittest.main()
