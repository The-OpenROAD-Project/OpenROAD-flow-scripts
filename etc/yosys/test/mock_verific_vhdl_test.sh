#!/bin/sh
# Reads hello_vhdl.vhd through the Verific frontend, here the mock in
# mock_verific, and checks that it is y = a xor b.
set -eu
yosys=$1
vhd=$2

"$yosys" -q -p "
verific -vhdl $vhd;
verific -import -no-split-complex-ports hello_vhdl;
hierarchy -check -top hello_vhdl;
select -assert-count 2 hello_vhdl/i:*;
select -assert-count 1 hello_vhdl/o:*;
select -assert-count 1 hello_vhdl/t:*;
select -assert-count 1 hello_vhdl/t:\$xor;
sat -set a 0 -set b 0 -prove y 0 -verify hello_vhdl;
sat -set a 0 -set b 1 -prove y 1 -verify hello_vhdl;
sat -set a 1 -set b 0 -prove y 1 -verify hello_vhdl;
sat -set a 1 -set b 1 -prove y 0 -verify hello_vhdl;
"
echo "PASS: hello_vhdl is y = a xor b"
