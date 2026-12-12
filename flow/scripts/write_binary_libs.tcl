# Fill the binary liberty (.blib) cache with the libraries the OpenROAD stages read
source $::env(SCRIPTS_DIR)/util.tcl

set lib_files {}
if { $::env(CORNERS) ne "" } {
  foreach corner $::env(CORNERS) {
    lappend lib_files {*}$::env([string toupper $corner]_LIB_FILES)
  }
} else {
  lappend lib_files {*}$::env(LIB_FILES)
}

set written 0
set cached 0
array set seen {}
foreach lib_file $lib_files {
  # A library given as binary liberty is read as it is.
  if { [file extension $lib_file] eq ".blib" } {
    continue
  }
  set blib [binary_lib_path $lib_file]
  if { [info exists seen($blib)] } {
    continue
  }
  set seen($blib) 1
  if { [binary_lib_usable $blib] } {
    incr cached
    continue
  }
  # Publish with a rename, so concurrent flows never read a partial file
  set tmp "$blib.tmp.[info hostname].[pid]"
  if {
    [catch {
      file mkdir [file dirname $blib]
      log_cmd write_liberty_binary $lib_file $tmp
      file rename -force $tmp $blib
    } msg]
  } {
    file delete -force $tmp
    error "Could not write $blib: $msg"
  }
  incr written
}
puts "Binary liberty files: $written written, $cached already cached"
