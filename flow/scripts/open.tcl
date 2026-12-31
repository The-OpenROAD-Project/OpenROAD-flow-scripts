source $::env(SCRIPTS_DIR)/util.tcl

source_env_var_if_exists PLATFORM_TCL

if { $::env(GUI_TIMING) } {
  source $::env(SCRIPTS_DIR)/read_liberty.tcl
}

if { [env_var_exists_and_non_empty DEF_FILE] } {
  log_cmd read_lef $::env(TECH_LEF)
  log_cmd read_lef $::env(SC_LEF)
  foreach lef $::env(ADDITIONAL_LEFS) {
    log_cmd read_lef $lef
  }
  set input_file $::env(DEF_FILE)
  log_cmd read_def $input_file
} elseif { [env_var_exists_and_non_empty V_FILE] } {
  log_cmd read_lef $::env(TECH_LEF)
  log_cmd read_lef $::env(SC_LEF)
  foreach lef $::env(ADDITIONAL_LEFS) {
    log_cmd read_lef $lef
  }
  set input_file $::env(V_FILE)
  log_cmd read_verilog $input_file
  log_cmd link_design {*}[hier_options] $::env(DESIGN_NAME)
} else {
  set input_file $::env(ODB_FILE)
  log_cmd read_db {*}[hier_options] $input_file
}

proc read_timing { input_file } {
  set design_stage [lindex [extract_stage $input_file] 0]
  log_cmd read_sdc [sdc_file_of $input_file]
  if { [file exists $::env(PLATFORM_DIR)/derate.tcl] } {
    source $::env(PLATFORM_DIR)/derate.tcl
  }

  if { $::env(LAYER_PARASITICS_FILE) ne "" } {
    log_cmd source $::env(LAYER_PARASITICS_FILE)
  } else {
    log_cmd source $::env(PLATFORM_DIR)/setRC.tcl
  }
  if { $::env(WIRE_LOAD_MODEL) ne "" } {
    # OpenSTA applies a wire-load model only to nets without parasitics.
    log_cmd set_wire_load_model -name $::env(WIRE_LOAD_MODEL)
  }
  if { $design_stage >= 4 } {
    # CTS has run, so propagate clocks
    set_propagated_clock [all_clocks]
  }

  orfs_load_parasitics [file rootname [file tail $input_file]]

  if { $design_stage == 1 } {
    # Repair the unplaced netlist, as placement will, so its timing is not
    # that of unbuffered high-fanout nets. Nothing is written back.
    repair_design_helper
  }

  # Warm up OpenSTA, so clicking on timing related buttons reacts faster
  if { [gui::enabled] } {
    set _tmp [log_cmd sta::find_timing]
    set _tmp [log_cmd sta::find_requireds]
  }
}

if { [ord::openroad_gui_compiled] } {
  set db_basename [file rootname [file tail $input_file]]
  gui::set_title \
    "OpenROAD - $::env(PLATFORM)/$::env(DESIGN_NICKNAME)/$::env(FLOW_VARIANT) - ${db_basename}"
}

use_ccs_delay_calculator

if { $::env(GUI_TIMING) } {
  puts "GUI_TIMING=1 reading timing, takes a little while for large designs..."
  read_timing $input_file
  if { [gui::enabled] } {
    log_cmd gui::select_chart "Endpoint Slack"
    log_cmd gui::update_timing_report
  }
}
