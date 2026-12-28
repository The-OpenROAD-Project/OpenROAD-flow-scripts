#!/usr/bin/env bash

set -euo pipefail

if [[ $# -gt 1 ]]; then
    echo "Usage: $0 [--local|--docker]" >&2
    exit 2
fi

mode="docker"
case "${1:-}" in
    ""|--docker)
        mode="docker"
        ;;
    --local)
        mode="local"
        ;;
    *)
        echo "Usage: $0 [--local|--docker]" >&2
        exit 2
        ;;
esac

repo_dir="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd -P)"
cd "$repo_dir"

if [[ "$mode" == "local" ]]; then
    if [[ -n "${VIRTUAL_ENV:-}" ]]; then
        echo "Expected VIRTUAL_ENV to be unset before sourcing ./env.sh, got: ${VIRTUAL_ENV}" >&2
        exit 1
    fi
fi

# shellcheck disable=SC1091
source ./env.sh

python_exe="$(make -s -C flow print-PYTHON_EXE | sed -n 's/^PYTHON_EXE: //p')"
if [[ "$mode" == "local" ]]; then
    expected_python="${repo_dir}/.venv/bin/python3"
    if [[ "$python_exe" != "$expected_python" ]]; then
        echo "Expected PYTHON_EXE=${expected_python}, got: ${python_exe}" >&2
        exit 1
    fi
elif [[ -z "$python_exe" ]]; then
    echo "Could not resolve PYTHON_EXE from flow/Makefile" >&2
    exit 1
fi

"$python_exe" -c 'import klayout.db'

openroad -help >/dev/null
yosys -help >/dev/null
yosys -p "plugin -i slang; slang_version"
make -C flow DESIGN_CONFIG=./designs/nangate45/gcd/config.mk
