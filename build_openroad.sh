#!/usr/bin/env bash
# This script builds the OpenROAD Flow tools locally or in a Docker image.

# Exit on first error, do not allow unbound variables
set -eu

# Make sure we are on the correct folder before beginning
DIR="$(dirname $(readlink -f $0))"
cd "$DIR"

# Set up paths to dependencies, such as bazelisk. Safe no-op
# if tools were set up elsewhere in the path.
. dev_env.sh

# Defaults variable values
NICE=""

OPENROAD_APP_REMOTE="origin"
OPENROAD_APP_BRANCH="master"

INSTALL_PATH="$(pwd)/tools/install"

OPENROAD_APP_USER_ARGS=()
OPENROAD_APP_ARGS=()

DOCKER_OS_NAME="ubuntu26.04"
PROC=-1
VERIFIC_DIR=""

function usage() {
        cat << EOF

Usage: $0 [-h|--help] [-o|--local] [-l|--latest]
          [--or_branch BRANCH_NAME] [--or_repo REPO_URL] [--no_init]
          [-s|--skip_openroad] [--openroad_only]
          [-n|--nice] [-t|--threads N]
          [--with-verific PATH]
          [--openroad-args-overwrite] [--openroad-args STRING]
          [--install-path PATH] [--clean] [--clean-force]
          [--3d]

          [-c|--copy-platforms]

Options:
    -h, --help              Print this help message.

    -o, --local             Build locally instead of building a Docker image.

    -l, --latest            Use the head of branch --or_branch or 'master'
                            by default for tools/OpenROAD.

    -s, --skip_openroad     Skip building and all git operations on OpenROAD.

    --openroad_only         Build only OpenROAD; skip Yosys and
                            kepler-formal. Requires --local.

    --or_branch BRANCH_NAME Use the head of branch BRANCH for tools/OpenROAD.

    --or_repo REPO_URL      Use a fork at REPO-URL (https/ssh) for tools/OpenROAD.

    --no_init               Skip initializing submodules.

    -t, --threads N         Use N cpus when compiling software.

    -n, --nice              Nice all jobs. Use all cpus unless --threads is
                            also given, then use N threads.

    --openroad-args-overwrite
                            Do not use the default OpenROAD Build.sh arguments.

    --openroad-args STRING  Additional arguments for OpenROAD Build.sh.
                            For example: '-no-gui'. Quotes group one argument
                            that holds spaces. All other characters, a
                            backslash included, are literal.

    --with-verific PATH     Build Yosys with the Verific frontend, from the
                            Verific folder PATH. See etc/yosys/README.md.

    --install-path PATH     Path to install tools. Default is ${INSTALL_PATH}.

    --clean                 Call git clean interactively before compile.
                            Useful to remove old build files.

    --clean-force           Call git clean before compile. WARNING: this option
                            will not ask for confirmation. Useful to remove
                            old build files.

    --3d                    Install the Python requirements of tools/YAP, needed
                            by the 3D hybrid bonding yield flow but not by the
                            RTL-to-GDS flow. See docs/user/ThreeDFlow.md.


Options valid only for Docker builds:
    -c, --copy-platforms    Copy platforms to inside docker image.

    --os=DOCKER_OS_NAME     Use ubuntu26.04 (default) or ubuntu24.04.

    This script builds the OpenROAD tools: openroad, yosys with its slang
    plugin, and kepler-formal. OpenROAD is built from the linked submodule
    hash; Yosys and kepler-formal from the versions pinned in etc/yosys and
    etc/kepler-formal.

EOF
}

