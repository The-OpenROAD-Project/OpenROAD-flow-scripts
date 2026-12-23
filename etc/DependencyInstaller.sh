#!/usr/bin/env bash

set -euo pipefail

# Capture the script's absolute directory before any cd
if [[ "$OSTYPE" == "darwin"* ]]; then
    _script_dir="$(dirname $(perl -e 'use Cwd "abs_path";print abs_path(shift)' $0))"
else
    _script_dir="$(dirname $(readlink -f $0))"
fi

# Make sure we are on the correct folder before beginning
cd "${_script_dir}/../"

_installORDependencies() {
    ./tools/OpenROAD/etc/DependencyInstaller.sh ${OR_INSTALLER_ARGS}
}

# Succeeds only if the Python interpreter $1 is 3.12 or newer. The lock files
# are compiled with Python 3.12, and older versions cannot install some of
# their pins.
_checkPython() {
    "$1" -c '
import sys
if sys.version_info < (3, 12):
    sys.exit("ERROR: etc/requirements-common_lock.txt needs Python 3.12"
             " or newer; %s is %s." % (sys.executable, sys.version.split()[0]))
'
}

_installPipCommon() {
    local lockfile piplock
    lockfile="${_script_dir}/requirements-common_lock.txt"
    piplock="${_script_dir}/requirements-pip_lock.txt"
    if [[ -n "${VIRTUAL_ENV:-}" ]]; then
        # The lock goes into the virtual environment, created if it does
        # not exist yet; the Docker images name one with ENV VIRTUAL_ENV.
        if [[ ! -e "${VIRTUAL_ENV}/bin/python3" && ! -L "${VIRTUAL_ENV}/bin/python3" ]]; then
            _checkPython python3 || exit 1
            python3 -m venv "${VIRTUAL_ENV}"
        elif [[ ! -x "${VIRTUAL_ENV}/bin/python3" ]] || ! _checkPython "${VIRTUAL_ENV}/bin/python3"; then
            echo "Move ${VIRTUAL_ENV} aside and recreate it with Python 3.12 or newer." >&2
            exit 1
        fi
        "${VIRTUAL_ENV}/bin/python3" -m pip install --no-cache-dir --upgrade --require-hashes -r "$piplock"
        "${VIRTUAL_ENV}/bin/python3" -m pip install --no-cache-dir -r "$lockfile"
    elif [[ "$OSTYPE" == "darwin"* ]]; then
        if [[ "$EUID" -eq 0 ]]; then
            echo "Error: Do NOT run with sudo."
            exit 1
        fi
        echo "Error: Activate a virtual environment on macOS."
        exit 1
    else
        _checkPython python3 || exit 1
        # pip before 23.3 fails --require-hashes on requirements-common_lock.txt:
        # it does not match an extras-bearing pin such as
        # googleapis-common-protos[grpc]==X against a plain request for the same
        # package. Raise pip first, from its own hashed lock.
        if [[ $(id -u) == 0 ]]; then
            python3 -m pip install --no-cache-dir --upgrade --require-hashes -r "$piplock"
            python3 -m pip install --no-cache-dir -r "$lockfile"
        else
            python3 -m pip install --no-cache-dir --user --upgrade --require-hashes -r "$piplock"
            python3 -m pip install --no-cache-dir --user -r "$lockfile"
        fi
    fi
}

# Enterprise Linux 8/9 cleanup
_install_EL8_EL9_CleanUp() {
    dnf clean -y all
}

# Enterprise Linux 8/9 package installation (EL8/EL9 = RHEL, Rocky Linux, or AlmaLinux)
_install_EL8_EL9_Packages() {
    # Re-detect EL version
    if [[ -f /etc/os-release ]]; then
        elVersion=$(awk -F= '/^VERSION_ID/{print $2}' /etc/os-release | sed 's/"//g' | cut -d. -f1)
    else
        echo "ERROR: Could not detect Enterprise Linux version"
        exit 1
    fi

    # EL8 and EL9 use `dnf`, instead of `yum`
    dnf -y update
    # The OpenROAD installer has installed curl, git and the libraries
    # its Bazel build and GUI need. Bazel downloads the compiler and the
    # libraries for OpenROAD, Yosys and kepler-formal. The flow needs make
    # and tcl (tclsh for cell-veneer/wrap.tcl), and build_openroad.sh needs
    # find.
    dnf -y install \
        findutils \
        make \
        tcl

    # The pip lock files need Python 3.12 or newer, which
    # is newer than the EL8 and EL9 defaults.
    dnf -y install python3.12 python3.12-pip
    update-alternatives --install /usr/bin/python3 python3 "$(command -v python3.12)" 50
    # EL8 registers its Python 3.6 with a higher priority, so select 3.12.
    update-alternatives --set python3 "$(command -v python3.12)"
}

