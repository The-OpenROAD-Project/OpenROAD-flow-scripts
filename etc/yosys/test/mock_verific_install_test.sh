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

for forbidden in \
	share/yosys/verific/vhdl_vdbs_2008/LICENSE_MARKER.txt \
	share/yosys/verific/vhdl_vdbs_2008/source.vhd
do
	if [ -e "$prefix/$forbidden" ]; then
		echo "FAIL: non-.vdb file was installed: $forbidden" >&2
		exit 1
	fi
done

extra="$(find "$prefix/share/yosys/verific" -type f ! -name '*.vdb')"
if [ -n "$extra" ]; then
	echo "FAIL: unexpected non-.vdb files under share/yosys/verific:" >&2
	printf '%s\n' "$extra" >&2
	exit 1
fi

echo "PASS: //:install populated binaries, slang.so, and .vdb-only vhdl_vdbs_2008"