# Split a shell-like string into words and add them to
# OPENROAD_APP_USER_ARGS. A single or double quote groups a word. Every other
# character, a backslash included, is literal, and there is no escape
# character. A quoted word therefore cannot hold its own quote character.
# Nothing is expanded, so text such as $(...) stays literal.
__append_openroad_args()
{
        local text="$1"
        local word="" quote="" char="" have_word=0 index

        for (( index = 0; index < ${#text}; index++ )); do
                char="${text:index:1}"
                if [ -n "${quote}" ]; then
                        if [ "${char}" = "${quote}" ]; then
                                quote=""
                        else
                                word+="${char}"
                        fi
                elif [ "${char}" = "'" ] || [ "${char}" = '"' ]; then
                        quote="${char}"
                        have_word=1
                elif [[ "${char}" =~ [[:space:]] ]]; then
                        if [ "${have_word}" -eq 1 ]; then
                                OPENROAD_APP_USER_ARGS+=("${word}")
                                word=""
                                have_word=0
                        fi
                else
                        word+="${char}"
                        have_word=1
                fi
        done

        if [ -n "${quote}" ]; then
                echo "[ERROR FLW-0006] Unbalanced ${quote} quote in OpenROAD build arguments: ${text}" >&2
                exit 1
        fi

        if [ "${have_word}" -eq 1 ]; then
                OPENROAD_APP_USER_ARGS+=("${word}")
        fi
}

# Parse arguments
__CMD="$0 $@"
while (( "$#" )); do
        case "$1" in
                -h|--help)
                        usage 2> /dev/null
                        exit
                        ;;
                -o|--local)
                        LOCAL_BUILD=1
                        ;;
                -l|--latest)
                        USE_OPENROAD_APP_LATEST=1
                        ;;
                -s|--skip_openroad)
                        SKIP_OPENROAD=1
                        ;;
                --openroad_only)
                        OPENROAD_ONLY=1
                        ;;
                --or_branch)
                        OPENROAD_APP_BRANCH="$2"
                        shift
                        ;;
                --or_repo)
                        OPENROAD_APP_GIT_URL="$2"
                        shift
                        ;;
                --no_init)
                        OPENROAD_FLOW_NO_GIT_INIT=1
                        ;;
                -t|--threads)
                        PROC="$2"
                        shift
                        ;;
                -n|--nice)
                        NICE="nice"
                        ;;
                -c|--copy-platforms)
                        DOCKER_COPY_PLATFORMS=1
                        ;;
                --with-verific)
                        if [ ! -d "$2" ]; then
                                echo "[ERROR FLW-0039] Verific path '$2' does not exist." >&2
                                exit 1
                        fi
                        if [ -z "$(ls -A "$2")" ]; then
                                echo "[ERROR FLW-0038] Verific path '$2' is empty." >&2
                                exit 1
                        fi
                        VERIFIC_DIR="$(cd "$2" && pwd)"
                        shift
                        ;;
                --openroad-args-overwrite)
                        OPENROAD_APP_OVERWRITE_ARGS=1
                        ;;
                --openroad-args)
                        __append_openroad_args "$2"
                        shift
                        ;;
                --install-path)
                        INSTALL_PATH="$2"
                        shift
                        ;;
                --clean)
                        CLEAN_BEFORE=1
                        ;;
                --clean-force)
                        CLEAN_BEFORE=1
                        CLEAN_FORCE=1
                        ;;
                --3d)
                        SETUP_3D=1
                        ;;
                --os=* )
                        DOCKER_OS_NAME="${1#*=}"
                        ;;
                -*|--*) # unsupported flags
                        echo "[ERROR FLW-0005] Unsupported flag $1." >&2
                        usage 2> /dev/null
                        exit 1
                        ;;
        esac
        shift
done

if [ ! -z "${OPENROAD_ONLY+x}" ]; then
        if [ -z "${LOCAL_BUILD+x}" ]; then
                echo "[ERROR FLW-0033] --openroad_only requires --local." >&2
                exit 1
        fi
        if [ ! -z "${SKIP_OPENROAD+x}" ]; then
                echo "[ERROR FLW-0033] --openroad_only and --skip_openroad are mutually exclusive." >&2
                exit 1
        fi
fi

if [[ "$PROC" == "-1" ]]; then
        if [[ "$OSTYPE" == "linux-gnu"* ]]; then
                PROC=$(nproc --all)
        elif [[ "$OSTYPE" == "darwin"* ]]; then
                PROC=$(sysctl -n hw.ncpu)
        else
                cat << EOF
[WARNING FLW-0025] Unsupported OSTYPE: cannot determine number of host CPUs"
  Defaulting to 2 threads. Use --threads N to use N threads"
EOF
  PROC=2
        fi
fi

echo "[INFO FLW-0028] Compiling with ${PROC} threads."

# Only add install prefix variables after parsing arguments.
# Build.sh always builds with Bazel --config=release, which includes
# --config=opt (-O3 and ThinLTO).
OPENROAD_APP_ARGS=(
        "-prefix=${INSTALL_PATH}/OpenROAD"
        "-threads=${PROC}"
)

__args_setup() {
        if [ ! -z "${OPENROAD_APP_OVERWRITE_ARGS+x}" ]; then
                echo "[INFO FLW-0015] Overwriting OpenROAD build arguments."
                OPENROAD_APP_ARGS=(${OPENROAD_APP_USER_ARGS[@]+"${OPENROAD_APP_USER_ARGS[@]}"})
        else
                OPENROAD_APP_ARGS+=(${OPENROAD_APP_USER_ARGS[@]+"${OPENROAD_APP_USER_ARGS[@]}"})
        fi
}

