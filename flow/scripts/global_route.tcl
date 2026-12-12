utl::set_metrics_stage "globalroute__{}"
source $::env(SCRIPTS_DIR)/load.tcl
erase_non_stage_variables grt
load_stage_input 4_cts.odb

source_step_tcl PRE GLOBAL_ROUTE

set res_aware ""
append_env_var res_aware ENABLE_RESISTANCE_AWARE -resistance_aware 0

set use_cugr ""
append_env_var use_cugr GLOBAL_ROUTE_USE_CUGR -use_cugr 0

# The flow's choice to accept congestion, from GLOBAL_ROUTE_ARGS, passed
# to every incremental reroute and to repair_antennas: each call decides
# for itself, and one without -allow_congestion reroutes a congested route
# harder and then fails on it.
set allow_congestion ""
if { [lsearch -exact $::env(GLOBAL_ROUTE_ARGS) -allow_congestion] >= 0 } {
  set allow_congestion -allow_congestion
}

proc set_grt_seed { } {
  if { $::env(GRT_SEED) ne "" } {
    log_cmd set_global_routing_random -seed $::env(GRT_SEED)
  }
}

# Multiply every routing layer's adjustment by scale. The scaled adjustments
# are written to the database, so antenna repair after detailed routing uses
# them too.
proc scale_layer_adjustments { scale } {
  if { $scale == 1 } {
    return
  }
  foreach layer [[ord::get_db_tech] getLayers] {
    set adjustment [$layer getLayerAdjustment]
    if { $adjustment != 0 } {
      log_cmd set_global_routing_layer_adjustment [$layer getName] \
        [expr { $adjustment * $scale }]
    }
  }
}

proc do_global_route { res_aware use_cugr } {
  set_grt_seed
  # CUGR runs a full 3D maze pass per iteration; use a tighter default.
  set cong_iters "-congestion_iterations 30"
  if { $use_cugr ne "" } {
    set cong_iters "-congestion_iterations 10"
  }
  set all_args [concat [list \
    -congestion_report_file $::global_route_congestion_report] \
    $cong_iters $::env(GLOBAL_ROUTE_ARGS) {*}$res_aware {*}$use_cugr]

  log_cmd global_route {*}$all_args
}
set additional_args ""
append_env_var additional_args dbProcessNode -db_process_node 1
append_env_var additional_args VIA_IN_PIN_MIN_LAYER -via_in_pin_bottom_layer 1
append_env_var additional_args VIA_IN_PIN_MAX_LAYER -via_in_pin_top_layer 1

log_cmd pin_access {*}$additional_args

# CUGR charges via demand and follows the design rules more closely than
# FastRoute, so it may need less of the capacity the layer adjustments hold
# back.
if { $::env(GLOBAL_ROUTE_USE_CUGR) } {
  scale_layer_adjustments $::env(GLOBAL_ROUTE_CUGR_ADJUSTMENT_SCALE)
}
do_global_route $res_aware $use_cugr

use_ccs_delay_calculator
set_placement_padding -global \
  -left $::env(CELL_PAD_IN_SITES_DETAIL_PLACEMENT) \
  -right $::env(CELL_PAD_IN_SITES_DETAIL_PLACEMENT)

set_propagated_clock [all_clocks]
# Whether the parasitics are estimated and current: a repair or power
# recovery below reads them, report_metrics alone does not need them here.
set estimated [expr {
  !$::env(SKIP_INCREMENTAL_REPAIR)
  || (!$::env(OPT_POST_GRT_WNS) && $::env(RECOVER_POWER) != 0)
}]
if { $estimated } {
  log_cmd estimate_parasitics
}

set_dont_use $::env(DONT_USE_CELLS)

# Whether a step below changed the design or its routes since the
# parasitics were estimated above.
set design_changed 0

