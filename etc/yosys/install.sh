#!/usr/bin/env bash
# Usage: bazelisk run //:install -- <prefix>
#
# Installs <prefix>/bin/yosys, <prefix>/bin/yosys-abc and
# <prefix>/share/yosys, with the slang plugin in share/yosys/plugins.
# Yosys finds share/yosys and yosys-abc relative to the path it was run
# by, so the install can move.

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

# The Yosys build puts yosys-abc and share/ next to the binary. Copy them
# from the runfiles tree, which holds exactly the files of this build: the
# output directory may still hold files that an earlier version had.
runfiles="${RUNFILES_DIR:-$0.runfiles}/$(dirname "${YOSYS_RLOCATION}")"
if [[ ! -d "${runfiles}/share" ]]; then
    echo "ERROR: no runfiles tree at ${runfiles}" >&2
    exit 1
fi
yosys="${runfiles}/$(basename "${YOSYS_RLOCATION}")"
slang="$(rlocation "${SLANG_RLOCATION}")"

# Bazel outputs are read-only; make a previous install removable.
for path in bin/yosys bin/yosys-abc share/yosys; do
    if [[ -e "${prefix}/${path}" ]]; then
        chmod -R u+w "${prefix}/${path}"
        rm -rf "${prefix:?}/${path}"
    fi
done
mkdir -p "${prefix}/bin" "${prefix}/share/yosys/plugins"
cp -L "${yosys}" "${runfiles}/yosys-abc" "${prefix}/bin/"
cp -RL "${runfiles}/share/." "${prefix}/share/yosys/"
cp -L "${slang}" "${prefix}/share/yosys/plugins/slang.so"
# A Yosys built with Verific's vhdl component reads its VHDL packages from
# share/yosys/verific/vhdl_vdbs_<standard>. Copy only compiled .vdb files so
# non-runtime files such as source or license markers are never installed.
vdb_list="$(mktemp)"
trap 'rm -f "${vdb_list}"' EXIT
for standard in 1987 1993 2008 2019; do
    for vdbs in "${RUNFILES_DIR:-$0.runfiles}"/*verific/vhdl_packages/vdbs_"${standard}"; do
        [[ -d "${vdbs}" ]] || continue
        find -L "${vdbs}" -type f -name '*.vdb' -print0 > "${vdb_list}"
        while IFS= read -r -d '' vdb; do
            rel="${vdb#"${vdbs}"/}"
            dst="${prefix}/share/yosys/verific/vhdl_vdbs_${standard}/${rel}"
            mkdir -p "$(dirname "${dst}")"
            cp -L "${vdb}" "${dst}"
        done < "${vdb_list}"
    done
done
chmod -R u+w "${prefix}/bin/yosys" "${prefix}/bin/yosys-abc" "${prefix}/share/yosys"

echo "Yosys installed to $(cd "${prefix}" && pwd)/bin/yosys"
