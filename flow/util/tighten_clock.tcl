# Measure clock periods, waveforms, types, and setup worst slack in OpenROAD
# for a completed checkpoint and an optional list of candidate probe SDC files.

proc json_escape { text } {
  set escaped [string map {\\ \\\\ \" \\\" \b \\b \f \\f \n \\n \r \\r \t \\t} $text]
  set out ""
  foreach ch [split $escaped ""] {
    scan $ch %c code
    if { $code < 32 } {
      append out [format "\\u%04x" $code]
    } else {
      append out $ch
    }
  }
  return $out
}

proc format_json_float { value } {
  if { $value eq "" } {
    return "null"
  }
  if { ![string is double -strict $value] || $value != $value || abs($value) >= 1e29 } {
    return "null"
  }
  return [format "%.17g" $value]
}

proc split_non_empty_lines { raw } {
  set items [list]
  foreach item [split $raw "\n"] {
    if { $item ne "" } {
      lappend items $item
    }
  }
  return $items
}

proc has_orfs_make_env { } {
  set required {PLATFORM_DIR LIB_FILES CORNERS LAYER_PARASITICS_FILE WIRE_LOAD_MODEL LIB_MODEL}
  foreach var $required {
    if { ![info exists ::env($var)] } {
      return 0
    }
  }
  return [expr { $::env(PLATFORM_DIR) ne "" }]
}

proc load_checkpoint_for_measure { odb sdc spef libs } {
  if { [has_orfs_make_env] } {
    uplevel #0 [list source $::env(SCRIPTS_DIR)/load.tcl]
    load_design_from [file dirname $odb] [file tail $odb] $sdc
    if { [regexp {^([0-9])_(?:([0-9])_)?} [file tail $odb]] } {
      set stage_num [lindex [extract_stage $odb] 0]
      if { $stage_num >= 4 } {
        log_cmd set_propagated_clock [all_clocks]
      }
    }
    if { $spef ne "" } {
      log_cmd read_spef $spef
    } else {
      orfs_load_parasitics [file rootname [file tail $odb]]
    }
    return
  }

  uplevel #0 [list source $::env(SCRIPTS_DIR)/util.tcl]
  uplevel #0 [list source $::env(SCRIPTS_DIR)/report_metrics.tcl]
  if { [llength $libs] == 0 } {
    error "standalone OpenROAD measurement requires --lib (or run via 'make tighten_clock')"
  }
  foreach lib $libs {
    log_cmd read_liberty $lib
  }
  log_cmd read_db $odb
  log_cmd read_sdc $sdc
  if { [grt::design_is_placed] && [regexp {^([0-9])_(?:([0-9])_)?} [file tail $odb]] } {
    set stage_num [lindex [extract_stage $odb] 0]
    if { $stage_num >= 4 } {
      log_cmd set_propagated_clock [all_clocks]
    }
  }
  if { $spef ne "" } {
    log_cmd read_spef $spef
  } elseif { [grt::design_is_placed] } {
    error "standalone measurement on a placed or routed checkpoint requires --spef\
      (or run via 'make tighten_clock' so platform RC rules are loaded)"
  }
}

proc snapshot_clocks_json { include_slack } {
  sta::update_generated_clks
  if { $include_slack } {
    sta::find_timing
  }
  set entries [list]
  foreach clk [sta::sort_by_name [all_clocks]] {
    set name [get_name $clk]
    set period_ui [sta::time_sta_ui [$clk period]]
    set wf_items [list]
    foreach edge_time [$clk waveform] {
      lappend wf_items [format_json_float [sta::time_sta_ui $edge_time]]
    }
    set fields [list \
      "\"period\": [format_json_float $period_ui]" \
      "\"waveform\": \[[join $wf_items ", "]\]"]
    if { $include_slack } {
      set is_virtual [expr { [$clk is_virtual] ? "true" : "false" }]
      set is_generated [expr { [$clk is_generated] ? "true" : "false" }]
      set is_propagated [expr { [$clk is_propagated] ? "true" : "false" }]
      set slack [clock_setup_worst_slack $clk]
      lappend fields \
        "\"is_virtual\": $is_virtual" \
        "\"is_generated\": $is_generated" \
        "\"is_propagated\": $is_propagated" \
        "\"slack\": [format_json_float $slack]"
    }
    lappend entries "\"[json_escape $name]\": { [join $fields ", "] }"
  }
  return "{ [join $entries ", "] }"
}

proc measure_probes_json { probe_paths } {
  set items [list]
  foreach probe_path $probe_paths {
    set existing_clks [all_clocks]
    if { [llength $existing_clks] > 0 } {
      delete_clock $existing_clks
    }
    if { [catch { log_cmd read_sdc $probe_path } err] } {
      lappend items "{ \"path\": \"[json_escape $probe_path]\",\
        \"error\": \"[json_escape $err]\", \"clocks\": null }"
    } else {
      set probe_clks [snapshot_clocks_json 0]
      lappend items "{ \"path\": \"[json_escape $probe_path]\",\
        \"error\": null, \"clocks\": $probe_clks }"
    }
  }
  return "\[[join $items ", "]\]"
}

proc tighten_clock_main { odb sdc spef libs probes result_json } {
  load_checkpoint_for_measure $odb $sdc $spef $libs

  set time_unit "[sta::unit_scale_abbreviation time]s"
  set base_clocks [snapshot_clocks_json 1]
  set probe_results [measure_probes_json $probes]

  set fh [open $result_json w]
  puts $fh "{"
  puts $fh "  \"time_unit\": \"[json_escape $time_unit]\","
  puts $fh "  \"clocks\": $base_clocks,"
  puts $fh "  \"probes\": $probe_results"
  puts $fh "}"
  close $fh
}

tighten_clock_main \
  $::env(TIGHTEN_CLOCK_ODB) \
  $::env(TIGHTEN_CLOCK_SDC) \
  $::env(TIGHTEN_CLOCK_SPEF) \
  [split_non_empty_lines $::env(TIGHTEN_CLOCK_LIBS)] \
  [split_non_empty_lines $::env(TIGHTEN_CLOCK_PROBES)] \
  $::env(TIGHTEN_CLOCK_RESULT_JSON)