_DOCKER_STAGED_VERIFIC_DIR=""
_DOCKER_COPIED_PLATFORMS=0

__docker_build_cleanup()
{
        if [ -n "${_DOCKER_STAGED_VERIFIC_DIR}" ]; then
                chmod -R u+w "${_DOCKER_STAGED_VERIFIC_DIR}" 2>/dev/null || true
                rm -rf "${_DOCKER_STAGED_VERIFIC_DIR}"
                _DOCKER_STAGED_VERIFIC_DIR=""
        fi
        if [ "${_DOCKER_COPIED_PLATFORMS}" -eq 1 ] && [ -f .dockerignore.bak ]; then
                mv .dockerignore.bak .dockerignore
                _DOCKER_COPIED_PLATFORMS=0
        fi
}

__validate_docker_verific_path()
{
        if [ -z "${VERIFIC_DIR}" ]; then
                return 0
        fi
        local dir_real tools_real verific_real
        dir_real="$(cd "${DIR}" && pwd -P)"
        tools_real="$(cd "${DIR}/tools" && pwd -P)"
        verific_real="$(cd "${VERIFIC_DIR}" && pwd -P)"
        # Reject Verific paths inside the repo except .dockerignore'd
        # tools/verific so COPY stages in Dockerfile.builder can never
        # pull commercial sources into the image or registry cache.
        case "${verific_real}" in
                "${tools_real}/verific"|"${tools_real}/verific"/*)
                        ;;
                "${dir_real}"|"${dir_real}"/*)
                        echo "[ERROR FLW-0037] --with-verific path '${VERIFIC_DIR}' is inside the repository outside .dockerignore'd tools/verific and could be copied into the Docker image or cache. Place Verific outside the repository or in tools/verific." >&2
                        exit 1
                        ;;
        esac
}

__docker_build()
{
        echo "[INFO FLW-0020] Building docker image for OpenROAD Flow."
        local builder_options=()
        local dir_real verific_real
        trap __docker_build_cleanup EXIT
        trap '__docker_build_cleanup; exit 130' INT
        trap '__docker_build_cleanup; exit 143' TERM
        if [ ! -z "${DOCKER_COPY_PLATFORMS+x}" ]; then
                cp .dockerignore{,.bak}
                _DOCKER_COPIED_PLATFORMS=1
                sed -i '/flow\/platforms/d' .dockerignore
        fi
        if [ -n "${VERIFIC_DIR}" ]; then
                __validate_docker_verific_path
                dir_real="$(cd "${DIR}" && pwd -P)"
                verific_real="$(cd "${VERIFIC_DIR}" && pwd -P)"
                # Always stage via cp -RL into a temporary directory outside the
                # repository with a shell-safe path (DockerHelper.sh uses eval)
                # so external symlinks work inside Buildx and the main build
                # context never carries commercial files.
                local tmp_base="${TMPDIR:-/tmp}"
                local tmp_real=""
                if [[ "${tmp_base}" =~ ^/[A-Za-z0-9._/-]+$ ]] && [ -d "${tmp_base}" ]; then
                        tmp_real="$(cd "${tmp_base}" 2>/dev/null && pwd -P && printf x)" || tmp_real=""
                        tmp_real="${tmp_real%$'\n'x}"
                fi
                case "${tmp_real}" in
                        ""|"${dir_real}"|"${dir_real}"/*)
                                tmp_real="$(cd /tmp 2>/dev/null && pwd -P && printf x)" || tmp_real=""
                                tmp_real="${tmp_real%$'\n'x}"
                                ;;
                esac
                if [[ ! "${tmp_real}" =~ ^/[A-Za-z0-9._/-]+$ ]]; then
                        tmp_real="$(cd /tmp 2>/dev/null && pwd -P && printf x)" || tmp_real=""
                        tmp_real="${tmp_real%$'\n'x}"
                fi
                if [[ ! "${tmp_real}" =~ ^/[A-Za-z0-9._/-]+$ ]] || [[ "${tmp_real}" == "${dir_real}" || "${tmp_real}" == "${dir_real}"/* ]]; then
                        echo "[ERROR FLW-0037] Cannot find a safe temporary staging directory outside '${dir_real}'." >&2
                        exit 1
                fi
                _DOCKER_STAGED_VERIFIC_DIR="$(mktemp -d "${tmp_real}/orfs-verific-ctx.XXXXXX")"
                cp -RL "${VERIFIC_DIR}/." "${_DOCKER_STAGED_VERIFIC_DIR}/"
                builder_options=("-buildArgs=--build-arg withVerific=1 --build-context verific=${_DOCKER_STAGED_VERIFIC_DIR}")
        fi
        ./etc/DockerHelper.sh create -target=dev -os="${DOCKER_OS_NAME}" -threads="${PROC}"
        ./etc/DockerHelper.sh create -target=builder -os="${DOCKER_OS_NAME}" -threads="${PROC}" \
                ${builder_options[@]+"${builder_options[@]}"}
        __docker_build_cleanup
        trap - EXIT INT TERM
}

# Apply the patches carried in etc/openroad/patches to tools/OpenROAD, in
# name order; see etc/openroad/README.md. A patch that is already applied,
# by an earlier run or because tools/OpenROAD's commit contains it, is
# skipped. One that neither applies nor is applied stops the build and
# names the patch. The patches are applied from the ORFS root because in
# the Docker builder tools/OpenROAD has no git metadata of its own.
__apply_openroad_patches()
{
        local patch
        for patch in etc/openroad/patches/*.patch; do
                if [ ! -e "${patch}" ]; then
                        # No patches carried: the glob matched nothing.
                        return
                fi
                if git apply --check --reverse --directory=tools/OpenROAD "${patch}" 2> /dev/null; then
                        echo "[INFO FLW-0040] ${patch} is already applied to tools/OpenROAD."
                        continue
                fi
                if ! git apply --directory=tools/OpenROAD "${patch}"; then
                        echo "[ERROR FLW-0041] ${patch} does not apply to tools/OpenROAD; see etc/openroad/README.md." >&2
                        exit 1
                fi
                echo "[INFO FLW-0042] Applied ${patch} to tools/OpenROAD."
        done
}

__local_build()
{
        if [ -z "${SKIP_OPENROAD+x}" ]; then
                __apply_openroad_patches
                echo "[INFO FLW-0018] Compiling OpenROAD."
                ${NICE} ./tools/OpenROAD/etc/Build.sh ${OPENROAD_APP_ARGS[@]+"${OPENROAD_APP_ARGS[@]}"}
        fi

        if [ ! -z "${OPENROAD_ONLY+x}" ]; then
                return
        fi

        # etc/yosys and etc/kepler-formal pin Yosys and kepler-formal;
        # Bazel downloads them, their dependencies and the compiler. See
        # the README.md in each.
        if ! command -v bazelisk &> /dev/null; then
                echo "[ERROR FLW-0034] Yosys and kepler-formal need bazelisk; run etc/DependencyInstaller.sh -common." >&2
                exit 1
        fi

        echo "[INFO FLW-0017] Installing Yosys."
        YOSYS_PREFIX="${INSTALL_PATH}/yosys"
        if [[ "${YOSYS_PREFIX}" != /* ]]; then
                YOSYS_PREFIX="$(pwd)/${YOSYS_PREFIX}"
        fi
        YOSYS_BAZEL_ARGS=()
        if [ -n "${VERIFIC_DIR}" ]; then
                echo "[INFO FLW-0036] Building Yosys with Verific from ${VERIFIC_DIR}."
                YOSYS_BAZEL_ARGS=(--config=verific "--repo_env=VERIFIC_DIR=${VERIFIC_DIR}")
        fi
        (cd "${DIR}/etc/yosys" && \
                ${NICE} bazelisk run --jobs="${PROC}" ${YOSYS_BAZEL_ARGS[@]+"${YOSYS_BAZEL_ARGS[@]}"} //:install -- "${YOSYS_PREFIX}" && \
                ./install_licenses.sh "${YOSYS_PREFIX}" ${YOSYS_BAZEL_ARGS[@]+"${YOSYS_BAZEL_ARGS[@]}"})

        echo "[INFO FLW-0031] Installing kepler-formal"
        KEPLER_PREFIX="${INSTALL_PATH}/kepler-formal"
        if [[ "${KEPLER_PREFIX}" != /* ]]; then
                KEPLER_PREFIX="$(pwd)/${KEPLER_PREFIX}"
        fi
        (cd "${DIR}/etc/kepler-formal" && \
                ${NICE} bazelisk run --jobs="${PROC}" //:install -- "${KEPLER_PREFIX}" && \
                ./install_licenses.sh "${KEPLER_PREFIX}")
}

__update_openroad_app_remote()
(
        cd tools/OpenROAD
        remotes=$(git remote)
        SAVEIFS=$IFS
        IFS=$'\n'
        remotes=($remotes)
        IFS=$SAVEIFS
        if [[ ! " ${remotes[@]} " =~ " ${OPENROAD_APP_REMOTE} " ]]; then
                git remote add "${OPENROAD_APP_REMOTE}" "${OPENROAD_APP_GIT_URL}"
        fi
)

__change_openroad_app_remote()
{
        base_url=$(dirname "${OPENROAD_APP_GIT_URL}")
        if [[ ${base_url##*/} = $base_url ]]; then
                OPENROAD_APP_REMOTE=${base_url##*:}
        else
                OPENROAD_APP_REMOTE=${base_url##*/}
        fi
        __update_openroad_app_remote
}

__update_openroad_app_latest()
(
        cd tools/OpenROAD
        git fetch "${OPENROAD_APP_REMOTE}"
        git checkout "${OPENROAD_APP_REMOTE}/${OPENROAD_APP_BRANCH}"
        git pull "${OPENROAD_APP_REMOTE}" "${OPENROAD_APP_BRANCH}"
        git submodule update --init --recursive
)

__common_setup()
{
        # Clone repositories
        if [ -z "${OPENROAD_FLOW_NO_GIT_INIT+x}" ]; then
                echo "[INFO FLW-0002] Updating git submodules."
                git submodule update --init --recursive
        fi

        if [ ! -z "${OPENROAD_APP_GIT_URL+x}" ]; then
                echo -n "[INFO FLW-0003] Changing OpenROAD app remote to"
                echo " ${OPENROAD_APP_GIT_URL}."
                __change_openroad_app_remote
        fi

        if [ -z "${SKIP_OPENROAD+x}" ] &&  ( [ ! -z "${USE_OPENROAD_APP_LATEST+x}" ] || [ "${OPENROAD_APP_BRANCH}" != "master" ] ) ; then
                echo -n "[INFO FLW-0004] Updating OpenROAD app to the HEAD"
                echo "  of ${OPENROAD_APP_REMOTE}/${OPENROAD_APP_BRANCH}."
                __update_openroad_app_latest
        fi
}

# Set up the 3D hybrid bonding yield flow. tools/YAP comes in with the other
# submodules; only its Python requirements are opt-in, so that a plain
# RTL-to-GDS build does not pull them into the user's environment.
__setup_3d()
{
        local venv="${DIR}/tools/install/yap-venv"
        echo "[INFO FLW-0035] Installing YAP Python requirements for the 3D flow into ${venv}."
        ${PYTHON_EXE:-python3} -m venv "${venv}"
        "${venv}/bin/python" -m pip install -r "${DIR}/tools/YAP/requirements.txt"
}

__logging()
{
        local log_file="build_openroad.log"
        echo "[INFO FLW-0027] Saving logs to ${log_file}"
        echo "[INFO FLW-0028] $__CMD"
        exec > >(tee -i "${log_file}")
        exec 2>&1
}

__cleanup()
{
        if [ -n "${VERIFIC_DIR}" ]; then
                local tools_real verific_real
                tools_real="$(cd "${DIR}/tools" && pwd -P)"
                verific_real="$(cd "${VERIFIC_DIR}" && pwd -P)"
                case "${verific_real}" in
                        "${tools_real}/verific"|"${tools_real}/verific"/*)
                                ;;
                        "${tools_real}"|"${tools_real}"/*)
                                echo "[ERROR FLW-0037] --with-verific path '${VERIFIC_DIR}' is inside tools/ outside tools/verific and would be removed by cleanup. Place Verific outside the repository or in tools/verific." >&2
                                exit 1
                                ;;
                esac
        fi
        if [ ! -z "${CLEAN_FORCE+x}" ]; then
                CLEAN_CMD="-x -d --force"
        else
                CLEAN_CMD="-x -d --interactive"
        fi
        echo "[INFO FLW-0026] Cleaning up previous binaries and build files."
        git clean ${CLEAN_CMD} -e /tools/verific tools
        git submodule foreach --recursive git clean ${CLEAN_CMD}
}

__logging
if [ -z "${LOCAL_BUILD+x}" ] && command -v docker &> /dev/null; then
        __validate_docker_verific_path
fi
if [ ! -z "${CLEAN_BEFORE+x}" ]; then
        __cleanup
fi
__args_setup
__common_setup

if [ ! -z "${SETUP_3D+x}" ]; then
        __setup_3d
fi

# Choose install method
if [ -z "${LOCAL_BUILD+x}" ] && command -v docker &> /dev/null; then
        echo "[INFO FLW-0000] Using docker build method."
        __docker_build
else
        echo -n "[INFO FLW-0001] Using local build method."
        echo " This will create binaries at 'tools/install' unless overwritten."
        __local_build
fi
