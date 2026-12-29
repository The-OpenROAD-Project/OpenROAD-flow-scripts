#!/usr/bin/env bash
set -ue -o pipefail

# io_placement exercises ADDITIONAL_FILES.
TARGET=3_2_place_iop
ISSUE_TARGET=io_placement

make DESIGN_CONFIG=designs/asap7/gcd/config.mk $TARGET
make ISSUE_TAG=tag DESIGN_CONFIG=designs/asap7/gcd/config.mk ${ISSUE_TARGET}_issue
test_archive=${ISSUE_TARGET}_tag.tar.gz
ls -l $test_archive
echo "Testing $test_archive"
. ../env.sh
rm -rf results/make-issue/
mkdir -p results/make-issue/
cd results/make-issue/
tar --strip-components=1 -xzf ../../$test_archive
sed -i 's/openroad -no_init/openroad -exit -no_init/g' run-me-gcd-asap7-base.sh
./run-me-gcd-asap7-base.sh
openroad -exit -no_init vars-gcd-asap7-base.tcl
