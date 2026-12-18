#!/bin/sh
# Verifies an installed Yosys finds share/yosys, its bundled Tcl init.tcl,
# slang.so, and yosys-abc when invoked by bare name via PATH or via a symlink
# in another directory.
set -eu
installer=$1
prefix="${TEST_TMPDIR:?}/prefix"
workdir="${TEST_TMPDIR:?}/workdir"
symlink_bin="${TEST_TMPDIR:?}/symlink_bin"

unset BUILD_WORKING_DIRECTORY TCL_LIBRARY
"$installer" "$prefix"
mkdir -p "$workdir" "$symlink_bin"
ln -s "$prefix/bin/yosys" "$symlink_bin/yosys"

cat > "$workdir/check.tcl" << 'EOF'
yosys -import
if { [info commands auto_load] eq "" } {
    error "Tcl init.tcl was not loaded"
}
set expected [file normalize "$::env(EXPECTED_PREFIX)/share/yosys/tcl"]
set actual [file normalize [info library]]
if { $actual ne $expected } {
    error "Tcl loaded library '$actual', expected '$expected'"
}
EOF

cat > "$workdir/tiny.v" << 'EOF'
module tiny(input a, input b, output y);
assign y = a & b;
endmodule
EOF

(
    cd "$workdir"
    export EXPECTED_PREFIX="$prefix"
    PATH="$prefix/bin:$PATH" yosys -q -c "$workdir/check.tcl"
    PATH="$prefix/bin:$PATH" yosys -q -p "plugin -i slang; read_verilog +/simcells.v"
    PATH="$prefix/bin:$PATH" yosys -q -p "read_verilog $workdir/tiny.v; synth -top tiny"
    PATH="$symlink_bin:$PATH" yosys -q -c "$workdir/check.tcl"
    PATH="$symlink_bin:$PATH" yosys -q -p "plugin -i slang; read_verilog +/simcells.v"
    "$symlink_bin/yosys" -q -p "read_verilog $workdir/tiny.v; synth -top tiny"
)

echo "PASS: installed yosys works via PATH and symlinks for bundled Tcl, plugins, share/yosys, and yosys-abc"
