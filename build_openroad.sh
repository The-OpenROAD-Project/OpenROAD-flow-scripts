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

INSTALL_PATH="$(pwd)/tools/install"

OPENROAD_APP_USER_ARGS=()

DOCKER_OS_NAME="ubuntu26.04"
PROC=-1

function usage() {
        cat << EOF

Usage: $0 [-h|--help] [-o|--local] [--no_init]
          [-s|--skip_openroad] [--openroad_only]
          [-n|--nice] [-j|--jobs N]
          [--openroad-args STRING]
          [--install-path PATH] [--clean] [--clean-force]

          [-c|--copy-platforms]

Options:
    -h, --help              Print this help message.

    -o, --local             Build locally instead of building a Docker image.

    -s, --skip_openroad     Skip building OpenROAD.

    --openroad_only         Build only OpenROAD; skip Yosys and
                            kepler-formal. Requires --local.

    --no_init               Skip initializing submodules.

    -j, --jobs N            Run N Bazel jobs at a time when compiling
                            software.

    -n, --nice              Nice all jobs. Use all cpus unless --jobs is
                            also given, then run N jobs.

    --openroad-args STRING  Additional Bazel options for building OpenROAD
                            in etc/openroad. For example, to build an
                            OpenROAD checkout instead of the pinned commit:
                            '--override_module=openroad=/path/to/OpenROAD'.
                            Quotes group one argument that holds spaces.
                            All other characters, a backslash included,
                            are literal.

    --install-path PATH     Path to install tools. Default is ${INSTALL_PATH}.

    --clean                 Call git clean interactively before compile.
                            Useful to remove old build files.

    --clean-force           Call git clean before compile. WARNING: this option
                            will not ask for confirmation. Useful to remove
                            old build files.


Options valid only for Docker builds:
    -c, --copy-platforms    Copy platforms to inside docker image.

    --os=DOCKER_OS_NAME     Use ubuntu26.04 (default) or ubuntu24.04.

    This script builds the OpenROAD tools: openroad, yosys with its slang
    plugin, kepler-formal and GNU make, at the versions pinned in
    etc/openroad, etc/yosys, etc/kepler-formal and etc/make.

EOF
}

# Split a shell-like string into words and add them to
# OPENROAD_APP_USER_ARGS, the Bazel options for OpenROAD. A single or double quote groups a word. Every other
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
                -l|--latest|--or_branch|--or_repo)
                        echo "[ERROR FLW-0037] $1 was removed: etc/openroad/MODULE.bazel pins OpenROAD. To build another commit or a fork, change the commit or remote there, or build a checkout with --openroad-args '--override_module=openroad=/path/to/OpenROAD'; see etc/openroad/README.md." >&2
                        exit 1
                        ;;
                -s|--skip_openroad)
                        SKIP_OPENROAD=1
                        ;;
                --openroad_only)
                        OPENROAD_ONLY=1
                        ;;
                --no_init)
                        OPENROAD_FLOW_NO_GIT_INIT=1
                        ;;
                -j|--jobs)
                        PROC="$2"
                        shift
                        ;;
                -t|--threads)
                        echo "[ERROR FLW-0037] $1 was renamed --jobs: Bazel runs N jobs at a time." >&2
                        exit 1
                        ;;
                -n|--nice)
                        NICE="nice"
                        ;;
                -c|--copy-platforms)
                        DOCKER_COPY_PLATFORMS=1
                        ;;
                --with-verific)
                        echo "[ERROR FLW-0035] ORFS no longer builds Yosys with Verific; build it outside ORFS and set YOSYS_EXE, see docs/user/OwnYosys.md." >&2
                        exit 1
                        ;;
                --openroad-args-overwrite)
                        echo "[ERROR FLW-0037] $1 was removed: OpenROAD builds with Bazel from etc/openroad, whose .bazelrc holds the default options. --openroad-args adds Bazel options." >&2
                        exit 1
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
  Defaulting to 2 jobs. Use --jobs N to run N jobs"
EOF
  PROC=2
        fi
fi

echo "[INFO FLW-0028] Compiling with ${PROC} jobs."

__docker_build()
{
        echo "[INFO FLW-0020] Building docker image for OpenROAD Flow."
        if [ ! -z "${DOCKER_COPY_PLATFORMS+x}" ]; then
                cp .dockerignore{,.bak}
                sed -i '/flow\/platforms/d' .dockerignore
        fi
        ./etc/DockerHelper.sh create -target=dev -os="${DOCKER_OS_NAME}" -threads="${PROC}"
        ./etc/DockerHelper.sh create -target=builder -os="${DOCKER_OS_NAME}" -threads="${PROC}"
        if [ ! -z "${DOCKER_COPY_PLATFORMS+x}" ]; then
                mv .dockerignore{.bak,}
        fi
}

__local_build()
{
        # etc/openroad, etc/yosys, etc/kepler-formal and etc/make pin
        # OpenROAD, Yosys, kepler-formal and GNU make; Bazel downloads
        # them, their dependencies and the compiler. See the README.md in
        # each.
        if [ -z "${SKIP_OPENROAD+x}" ]; then
                echo "[INFO FLW-0018] Compiling OpenROAD."
                ${NICE} ./etc/install_tool.sh openroad "${INSTALL_PATH}/OpenROAD" \
                        --jobs="${PROC}" "${OPENROAD_APP_USER_ARGS[@]}"
        fi

        if [ ! -z "${OPENROAD_ONLY+x}" ]; then
                return
        fi

        echo "[INFO FLW-0017] Installing Yosys."
        ${NICE} ./etc/install_tool.sh yosys "${INSTALL_PATH}/yosys" --jobs="${PROC}"

        echo "[INFO FLW-0031] Installing kepler-formal"
        ${NICE} ./etc/install_tool.sh kepler-formal "${INSTALL_PATH}/kepler-formal" --jobs="${PROC}"

        echo "[INFO FLW-0035] Installing make."
        ${NICE} ./etc/install_tool.sh make "${INSTALL_PATH}/make" --jobs="${PROC}"
}

__common_setup()
{
        # Clone repositories
        if [ -z "${OPENROAD_FLOW_NO_GIT_INIT+x}" ]; then
                echo "[INFO FLW-0002] Updating git submodules."
                git submodule update --init --recursive
        fi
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
        if [ ! -z "${CLEAN_FORCE+x}" ]; then
                CLEAN_CMD="-x -d --force"
        else
                CLEAN_CMD="-x -d --interactive"
        fi
        echo "[INFO FLW-0026] Cleaning up previous binaries and build files."
        git clean ${CLEAN_CMD} tools
        git submodule foreach --recursive git clean ${CLEAN_CMD}
}

__logging
if [ ! -z "${CLEAN_BEFORE+x}" ]; then
        __cleanup
fi
__common_setup

# Choose install method
if [ -z "${LOCAL_BUILD+x}" ] && command -v docker &> /dev/null; then
        echo "[INFO FLW-0000] Using docker build method."
        __docker_build
else
        echo -n "[INFO FLW-0001] Using local build method."
        echo " This will create binaries at 'tools/install' unless overwritten."
        __local_build
fi
