yosys -import

source $::env(SCRIPTS_DIR)/util.tcl
erase_non_stage_variables synth

# If using a cached, gate level netlist, then copy over to the results dir with
# preserve timestamps flag set. If you don't, subsequent runs will cause the
# floorplan step to be re-executed.
#
# Plain cp + touch -r rather than cp -p: -p also preserves mode, which makes
# cp copy ACLs. That fails with EOPNOTSUPP when the source is on an NFSv4
# mount (every file there carries a system.nfs4_acl xattr) and the
# destination filesystem, e.g. ext4 or tmpfs, cannot store it. Only the
# timestamps matter for make's up-to-date checks; touch -r preserves them
# with nanosecond precision and, unlike cp --preserve=timestamps, is
# portable to macOS/BSD.
if { $::env(SYNTH_NETLIST_FILES) ne "" } {
  if { [llength $::env(SYNTH_NETLIST_FILES)] == 1 } {
    log_cmd exec cp $::env(SYNTH_NETLIST_FILES) $::env(RESULTS_DIR)/1_2_yosys.v
    log_cmd exec touch -r $::env(SYNTH_NETLIST_FILES) \
      $::env(RESULTS_DIR)/1_2_yosys.v
  } else {
    # The date should be the most recent date of the files, but to
    # keep things simple we just use the creation date
    log_cmd exec cat {*}$::env(SYNTH_NETLIST_FILES) > $::env(RESULTS_DIR)/1_2_yosys.v
  }
  foreach report $::env(CACHED_REPORTS) {
    set dst $::env(REPORTS_DIR)/[file tail $report]
    log_cmd exec cp $report $dst
    log_cmd exec touch -r $report $dst
  }
  exit
}

proc read_checkpoint { file } {
  # We are reading a Yosys checkpoint
  if { [file extension $file] eq ".json" } {
    read_json $file
  } else {
    read_rtlil $file
  }
}

# AUTO_MEMORIES: what synthesis does to the modules util.tcl's
# auto_memories_blackboxes names; see docs/user/AutoMemories.md.
source $::env(SCRIPTS_DIR)/memories/check_blackboxed.tcl
source $::env(SCRIPTS_DIR)/memories/max_bits.tcl
source $::env(SCRIPTS_DIR)/memories/drop_parameters.tcl

proc read_auto_memories_inline { } {
  foreach m [auto_memories_names inline.txt] {
    # A parameterized RTL module (ibex_register_file_ff #(...)) is
    # instantiated with parameters the generated netlist has no
    # declaration for, which hierarchy refuses. The netlist is that module
    # at the instance's widths, as regfile_ram.py's port check has
    # confirmed: drop the parameters from its instances.
    auto_memories_drop_parameters [list $m]
    read_verilog -overwrite "$::env(AUTO_MEMORIES_DIR)/$m.v"
  }
}

