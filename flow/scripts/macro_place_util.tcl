if { [find_macros] ne "" } {
  # If wrappers defined replace macros with their wrapped version
  if { $::env(MACRO_WRAPPERS) ne "" } {
    source $::env(MACRO_WRAPPERS)

    set wrapped_macros [dict keys [dict get $wrapper around]]
    set db [ord::get_db]
    set block [ord::get_db_block]

    foreach inst [$block getInsts] {
      if { [lsearch -exact $wrapped_macros [[$inst getMaster] getName]] > -1 } {
        set new_master [dict get $wrapper around [[$inst getMaster] getName]]
        puts "Replacing [[$inst getMaster] getName] with $new_master for [$inst getName]"
        $inst swapMaster [$db findMaster $new_master]
      }
    }
  }

  if { $::env(MACRO_PLACEMENT_TCL) ne "" } {
    log_cmd source $::env(MACRO_PLACEMENT_TCL)
  }

  set additional_rtlmp_args ""
  append_env_var additional_rtlmp_args RTLMP_MAX_LEVEL -max_num_level 1
  append_env_var additional_rtlmp_args RTLMP_MAX_INST -max_num_inst 1
  append_env_var additional_rtlmp_args RTLMP_MIN_INST -min_num_inst 1
  append_env_var additional_rtlmp_args RTLMP_MAX_MACRO -max_num_macro 1
  append_env_var additional_rtlmp_args RTLMP_MIN_MACRO -min_num_macro 1

  append_env_var additional_rtlmp_args RTLMP_MIN_CHANNEL_SIZE -min_channel_size 1
  # Pin-aware channels trim the channels RTLMP_MIN_CHANNEL_SIZE asks for.
  if { $::env(RTLMP_MIN_CHANNEL_SIZE) ne "" && $::env(RTLMP_PIN_AWARE_CHANNELS) } {
    lappend additional_rtlmp_args -pin_aware_channels
  }
  append_env_var additional_rtlmp_args RTLMP_MIN_AR -min_ar 1
  append_env_var additional_rtlmp_args RTLMP_AREA_WT -area_weight 1
  append_env_var additional_rtlmp_args RTLMP_WIRELENGTH_WT -wirelength_weight 1
  append_env_var additional_rtlmp_args RTLMP_OUTLINE_WT -outline_weight 1
  append_env_var additional_rtlmp_args RTLMP_BOUNDARY_WT -boundary_weight 1
  append_env_var additional_rtlmp_args RTLMP_NOTCH_WT -notch_weight 1
  lappend additional_rtlmp_args -report_directory $::env(RTLMP_RPT_DIR)
  append_env_var additional_rtlmp_args RTLMP_KEEP_CLUSTERING \
    -keep_clustering_data 0
  append_env_var additional_rtlmp_args RTLMP_SNAP_TO_SITE_GRID \
    -snap_to_site_grid 0
  append_env_var additional_rtlmp_args RTLMP_FENCE_LX -fence_lx 1
  append_env_var additional_rtlmp_args RTLMP_FENCE_LY -fence_ly 1
  append_env_var additional_rtlmp_args RTLMP_FENCE_UX -fence_ux 1
  append_env_var additional_rtlmp_args RTLMP_FENCE_UY -fence_uy 1

  append additional_rtlmp_args " -target_util [place_density_with_lb_addon]"

  set all_args $additional_rtlmp_args

  if { $::env(RTLMP_ARGS) ne "" } {
    set all_args $::env(RTLMP_ARGS)
  }

  log_cmd rtl_macro_placer {*}$all_args
} else {
  puts "No macros found: Skipping macro_placement"
}
