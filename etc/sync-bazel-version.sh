#!/usr/bin/env bash
# Keep every .bazelversion file in ORFS equal to the one in tools/OpenROAD, so
# that all the flow tools build with one Bazel version.
#
# etc/yosys and etc/kepler-formal need their own files: Docker builds copy
# those folders without tools/OpenROAD or the root of the repository.
set -euo pipefail

usage() {
    cat <<EOF
Usage: $0 [--check] [--source FILE]

Copy the Bazel version of tools/OpenROAD to every .bazelversion file in ORFS.
The root folder and each folder with a MODULE.bazel file must have one.

  --check          change nothing, and fail if a file is missing or different
  --source FILE    read the version from FILE, not tools/OpenROAD/.bazelversion
EOF
}

# With CDPATH set, cd can print the path or go to another folder.
repo="$(CDPATH='' cd -- "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
source_file="${repo}/tools/OpenROAD/.bazelversion"
check=0
while [ "$#" -gt 0 ]; do
    case "$1" in
        --check) check=1 ;;
        --source)
            [ "$#" -ge 2 ] || { usage >&2; exit 2; }
            source_file="$2"
            shift
            ;;
        -h | --help) usage; exit 0 ;;
        *) usage >&2; exit 2 ;;
    esac
    shift
done

version="$(cat "${source_file}" 2>/dev/null || true)"
if [ -z "${version}" ]; then
    echo "ERROR: found no Bazel version in '${source_file}'." >&2
    echo "If tools/OpenROAD is empty, run: git submodule update --init tools/OpenROAD" >&2
    exit 1
fi

# git ls-files does not list files inside submodules.
files="$(
    {
        echo .bazelversion
        git -C "${repo}" ls-files -- '*/.bazelversion'
        git -C "${repo}" ls-files -- '*/MODULE.bazel' |
            sed 's/MODULE\.bazel$/.bazelversion/'
    } | sort -u
)"

status=0
while IFS= read -r file; do
    current="$(cat "${repo}/${file}" 2>/dev/null || true)"
    if [ "${current}" = "${version}" ]; then
        continue
    fi
    if [ "${check}" -eq 1 ]; then
        echo "ERROR: ${file} has Bazel ${current:-(no version)}, but OpenROAD uses ${version}." >&2
        status=1
    else
        echo "${version}" > "${repo}/${file}"
        echo "Set ${file} to ${version}."
    fi
done <<< "${files}"

if [ "${status}" -ne 0 ]; then
    echo "Run etc/sync-bazel-version.sh and commit the result." >&2
fi
exit "${status}"
