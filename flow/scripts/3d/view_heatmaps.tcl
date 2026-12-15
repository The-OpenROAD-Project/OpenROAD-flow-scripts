# Without this the viewer comes up with no heat maps and an "invalid command
# name" for every map, which reads as "the heatmaps are broken" rather than
# "this binary does not have the feature".
if { [llength [info commands web_load_chiplet_heatmap]] == 0 } {
  # puts goes through the logger, so these lines also reach the log of the web
  # viewer. The trace of the error below is printed in the terminal only.
  puts "\[ERROR\] This OpenROAD build has no 'web_load_chiplet_heatmap'."
  puts "        No heat maps are loaded."
  puts "        Check the version banner above against the commit you expect."
  puts "        Note that build_openroad.sh runs 'git submodule update' unless"
  puts "        given --no_init, which resets tools/OpenROAD to the pinned commit."
  error "web_load_chiplet_heatmap is not available in this OpenROAD build"
}

read_db $env(DB_PATH)

set csv_files [lsort [glob -nocomplain $env(HEATMAP_DIR)/*/*_overall_risk.csv]]

if { [llength $csv_files] == 0 } {
  puts "\[WARNING\] No risk maps under $env(HEATMAP_DIR). Run 'make generate_risk_map' first."
}

# Each CSV names the chiplet it belongs to in its header row, so the server
# resolves and transforms it into the right place in the stack. The returned
# short name is what the viewer's Heat Maps panel keys on.
foreach csv_file $csv_files {
  set short_name [web_load_chiplet_heatmap $csv_file]
  puts "Loaded heatmap: $csv_file -> $short_name"
}
