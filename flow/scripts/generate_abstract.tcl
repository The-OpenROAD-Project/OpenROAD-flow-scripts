source $::env(SCRIPTS_DIR)/load.tcl
erase_non_stage_variables generate_abstract

set stem $::env(ABSTRACT_SOURCE)

set design_stage [lindex [extract_stage $stem.odb] 0]

log_cmd load_design $stem.odb

orfs_load_parasitics $stem

if { $design_stage >= 4 } {
  set_propagated_clock [all_clocks]
}
# write_timing_model includes the source latency in the model
set_clock_latency -source 0 [all_clocks]
puts "Generating abstract views"
set lib_ext [expr { $::env(ABSTRACT_BINARY_LIBERTY) ? ".blib" : ".lib" }]
if { $::env(CORNERS) ne "" } {
  foreach corner $::env(CORNERS) {
    log_cmd write_timing_model -scene $corner \
      $::env(RESULTS_DIR)/$::env(DESIGN_NAME)_$corner$lib_ext
  }
} else {
  log_cmd write_timing_model $::env(RESULTS_DIR)/$::env(DESIGN_NAME)_typ$lib_ext
}
log_cmd write_abstract_lef -bloat_occupied_layers $::env(RESULTS_DIR)/$::env(DESIGN_NAME).lef

if { $::env(CDL_FILES) ne "" } {
  cdl read_masters $::env(CDL_FILES)
  cdl out $::env(RESULTS_DIR)/$stem.cdl
}
