#!/usr/bin/env bash
# Usage: bazelisk run //:install -- <prefix>
#
# Installs <prefix>/bin/make.

# --- begin runfiles.bash initialization v3 ---
set -uo pipefail; set +e; f=bazel_tools/tools/bash/runfiles/runfiles.bash
# shellcheck disable=SC1090
source "${RUNFILES_DIR:-/dev/null}/$f" 2>/dev/null || \
  source "$(grep -sm1 "^$f " "${RUNFILES_MANIFEST_FILE:-/dev/null}" | cut -f2- -d' ')" 2>/dev/null || \
  source "$0.runfiles/$f" 2>/dev/null || \
  source "$(grep -sm1 "^$f " "$0.runfiles_manifest" | cut -f2- -d' ')" 2>/dev/null || \
  source "$(grep -sm1 "^$f " "$0.exe.runfiles_manifest" | cut -f2- -d' ')" 2>/dev/null || \
  { echo>&2 "ERROR: cannot find $f"; exit 1; }; f=; set -e
# --- end runfiles.bash initialization v3 ---

if [[ $# -ne 1 ]]; then
    echo "Usage: bazelisk run //:install -- <prefix>" >&2
    exit 2
fi

# A relative prefix is relative to where bazelisk was run, not to the
# runfiles directory this script runs in.
prefix="$1"
if [[ "${prefix}" != /* ]]; then
    prefix="${BUILD_WORKING_DIRECTORY:-$(pwd)}/${prefix}"
fi

make="$(rlocation "${MAKE_RLOCATION}")"

# Bazel outputs are read-only; make a previous install removable.
if [[ -e "${prefix}/bin/make" ]]; then
    chmod u+w "${prefix}/bin/make"
    rm -f "${prefix}/bin/make"
fi
mkdir -p "${prefix}/bin"
cp -L "${make}" "${prefix}/bin/make"
chmod u+w "${prefix}/bin/make"

echo "make installed to $(cd "${prefix}" && pwd)/bin/make"
