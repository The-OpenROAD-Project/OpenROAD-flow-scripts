proc check_kepler_formal { } {
  if { ![file executable $::env(KEPLER_FORMAL_EXE)] } {
    error "Kepler Formal not found. Install Kepler Formal or set KEPLER_FORMAL_EXE."
  }
}

proc lec_check_enabled { } {
  if { !$::env(LEC_CHECK) } {
    return 0
  }
  check_kepler_formal
  return 1
}

# cluster_flops merges flip-flops into multi-bit cells during placement, so
# the final netlist no longer has the flip-flops of the synthesis netlist. LEC
# compares the logic between matching flip-flops and would report a
# difference, so the check of the synthesis netlist against the final one is
# left to SEC, which does not need that matching. The repair timing check
# still runs: both of its netlists are written after the clustering.
proc lec_test_skipped { step } {
  return [expr { ![string equal $step 4_rsz] && $::env(CLUSTER_FLOPS) }]
}

proc write_lec_verilog { filename } {
  set remove_cells [find_physical_only_masters]
  lappend remove_cells {*}$::env(REMOVE_CELLS_FOR_LEC)
  set out_file $::env(RESULTS_DIR)/$filename
  write_verilog -remove_cells $remove_cells $out_file

  # Add auxiliary Verilog files (e.g., blackbox stubs) for LEC
  set out [open $out_file a]
  foreach aux_file $::env(LEC_AUX_VERILOG_FILES) {
    if { ![file exists $aux_file] } {
      close $out
      error "LEC auxiliary Verilog file not found: $aux_file"
    }
    puts $out "\n// ORFS auxiliary Verilog for Kepler LEC: $aux_file"
    set in [open $aux_file r]
    fcopy $in $out
    close $in
    puts $out ""
  }
  close $out
}

# Liberty files for kepler-formal: the ones read_liberty.tcl reads, LIB_FILES
# plus the AUTO_MEMORIES views. Without the latter the generated macros are
# unknown cells and netlist loading stops.
proc formal_lib_files { } {
  return [concat $::env(LIB_FILES) [auto_memories_views .lib]]
}

proc write_lec_script { step file1 file2 } {
  # Exclude select Liberty files from being passed to kepler-formal
  foreach lib_to_remove $::env(REMOVE_LIBS_FOR_LEC) {
    set remove_libs_set($lib_to_remove) 1
  }
  set lib_list [lmap item [formal_lib_files] {
    if { [info exists remove_libs_set($item)] } { continue }
    set item
  }]
  set outfile [open "$::env(OBJECTS_DIR)/${step}_lec_test.yml" w]
  puts $outfile "format: verilog"
  # Compare what matches when registers exist in one netlist only
  puts $outfile "allow-boundary-mismatch: true"
  puts $outfile "input_paths:"
  puts $outfile "  - $::env(RESULTS_DIR)/${file1}"
  puts $outfile "  - $::env(RESULTS_DIR)/${file2}"
  puts $outfile "liberty_files:"
  foreach libFile $lib_list {
    puts $outfile " - $libFile"
  }
  puts $outfile "log_file: $::env(LOG_DIR)/${step}_lec_check.log"
  close $outfile
}

# Hardened sub-blocks (BLOCKS) enter the parent netlist as timing-only
# abstracts with no logic model, so a formal check would treat every output
# cone that reaches one as opaque. Return the instance paths of all block
# instances in the loaded design; both netlists come from the same run, so the
# same path exists in both and each instance can be paired with itself.
# Escapes every unescaped `/` in an instance name as `\/`, the OpenSTA SDC
# convention kepler-formal reads: `/` separates hierarchy levels and `\/` is a
# literal slash inside one name. Existing escapes are kept as they are.
proc formal_escape_slashes { name } {
  set escaped ""
  set length [string length $name]
  for { set i 0 } { $i < $length } { incr i } {
    set ch [string index $name $i]
    if { $ch eq "\\" } {
      incr i
      append escaped "\\" [string index $name $i]
    } elseif { $ch eq "/" } {
      append escaped "\\/"
    } else {
      append escaped $ch
    }
  }
  return $escaped
}

# Mirrors dbNetwork::stripParentPrefix: in a hierarchical database write_verilog
# names a leaf by what follows the last unescaped `/` of its database name.
proc formal_strip_parent_prefix { name } {
  set pos [string last "/" $name]
  while { $pos >= 0 } {
    if { $pos == 0 || [string index $name [expr { $pos - 1 }]] ne "\\" } {
      return [string range $name [expr { $pos + 1 }] end]
    }
    set pos [string last "/" $name [expr { $pos - 2 }]]
  }
  return $name
}

# Boundary path of a block instance exactly as write_verilog names it: in a flat
# database the whole instance name is one leaf (`\u0/r0 ` in Verilog, so the
# path is `u0\/r0`); in a hierarchical database the leaf keeps its module
# instance path and loses the parent prefix. Paths are never reinterpreted.
proc formal_boundary_path { inst } {
  set name [$inst getName]
  set prefix ""
  if { [[ord::get_db] hasHierarchy] } {
    set mod_inst [[$inst getModule] getModInst]
    if { $mod_inst ne "NULL" } {
      set prefix "[$mod_inst getHierarchicalName]/"
    }
    set name [formal_strip_parent_prefix $name]
  }
  return "$prefix[formal_escape_slashes $name]"
}

