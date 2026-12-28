#!/usr/bin/env python3
"""A dissolved register file's core cells have their supply pins connected.

regfile_dissolve.tcl creates a register file's cells after macro
placement and marks its core dont_touch, and global_connect skips a
dont_touch instance (ODB-0383). The global connections stored in the
database at floorplan are made again when the cells are created, before
they are marked, so the PDN step's global_connect leaves no instance with
a supply pin on no net.

regfile_dissolve.tcl runs as is on a nangate45 design of one register
file macro, `rf`, whose generated netlist is three inverters in a chain:
the middle one has no pin on a net that leaves the core, so it is
dont_touch. Floorplan is made by hand: the rows and the platform's
global connections, written to an .odb and read back, as the macro step
reads floorplan's result.

Skipped when no openroad is available: OPENROAD_EXE or openroad on PATH.
"""

import os
import shutil
import subprocess
import tempfile
import unittest

FLOW = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
SCRIPTS = os.path.join(FLOW, "scripts")
PLATFORM = os.path.join(FLOW, "platforms", "nangate45")
LEF = os.path.join(PLATFORM, "lef")
TECH_LEF = os.path.join(LEF, "NangateOpenCellLibrary.tech.lef")
SC_LEF = os.path.join(LEF, "NangateOpenCellLibrary.macro.mod.lef")
LIB = os.path.join(PLATFORM, "lib", "NangateOpenCellLibrary_typical.lib")
SITE = "FreePDK45_38x28_10R_NP_162NW_34O"

# The register file's abstract: 3.04 x 1.4 um, one row of the platform.
RF_LEF = """\
VERSION 5.8 ;
BUSBITCHARS "[]" ;
DIVIDERCHAR "/" ;
MACRO rf
  CLASS BLOCK ;
  ORIGIN 0 0 ;
  SIZE 3.04 BY 1.4 ;
  PIN A
    DIRECTION INPUT ;
    USE SIGNAL ;
    PORT
      LAYER metal2 ;
        RECT 0 0.6 0.07 0.67 ;
    END
  END A
  PIN Y
    DIRECTION OUTPUT ;
    USE SIGNAL ;
    PORT
      LAYER metal2 ;
        RECT 2.97 0.6 3.04 0.67 ;
    END
  END Y
END rf
END LIBRARY
"""

DESIGN = """\
module top (input a, output y);
  rf u_rf (.A(a), .Y(y));
endmodule
"""

# The generator's netlist and placement, as regfile_dissolve.tcl reads
# them: one instance a line, and `<cell> <x> <y> <orient>` in DBU.
RF_NETLIST = """\
INV_X1 \\inv1 (.A(A), .ZN(n1));
INV_X1 \\inv2 (.A(n1), .ZN(n2));
INV_X1 \\inv3 (.A(n2), .ZN(Y));
"""
RF_PLACE = """\
inv1 0 0 R0
inv2 760 0 R0
inv3 1520 0 R0
"""

FLOORPLAN = f"""\
read_liberty {{{LIB}}}
read_lef {{{TECH_LEF}}}
read_lef {{{SC_LEF}}}
read_lef rf.lef
read_verilog top.v
link_design top
initialize_floorplan -die_area {{0 0 20 20}} -core_area {{2 2 18 18}} \\
  -site {SITE}
source {{{os.path.join(PLATFORM, "global_connect.tcl")}}}
global_connect
write_db floorplan.odb
"""

# The macro step: the macro placed, the register file dissolved, then
# the PDN step's global_connect.
MACRO = f"""\
source {{{os.path.join(SCRIPTS, "util.tcl")}}}
read_liberty {{{LIB}}}
read_db floorplan.odb
set block [ord::get_db_block]
set core [$block getCoreArea]
set macro [$block findInst u_rf]
$macro setOrient R0
$macro setLocation [$core xMin] [$core yMin]
$macro setPlacementStatus FIRM
source {{{os.path.join(SCRIPTS, "regfile_dissolve.tcl")}}}
global_connect
foreach inst [$block getInsts] {{
  set unsupplied 0
  foreach iterm [$inst getITerms] {{
    set type [[$iterm getMTerm] getSigType]
    if {{ $type in {{POWER GROUND}} && [$iterm getNet] eq "NULL" }} {{
      set unsupplied 1
    }}
  }}
  puts "inst [$inst getName] [$inst isDoNotTouch] $unsupplied"
}}
"""


def openroad():
    return os.environ.get("OPENROAD_EXE") or shutil.which("openroad")


def run(script, cwd, env):
    result = subprocess.run(
        [openroad(), "-no_init", "-no_splash", "-exit", script],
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


@unittest.skipUnless(openroad(), "no openroad: set OPENROAD_EXE")
class RegfileDissolveSuppliesTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(cls.tmp.cleanup)
        cwd = cls.tmp.name
        memories = os.path.join(cwd, "memories")
        os.mkdir(memories)
        files = {
            "rf.lef": RF_LEF,
            "top.v": DESIGN,
            "floorplan.tcl": FLOORPLAN,
            "macro.tcl": MACRO,
            os.path.join("memories", "regfiles.txt"): "rf\n",
            os.path.join("memories", "rf.v"): RF_NETLIST,
            os.path.join("memories", "rf.place"): RF_PLACE,
        }
        for name, text in files.items():
            with open(os.path.join(cwd, name), "w") as f:
                f.write(text)
        env = dict(
            os.environ,
            AUTO_MEMORIES="1",
            AUTO_MEMORIES_DIR=memories,
            REPORTS_DIR=cwd,
        )
        run("floorplan.tcl", cwd, env)
        cls.insts = {}
        for line in run("macro.tcl", cwd, env).splitlines():
            words = line.split()
            if len(words) == 4 and words[0] == "inst":
                cls.insts[words[1]] = (words[2] == "1", words[3] == "1")

    def test_the_macro_is_dissolved_and_its_inner_cell_is_dont_touch(self):
        self.assertNotIn("u_rf", self.insts)
        self.assertEqual(self.insts["u_rf/inv2"][0], True)

    def test_no_instance_has_a_supply_pin_on_no_net(self):
        unsupplied = [name for name, (_, u) in self.insts.items() if u]
        self.assertEqual(unsupplied, [])


if __name__ == "__main__":
    unittest.main()