proc read_design_sources { } {
  # We are reading Verilog sources
  source $::env(SCRIPTS_DIR)/synth_stdcells.tcl

  # Setup verilog include directories
  set vIdirsArgs ""
  foreach dir $::env(VERILOG_INCLUDE_DIRS) {
    lappend vIdirsArgs "-I$dir"
  }
  set vIdirsArgs [join $vIdirsArgs]

  if { $::env(SYNTH_HDL_FRONTEND) eq "slang" } {
    # Yosys >= 0.67 can build read_slang in (frontends/slang), while the
    # Bazel Central Registry Yosys installed by etc/yosys ships it as a
    # plugin in share/yosys/plugins/slang.so. `plugin -i` loads it when
    # read_slang is not built in, so a build system can supply either one.
    if { [info commands read_slang] eq "" } {
      plugin -i slang
    }
    set slang_args [list \
      -D SYNTHESIS --keep-hierarchy --compat=vcs --ignore-assertions --top $::env(DESIGN_NAME) \
      {*}$vIdirsArgs {*}$::env(VERILOG_DEFINES)]

    # slang requires all files at once
    lappend slang_args {*}[synth_verilog_files]

    # Add clock gate cell definition, if available
    if { $::env(CLKGATE_MAP_FILE) ne "" } {
      lappend slang_args $::env(CLKGATE_MAP_FILE)
    }

    # Apply top-level parameters
    dict for {key value} [env_var_or_empty VERILOG_TOP_PARAMS] {
      lappend slang_args -G "$key=$value"
    }

    # Automatically blackbox macros from ADDITIONAL_LIBS so that
    # any competing Verilog definitions in the source files are
    # ignored in favor of the liberty view, consistent with the
    # behavior of the builtin Verilog frontend.
    if { $::env(ADDITIONAL_LIBS) ne "" } {
      foreach m [get_liberty_cell_names] {
        lappend slang_args --blackboxed-module "$m"
      }
    }

    # Apply module blackboxing based on module names as they appear
    # in the input, that is before any module name mangling done
    # by elaboration and synthesis
    foreach m $::env(SYNTH_BLACKBOXES) {
      lappend slang_args --blackboxed-module "$m"
    }

    # Blackbox AUTO_MEMORIES-detected memory modules so their generated
    # liberty view wins over their behavioral bodies.
    foreach m [concat [auto_memories_blackboxes] [auto_memories_names inline.txt]] {
      lappend slang_args --blackboxed-module "$m"
    }

    # Add user arguments
    lappend slang_args {*}$::env(SYNTH_SLANG_ARGS)

    yosys read_slang {*}$slang_args
    set cores [auto_memories_names regfile_cores.txt]
    set sourced {}
    foreach m [auto_memories_blackboxes] {
      if { [lsearch -exact $cores $m] < 0 } {
        lappend sourced $m
      }
    }
    auto_memories_check_blackboxed $sourced
    auto_memories_drop_parameters $sourced
    read_auto_memories_inline

    # Workaround for yosys-slang#119
    setattr -unset init
  } elseif { $::env(SYNTH_HDL_FRONTEND) eq "verific" } {
    # VERILOG_FILES may hold VHDL, read by its extension. Prepare sources once
    # so SYNTH_VERILOG_SURGERY runs a single time.
    set verilog_files [synth_verilog_files]
    set vhdl_files [lsearch -all -inline -nocase -regexp $verilog_files {\.vhdl?$}]
    set sv_files [lsearch -all -inline -not -nocase -regexp $verilog_files {\.vhdl?$}]
    if { [llength $vhdl_files] > 0 } {
      log_cmd verific -vhdl {*}$vhdl_files
    }
    if { [llength $sv_files] > 0 } {
      if { $::env(VERILOG_INCLUDE_DIRS) ne "" } {
        log_cmd verific -vlog-incdir {*}$::env(VERILOG_INCLUDE_DIRS)
      }
      if { $::env(VERILOG_DEFINES) ne "" } {
        set vlog_defines {}
        foreach tok $::env(VERILOG_DEFINES) {
          if { $tok ne "-D" } {
            lappend vlog_defines [regsub {^-D} $tok {}]
          }
        }
        if { [llength $vlog_defines] > 0 } {
          log_cmd verific -vlog-define {*}$vlog_defines
        }
      }
      log_cmd verific -sv2012 {*}$sv_files
    }
    log_cmd verific -import -no-split-complex-ports $::env(DESIGN_NAME)

    dict for {key value} [env_var_or_empty VERILOG_TOP_PARAMS] {
      # Apply top-level parameters
      chparam -set $key $value $::env(DESIGN_NAME)
    }

    if { $::env(SYNTH_BLACKBOXES) ne "" } {
      error "Non-empty SYNTH_BLACKBOXES unsupported with HDL frontend \"verific\""
    }
    if { [llength [concat [auto_memories_blackboxes] [auto_memories_names inline.txt]]] > 0 } {
      error "AUTO_MEMORIES unsupported with HDL frontend \"$::env(SYNTH_HDL_FRONTEND)\""
    }
  } elseif { $::env(SYNTH_HDL_FRONTEND) eq "" } {
    verilog_defaults -push
    if { $::env(VERILOG_DEFINES) ne "" } {
      verilog_defaults -add {*}$::env(VERILOG_DEFINES)
    }
    foreach file [synth_verilog_files] {
      read_verilog -defer -sv {*}$vIdirsArgs $file
    }
    # Read platform specific mapfile for OPENROAD_CLKGATE cells
    if { $::env(CLKGATE_MAP_FILE) ne "" } {
      read_verilog -defer $::env(CLKGATE_MAP_FILE)
    }
    verilog_defaults -pop

    dict for {key value} [env_var_or_empty VERILOG_TOP_PARAMS] {
      # Apply top-level parameters
      chparam -set $key $value $::env(DESIGN_NAME)
    }

    # AUTO_MEMORIES blackboxing runs before `hierarchy -check`: a
    # memory wrapper may instantiate modules the sources never define
    # (the behavioral body is being discarded anyway), so the check is
    # only meaningful after the bodies are gone.
    set auto_blackboxes [auto_memories_blackboxes]
    if { [llength $auto_blackboxes] > 0 } {
      hierarchy -top $::env(DESIGN_NAME)
      # Not checked with auto_memories_check_blackboxed: slang is the
      # supported frontend for AUTO_MEMORIES.
      foreach m $auto_blackboxes {
        blackbox $m
      }
      hierarchy -check -top $::env(DESIGN_NAME)
    }
    if { [llength [auto_memories_names inline.txt]] > 0 } {
      read_auto_memories_inline
      hierarchy -check -top $::env(DESIGN_NAME)
    }
    if { $::env(SYNTH_BLACKBOXES) ne "" } {
      hierarchy -check -top $::env(DESIGN_NAME)
      foreach m $::env(SYNTH_BLACKBOXES) {
        blackbox $m
      }
    }
  } else {
    error "Unrecognized HDL frontend: $::env(SYNTH_HDL_FRONTEND)"
  }
}

