#!/usr/bin/env bash

set -euo pipefail
# With CDPATH set, cd can print the directory into the paths below.
unset CDPATH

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

repo_dir="$(cd -P -- "$(dirname -- "${BASH_SOURCE[0]}")/../.." && pwd -P)"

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

# Optional user bazelrc copied to /home/orfs/.bazelrc (outside the Git tree so
# git clean -ffdx preserves it), plus optional TLS CA bundle
# (INSTALLER_BAZEL_CACHE_CA -> /run/secrets/bazel-cache-ca) and Bearer auth
# token file (INSTALLER_BAZEL_CACHE_AUTH -> /run/secrets/bazel-cache-auth) read
# by /usr/local/bin/bazel-cache-cred-helper.
# Security notes (matching docker/Dockerfile.builder):
# - Keep ~/.bazelrc free of credentials because it applies to every Bazel
#   workspace built by build_openroad.sh.
# - Scope --credential_helper=<host>=/usr/local/bin/bazel-cache-cred-helper so
#   the token is never sent to unrelated hosts.
# - --tls_certificate replaces default trust roots for every grpcs:// endpoint.
# All optional files reach the container via one base64 stdin bundle so no host
# path reaches a docker option, DinD volume boundaries do not break mounts, and
# secrets written under /run/secrets live on tmpfs rather than the disk layer.
check_readable_file() {
    local var_name="$1"
    local path="$2"
    if [[ ! -f "${path}" ]] || ! cat <"${path}" >/dev/null; then
        echo "${var_name} must be a readable file: ${path}" >&2
        exit 2
    fi
}

