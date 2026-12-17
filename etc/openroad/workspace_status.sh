#!/usr/bin/env bash
# The version `openroad -version` prints, for Bazel's --stamp.
#
# OpenROAD writes its version from `git describe` of its own checkout,
# which a module fetched by Bazel does not have. This prints the commit
# MODULE.bazel pins and the number of patches it carries, such as
# 827cd06aa933+1-patches, unless OPENROAD_VERSION sets the version.
set -euo pipefail

cd "$(dirname "$0")"
if [[ -n "${OPENROAD_VERSION:-}" ]]; then
    version="${OPENROAD_VERSION}"
else
    commit="$(sed -n 's/^ *commit = "\([0-9a-f]\{12\}\)[0-9a-f]*",$/\1/p' MODULE.bazel)"
    if [[ -z "${commit}" ]]; then
        echo "ERROR: no commit = \"...\" in $(pwd)/MODULE.bazel" >&2
        exit 1
    fi
    patches="$(sed -n 's|^ *"//patches:openroad-.*\.patch",$|&|p' MODULE.bazel | wc -l)"
    version="${commit}+${patches// /}-patches"
fi
echo "STABLE_GIT_VERSION ${version}"
