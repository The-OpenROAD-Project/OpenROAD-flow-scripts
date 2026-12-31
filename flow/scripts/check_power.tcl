# Sanity checks for report_power. Flags power numbers that look normal but
# are not: memories, macros or blocks counted as 0 W, default activity,
# missing parasitics, totals that do not add up. Read-only: it changes no
# result.
#
#   check_power [-scene scene] [-verbose] [-max_list count]
#               [-min_annotated_pct pct] [-report_file file]
#
# Prints one PASS/WARN/FAIL line per check (appended to -report_file when
# given) and returns {fail_count warn_count}.

proc check_power { args } {
  sta::parse_key_args "check_power" args \
    keys {-scene -max_list -min_annotated_pct -report_file} flags {-verbose}
  sta::check_argc_eq0 "check_power" $args

  set scene [sta::parse_scene keys]
  set max_list 10
  if { [info exists keys(-max_list)] } {
    set max_list $keys(-max_list)
  }
  if { [info exists flags(-verbose)] } {
    set max_list -1
  }
  set min_annotated_pct 90.0
  if { [info exists keys(-min_annotated_pct)] } {
    set min_annotated_pct $keys(-min_annotated_pct)
  }

  set results [power_check::run $scene $min_annotated_pct]
  set fails [power_check::count $results FAIL]
  set warns [power_check::count $results WARN]
  set passes [power_check::count $results PASS]
  set summary "check_power summary: $fails FAIL, $warns WARN, $passes PASS"
  set text [power_check::format_results $results $max_list]
  if { [info exists keys(-report_file)] } {
    set stream [open $keys(-report_file) a]
    puts $stream $text
    puts $stream $summary
    close $stream
  } else {
    puts $text
  }
  puts $summary
  return [list $fails $warns]
}

