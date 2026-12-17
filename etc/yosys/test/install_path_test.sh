#!/bin/sh
# Verifies an installed Yosys finds share/yosys, Tcl init.tcl, slang.so, and
# yosys-abc when invoked by bare name via PATH from another directory.
set -eu
installer=$1
prefix="${TEST_TMPDIR:?}/prefix"
workdir="${TEST_TMPDIR:?}/workdir"

unset BUILD_WORKING_DIRECTORY
"$installer" "$prefix"
mkdir -p "$workdir"

cat > "$workdir/check.tcl" << 'EOF'
yosys -import
if { [info commands auto_load] eq "" } {
    error "Tcl init.tcl was not loaded"
}
EOF

cat > "$workdir/tiny.v" << 'EOF'
module tiny(input a, input b, output y);
assign y = a & b;
endmodule
EOF

(
    cd "$workdir"
    PATH="$prefix/bin:$PATH" yosys -q -c "$workdir/check.tcl"
    PATH="$prefix/bin:$PATH" yosys -q -p "plugin -i slang; read_verilog +/simcells.v"
    PATH="$prefix/bin:$PATH" yosys -q -p "read_verilog $workdir/tiny.v; synth -top tiny"
)

echo "PASS: installed yosys works via PATH for Tcl, plugins, share/yosys, and yosys-abc"
