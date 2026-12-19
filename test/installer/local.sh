#!/usr/bin/env bash

set -euo pipefail

if [[ $# -lt 1 || $# -gt 2 ]]; then
    echo "Usage: $0 <ubuntu:24.04|ubuntu:26.04> [threads]" >&2
    exit 2
fi

base_image="$1"
case "$base_image" in
    ubuntu:24.04|ubuntu:26.04) ;;
    *)
        echo "Unsupported base image: ${base_image} (expected ubuntu:24.04 or ubuntu:26.04)" >&2
        exit 2
        ;;
esac

if [[ $# -eq 2 ]]; then
    num_threads="$2"
elif [[ "$OSTYPE" == "linux-gnu"* ]]; then
    num_threads="$(nproc --all)"
elif [[ "$OSTYPE" == "darwin"* ]]; then
    num_threads="$(sysctl -n hw.ncpu)"
else
    num_threads="2"
fi

if [[ ! "$num_threads" =~ ^[1-9][0-9]*$ ]]; then
    echo "Invalid thread count: ${num_threads}" >&2
    exit 2
fi

repo_dir="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd -P)"

# A linked git worktree stores a host-only gitdir path in .git, which does not
# resolve inside the container when setup.sh runs git submodule status.
if [[ -f "${repo_dir}/.git" ]]; then
    echo "Cannot run local installer from a linked git worktree (${repo_dir}/.git is a file); use a full clone." >&2
    exit 2
fi

docker_args=(
    run --rm
    -v "${repo_dir}:/src:ro"
    -e "NUM_THREADS=${num_threads}"
    -e "DEBIAN_FRONTEND=noninteractive"
)

# Mount node-local Git mirrors read-only when present (used by Jenkins pods
# whose checkouts borrow objects through .git/objects/info/alternates).
if [[ -n "${GIT_MIRRORS_DIR:-}" && -d "${GIT_MIRRORS_DIR}" ]]; then
    docker_args+=(-v "${GIT_MIRRORS_DIR}:${GIT_MIRRORS_DIR}:ro")
fi

# On Kubernetes pods, root processes share node pipe-page accounting; grant
# CAP_SYS_RESOURCE so Ubuntu 26.04 tee inside build_openroad.sh cannot abort.
if [[ "${LOCAL_INSTALLER_ADD_SYS_RESOURCE:-0}" == "1" ]]; then
    docker_args+=(--cap-add=SYS_RESOURCE)
fi
if [[ -n "${LOCAL_INSTALLER_CPUS:-}" ]]; then
    docker_args+=(--cpus="$LOCAL_INSTALLER_CPUS")
fi
if [[ -n "${LOCAL_INSTALLER_MEMORY:-}" ]]; then
    docker_args+=(--memory="$LOCAL_INSTALLER_MEMORY")
fi

container_script=$(cat <<'EOF'
set -euo pipefail
apt-get update
apt-get install -y --no-install-recommends ca-certificates git sudo
useradd --create-home --shell /bin/bash orfs
printf 'orfs ALL=(ALL) NOPASSWD: ALL\n' >/etc/sudoers.d/orfs
chmod 0440 /etc/sudoers.d/orfs
cp -a /src /home/orfs/OpenROAD-flow-scripts
chown -R orfs:orfs /home/orfs/OpenROAD-flow-scripts
git config --system --add safe.directory '*'
sudo -u orfs -- env -u VIRTUAL_ENV HOME=/home/orfs NUM_THREADS="$NUM_THREADS" NUM_CORES="$NUM_THREADS" bash -euo pipefail -c '
cd /home/orfs/OpenROAD-flow-scripts
git clean -ffdx
git submodule foreach --recursive git clean -ffdx
sudo DEBIAN_FRONTEND=noninteractive ./setup.sh
./build_openroad.sh --local --threads "$NUM_THREADS"
./test/installer/verify.sh --local
'
EOF
)

exec docker "${docker_args[@]}" "$base_image" bash -euo pipefail -c "$container_script"
