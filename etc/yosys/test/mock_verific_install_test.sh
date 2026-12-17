#!/bin/sh
# Verifies //:install copies binaries, the slang plugin, and Verific VHDL
# packages into the target prefix.
set -eu
installer=$1
prefix="${TEST_TMPDIR:?}/prefix"

unset BUILD_WORKING_DIRECTORY
"$installer" "$prefix"

for rel in \
	bin/yosys \
	bin/yosys-abc \
	share/yosys/plugins/slang.so \
	share/yosys/verific/vhdl_vdbs_2008/mock.vdb
do
	if [ ! -e "$prefix/$rel" ]; then
		echo "FAIL: missing installed file $rel" >&2
		exit 1
	fi
done

echo "PASS: //:install populated binaries, slang.so, and vhdl_vdbs_2008"