check_outside_repo() {
    local var_name="$1"
    local cur="$2"
    local dir base out target hops=0
    while true; do
        if [[ "$cur" == */* ]]; then
            dir="${cur%/*}"
            base="${cur##*/}"
            [[ -z "$dir" ]] && dir="/"
        else
            dir="."
            base="$cur"
        fi
        out="$(cd -P -- "$dir" && pwd -P && printf x)"
        dir="${out%$'\n'x}"
        if [[ "$dir" == "/" ]]; then
            cur="/${base}"
        else
            cur="${dir}/${base}"
        fi
        if [[ "$cur" == "$repo_dir" || "$cur" == "${repo_dir}/"* ]]; then
            echo "${var_name} must be outside the repository checkout (${repo_dir}): ${cur}" >&2
            exit 2
        fi
        if [[ ! -L "$cur" ]]; then
            break
        fi
        hops=$((hops + 1))
        if [[ "$hops" -gt 40 ]]; then
            echo "${var_name} symlink chain too deep: ${cur}" >&2
            exit 2
        fi
        out="$(readlink "$cur" && printf x)"
        target="${out%$'\n'x}"
        if [[ "$target" == /* ]]; then
            cur="$target"
        elif [[ "$dir" == "/" ]]; then
            cur="/${target}"
        else
            cur="${dir}/${target}"
        fi
    done
}

use_stdin_bundle=0
if [[ -n "${INSTALLER_USER_BAZELRC:-}" ]]; then
    check_readable_file "INSTALLER_USER_BAZELRC" "${INSTALLER_USER_BAZELRC}"
    use_stdin_bundle=1
    docker_args+=(-e "HAS_INSTALLER_USER_BAZELRC=1")
fi
if [[ -n "${INSTALLER_BAZEL_CACHE_CA:-}" ]]; then
    check_readable_file "INSTALLER_BAZEL_CACHE_CA" "${INSTALLER_BAZEL_CACHE_CA}"
    use_stdin_bundle=1
    docker_args+=(-e "HAS_INSTALLER_BAZEL_CACHE_CA=1")
fi
if [[ -n "${INSTALLER_BAZEL_CACHE_AUTH:-}" ]]; then
    check_readable_file "INSTALLER_BAZEL_CACHE_AUTH" "${INSTALLER_BAZEL_CACHE_AUTH}"
    check_outside_repo "INSTALLER_BAZEL_CACHE_AUTH" "${INSTALLER_BAZEL_CACHE_AUTH}"
    if [[ ! -f "${repo_dir}/docker/bazel-cache-cred-helper" ]]; then
        echo "INSTALLER_BAZEL_CACHE_AUTH requires ${repo_dir}/docker/bazel-cache-cred-helper" >&2
        exit 2
    fi
    use_stdin_bundle=1
    docker_args+=(-e "HAS_INSTALLER_BAZEL_CACHE_AUTH=1")
fi
if [[ -n "${INSTALLER_BAZEL_CACHE_CA:-}" || -n "${INSTALLER_BAZEL_CACHE_AUTH:-}" ]]; then
    docker_args+=(--tmpfs "/run/secrets:mode=0755")
fi
if [[ "${use_stdin_bundle}" == "1" ]]; then
    docker_args+=(--interactive)
fi

container_script=$(cat <<'EOF'
set -euo pipefail
# Read standard input before any other command can consume it.
# BEGIN_STDIN_DECODER
if [[ "${HAS_INSTALLER_USER_BAZELRC:-0}" == "1" || "${HAS_INSTALLER_BAZEL_CACHE_CA:-0}" == "1" || "${HAS_INSTALLER_BAZEL_CACHE_AUTH:-0}" == "1" ]]; then
    (
        set +x
        umask 077
        saw_end=0
        while IFS=' ' read -r item_name item_b64; do
            case "$item_name" in
                bazelrc) dest=/etc/orfs-installer.bazelrc ;;
                ca)      dest=/run/secrets/bazel-cache-ca ;;
                auth)    dest=/run/secrets/bazel-cache-auth ;;
                END)
                    saw_end=1
                    break
                    ;;
                *)
                    echo "Unexpected installer stdin item: ${item_name}" >&2
                    exit 2
                    ;;
            esac
            printf '%s' "$item_b64" | base64 -d >"$dest"
        done
        if [[ "$saw_end" != "1" ]]; then
            echo "Truncated installer stdin bundle" >&2
            exit 2
        fi
        if [[ "${HAS_INSTALLER_USER_BAZELRC:-0}" == "1" && ! -f /etc/orfs-installer.bazelrc ]]; then
            echo "Missing bazelrc in installer stdin bundle" >&2
            exit 2
        fi
        if [[ "${HAS_INSTALLER_BAZEL_CACHE_CA:-0}" == "1" && ! -f /run/secrets/bazel-cache-ca ]]; then
            echo "Missing ca in installer stdin bundle" >&2
            exit 2
        fi
        if [[ "${HAS_INSTALLER_BAZEL_CACHE_AUTH:-0}" == "1" && ! -f /run/secrets/bazel-cache-auth ]]; then
            echo "Missing auth in installer stdin bundle" >&2
            exit 2
        fi
    )
fi
# END_STDIN_DECODER
apt-get update
apt-get install -y --no-install-recommends ca-certificates git sudo
useradd --create-home --shell /bin/bash orfs
printf 'orfs ALL=(ALL) NOPASSWD: ALL\n' >/etc/sudoers.d/orfs
chmod 0440 /etc/sudoers.d/orfs
cp -a /src /home/orfs/OpenROAD-flow-scripts
chown -R orfs:orfs /home/orfs/OpenROAD-flow-scripts
if [[ "${HAS_INSTALLER_USER_BAZELRC:-0}" == "1" ]]; then
    install -o orfs -g orfs -m 0600 /etc/orfs-installer.bazelrc /home/orfs/.bazelrc
    rm -f /etc/orfs-installer.bazelrc
fi
if [[ "${HAS_INSTALLER_BAZEL_CACHE_CA:-0}" == "1" ]]; then
    chmod 0444 /run/secrets/bazel-cache-ca
fi
if [[ "${HAS_INSTALLER_BAZEL_CACHE_AUTH:-0}" == "1" ]]; then
    install -o root -g root -m 0755 /src/docker/bazel-cache-cred-helper /usr/local/bin/bazel-cache-cred-helper
    chown orfs:orfs /run/secrets/bazel-cache-auth
    chmod 0400 /run/secrets/bazel-cache-auth
fi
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

emit_stdin_bundle() {
    set +x
    if [[ -n "${INSTALLER_USER_BAZELRC:-}" ]]; then
        printf 'bazelrc '
        base64 <"${INSTALLER_USER_BAZELRC}" | tr -d '\r\n'
        printf '\n'
    fi
    if [[ -n "${INSTALLER_BAZEL_CACHE_CA:-}" ]]; then
        printf 'ca '
        base64 <"${INSTALLER_BAZEL_CACHE_CA}" | tr -d '\r\n'
        printf '\n'
    fi
    if [[ -n "${INSTALLER_BAZEL_CACHE_AUTH:-}" ]]; then
        printf 'auth '
        base64 <"${INSTALLER_BAZEL_CACHE_AUTH}" | tr -d '\r\n'
        printf '\n'
    fi
    printf 'END\n'
}

if [[ "${use_stdin_bundle}" == "1" ]]; then
    exec docker "${docker_args[@]}" "$base_image" bash -euo pipefail -c "$container_script" < <(emit_stdin_bundle)
else
    exec docker "${docker_args[@]}" "$base_image" bash -euo pipefail -c "$container_script"
fi
