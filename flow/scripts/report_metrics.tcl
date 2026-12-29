proc report_puts { out } {
  upvar 1 when when
  upvar 1 filename filename
  set fileId [open $filename a]
  puts $fileId $out
  close $fileId
}

#-----------------------------------------------------------------------------
# Gets the power file scope arg and escapes, if necessary
#-----------------------------------------------------------------------------
proc get_power_file_scope_args { } {
  set args [list]

  if { $::env(POWER_FILE_SCOPE) ne "" } {
    set scope_val $::env(POWER_FILE_SCOPE)

    # 1. Strip surrounding quotes from shell/Make
    set scope_val [string trim $scope_val "\"'"]

    # 2. Normalize: remove ALL backslashes preceding [, ], or .
    regsub -all {\\+(\[|\]|\.)} $scope_val {\1} scope_val

    # 3. Apply exactly one backslash escape to [, ], and .
    regsub -all {(\[|\]|\.)} $scope_val {\\\1} scope_val

    lappend args -scope $scope_val
  }

  return $args
}

proc clock_setup_worst_slack { clk } {
  set worst ""
  foreach dir {-from -to} {
    set paths [log_cmd find_timing_paths $dir $clk -sort_by_slack]
    foreach path $paths {
      if { [$path is_unconstrained] } {
        continue
      }
      set slack [sta::time_sta_ui [$path slack]]
      if { ![string is double -strict $slack] || $slack != $slack || abs($slack) >= 1e29 } {
        continue
      }
      if { $worst eq "" || $slack < $worst } {
        set worst $slack
      }
      break
    }
  }
  return $worst
}

proc report_clock_setup_slack { when filename } {
  set fileId [open $filename a]
  puts $fileId "\n=========================================================================="
  puts $fileId "$when report_clock_setup_slack"
  puts $fileId "--------------------------------------------------------------------------"
  foreach clk [sta::sort_by_name [all_clocks]] {
    set clk_name [get_name $clk]
    set period [get_property $clk period]
    set slack [clock_setup_worst_slack $clk]
    if { $slack ne "" } {
      puts $fileId [format "%s period = %.4f setup_ws = %.4f" $clk_name $period $slack]
      utl::metric_float "timing__setup__ws__clock:${clk_name}" $slack
    } else {
      puts $fileId [format "%s period = %.4f setup_ws = unconstrained" $clk_name $period]
    }
  }
  close $fileId
}

