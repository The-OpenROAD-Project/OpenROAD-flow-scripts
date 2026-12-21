#!/usr/bin/env bash
# Usage: install_licenses.sh <prefix> [bazel-build-args...]
#
# Copies the license notices of every open-source module that goes into the
# yosys binary, yosys-abc and the slang plugin (yosys, abc, sv-elab, slang,
# Tcl, the statically linked libc++, ...) into
# <prefix>/share/yosys/licenses/<repository>/.
#
# The modules are the repositories cquery finds in the target
# configuration of //:install; build tools such as bison run in the exec
# configuration and are left out. Any extra arguments after <prefix> are
# forwarded to bazelisk cquery so the queried configuration matches the
# install command (for example `--config=verific --repo_env=VERIFIC_DIR=...`).
# Run it after `bazelisk run //:install`, from this folder, so that the
# repositories are fetched.
set -euo pipefail

if [[ $# -lt 1 ]]; then
    echo "Usage: $0 <prefix> [bazel-build-args...]" >&2
    exit 1
fi
dest="$(cd "$1" && pwd)/share/yosys/licenses"
shift
bazel_args=("$@")
binary=//:install

cd "$(dirname "$0")"
external="$(bazelisk info output_base)/external"
config="$(bazelisk cquery ${bazel_args[@]+"${bazel_args[@]}"} "${binary}" | awk '{print $NF}')"
repos="$(bazelisk cquery ${bazel_args[@]+"${bazel_args[@]}"} --consistent_labels "deps(${binary})" \
    | awk -v c="${config}" '$NF == c' \
    | sed -n 's|^@@\([^/]*\)//.*|\1|p' | sort -u)"

if [[ -e "${dest}" ]]; then
    chmod -R u+w "${dest}"
    rm -rf "${dest}"
fi
count=0
for repo in ${repos}; do
    [[ -n "${repo}" ]] || continue
    # Never copy commercial license key files from VERIFIC_DIR.
    case "${repo}" in
        *+verific) continue ;;
    esac
    if [[ ! -d "${external}/${repo}" ]]; then
        echo "[WARNING] skipping missing external repository directory: ${repo}" >&2
        continue
    fi
    # Some modules unpack into a subdirectory (zlib-1.3.2/, slang-12.0/),
    # and the llvm-project one keeps libc++'s notice in libcxx/.
    files="$(cd "${external}/${repo}" && find . -maxdepth 2 \
        \( -iname 'LICENSE*' -o -iname 'LICENCE*' -o -iname 'COPYING*' \
           -o -iname 'NOTICE*' -o -iname 'COPYRIGHT*' \) \
        -print -prune)"
    [[ -n "${files}" ]] || continue
    # Keep each notice's path under the repository. cp --parents is GNU
    # only, so make the directory first: this also runs on macOS.
    while IFS= read -r f; do
        target="${dest}/${repo}/${f#./}"
        mkdir -p "$(dirname "${target}")"
        cp -RL "${external}/${repo}/${f#./}" "${target}"
    done <<< "${files}"
    count=$((count + 1))
done
if [[ ${count} -eq 0 ]]; then
    echo "[ERROR] no license notices found for ${binary} in ${external}" >&2
    exit 1
fi
chmod -R u+w "${dest}"
echo "Installed the license notices of ${count} modules in ${dest}"