_installUbuntuCleanUp() {
    apt-get autoclean -y
    apt-get autoremove -y
}

_installUbuntuPackages() {
    export DEBIAN_FRONTEND="noninteractive"
    apt-get -y update
    # The OpenROAD installer has installed curl, git and the libraries
    # its Bazel build and GUI need. Bazel downloads the compiler and the
    # libraries for OpenROAD, Yosys and kepler-formal. The flow needs make,
    # tcl (tclsh for cell-veneer/wrap.tcl), and a Python virtual environment
    # for etc/requirements-common_lock.txt.
    apt-get -y install --no-install-recommends \
        make \
        python3-venv \
        tcl

    if command -v docker &> /dev/null; then
        # The user can uninstall docker if they want to reinstall it,
        # and also this allows the user to choose drop in replacements
        # for docker, such as podman-docker
        echo "Docker is already installed, skip docker reinstall."
        return 0
    fi

    # Add Docker's official GPG key:
    install -m 0755 -d /etc/apt/keyrings
    curl -fsSL https://download.docker.com/linux/ubuntu/gpg \
        -o /etc/apt/keyrings/docker.asc
    chmod a+r /etc/apt/keyrings/docker.asc

    # Add the repository to Apt sources:
    echo "deb [arch=$(dpkg --print-architecture) signed-by=/etc/apt/keyrings/docker.asc] https://download.docker.com/linux/ubuntu \
        $(. /etc/os-release && echo "$VERSION_CODENAME") stable" | \
        tee /etc/apt/sources.list.d/docker.list > /dev/null

    apt-get -y update
    if [[ $1 != "rodete" ]]; then
        apt-get -y install --no-install-recommends \
            docker-ce \
            docker-ce-cli \
            containerd.io \
            docker-buildx-plugin \
            docker-compose-plugin
    fi
}

_installDarwinPackages() {
    brew install python
    brew install docker docker-buildx
}

_installCI() {
    apt-get -y update
    apt-get -y install --no-install-recommends \
        apt-transport-https \
        ca-certificates \
        coreutils \
        curl \
        gnupg \
        jq \
        lsb-release \
        python3 \
        software-properties-common \
        zip
}

_help() {
    cat <<EOF

All arguments and flags are only applicable for OpenROAD dependencies
Usage: $0 [-all|-base|-common] [-<ARGS>]
                                # Installs all of OpenROAD's dependencies no
                                #     need to run -base or -common. Requires
                                #     privileged access.
                                #
       $0 -base
                                # Installs OpenROAD's base dependencies using
                                #     package managers. -common must be
                                #     executed in another command.
       $0 -common
                                # Installs OpenROAD's common dependencies,
                                #     including Bazel (bazelisk) (-base must
                                #     be executed in another command).
       $0 -prefix=DIR
                                # Installs common dependencies in an existing
                                #     user-specified directory. Only used
                                #     with -common. This flag cannot be used
                                #     with sudo or with root access.
       $0 -local
                                # Installs common dependencies in
                                #    "$HOME/.local". Only used with
                                #    -common. This flag cannot be used with
                                #    sudo or with root access.
       $0 -ci
                                # Installs CI tools
       $0 -constant-build-dir
                                #  Use constant build directory, instead of
                                #    random one.
EOF
    exit "${1:-1}"
}

# default args
OR_INSTALLER_ARGS=""
# default option
option="none"
CI="no"

# default values, can be overwritten by cmdline args
while [ "$#" -gt 0 ]; do
    case "${1}" in
        -h|-help)
            _help 0
            ;;
        -all)
            if [[ "${option}" != "none" ]]; then
                echo "WARNING: previous argument -${option} will be overwritten with -all." >&2
            fi
            option="all"
            ;;
        -base)
            if [[ "${option}" != "none" ]]; then
                echo "WARNING: previous argument -${option} will be overwritten with -base." >&2
            fi
            option="base"
            ;;
        -common)
            if [[ "${option}" != "none" ]]; then
                echo "WARNING: previous argument -${option} will be overwritten with -common." >&2
            fi
            option="common"
            ;;
        -cmake)
            echo "ERROR: -cmake: the CMake build was removed. OpenROAD builds with Bazel." >&2
            exit 1
            ;;
        -local)
            OR_INSTALLER_ARGS="${OR_INSTALLER_ARGS} -local"
            ;;
        -ci)
            CI="yes"
            ;;
        -prefix=*)
            OR_INSTALLER_ARGS="${OR_INSTALLER_ARGS} $1"
            ;;
        -constant-build-dir)
            OR_INSTALLER_ARGS="${OR_INSTALLER_ARGS} $1"
            ;;
        -bazel|-save-deps-prefixes=*|-threads=*|-yosys-ver=*)
            # Kept as no-op warnings for callers (such as CI and provisioning)
            # that still pass legacy installer flags; Bazel is the only build
            # and etc/yosys/MODULE.bazel pins Yosys.
            echo "WARNING: ${1} has no effect and will be removed in a future release." >&2
            ;;
        *)
            echo "unknown option: ${1}" >&2
            _help
            ;;
    esac
    shift 1