if { $::env(ABC_SCRIPT) ne "" } {
  puts "Using ABC script $::env(ABC_SCRIPT)."
  set abc_script $::env(ABC_SCRIPT)
} elseif { $::env(ABC_AREA) } {
  puts "Using ABC area script."
  set abc_script $::env(SCRIPTS_DIR)/abc_area.script
} else {
  puts "Using ABC speed script."
  set abc_script $::env(SCRIPTS_DIR)/abc_speed.script
}

# Create argument list for stat
set lib_args ""
foreach lib $::env(LIB_FILES) {
  append lib_args "-liberty $lib "
}

# Technology mapping reads each liberty file whole, every time it runs.
# A macro's timing model is no mapping target: leave SYNTH_MACRO_LIBS out.
set all_libs [lmap lib $::env(LIB_FILES) { file normalize $lib }]
set macro_libs [lmap lib $::env(SYNTH_MACRO_LIBS) { file normalize $lib }]
foreach lib $macro_libs {
  if { $lib ni $all_libs } {
    error "SYNTH_MACRO_LIBS: $lib is not in LIB_FILES"
  }
}
set map_lib_args ""
foreach lib $::env(LIB_FILES) {
  if { [file normalize $lib] ni $macro_libs } {
    append map_lib_args "-liberty $lib "
  }
}

# Exclude dont_use cells. This includes macros that are specified via
# LIB_FILES and ADDITIONAL_LIBS that are included in LIB_FILES.
set lib_dont_use_args ""
foreach cell $::env(DONT_USE_CELLS) {
  lappend lib_dont_use_args -dont_use $cell
}
# Never map logic onto a hardened block. A block's timing model gives a
# constant output a function, and ABC would take the block for a gate.
foreach block $::env(BLOCKS) {
  lappend lib_dont_use_args -dont_use $block
}

# Technology mapping for cells
set abc_args [list -script $abc_script \
  {*}$map_lib_args {*}$lib_dont_use_args -constr $::env(OBJECTS_DIR)/abc.constr]

set constr [open $::env(OBJECTS_DIR)/abc.constr w]
puts $constr "set_driving_cell $::env(ABC_DRIVER_CELL)"
puts $constr "set_load $::env(ABC_LOAD_IN_FF)"
close $constr

proc convert_liberty_areas { } {
  cellmatch -derive_luts =A:liberty_cell
  # find a reference nand2 gate
  set found_cell ""
  set found_cell_area ""
  # iterate over all cells with a nand2 signature
  foreach cell [tee -q -s result.string select -list-mod =*/a:lut=4'b0111 %m] {
    if { ![rtlil::has_attr -mod $cell area] } {
      puts "Cell $cell missing area information"
      continue
    }
    set area [rtlil::get_attr -string -mod $cell area]
    if { $found_cell eq "" || $area < $found_cell_area } {
      set found_cell $cell
      set found_cell_area $area
    }
  }
  if { $found_cell eq "" } {
    error "reference nand2 cell not found"
  }

  # convert the area on all Liberty cells to a gate number equivalent
  foreach box [tee -q -s result.string select -list-mod =A:area =A:liberty_cell %i] {
    if { [rtlil::has_attr -mod $box blackbox] } {
      set gate_eq 0
    } else {
      set area [rtlil::get_attr -mod -string $box area]
      set gate_eq [expr { int($area / $found_cell_area) }]
    }
    rtlil::set_attr -mod -uint $box gate_cost_equivalent $gate_eq
  }

  # An AUTO_MEMORIES macro is a blackbox from the RTL's own module, not a
  # Liberty cell: it costs its generated view's area, or
  # keep_hierarchy -min_cost refuses it ("Missing cost information on
  # instanced blackbox"). Its view is not read in its place, as its pins
  # need not be the module's (FakeRAM uses its own names).
  # One name per line, not a Tcl list: yosys lists an escaped module with
  # its leading backslash (`\1d_ram`), which list parsing reads as an
  # escape, and blackboxes.txt names it as read_slang takes it (`1d_ram`).
  set modules {}
  foreach line [split [tee -q -s result.string select -list-mod =*] "\n"] {
    set line [string trim $line]
    if { $line ne "" } {
      lappend modules [regsub {^\\} $line {}]
    }
  }
  dict for {m area} [auto_memories_areas] {
    if { [lsearch -exact $modules $m] < 0 } {
      # slang imports a blackboxed module only where it is instanced
      continue
    }
    if { ![rtlil::has_attr -mod $m blackbox] } {
      # e.g. slang's per-instance `<definition>$<instance path>`, which
      # --blackboxed-module does not match: the body was elaborated
      error "AUTO_MEMORIES macro $m is in the design but was not\
        blackboxed; its name does not match the module's definition"
    }
    rtlil::set_attr -mod -uint $m gate_cost_equivalent 0
  }
}