proc report_metrics { stage when { include_erc true } { include_clock_skew true } } {
  if { $::env(SKIP_REPORT_METRICS) } {
    return
  }
  puts "Report metrics stage $stage, $when..."
  set filename $::env(REPORTS_DIR)/${stage}_[string map {" " "_"} $when].rpt
  set fileId [open $filename w]
  close $fileId
  report_puts "\n=========================================================================="
  report_puts "$when report_tns"
  report_puts "--------------------------------------------------------------------------"
  report_tns >> $filename
  report_tns_metric
  report_tns_metric -hold

  report_puts "\n=========================================================================="
  report_puts "$when report_wns"
  report_puts "--------------------------------------------------------------------------"
  report_wns >> $filename

  report_puts "\n=========================================================================="
  report_puts "$when report_worst_slack"
  report_puts "--------------------------------------------------------------------------"
  report_worst_slack >> $filename
  report_worst_slack_metric
  report_worst_slack_metric -hold
  report_clock_setup_slack $when $filename

  report_puts "\n=========================================================================="
  report_puts "$when report_clock_min_period"
  report_puts "--------------------------------------------------------------------------"
  report_clock_min_period -include_port_paths >> $filename
  report_fmax_metric

  if { $include_clock_skew && $::env(REPORT_CLOCK_SKEW) } {
    report_puts "\n=========================================================================="
    report_puts "$when report_clock_skew"
    report_puts "--------------------------------------------------------------------------"
    report_clock_skew >> $filename
    report_clock_skew_metric
    report_clock_skew_metric -hold
  }

  report_puts "\n=========================================================================="
  report_puts "$when report_checks -path_delay min"
  report_puts "--------------------------------------------------------------------------"
  report_checks -path_delay min -fields {slew cap input net fanout} \
    -format full_clock_expanded >> $filename

  report_puts "\n=========================================================================="
  report_puts "$when report_checks -path_delay max"
  report_puts "--------------------------------------------------------------------------"
  report_checks -path_delay max -fields {slew cap input net fanout} \
    -format full_clock_expanded >> $filename

  report_puts "\n=========================================================================="
  report_puts "$when report_checks -unconstrained"
  report_puts "--------------------------------------------------------------------------"
  report_checks -unconstrained -fields {slew cap input net fanout} \
    -format full_clock_expanded >> $filename

  if { $include_erc } {
    report_puts "\n=========================================================================="
    report_puts "$when report_check_types -max_slew -max_cap -max_fanout -violators"
    report_puts "--------------------------------------------------------------------------"
    report_check_types -max_slew -max_capacitance -max_fanout -violators >> $filename

    report_erc_metrics

    report_puts "\n=========================================================================="
    report_puts "$when max_slew_check_slack"
    report_puts "--------------------------------------------------------------------------"
    report_puts "[sta::max_slew_check_slack]"

    report_puts "\n=========================================================================="
    report_puts "$when max_slew_check_limit"
    report_puts "--------------------------------------------------------------------------"
    report_puts "[sta::max_slew_check_limit]"

    if { [sta::max_slew_check_limit] < 1e30 } {
      report_puts "\n=========================================================================="
      report_puts "$when max_slew_check_slack_limit"
      report_puts "--------------------------------------------------------------------------"
      report_puts [format "%.4f" [sta::max_slew_check_slack_limit]]
    }

    report_puts "\n=========================================================================="
    report_puts "$when max_fanout_check_slack"
    report_puts "--------------------------------------------------------------------------"
    report_puts "[sta::max_fanout_check_slack]"

    report_puts "\n=========================================================================="
    report_puts "$when max_fanout_check_limit"
    report_puts "--------------------------------------------------------------------------"
    report_puts "[sta::max_fanout_check_limit]"

    if { [sta::max_fanout_check_limit] < 1e30 } {
      report_puts "\n=========================================================================="
      report_puts "$when max_fanout_check_slack_limit"
      report_puts "--------------------------------------------------------------------------"
      report_puts [format "%.4f" [sta::max_fanout_check_slack_limit]]
    }

    report_puts "\n=========================================================================="
    report_puts "$when max_capacitance_check_slack"
    report_puts "--------------------------------------------------------------------------"
    report_puts "[sta::max_capacitance_check_slack]"

    report_puts "\n=========================================================================="
    report_puts "$when max_capacitance_check_limit"
    report_puts "--------------------------------------------------------------------------"
    report_puts "[sta::max_capacitance_check_limit]"

    if { [sta::max_capacitance_check_limit] < 1e30 } {
      report_puts "\n=========================================================================="
      report_puts "$when max_capacitance_check_slack_limit"
      report_puts "--------------------------------------------------------------------------"
      report_puts [format "%.4f" [sta::max_capacitance_check_slack_limit]]
    }

    report_puts "\n=========================================================================="
    report_puts "$when max_slew_violation_count"
    report_puts "--------------------------------------------------------------------------"
    report_puts "max slew violation count [sta::max_slew_violation_count]"

    report_puts "\n=========================================================================="
    report_puts "$when max_fanout_violation_count"
    report_puts "--------------------------------------------------------------------------"
    report_puts "max fanout violation count [sta::max_fanout_violation_count]"

    report_puts "\n=========================================================================="
    report_puts "$when max_cap_violation_count"
    report_puts "--------------------------------------------------------------------------"
    report_puts "max cap violation count [sta::max_capacitance_violation_count]"

    report_puts "\n=========================================================================="
    report_puts "$when setup_violation_count"
    report_puts "--------------------------------------------------------------------------"
    report_puts "setup violation count [sta::endpoint_violation_count max]"

    report_puts "\n=========================================================================="
    report_puts "$when hold_violation_count"
    report_puts "--------------------------------------------------------------------------"
    report_puts "hold violation count [sta::endpoint_violation_count min]"

    set critical_path [lindex [find_timing_paths -sort_by_slack] 0]
    if { $critical_path ne "" } {
      set path_delay [sta::format_time [[$critical_path path] arrival] 4]
      set path_slack [sta::format_time [[$critical_path path] slack] 4]
    } else {
      set path_delay -1
      set path_slack 0
    }

    if { [llength [all_registers]] != 0 } {
      report_puts "\n=========================================================================="
      report_puts "$when report_checks -path_delay max reg to reg"
      report_puts "--------------------------------------------------------------------------"
      report_checks -path_delay max -from [all_registers] -to [all_registers] \
        -format full_clock_expanded >> $filename
      report_puts "\n=========================================================================="
      report_puts "$when report_checks -path_delay min reg to reg"
      report_puts "--------------------------------------------------------------------------"
      report_checks -path_delay min -from [all_registers] -to [all_registers] \
        -format full_clock_expanded >> $filename

      set inp_to_reg_critical_path \
        [lindex [find_timing_paths -path_delay max -from [all_inputs] -to [all_registers]] 0]
      if { $inp_to_reg_critical_path ne "" } {
        set target_clock_latency_max \
          [sta::format_time [$inp_to_reg_critical_path target_clk_delay] 4]
      } else {
        set target_clock_latency_max 0
      }


      set inp_to_reg_critical_path [lindex \
        [find_timing_paths -path_delay min -from [all_inputs] -to [all_registers]] 0]
      if { $inp_to_reg_critical_path ne "" } {
        set target_clock_latency_min \
          [sta::format_time [$inp_to_reg_critical_path target_clk_delay] 4]
        set source_clock_latency [sta::format_time [$inp_to_reg_critical_path source_clk_latency] 4]
      } else {
        set target_clock_latency_min 0
        set source_clock_latency 0
      }

      report_puts "\n=========================================================================="
      report_puts "$when critical path target clock latency max path"
      report_puts "--------------------------------------------------------------------------"
      report_puts "$target_clock_latency_max"

      report_puts "\n=========================================================================="
      report_puts "$when critical path target clock latency min path"
      report_puts "--------------------------------------------------------------------------"
      report_puts "$target_clock_latency_min"

      report_puts "\n=========================================================================="
      report_puts "$when critical path source clock latency min path"
      report_puts "--------------------------------------------------------------------------"
      report_puts "$source_clock_latency"
    } else {
      puts "No registers in design"
    }
    # end if all_registers

    report_puts "\n=========================================================================="
    report_puts "$when critical path delay"
    report_puts "--------------------------------------------------------------------------"
    report_puts "$path_delay"

    report_puts "\n=========================================================================="
    report_puts "$when critical path slack"
    report_puts "--------------------------------------------------------------------------"
    report_puts "$path_slack"

    report_puts "\n=========================================================================="
    report_puts "$when slack div critical path delay"
    report_puts "--------------------------------------------------------------------------"
    if { $path_delay != 0.0 } {
      report_puts "[format "%4f" [expr { $path_slack / $path_delay * 100 }]]"
    } else {
      report_puts "N/A (0 delay)"
    }
  }

  report_puts "\n=========================================================================="
  report_puts "$when report_power"
  report_puts "--------------------------------------------------------------------------"

  set scope_args [get_power_file_scope_args]
  if { $::env(SAIF_FILE) ne "" } {
    read_saif {*}$scope_args $::env(SAIF_FILE)
    report_activity_annotation
  } elseif { $::env(VCD_FILE) ne "" } {
    read_vcd {*}$scope_args $::env(VCD_FILE)
    report_activity_annotation
  }
  if { $::env(CORNERS) ne "" } {
    foreach corner $::env(CORNERS) {
      report_puts "Corner: $corner"
      report_power -scene $corner >> $filename
      report_power_metric -corner $corner
    }
    unset corner
  } else {
    report_power >> $filename
    report_power_metric
  }

  # TODO these only work to stdout, whereas we want to append to the $filename
  puts "\n=========================================================================="
  puts "$when report_design_area"
  puts "--------------------------------------------------------------------------"
  report_design_area
  report_design_area_metrics
}
