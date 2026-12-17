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

# Bazel builds OpenROAD, Yosys, kepler-formal and make from etc/, and
# downloads their compiler and libraries; bazelisk, which runs the Bazel
# version each folder's .bazelversion names, is all they need on the
# host. Bump these together, with the checksums from the release page.
BAZELISK_VERSION="1.28.1"
BAZELISK_SHA256_AMD64="22e7d3a188699982f661cf4687137ee52d1f24fec1ec893d91a6c4d791a75de8"
BAZELISK_SHA256_ARM64="8ded44b58a0d9425a4178af26cf17693feac3b87bdcfef0a2a0898fcd1afc9f2"

# Installs bazelisk into ${PREFIX}/bin, /usr/local/bin by default, unless
# a bazelisk is already on PATH.
_installBazelisk() {
    if command -v bazelisk &> /dev/null; then
        echo "bazelisk is already installed: $(command -v bazelisk)"
        return 0
    fi
    if [[ "$OSTYPE" == "darwin"* ]]; then
        brew install bazelisk
        return 0
    fi
    local arch sha256 bindir
    case "$(uname -m)" in
        x86_64)
            arch=amd64
            sha256="${BAZELISK_SHA256_AMD64}"
            ;;
        aarch64)
            arch=arm64
            sha256="${BAZELISK_SHA256_ARM64}"
            ;;
        *)
            echo "ERROR: no bazelisk for $(uname -m)" >&2
            exit 1
            ;;
    esac
    bindir="${PREFIX:-/usr/local}/bin"
    mkdir -p "${bindir}"
    curl -sSfL --retry 5 -o "${bindir}/bazelisk.download" \
        "https://github.com/bazelbuild/bazelisk/releases/download/v${BAZELISK_VERSION}/bazelisk-linux-${arch}"
    if ! echo "${sha256}  ${bindir}/bazelisk.download" | sha256sum --quiet -c -; then
        rm -f "${bindir}/bazelisk.download"
        echo "ERROR: bazelisk v${BAZELISK_VERSION} does not match its checksum" >&2
        exit 1
    fi
    chmod +x "${bindir}/bazelisk.download"
    mv "${bindir}/bazelisk.download" "${bindir}/bazelisk"
    echo "Installed bazelisk v${BAZELISK_VERSION} in ${bindir}"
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
    # Bazel downloads the compiler and the libraries for OpenROAD, Yosys,
    # kepler-formal and make; git fetches OpenROAD, curl bazelisk.
    # build_openroad.sh needs find.
    dnf -y install findutils git
    # EL9 ships curl-minimal, which conflicts with the full curl package.
    if ! command -v curl &> /dev/null; then
        dnf -y install curl
    fi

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
    # Bazel downloads the compiler and the libraries for OpenROAD, Yosys,
    # kepler-formal and make; git fetches OpenROAD, curl bazelisk. The
    # flow needs a Python virtual environment for
    # etc/requirements-common_lock.txt.
    apt-get -y install --no-install-recommends \
        ca-certificates curl git python3-venv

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

Usage: $0 [-all|-base|-common] [-<ARGS>]
                                # Installs all of ORFS's dependencies no
                                #     need to run -base or -common. Requires
                                #     privileged access.
                                #
       $0 -base
                                # Installs ORFS's dependencies using
                                #     package managers. -common must be
                                #     executed in another command.
       $0 -common
                                # Installs bazelisk, which builds the
                                #     tools, and the Python packages
                                #     (-base must be executed in another
                                #     command).
       $0 -prefix=DIR
                                # Installs bazelisk in DIR/bin. Only used
                                #     with -common. This flag cannot be used
                                #     with sudo or with root access.
       $0 -local
                                # Installs bazelisk in "$HOME/.local/bin".
                                #     Only used with -common. This flag
                                #     cannot be used with sudo or with root
                                #     access.
       $0 -ci
                                # Installs CI tools
EOF
    exit "${1:-1}"
}

# default prefix
PREFIX=""
# default option
option="none"
# default isLocal
isLocal="false"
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
        -local)
            PREFIX="${HOME}/.local"
            ;;
        -ci)
            CI="yes"
            ;;
        -prefix=*)
            PREFIX=${1#*=}
            ;;
        -constant-build-dir)
            # The Docker images and the CI pipeline still pass it; it was
            # for OpenROAD's installer, which this no longer runs.
            echo "WARNING: ${1} has no effect; Bazel builds the tools." >&2
            ;;
        -yosys-ver=*)
            # The CI pipeline still passes it; etc/yosys pins Yosys.
            echo "WARNING: ${1} has no effect; etc/yosys/MODULE.bazel pins Yosys." >&2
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
            _installBazelisk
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
            _installBazelisk
            _installPipCommon
        fi
        ;;
    "Darwin" )
        if [[ ${CI} == "yes" ]]; then
            echo "WARNING: Installing CI dependencies is only supported on Ubuntu 24.04 and 26.04" >&2
        fi
        if [[ "${option}" == "base" || "${option}" == "all" ]]; then
            _installDarwinPackages
        fi
        if [[ "${option}" == "common" || "${option}" == "all" ]]; then
            _installBazelisk
            _installPipCommon
        fi
        ;;
    *)
        echo "unsupported system: ${os}" >&2
        _help
        ;;
esac
