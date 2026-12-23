#!/usr/bin/env bash
# Keep every .bazelversion file in ORFS equal to the one in tools/OpenROAD, so
# that all the flow tools build with one Bazel version.
#
# etc/yosys and etc/kepler-formal need their own files: Docker builds copy
# those folders without tools/OpenROAD or the root of the repository.
set -euo pipefail

usage() {
    cat <<EOF
Usage: $0 [--check]

Copy the Bazel version of tools/OpenROAD to every .bazelversion file in ORFS.

  --check    change nothing, and fail if a file has another version
EOF
}

check=0
case "${1:-}" in
    "") ;;
    --check) check=1 ;;
    -h | --help) usage; exit 0 ;;
    *) usage >&2; exit 2 ;;
esac

cd "$(dirname "${BASH_SOURCE[0]}")/.."

source_file=tools/OpenROAD/.bazelversion
if [ ! -s "${source_file}" ]; then
    echo "ERROR: ${source_file} is missing. Run: git submodule update --init tools/OpenROAD" >&2
    exit 1
fi

# git ls-files does not list files inside submodules.
files="$(git ls-files -- .bazelversion '*/.bazelversion')"
if [ -z "${files}" ]; then
    echo "ERROR: found no .bazelversion file in ORFS." >&2
    exit 1
fi

status=0
while IFS= read -r file; do
    if cmp -s "${source_file}" "${file}"; then
        continue
    fi
    if [ "${check}" -eq 1 ]; then
        echo "ERROR: ${file} has Bazel $(cat "${file}"), but OpenROAD uses $(cat "${source_file}")." >&2
        status=1
    else
        cp "${source_file}" "${file}"
        echo "Set ${file} to $(cat "${file}")."
    fi
done <<< "${files}"

if [ "${status}" -ne 0 ]; then
    echo "Run etc/sync-bazel-version.sh and commit the result." >&2
fi
exit "${status}"