if { !$::env(SKIP_INCREMENTAL_REPAIR) } {
  if { $::env(DETAILED_METRICS) } {
    report_metrics 5 "global route pre repair design"
  }

  # Repair design using global route parasitics
  repair_design_helper
  if { $::env(DETAILED_METRICS) } {
    report_metrics 5 "global route post repair design"
  }

  # Running DPL to fix overlapped instances
  # Run to get modified net by DPL
  utl::push_metrics_stage "globalroute__repair_design__{}"
  log_cmd global_route -start_incremental {*}$allow_congestion
  detailed_placement_helper -quiet
  # Route only the modified net by DPL
  log_cmd global_route -end_incremental {*}$res_aware \
    {*}$allow_congestion \
    -congestion_report_file $::env(REPORTS_DIR)/congestion_post_repair_design.rpt
  utl::pop_metrics_stage

  # Repair timing using global route parasitics
  puts "Repair setup and hold violations..."
  log_cmd estimate_parasitics

  repair_timing_helper

  if { $::env(DETAILED_METRICS) } {
    report_metrics 5 "global route post repair timing"
  }

  utl::push_metrics_stage "globalroute__repair_timing__{}"
  log_cmd global_route -start_incremental {*}$allow_congestion
  detailed_placement_helper -quiet
  log_cmd check_placement -placeable -verbose
  # Route only the modified net by DPL
  log_cmd global_route -end_incremental {*}$res_aware \
    {*}$allow_congestion \
    -congestion_report_file $::env(REPORTS_DIR)/congestion_post_repair_timing.rpt
  utl::pop_metrics_stage

  set estimated [expr { $::env(OPT_POST_GRT_WNS) || $::env(RECOVER_POWER) != 0 }]
  if { $estimated } {
    log_cmd estimate_parasitics
  }

  if { $::env(OPT_POST_GRT_WNS) } {
    set design_changed 1
    set repair_timing_args \
      [list -setup -sequence "vt_swap reroute" -skip_last_gasp -repair_tns 0 -verbose]
    if { $::env(MATCH_CELL_FOOTPRINT) } {
      lappend repair_timing_args -match_cell_footprint
    }
    if { $::env(SETUP_SLACK_MARGIN) != 0 } {
      lappend repair_timing_args -setup_margin $::env(SETUP_SLACK_MARGIN)
    }
    log_cmd repair_timing {*}$repair_timing_args

    if { $::env(DETAILED_METRICS) } {
      report_metrics 5 "global route post repair timing_opt_wns"
    }
  }
}

if { !$::env(OPT_POST_GRT_WNS) && $::env(RECOVER_POWER) != 0 } {
  set design_changed 1
  utl::push_metrics_stage "globalroute__recover_power__{}"
  log_cmd global_route -start_incremental {*}$allow_congestion
  recover_power_helper
  # Route the modified nets by rsz journal restore
  log_cmd global_route -end_incremental {*}$res_aware \
    {*}$allow_congestion \
    -congestion_report_file $::env(REPORTS_DIR)/congestion_post_recover_power.rpt
  utl::pop_metrics_stage
}

if { !$::env(SKIP_ANTENNA_REPAIR) } {
  set design_changed 1
  puts "Repair antennas..."
  repair_antennas -iterations $::env(MAX_REPAIR_ANTENNAS_ITER_GRT) \
    {*}$allow_congestion
  # repair antennas calls DPL internally
  log_cmd check_placement -placeable -verbose
  check_antennas -report_file $::env(REPORTS_DIR)/grt_antennas.log
}

# CUGR, unlike FastRoute, can end the incremental routes and antenna repair
# with congestion; report it once global routing is final.
if { $::env(GLOBAL_ROUTE_USE_CUGR) && [has_congestion] } {
  log_cmd report_congestion
}

# The parasitics for report_metrics: those estimated above are still
# current when nothing has changed since.
if { $design_changed || !$estimated } {
  estimate_parasitics_for_report
}

report_metrics 5 "global route"

# Write SDC to results with updated clock periods that are just failing.
# Use make target update_sdc_clock to install the updated sdc.
if { !$::env(SKIP_REPORT_METRICS) } {
  source [file join $::env(SCRIPTS_DIR) "write_ref_sdc.tcl"]
}

write_guides $::env(RESULTS_DIR)/route.guide
source_step_tcl POST GLOBAL_ROUTE
orfs_write_db $::env(RESULTS_DIR)/5_1_grt.odb
