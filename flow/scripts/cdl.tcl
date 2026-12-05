source $::env(SCRIPTS_DIR)/load.tcl
erase_non_stage_variables final
load_design 6_final.odb

set cdl_masters [list $::env(CDL_FILE)]
if { [env_var_exists_and_non_empty ADDITIONAL_CDLS] } {
  foreach cdl_file $::env(ADDITIONAL_CDLS) {
    lappend cdl_masters $cdl_file
  }
}
log_cmd write_cdl -include_fillers -masters $cdl_masters $::env(RESULTS_DIR)/6_final.cdl
