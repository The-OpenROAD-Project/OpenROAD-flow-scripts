source $::env(SCRIPTS_DIR)/load.tcl
load_design 6_final.odb

source $::env(UTILS_DIR)/write_rc_helper.tcl

estimate_parasitics -global_routing
fetch_nets_rc grt_nets_rc

read_spef $::env(RESULTS_DIR)/6_final.spef
fetch_nets_rc rcx_nets_rc

write_nets_rc_csv $::env(RESULTS_DIR)/6_nets_rc.csv grt_nets_rc rcx_nets_rc

# Disable segment and via-resistance merging so each wire shape keeps one rseg.
extract_parasitics -ext_model_file $::env(RCX_RULES) -max_res 0 -no_merge_via_res
fetch_segments_rc segments_rc

write_segments_rc_csv $::env(RESULTS_DIR)/6_segments_rc.csv segments_rc
