#!/usr/bin/env bash
# Usage: etc/install_tool.sh <tool> <prefix> [<bazel option>...]
#
# Builds and installs the tool that etc/<tool>/MODULE.bazel pins
# (openroad, yosys, kepler-formal or make) into <prefix>, then the
# license notices of every module that goes into it. The Bazel options,
# such as --jobs=N, go to `bazelisk run`.
#
# build_openroad.sh and setup.sh install every tool this way; see
# etc/<tool>/README.md.
set -euo pipefail

if [[ $# -lt 2 ]]; then
    echo "Usage: $0 <tool> <prefix> [<bazel option>...]" >&2
    exit 1
fi
tool="$1"
prefix="$2"
shift 2

dir="$(cd "$(dirname "$0")" && pwd)/${tool}"
if [[ ! -f "${dir}/MODULE.bazel" ]]; then
    echo "[ERROR FLW-0036] No ${dir}/MODULE.bazel: unknown tool ${tool}." >&2
    exit 1
fi
if ! command -v bazelisk &> /dev/null; then
    echo "[ERROR FLW-0034] ${tool} needs bazelisk; run etc/DependencyInstaller.sh -common." >&2
    exit 1
fi

# bazelisk runs in etc/<tool>, so make a relative prefix absolute here.
if [[ "${prefix}" != /* ]]; then
    prefix="$(pwd)/${prefix}"
fi
mkdir -p "${prefix}"

cd "${dir}"
bazelisk run "$@" //:install -- "${prefix}"
./install_licenses.sh "${prefix}"