done

if [[ "${option}" == "none"  ]]; then
        echo "You must use one of: -all|-base|-common" >&2
        _help
fi

# The OpenROAD installer puts the runtime libraries the Bazel builds
# need in -base, which needs root, and bazelisk in -common.
OR_INSTALLER_ARGS="${OR_INSTALLER_ARGS} -${option}"

platform="$(uname -s)"
case "${platform}" in
    "Linux" )
        if [[ -f /etc/os-release ]]; then
            os=$(awk -F= '/^NAME/{print $2}' /etc/os-release | sed 's/"//g')
        else
            os="Unidentified OS, could not find /etc/os-release."
        fi
        ;;
    "Darwin" )
        if [[ $(id -u) == 0 ]]; then>&2
            echo "ERROR: cannot install on macOS if you are root or using sudo  (not recommended for brew)." >&2
            exit 1
        fi
        os="Darwin"
        ;;
    *)
        echo "${platform} is not supported" >&2
        _help
        ;;
esac

case "${os}" in
    "Red Hat Enterprise Linux"* | "AlmaLinux" | "Rocky Linux")
        # Enterprise Linux support - dispatch based on specific version
        if [[ ${CI} == "yes" ]]; then
            echo "WARNING: Installing CI dependencies is only supported on Ubuntu 24.04 and 26.04" >&2
        fi

        # Detect EL version to choose appropriate functions
        if [[ -f /etc/os-release ]]; then
            elVersion=$(awk -F= '/^VERSION_ID/{print $2}' /etc/os-release | sed 's/"//g' | cut -d. -f1)
        else
            echo "ERROR: Could not detect Enterprise Linux version" >&2
            exit 1
        fi

        # Only EL8 and EL9 are supported; other versions stop before any install.
        case "${elVersion}" in
            "8"|"9")
                # EL8/EL9 = RHEL, Rocky Linux, or AlmaLinux
                # First install OpenROAD base
                _installORDependencies
                if [[ "${option}" == "base" || "${option}" == "all" ]]; then
                    _install_EL8_EL9_Packages
                    _install_EL8_EL9_CleanUp
                fi
                ;;
            *)
                echo "ERROR: Unsupported Enterprise Linux version: ${elVersion}" >&2
                exit 1
                ;;
        esac

        if [[ "${option}" == "common" || "${option}" == "all" ]]; then
            _installPipCommon
        fi
        ;;
    "Ubuntu" | "Debian GNU/Linux rodete" )
        version=$(awk -F= '/^VERSION_ID/{print $2}' /etc/os-release | sed 's/"//g')
        if [[ -z ${version} ]]; then
            version=$(awk -F= '/^VERSION_CODENAME/{print $2}' /etc/os-release | sed 's/"//g')
        fi
        if [[ ${CI} == "yes" ]]; then
            echo "Installing CI Tools"
            _installCI
        fi
        _installORDependencies
        if [[ "${option}" == "base" || "${option}" == "all" ]]; then
            _installUbuntuPackages "${version}"
            _installUbuntuCleanUp
        fi
        # The lock, which also has packages apt does not carry, among them
        # the klayout module the flow writes GDS with, goes into the
        # virtual environment VIRTUAL_ENV names; setup.sh names the
        # checkout's .venv. The lock needs Python 3.12, so on Ubuntu 22.04
        # (Python 3.10) the virtual environment needs a newer Python.
        if [[ "${option}" == "common" || "${option}" == "all" ]]; then
            if [[ -z "${VIRTUAL_ENV:-}" ]]; then
                echo "ERROR: set VIRTUAL_ENV to the virtual environment to" \
                    "install etc/requirements-common_lock.txt into," \
                    "or run setup.sh, which installs it into .venv." >&2
                exit 1
            fi
            _installPipCommon
        fi
        ;;
    "Darwin" )
        if [[ ${CI} == "yes" ]]; then
            echo "WARNING: Installing CI dependencies is only supported on Ubuntu 24.04 and 26.04" >&2
        fi
        _installORDependencies
        if [[ "${option}" == "base" || "${option}" == "all" ]]; then
            _installDarwinPackages
        fi
        if [[ "${option}" == "common" || "${option}" == "all" ]]; then
            _installPipCommon
        fi
        ;;
    *)
        echo "unsupported system: ${os}" >&2
        _help
        ;;
esac