# Hard macros are proof boundaries: the instances of the masters listed in
# BLOCKS, and every instance of a BLOCK-class master (SRAM macros, hardened
# sub-blocks). A macro is the same cell in both netlists, so only its
# connections need checking; expanding its contents into state would only make
# the proof slower. Macros without signal pins, such as layout markers, have
# nothing to compare and may be in the final netlist only, so they are left out.
proc formal_block_instance_paths { } {
  set paths {}
  set block [ord::get_db_block]
  foreach inst [$block getInsts] {
    set master [$inst getMaster]
    if {
      ([$master isBlock] || [lsearch -exact $::env(BLOCKS) [$master getName]] >= 0)
      && [has_signal_pins $master]
    } {
      lappend paths [formal_boundary_path $inst]
    }
  }
  return [lsort $paths]
}

proc formal_yaml_quote { text } {
  return "\"[string map {\\ \\\\ \" \\\"} $text]\""
}

proc write_sec_script { step file1 file2 } {
  set outfile [open "$::env(OBJECTS_DIR)/${step}_sec_test.yml" w]
  puts $outfile "format: verilog"
  puts $outfile "verification: sec"
  puts $outfile "sec_engine: pdr"
  puts $outfile "input_paths:"
  puts $outfile "  - $::env(RESULTS_DIR)/${file1}"
  puts $outfile "  - $::env(RESULTS_DIR)/${file2}"
  puts $outfile "liberty_files:"
  foreach libFile [formal_lib_files] {
    puts $outfile " - $libFile"
  }
  # Each macro instance becomes a proof boundary: its input pins are compared
  # across the two netlists and its output pins are shared free inputs, so the
  # macro is checked as a black box instead of hiding the cones behind it.
  set boundaries [formal_block_instance_paths]
  if { [llength $boundaries] > 0 } {
    puts $outfile "set_as_boundary:"
    foreach path $boundaries {
      set quoted [formal_yaml_quote $path]
      puts $outfile "  - \[$quoted, $quoted\]"
    }
  }
  puts $outfile "log_file: $::env(LOG_DIR)/${step}_sec_check.log"
  close $outfile
}

proc formal_check_label { step } {
  if { [string equal $step 4_rsz] } {
    return "Repair timing output"
  }
  return "Global output"
}

# Run kepler-formal through run_command.py, as the flow runs yosys and
# openroad, so its stdout and elapsed time/peak memory land in
# $LOG_DIR/${step}_${kind}.log. kepler-formal still writes its detailed
# log to the ${step}_${kind}_check.log named in its config.
proc run_kepler_formal { step kind } {
  set log $::env(LOG_DIR)/${step}_${kind}.log
  try {
    # Keep the elapsed-time report on stderr so exec does not treat it as an error.
    exec {*}$::env(RUN_CMD) --log $log -- \
      {*}$::env(KEPLER_FORMAL_EXE) --config $::env(OBJECTS_DIR)/${step}_${kind}_test.yml \
      2>@ stderr
  } trap CHILDSTATUS { msg opts } {
    set f [open $log r]
    set tail [lrange [split [string trimright [read $f]] "\n"] end-9 end]
    close $f
    set status [lindex [dict get $opts -errorcode] 2]
    error "Kepler Formal [string toupper $kind] check of $step failed (exit status $status).\
      Last lines of $log:\n  [join $tail "\n  "]"
  }
}

# Returns a message when LEC skipped outputs because their logic reads
# registers that only one netlist has, and an empty string otherwise. Such a
# mismatch is not a difference: LEC cannot compare these outputs.
proc lec_mismatch_message { step } {
  set in [open $::env(LOG_DIR)/${step}_lec_check.log r]
  set log [read $in]
  close $in
  if { [string first "due to unsupported variable" $log] < 0 } {
    return ""
  }
  set message "LEC incomplete: boundary mismatch"
  set sizes {common inputs: (\d+)\n[^\n]*diff0 inputs: (\d+)\n[^\n]*diff1 inputs: (\d+)}
  if { [regexp $sizes $log -> common only1 only2] } {
    append message " (design1 [expr { $common + $only1 }],\
      design2 [expr { $common + $only2 }], $common matched)"
  }
  append message "."
  # SEC compares the final netlist, and SEC_CHECK is not a variable of cts
  if { ![string equal $step 4_rsz] } {
    if { $::env(SEC_CHECK) } {
      append message " Unmatched logic is left to SEC."
    } else {
      append message " SEC is off, so unmatched logic is not checked."
    }
  }
  return $message
}

proc run_lec_test { step file1 file2 } {
  if { [lec_test_skipped $step] } {
    puts "[formal_check_label $step] lec test skipped with CLUSTER_FLOPS=1: use SEC_CHECK=1"
    return
  }
  check_kepler_formal
  write_lec_script $step $file1 $file2
  run_kepler_formal $step lec
  try {
    set count [exec grep -c "Found difference" $::env(LOG_DIR)/${step}_lec_check.log]
  } trap CHILDSTATUS {results options} {
    # This block executes if grep returns a non-zero exit code
    set count 0
  }
  set label [formal_check_label $step]
  if { $count > 0 } {
    error "$label failed lec test"
  }
  set mismatch [lec_mismatch_message $step]
  if { $mismatch ne "" } {
    puts $mismatch
  } else {
    puts "$label passed lec test"
  }
}

proc run_sec_test { step file1 file2 } {
  check_kepler_formal
  write_sec_script $step $file1 $file2
  run_kepler_formal $step sec
  try {
    set count [exec grep -c "SEC found a counterexample" $::env(LOG_DIR)/${step}_sec_check.log]
  } trap CHILDSTATUS {results options} {
    # This block executes if grep returns a non-zero exit code
    set count 0
  }
  if { $count > 0 } {
    error "Global output failed sec test"
  } else {
    puts "Global output passed sec test"
  }
}
