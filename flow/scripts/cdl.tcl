source $::env(SCRIPTS_DIR)/load.tcl
erase_non_stage_variables final
load_design 6_final.odb

set cdl_masters [list {*}$::env(CDL_FILE) {*}$::env(ADDITIONAL_CDLS)]
log_cmd write_cdl -include_fillers -masters $cdl_masters $::env(RESULTS_DIR)/6_final.cdl
