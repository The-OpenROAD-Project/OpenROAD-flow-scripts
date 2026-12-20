#!/bin/sh
# Negative control: hello_vhdl.vhd with "and" for "xor" is a construct the
# mock does not have. Yosys must stop with a non-zero exit and say so.
set -eu
yosys=$1
vhd=$2
tmp=${TEST_TMPDIR:?}

sed 's/ xor / and /' "$vhd" >"$tmp/hello_vhdl.vhd"
if ! grep -q ' and ' "$tmp/hello_vhdl.vhd"; then
	echo "FAIL: the negative control did not rewrite xor to and" >&2
	exit 1
fi

if "$yosys" -q -p "verific -vhdl $tmp/hello_vhdl.vhd" 2>"$tmp/stderr"; then
	echo "FAIL: yosys read an unsupported construct and exited 0" >&2
	exit 1
fi
cat "$tmp/stderr" >&2
for want in "mock Verific" "not mocked"; do
	if ! grep -q "$want" "$tmp/stderr"; then
		echo "FAIL: stderr lacks \"$want\"" >&2
		exit 1
	fi
done
echo "PASS: yosys stopped on the unsupported construct"
