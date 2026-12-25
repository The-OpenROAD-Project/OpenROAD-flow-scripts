#Read Liberty
# load_design sets liberty_view and liberty_keep_ccs; a script that sources
# this file itself reads every library as it is.
if { ![info exists liberty_view] } {
  set liberty_view full
  set liberty_keep_ccs 1
}
# REDUCED_LIBS is read only in the stages a drive view is for.
set reduced_libs {}
if { $liberty_view eq "drive" } {
  set reduced_libs $::env(REDUCED_LIBS)
}
set read_reduced {}
# With corners, every library is read once and then bound to the scene of
# each corner that lists it. define_scene resolves a library by the
# filename read_liberty was given.
if { $::env(CORNERS) ne "" } {
  set corner_libs [dict create]
  set read_libs {}
  foreach corner $::env(CORNERS) {
    set LIBKEY "[string toupper $corner]_LIB_FILES"
    foreach libFile $::env($LIBKEY) {
      lassign [liberty_view_file $libFile $liberty_view $reduced_libs] \
        libView reduced
      set lib [lib_file_to_read $libView]
      if { $lib ni $read_libs } {
        log_cmd read_liberty \
          {*}[liberty_view_flags $reduced $liberty_view $liberty_keep_ccs] $lib
        lappend read_libs $lib
        if { $reduced } {
          lappend read_reduced $libView
        }
      }
      dict lappend corner_libs $corner $lib
    }
    unset LIBKEY
  }
  unset corner
} else {
  ## no corner
  foreach libFile $::env(LIB_FILES) {
    lassign [liberty_view_file $libFile $liberty_view $reduced_libs] \
      libView reduced
    log_cmd read_liberty \
      {*}[liberty_view_flags $reduced $liberty_view $liberty_keep_ccs] \
      [lib_file_to_read $libView]
    if { $reduced } {
      lappend read_reduced $libView
    }
  }
}
if { $liberty_view eq "drive" } {
  foreach reduced $reduced_libs {
    if { $reduced ni $read_reduced } {
      error "REDUCED_LIBS has $reduced, but LIB_FILES has no\
        [regsub {_reduced\.lib$} [file tail $reduced] .lib] beside it."
    }
  }
  if { [llength $read_reduced] == 0 } {
    error "LIBERTY_VIEW=drive, but REDUCED_LIBS has no reduced model to read."
  }
}
unset reduced_libs read_reduced

# AUTO_MEMORIES: liberty views generated pre-synthesis by
# scripts/memories/gen_memories.py, named by blackboxes.txt.
foreach libFile [auto_memories_views .lib] {
  log_cmd read_liberty $libFile
  foreach corner $::env(CORNERS) {
    dict lappend corner_libs $corner $libFile
  }
}

if { $::env(CORNERS) ne "" } {
  foreach corner $::env(CORNERS) {
    log_cmd define_scene $corner -liberty [dict get $corner_libs $corner]
  }
  # The first corner is the command scene, as define_corners left it.
  log_cmd set_scene [lindex $::env(CORNERS) 0]
  unset corner corner_libs read_libs
}