namespace eval power_check {
# Each check returns a list of results {status name message items}.
proc run { scene min_annotated_pct } {
  set insts [sta::network_leaf_instances]
  # Per-instance power: {internal switching leakage total}
  set inst_powers [dict create]
  foreach inst $insts {
    dict set inst_powers $inst [sta::instance_power $inst $scene]
  }
  return [concat \
    [list [list INFO check_power "[llength $insts] leaf instances" {}]] \
    [check_black_boxes $insts] \
    [check_macro_power $insts $inst_powers] \
    [check_zero_power_cells $insts $inst_powers] \
    [check_activity_source $insts $min_annotated_pct] \
    [check_zero_switching $insts $inst_powers] \
    [check_parasitics] \
    [check_totals $scene $inst_powers]]
}

proc count { results status } {
  set n 0
  foreach result $results {
    if { [lindex $result 0] eq $status } {
      incr n
    }
  }
  return $n
}

# max_list < 0 lists every item.
proc format_results { results max_list } {
  set lines {}
  foreach result $results {
    lassign $result status name msg items
    lappend lines [format "\[%s\] %-16s %s" $status $name $msg]
    set shown $items
    if { $max_list >= 0 && [llength $items] > $max_list } {
      set shown [lrange $items 0 [expr { $max_list - 1 }]]
    }
    foreach item $shown {
      lappend lines "         $item"
    }
    set hidden [expr { [llength $items] - [llength $shown] }]
    if { $hidden > 0 } {
      lappend lines "         ... $hidden more (use -verbose)"
    }
  }
  return [join $lines "\n"]
}

proc inst_label { inst } {
  return "[get_full_name $inst] ([get_property $inst ref_name])"
}

proc is_nan { value } {
  return [expr { [string is double -strict $value] && $value != $value }]
}

proc is_macro { inst } {
  return [expr { [get_property $inst is_macro] || [get_property $inst is_memory] }]
}

proc has_pins { inst } {
  return [expr { [llength [get_pins -quiet -of_objects $inst]] > 0 }]
}

proc has_liberty_cell { inst } {
  set cell [get_property $inst liberty_cell]
  return [expr { $cell ne "NULL" && $cell ne "" }]
}

# LEF class of the instance master (COVER, PAD_INPUT, BLOCK, ...) in
# OpenROAD; "" in standalone OpenSTA.
proc master_type { inst } {
  if { [info commands ::ord::get_db] eq "" } {
    return ""
  }
  set master [[ord::get_db] findMaster [get_property $inst ref_name]]
  if { $master eq "NULL" } {
    return ""
  }
  return [$master getType]
}

proc count_items { counts } {
  set items {}
  dict for {name n} $counts {
    lappend items "$name x$n"
  }
  return $items
}

proc dict_total { counts } {
  set total 0
  dict for {name n} $counts {
    incr total $n
  }
  return $total
}

# Instances with no liberty cell (black boxes) count as 0 W. One with
# signal pins is missing logic, e.g. an SRAM whose liberty was not read.
# Pinless ones (tap, filler) and LEF COVER cells (bond pads, bumps) are
# physical only.
proc check_black_boxes { insts } {
  set signal {}
  set physical [dict create]
  foreach inst $insts {
    if { ![has_liberty_cell $inst] } {
      if { [has_pins $inst] && ![string match COVER* [master_type $inst]] } {
        lappend signal [inst_label $inst]
      } else {
        dict incr physical [get_property $inst ref_name]
      }
    }
  }
  if { [llength $signal] > 0 } {
    return [list [list FAIL black_boxes "[llength $signal] instances with signal pins\
      have no liberty cell and count as 0 W" $signal]]
  }
  set n [dict_total $physical]
  if { $n > 0 } {
    return [list [list PASS black_boxes "no logic black boxes ($n physical-only\
      instances ignored: pinless or COVER)" [count_items $physical]]]
  }
  return [list [list PASS black_boxes "every instance has a liberty cell" {}]]
}

# Memories, macros and hierarchical blocks with no power data count as
# 0 W with no warning, which looks the same as a design without them.
proc check_macro_power { insts inst_powers } {
  set macros 0
  set zero {}
  set no_leak {}
  set no_internal {}
  foreach inst $insts {
    if { [is_macro $inst] } {
      incr macros
      lassign [dict get $inst_powers $inst] internal switching leakage total
      if { $total == 0.0 } {
        lappend zero [inst_label $inst]
      } else {
        if { $leakage == 0.0 } {
          lappend no_leak [inst_label $inst]
        }
        if { $internal == 0.0 } {
          lappend no_internal [inst_label $inst]
        }
      }
    }
  }
  if { $macros == 0 } {
    return [list [list PASS macro_power "no memory or macro instances" {}]]
  }
  set results {}
  if { [llength $zero] > 0 } {
    lappend results [list FAIL macro_power "[llength $zero] of $macros memory/macro\
      instances report 0 W (no power data in liberty?)" $zero]
  }
  if { [llength $no_leak] > 0 } {
    lappend results [list WARN macro_power "[llength $no_leak] memory/macro\
      instances have 0 leakage power" $no_leak]
  }
  if { [llength $no_internal] > 0 } {
    lappend results [list WARN macro_power "[llength $no_internal] memory/macro\
      instances have 0 internal power" $no_internal]
  }
  if { [llength $results] == 0 } {
    lappend results [list PASS macro_power "$macros memory/macro instances have\
      power data" {}]
  }
  return $results
}

# Standard cells with neither internal nor leakage power usually have no
# power models in liberty. Pinless cells (filler, tap, decap) are skipped.
proc check_zero_power_cells { insts inst_powers } {
  set counts [dict create]
  set physical 0
  foreach inst $insts {
    if { [has_liberty_cell $inst] && ![is_macro $inst] } {
      lassign [dict get $inst_powers $inst] internal switching leakage total
      if { $internal == 0.0 && $leakage == 0.0 } {
        if { [has_pins $inst] } {
          dict incr counts [get_property $inst ref_name]
        } else {
          incr physical
        }
      }
    }
  }
  set skipped ""
  if { $physical > 0 } {
    set skipped " ($physical pinless physical-only instances skipped)"
  }
  if { [dict size $counts] == 0 } {
    return [list [list PASS zero_power_cells "all standard cells have power\
      data$skipped" {}]]
  }
  return [list [list WARN zero_power_cells "[dict_total $counts] instances of\
    [dict size $counts] cell types with signal pins have 0 internal and 0 leakage\
    power (tie cells are expected here)$skipped" [count_items $counts]]]
}

# Activity on instance output pins, by origin. Power from default activity
# is a guess. Macro outputs with no liberty function get the default input
# activity.
proc check_activity_source { insts min_annotated_pct } {
  set origins [dict create]
  set macro_defaults {}
  foreach inst $insts {
    set macro [is_macro $inst]
    foreach pin [get_pins -quiet -of_objects $inst] {
      if { [get_property $pin direction] eq "output" } {
        set origin [lindex [get_property $pin activity] 2]
        dict incr origins $origin
        if { $macro && $origin eq "input" } {
          lappend macro_defaults [get_full_name $pin]
        }
      }
    }
  }
  set histogram {}
  dict for {origin n} $origins {
    lappend histogram "$origin $n"
  }
  # Top-level input ports are not instance pins; the annotation summary
  # counts them.
  sta::with_output_to_variable summary { report_activity_annotation }
  set annotated 0
  set unannotated 0
  foreach line [split $summary "\n"] {
    if { [regexp {^(vcd|saif|simulation)\s+(\d+)} $line -> kind n] } {
      incr annotated $n
    } elseif { [regexp {^unannotated\s+(\d+)} $line -> n] } {
      set unannotated $n
    }
  }

  set results {}
  if { $annotated == 0 } {
    lappend results [list WARN activity_source "no vcd/saif/simulation activity:\
      power uses default or user-set input activity (default 0.1 per clock period,\
      duty 0.5)" $histogram]
  } else {
    set pct [expr { 100.0 * $annotated / ($annotated + $unannotated) }]
    set msg [format "%.1f%% of pins annotated from vcd/saif/simulation" $pct]
    if { $pct < $min_annotated_pct } {
      lappend results [list WARN activity_source "$msg (below $min_annotated_pct%);\
        the rest is propagated or default" $histogram]
    } else {
      lappend results [list PASS activity_source $msg {}]
    }
  }
  if { [llength $macro_defaults] > 0 } {
    lappend results [list WARN macro_activity "[llength $macro_defaults]\
      memory/macro output pins use the default input activity (no function in\
      liberty)" $macro_defaults]
  }
  return $results
}

# An output that toggles and drives loads but has 0 switching power
# usually means the supply voltage resolved to 0 (liberty with no
# voltage_map or pg_pin voltage and no operating_conditions).
proc check_zero_switching { insts inst_powers } {
  set zero {}
  foreach inst $insts {
    if { [has_liberty_cell $inst] } {
      set switching [lindex [dict get $inst_powers $inst] 1]
      if { $switching == 0.0 && [has_toggling_loaded_output $inst] } {
        lappend zero [inst_label $inst]
      }
    }
  }
  if { [llength $zero] == 0 } {
    return [list [list PASS zero_switching "every toggling, loaded output has\
      switching power" {}]]
  }
  return [list [list WARN zero_switching "[llength $zero] instances drive toggling,\
    loaded outputs but have 0 switching power (supply voltage 0? check\
    voltage_map/operating_conditions in liberty)" $zero]]
}

proc has_toggling_loaded_output { inst } {
  foreach pin [get_pins -quiet -of_objects $inst] {
    if {
      [get_property $pin direction] eq "output"
      && [lindex [get_property $pin activity] 0] > 0.0
    } {
      set net [get_nets -quiet -of_objects $pin]
      if {
        [llength $net] > 0 && $net ne "NULL"
        && [llength [get_pins -quiet -of_objects $net]] > 1
      } {
        return 1
      }
    }
  }
  return 0
}

# Without parasitics, switching power uses pin capacitance only (or a
# wireload model) and misses wire capacitance. Drivers with no loads and
# off-chip pad nets have no wires to annotate, so they are not counted.
proc check_parasitics { } {
  sta::with_output_to_variable report {
    report_parasitic_annotation -report_unannotated
  }
  set unannotated 0
  set partial 0
  set no_load 0
  set off_chip 0
  set section ""
  foreach line [split $report "\n"] {
    if { [regexp {^Found \d+ unannotated drivers} $line] } {
      set section unannotated
    } elseif { [regexp {^Found (\d+) partially unannotated drivers} $line -> partial] } {
      set section partial
    } elseif { $section eq "unannotated" && [regexp {^ (\S+)$} $line -> driver] } {
      set net [driver_net $driver]
      if { ![net_has_loads $net $driver] } {
        incr no_load
      } elseif { [is_off_chip_net $net] } {
        incr off_chip
      } else {
        incr unannotated
      }
    }
  }
  set ignored {}
  if { $no_load > 0 } {
    lappend ignored "$no_load without loads"
  }
  if { $off_chip > 0 } {
    lappend ignored "$off_chip off-chip pad nets"
  }
  set note ""
  if { [llength $ignored] > 0 } {
    set note " (ignored: [join $ignored {, }])"
  }
  set see "see report_parasitic_annotation -report_unannotated"
  if { $unannotated == 0 && $partial == 0 } {
    return [list [list PASS parasitics "all loaded drivers have parasitics$note" {}]]
  }
  if { $unannotated == 0 } {
    return [list [list WARN parasitics "$partial drivers partially annotated (some\
      loads missing from the parasitics; $see)$note" {}]]
  }
  return [list [list WARN parasitics "$unannotated drivers without parasitics,\
    $partial partially annotated: switching power misses wire capacitance\
    ($see)$note" {}]]
}

# Net driven by a pin, or by a top-level input port (whose net has the
# port's name). Empty if unconnected.
proc driver_net { name } {
  set pin [get_pins -quiet $name]
  if { [llength $pin] == 0 } {
    set net [get_nets -quiet $name]
  } else {
    set net [get_nets -quiet -of_objects $pin]
  }
  if { $net eq "NULL" } {
    return {}
  }
  return $net
}

proc net_has_loads { net driver } {
  if { [llength $net] == 0 } {
    return 0
  }
  set pins [get_pins -quiet -of_objects $net]
  if { [llength [get_pins -quiet $driver]] == 0 } {
    # Port driver: any instance pin is a load.
    return [expr { [llength $pins] > 0 }]
  }
  return [expr { [llength $pins] > 1 || [llength [get_ports -quiet -of_objects $net]] > 0 }]
}

# A net between a top-level port and a pad cell is outside the core: its
# load comes from set_load, not from extracted wires.
proc is_off_chip_net { net } {
  if { [llength [get_ports -quiet -of_objects $net]] == 0 } {
    return 0
  }
  foreach pin [get_pins -quiet -of_objects $net] {
    if { [string match PAD* [master_type [get_cells -of_objects $pin]]] } {
      return 1
    }
  }
  return 0
}

# Totals must be finite and match the sum of their parts.
proc check_totals { scene inst_powers } {
  # design_power: total, sequential, combinational, clock, macro, pad,
  # each {internal switching leakage total}.
  set design [sta::design_power $scene]
  set nan_insts {}
  set inst_sum 0.0
  dict for {inst powers} $inst_powers {
    set total [lindex $powers 3]
    if { [is_nan $total] } {
      lappend nan_insts [inst_label $inst]
    } else {
      set inst_sum [expr { $inst_sum + $total }]
    }
  }
  set design_nan 0
  foreach value $design {
    if { [is_nan $value] } {
      set design_nan 1
    }
  }
  if { $design_nan || [llength $nan_insts] > 0 } {
    return [list [list FAIL totals "NaN in power results" $nan_insts]]
  }

  lassign [lrange $design 0 3] internal switching leakage total
  set group_sum 0.0
  foreach group {1 2 3 4 5} {
    set group_sum [expr { $group_sum + [lindex $design [expr { $group * 4 + 3 }]] }]
  }
  set part_sum [expr { $internal + $switching + $leakage }]
  set problems {}
  if { ![close_enough $part_sum $total] } {
    lappend problems "internal+switching+leakage [fmt $part_sum] != total [fmt $total]"
  }
  if { ![close_enough $group_sum $total] } {
    lappend problems "sum of groups [fmt $group_sum] != total [fmt $total]"
  }
  if { ![close_enough $inst_sum $total] } {
    lappend problems "sum of leaf instances [fmt $inst_sum] != total [fmt $total]"
  }
  if { [llength $problems] > 0 } {
    return [list [list FAIL totals "power totals do not add up" $problems]]
  }
  if { $total > 0.0 && $switching == 0.0 } {
    return [list [list WARN totals "switching power is exactly 0 (total\
      [fmt $total] W): check activity and load capacitance" {}]]
  }
  return [list [list PASS totals "total [fmt $total] W matches its parts" {}]]
}

proc close_enough { a b } {
  set scale [expr { max(abs($a), abs($b), 1e-30) }]
  return [expr { abs($a - $b) / $scale < 1e-4 }]
}

proc fmt { value } {
  return [format "%.4e" $value]
}
}
