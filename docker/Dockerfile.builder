# syntax=docker/dockerfile:1.7-labs

# Target with dependencies to build all flow tools from their sources.
# i.e., "./build_openroad.sh --local" from inside a docker container
# NOTE: don't use this file directly unless you know what you are doing,
# instead use etc/DockerHelper.sh

ARG fromImage=openroad/flow-ubuntu26.04-dev:latest
# Image holding the prebuilt tools/install of every tool except OpenROAD
# (a build of the orfs-tools target). By default they are built here.
ARG toolsImage=orfs-tools

FROM $fromImage AS orfs-base

WORKDIR /OpenROAD-flow-scripts
COPY --link dev_env.sh dev_env.sh
COPY --link build_openroad.sh build_openroad.sh

# Default empty named context for the Verific frontend. Pass
# --build-arg withVerific=1 --build-context verific=<path> (or use
# build_openroad.sh --with-verific) to supply a Verific folder without
# copying it into any image or cache layer.
FROM scratch AS verific

FROM orfs-base AS orfs-tools-builder

# Copy only tracked open-source tool trees (for license collection below),
# never the whole tools/ directory, so a local tools/verific folder or
# tools/install output cannot enter an intermediate COPY layer exported by
# Buildx mode=max cache.
COPY --link tools/FakeRAM2.0 tools/FakeRAM2.0
COPY --link tools/codespace tools/codespace
COPY --link etc/kepler-formal etc/kepler-formal
COPY --link etc/yosys etc/yosys
ARG numThreads=$(nproc)
# Set to 1 together with --build-context verific=<path> so an empty verific
# context fails loudly instead of silently building without Verific.
ARG withVerific=""
# Legacy build arg kept only to fail loudly with migration instructions.
ARG verificPath=""

RUN --mount=type=bind,from=verific,target=/tmp/verific-src,readonly <<EOF
set -e
if [ -n "${verificPath}" ]; then
    echo "Error: --build-arg verificPath is no longer supported; pass --build-arg withVerific=1 --build-context verific=<path> (or use build_openroad.sh --with-verific <path>)." >&2
    exit 1
fi
set -- --no_init --local --skip_openroad --threads "${numThreads}"
has_verific=0
if [ -n "$(ls -A /tmp/verific-src)" ]; then
    has_verific=1
    set -- "$@" --with-verific /tmp/verific-src
elif [ -n "${withVerific}" ]; then
    echo "Error: withVerific was set but the verific build context is empty." >&2
    exit 1
fi
if [ "${has_verific}" -eq 1 ]; then
    verific_cache="$(mktemp -d /tmp/orfs-bazel-cache.XXXXXX)"
    export XDG_CACHE_HOME="${verific_cache}"
fi
./build_openroad.sh "$@"
if [ "${has_verific}" -eq 1 ]; then
    yosys_out_base="$(cd etc/yosys && bazelisk info output_base)"
    kepler_out_base="$(cd etc/kepler-formal && bazelisk info output_base)"
    (cd etc/yosys && bazelisk shutdown)
    (cd etc/kepler-formal && bazelisk shutdown)
    for out_base in "${yosys_out_base}" "${kepler_out_base}"; do
        if [ -z "${out_base}" ] || [ "${out_base}" = "/" ]; then
            echo "Error: invalid Bazel output_base '${out_base}' during Verific cleanup." >&2
            exit 1
        fi
        chmod -R u+w "${out_base}" 2>/dev/null || true
        rm -rf "${out_base}"
    done
    chmod -R u+w "${verific_cache}" 2>/dev/null || true
    rm -rf "${verific_cache}" "${HOME}/.cache/bazel" "${HOME}/.cache/bazelisk" etc/yosys/bazel-* etc/kepler-formal/bazel-*
fi
EOF

# Collect LICENSE files from tracked open-source tool trees into the install
# directory so they are available in the final image. Enumerate tracked
# subdirectories explicitly so untracked folders under tools/ cannot leak into
# tools/install/licenses/.
RUN for d in /OpenROAD-flow-scripts/tools/FakeRAM2.0 /OpenROAD-flow-scripts/tools/codespace; do \
        [ -d "$d" ] || continue; \
        find "$d" \( -name "*LICENSE*" -o -name "*LICENSES*" \); \
    done \
    | while IFS= read -r f; do \
        rel="${f#/OpenROAD-flow-scripts/tools/}"; \
        mkdir -p "/OpenROAD-flow-scripts/tools/install/licenses/$(dirname "$rel")"; \
        cp -r "$f" "/OpenROAD-flow-scripts/tools/install/licenses/$rel"; \
    done

# Yosys, kepler-formal and their licenses, without sources or build trees.
FROM orfs-base AS orfs-tools

COPY --link --from=orfs-tools-builder /OpenROAD-flow-scripts/tools/install tools/install

FROM $toolsImage AS tools

FROM orfs-base AS orfs-openroad-builder

COPY --link --chmod=0755 docker/bazel-cache-cred-helper /usr/local/bin/bazel-cache-cred-helper
COPY --link --from=tools /OpenROAD-flow-scripts/tools/install tools/install
COPY --link tools/OpenROAD tools/OpenROAD
ARG numThreads=$(nproc)
# The OpenROAD version, e.g. 26Q4-1798-g6932b6296c. Without git metadata,
# OpenROAD reports "unknown" unless this is set.
ARG openroadVersion=""
# Validated here too because an external toolsImage skips orfs-tools-builder.
ARG withVerific=""
ARG verificPath=""

# Only the disk, repository, and Bazelisk caches persist between builds.
# Bazel's output base and build logs stay on the container layer and are
# removed at step exit so logs do not enter image or cache layers.
#
# Callers may pass optional BuildKit secrets without baking endpoints or
# credentials into layers:
#   * `--secret id=bazelrc,src=<file>` injects a temporary user.bazelrc for
#     OpenROAD (loaded via `try-import %workspace%/user.bazelrc`). Keep
#     credentials out of user.bazelrc and do not enable `--announce_rc`.
#   * `--secret id=bazel-cache-auth,src=<file>` supplies an optional Bearer
#     token read by `--credential_helper=<host>=/usr/local/bin/bazel-cache-cred-helper`.
#     Always include the `<host>=` prefix so Bazel never sends the token to
#     other endpoints.
#   * `--secret id=bazel-cache-ca,src=<file>` supplies an optional TLS CA bundle
#     for `--tls_certificate=/run/secrets/bazel-cache-ca`. `--tls_certificate`
#     replaces default trust roots for every `grpcs://` endpoint, so also
#     override or clear `--experimental_remote_downloader`, or include public
#     roots in the bundle.
#   * Keep every secret `src` file outside the build context (or excluded by
#     `.dockerignore`, which excludes `user.bazelrc` and
#     `tools/OpenROAD/user.bazelrc`) so `COPY` cannot pack it into an image.
#   * BuildKit keeps secret contents out of this step's cache key; pass
#     `--no-cache-filter orfs-openroad-builder` (or change `numThreads`) when
#     adding, changing, or removing `--secret` on a warm cache.
# Omitting any secret is a no-op.
RUN --mount=type=cache,target=/root/.cache/bazel-disk-cache \
    --mount=type=cache,target=/root/.cache/bazel-repository-cache \
    --mount=type=cache,target=/root/.cache/bazelisk \
    --mount=type=secret,id=bazelrc,target=/OpenROAD-flow-scripts/tools/OpenROAD/user.bazelrc,mode=0400,required=false \
    --mount=type=secret,id=bazel-cache-auth,target=/run/secrets/bazel-cache-auth,mode=0400,required=false \
    --mount=type=secret,id=bazel-cache-ca,target=/run/secrets/bazel-cache-ca,mode=0444,required=false \
    <<EOF
set -e
cleanup() {
    (cd ./tools/OpenROAD && (bazelisk shutdown 2>/dev/null || bazel shutdown 2>/dev/null || true))
    chmod -R u+w /root/.cache/bazel 2>/dev/null || true
    rm -rf /root/.cache/bazel tools/OpenROAD/bazel-* tools/OpenROAD/build build_openroad.log
}
if [ -n "${verificPath}" ]; then
    echo "Error: --build-arg verificPath is no longer supported; pass --build-arg withVerific=1 --build-context verific=<path> (or use build_openroad.sh --with-verific <path>)." >&2
    exit 1
fi
if [ -n "${withVerific}" ]; then
    if [ ! -x tools/install/yosys/bin/yosys ] || \
       ! tools/install/yosys/bin/yosys -q -p "read -verific" >/dev/null 2>&1; then
        echo "Error: withVerific was set but toolsImage does not provide Yosys with the Verific frontend." >&2
        exit 1
    fi
fi
trap cleanup EXIT
OPENROAD_VERSION="${openroadVersion}" \
./build_openroad.sh --no_init \
                    --local \
                    --openroad_only \
                    --threads ${numThreads}
if [ ! -x tools/install/OpenROAD/bin/openroad ]; then
    echo "Error: tools/install/OpenROAD/bin/openroad is missing or not executable." >&2
    exit 1
fi
EOF

# tools/OpenROAD/openroad/sta is excluded because it is covered by a separate
# commercial license agreement.
RUN find /OpenROAD-flow-scripts/tools/OpenROAD \( -name "*LICENSE*" -o -name "*LICENSES*" \) \
    | grep -v '/OpenROAD/openroad/sta/' \
    | while IFS= read -r f; do \
        rel="${f#/OpenROAD-flow-scripts/tools/}"; \
        mkdir -p "/OpenROAD-flow-scripts/tools/install/licenses/$(dirname "$rel")"; \
        cp -r "$f" "/OpenROAD-flow-scripts/tools/install/licenses/$rel"; \
    done

FROM orfs-base

# The order for copying the directories is based on the frequency of changes (ascending order),
# and the layer size (descending order)
COPY --link docker docker
COPY --link flow/tutorials flow/tutorials
COPY --link docs docs
COPY --link flow/test flow/test
COPY --link flow/platforms flow/platforms
COPY --link flow/util flow/util
COPY --link flow/scripts flow/scripts
COPY --link flow/designs flow/designs
COPY --link tools/AutoTuner tools/AutoTuner
COPY --link tools/FakeRAM2.0 tools/FakeRAM2.0

COPY --link --from=orfs-openroad-builder /OpenROAD-flow-scripts/tools/install tools/install
COPY --link \
     --exclude=.git* --exclude=tools/ --exclude=docs/ --exclude=docker/ \
     --exclude=flow/designs --exclude=flow/platforms --exclude=flow/scripts \
     --exclude=flow/test --exclude=flow/tutorials --exclude=flow/util \
  . ./
