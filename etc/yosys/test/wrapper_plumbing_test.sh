#!/usr/bin/env bash
# Fast regression tests for ORFS installer and Verific wrapper plumbing:
# 1. etc/DependencyInstaller.sh rejection of removed legacy flags.
# 2. build_openroad.sh --with-verific staging, forwarding, and cleanup in Docker
#    mode (on both success and failure).
# 3. build_openroad.sh --local --skip_openroad --with-verific forwarding of
#    Verific flags to both bazelisk and install_licenses.sh.
# 4. flow/scripts/synth_preamble.tcl single synth_verilog_files call,
#    case-insensitive .vhd/.vhdl matching, pure-VHDL -vlog-* skipping, and
#    log_cmd logging (when tclsh is installed).
set -euo pipefail

REPO_ROOT="$(cd "$(dirname "$0")/../../.." && pwd)"
TMP="$(mktemp -d)"
trap 'rm -rf "$TMP"' EXIT

# 1. DependencyInstaller.sh rejects removed legacy flags
for flag in \
    "-save-deps-prefixes=/etc/openroad_deps_prefixes.txt" \
    "-bazel" \
    "-threads=4" \
    "-yosys-ver=v0.68"
do
    rc=0
    err="$(bash "${REPO_ROOT}/etc/DependencyInstaller.sh" "${flag}" -h 2>&1 >/dev/null)" || rc=$?
    if [[ "${rc}" -ne 1 ]]; then
        echo "FAIL: DependencyInstaller.sh exited ${rc} instead of 1 for removed flag ${flag}: ${err}" >&2
        exit 1
    fi
    if ! grep -Fq "unknown option: ${flag}" <<<"${err}"; then
        echo "FAIL: DependencyInstaller.sh did not report unknown option on stderr for ${flag}: ${err}" >&2
        exit 1
    fi
done
echo "PASS: DependencyInstaller.sh rejects removed legacy flags"

# 2. build_openroad.sh --with-verific in Docker mode (success, failure, 0555/symlink, in-place, and unsafe paths)
mkdir -p "$TMP/docker_repo/etc" "$TMP/docker_repo/tools/FakeRAM2.0/verific" "$TMP/docker_repo/vendor/verific" \
    "$TMP/bin" "$TMP/fake_verific/ro_sub" "$TMP/ext_target"
echo "marker" > "$TMP/fake_verific/marker.txt"
echo "external" > "$TMP/ext_target/linked.txt"
ln -s "$TMP/ext_target/linked.txt" "$TMP/fake_verific/linked.txt"
echo "readonly" > "$TMP/fake_verific/ro_sub/data.txt"
chmod 0555 "$TMP/fake_verific/ro_sub"
chmod 0444 "$TMP/fake_verific/ro_sub/data.txt"
trap 'chmod -R u+w "$TMP" 2>/dev/null || true; rm -rf "$TMP"' EXIT

cp "${REPO_ROOT}/build_openroad.sh" "$TMP/docker_repo/build_openroad.sh"
cp "${REPO_ROOT}/dev_env.sh" "$TMP/docker_repo/dev_env.sh"
cat > "$TMP/bin/docker" <<'EOF'
#!/usr/bin/env bash
exit 0
EOF
chmod +x "$TMP/bin/docker"

cat > "$TMP/docker_repo/etc/DockerHelper.sh" <<'EOF'
#!/usr/bin/env bash
args="$*"
printf '%s\n' "${args}" >> "${DOCKER_HELPER_LOG:?}"
if [[ "${args}" == *"-target=builder"* ]]; then
    ctx_path="${args#*--build-context verific=}"
    ctx_path="${ctx_path%% *}"
    if [[ -z "${ctx_path}" || ! -f "${ctx_path}/marker.txt" ]]; then
        echo "FAIL: staged verific build-context '${ctx_path}' missing marker.txt" >&2
        exit 1
    fi
    if [[ "${ctx_path}" == "${PWD}" || "${ctx_path}" == "${PWD}/"* ]]; then
        echo "FAIL: staged verific build-context '${ctx_path}' must live outside repo" >&2
        exit 1
    fi
    if [[ ! "${ctx_path}" =~ ^/[A-Za-z0-9._/-]+$ ]]; then
        echo "FAIL: staged verific build-context '${ctx_path}' contains unsafe characters" >&2
        exit 1
    fi
    if [[ "${CHECK_DEREF:-0}" == "1" ]] && [[ -L "${ctx_path}/linked.txt" || ! -f "${ctx_path}/linked.txt" ]]; then
        echo "FAIL: symlink in staged verific context was not dereferenced" >&2
        exit 1
    fi
    if [[ "${FAIL_BUILDER:-0}" == "1" ]]; then
        exit 1
    fi
fi
EOF
chmod +x "$TMP/docker_repo/etc/DockerHelper.sh"

mkdir -p "$TMP/stage_tmp"
TMPDIR="$TMP/stage_tmp" DOCKER_HELPER_LOG="$TMP/docker_ok.log" CHECK_DEREF=1 PATH="$TMP/bin:$PATH" \
    bash "$TMP/docker_repo/build_openroad.sh" --no_init --with-verific "$TMP/fake_verific" >/dev/null
if ! grep -Eq -- '-target=builder.*-buildArgs=--build-arg withVerific=1 --build-context verific=.*/orfs-verific-ctx\.[^ ]+' "$TMP/docker_ok.log"; then
    echo "FAIL: build_openroad.sh did not forward verific build-context to DockerHelper.sh:" >&2
    cat "$TMP/docker_ok.log" >&2
    exit 1
fi
if compgen -G "$TMP/stage_tmp/orfs-verific-ctx.*" >/dev/null; then
    echo "FAIL: build_openroad.sh left staged verific context behind after success" >&2
    exit 1
fi

if TMPDIR="$TMP/stage_tmp" DOCKER_HELPER_LOG="$TMP/docker_fail.log" FAIL_BUILDER=1 PATH="$TMP/bin:$PATH" \
    bash "$TMP/docker_repo/build_openroad.sh" --no_init --with-verific "$TMP/fake_verific" >/dev/null 2>&1; then
    echo "FAIL: expected build_openroad.sh to fail when DockerHelper.sh fails" >&2
    exit 1
fi
if compgen -G "$TMP/stage_tmp/orfs-verific-ctx.*" >/dev/null; then
    echo "FAIL: build_openroad.sh left staged verific context behind after failure" >&2
    exit 1
fi

# Existing tools/verific (including an external symlink) is staged with cp -RL
# outside the repo and preserved untouched on the host.
mkdir -p "$TMP/docker_repo/tools/verific"
echo "marker" > "$TMP/docker_repo/tools/verific/marker.txt"
ln -s "$TMP/ext_target/linked.txt" "$TMP/docker_repo/tools/verific/linked.txt"
TMPDIR="$TMP/stage_tmp" DOCKER_HELPER_LOG="$TMP/docker_inplace.log" CHECK_DEREF=1 PATH="$TMP/bin:$PATH" \
    bash "$TMP/docker_repo/build_openroad.sh" --no_init --with-verific tools/verific >/dev/null
if ! grep -Eq -- '-buildArgs=--build-arg withVerific=1 --build-context verific=.*/orfs-verific-ctx\.[^ ]+' "$TMP/docker_inplace.log"; then
    echo "FAIL: build_openroad.sh did not stage tools/verific into an external build-context:" >&2
    cat "$TMP/docker_inplace.log" >&2
    exit 1
fi
if [[ ! -f "$TMP/docker_repo/tools/verific/marker.txt" || ! -L "$TMP/docker_repo/tools/verific/linked.txt" ]]; then
    echo "FAIL: build_openroad.sh modified or deleted user-owned tools/verific" >&2
    exit 1
fi
if compgen -G "$TMP/stage_tmp/orfs-verific-ctx.*" >/dev/null; then
    echo "FAIL: build_openroad.sh left staged verific context behind after tools/verific build" >&2
    exit 1
fi

# --clean-force --with-verific tools/verific cleans other tools/ artifacts without deleting tools/verific
mkdir -p "$TMP/clean_repo/etc" "$TMP/clean_repo/tools/FakeRAM2.0" "$TMP/clean_repo/tools/install" "$TMP/clean_repo/tools/verific"
cp "${REPO_ROOT}/build_openroad.sh" "$TMP/clean_repo/build_openroad.sh"
cp "${REPO_ROOT}/dev_env.sh" "$TMP/clean_repo/dev_env.sh"
cp "$TMP/docker_repo/etc/DockerHelper.sh" "$TMP/clean_repo/etc/DockerHelper.sh"
echo "tracked" > "$TMP/clean_repo/tools/FakeRAM2.0/tracked.txt"
echo "stale" > "$TMP/clean_repo/tools/install/stale.bin"
echo "marker" > "$TMP/clean_repo/tools/verific/marker.txt"
(
    cd "$TMP/clean_repo"
    git init -q
    git config user.name test
    git config user.email test@example.com
    git add build_openroad.sh dev_env.sh etc/DockerHelper.sh tools/FakeRAM2.0/tracked.txt
    git commit -qm init
)
TMPDIR="$TMP/stage_tmp" DOCKER_HELPER_LOG="$TMP/docker_clean.log" PATH="$TMP/bin:$PATH" \
    bash "$TMP/clean_repo/build_openroad.sh" --no_init --clean-force --with-verific tools/verific >/dev/null
if [[ ! -f "$TMP/clean_repo/tools/verific/marker.txt" ]]; then
    echo "FAIL: --clean-force deleted tools/verific" >&2
    exit 1
fi
if [[ -e "$TMP/clean_repo/tools/install/stale.bin" ]]; then
    echo "FAIL: --clean-force did not clean tools/install/stale.bin" >&2
    exit 1
fi

# --clean-force with an unsafe in-repo Verific path must reject with FLW-0037 before git clean deletes it
mkdir -p "$TMP/clean_repo/tools/FakeRAM2.0/verific"
echo "marker" > "$TMP/clean_repo/tools/FakeRAM2.0/verific/marker.txt"
rm -f "$TMP/docker_clean_unsafe.log"
if out="$(TMPDIR="$TMP/stage_tmp" DOCKER_HELPER_LOG="$TMP/docker_clean_unsafe.log" PATH="$TMP/bin:$PATH" \
    bash "$TMP/clean_repo/build_openroad.sh" --no_init --clean-force --with-verific tools/FakeRAM2.0/verific 2>&1)"; then
    echo "FAIL: expected --clean-force --with-verific tools/FakeRAM2.0/verific to fail" >&2
    exit 1
fi
if ! grep -Fq 'FLW-0037' <<<"${out}"; then
    echo "FAIL: expected FLW-0037 for --clean-force with unsafe verific path, got:" >&2
    printf '%s\n' "${out}" >&2
    exit 1
fi
if [[ ! -f "$TMP/clean_repo/tools/FakeRAM2.0/verific/marker.txt" ]]; then
    echo "FAIL: --clean-force deleted unsafe verific directory before FLW-0037 check" >&2
    exit 1
fi
if [[ -e "$TMP/docker_clean_unsafe.log" ]]; then
    echo "FAIL: DockerHelper.sh was invoked for --clean-force with unsafe verific path" >&2
    exit 1
fi
if out="$(PATH="$TMP/bin:$PATH" \
    bash "$TMP/clean_repo/build_openroad.sh" --no_init --local --skip_openroad --clean-force --with-verific tools/FakeRAM2.0/verific 2>&1)"; then
    echo "FAIL: expected --local --clean-force --with-verific tools/FakeRAM2.0/verific to fail" >&2
    exit 1
fi
if ! grep -Fq 'FLW-0037' <<<"${out}"; then
    echo "FAIL: expected FLW-0037 for --local --clean-force with unsafe tools/ verific path, got:" >&2
    printf '%s\n' "${out}" >&2
    exit 1
fi
if [[ ! -f "$TMP/clean_repo/tools/FakeRAM2.0/verific/marker.txt" ]]; then
    echo "FAIL: --local --clean-force deleted unsafe verific directory before FLW-0037 check" >&2
    exit 1
fi
rm -rf "$TMP/clean_repo/tools/FakeRAM2.0/verific"

# In-repo TMPDIR and TMPDIR with spaces must fall back outside the repo with a safe path
mkdir -p "$TMP/docker_repo/etc/yosys" "$TMP/dir with space" "$TMP/empty_verific"
for bad_tmp in "$TMP/docker_repo/etc/yosys" "$TMP/dir with space"; do
    TMPDIR="${bad_tmp}" DOCKER_HELPER_LOG="$TMP/docker_badtmp.log" PATH="$TMP/bin:$PATH" \
        bash "$TMP/docker_repo/build_openroad.sh" --no_init --with-verific "$TMP/fake_verific" >/dev/null
    if compgen -G "${bad_tmp}/orfs-verific-ctx.*" >/dev/null; then
        echo "FAIL: build_openroad.sh staged inside unsafe TMPDIR '${bad_tmp}'" >&2
        exit 1
    fi
done

# Empty Verific directory must fail loudly with FLW-0038
if out="$(DOCKER_HELPER_LOG="$TMP/docker_empty.log" PATH="$TMP/bin:$PATH" \
    bash "$TMP/docker_repo/build_openroad.sh" --no_init --with-verific "$TMP/empty_verific" 2>&1)"; then
    echo "FAIL: expected build_openroad.sh to reject empty verific directory" >&2
    exit 1
fi
if ! grep -Fq 'FLW-0038' <<<"${out}"; then
    echo "FAIL: expected FLW-0038 for empty verific directory, got:" >&2
    printf '%s\n' "${out}" >&2
    exit 1
fi

# Unsafe in-repo paths that Dockerfile.builder copies into the final image must fail with FLW-0037
echo "marker" > "$TMP/docker_repo/tools/FakeRAM2.0/verific/marker.txt"
echo "marker" > "$TMP/docker_repo/vendor/verific/marker.txt"
for unsafe in "tools/FakeRAM2.0/verific" "vendor/verific"; do
    rm -f "$TMP/docker_unsafe.log"
    if out="$(TMPDIR="$TMP/stage_tmp" DOCKER_HELPER_LOG="$TMP/docker_unsafe.log" PATH="$TMP/bin:$PATH" \
        bash "$TMP/docker_repo/build_openroad.sh" --no_init --with-verific "${unsafe}" 2>&1)"; then
        echo "FAIL: expected build_openroad.sh to reject unsafe in-repo path '${unsafe}'" >&2
        exit 1
    fi
    if ! grep -Fq 'FLW-0037' <<<"${out}"; then
        echo "FAIL: expected FLW-0037 error for '${unsafe}', got:" >&2
        printf '%s\n' "${out}" >&2
        exit 1
    fi
    if [[ -e "$TMP/docker_unsafe.log" ]]; then
        echo "FAIL: DockerHelper.sh was invoked for unsafe in-repo path '${unsafe}'" >&2
        exit 1
    fi
done
echo "PASS: build_openroad.sh --with-verific Docker staging, forwarding, and cleanup"

# 3. build_openroad.sh --local --skip_openroad --with-verific forwards args to bazelisk & install_licenses.sh
mkdir -p "$TMP/local_repo/etc/yosys" "$TMP/local_repo/etc/kepler-formal" "$TMP/local_bin"
cp "${REPO_ROOT}/build_openroad.sh" "$TMP/local_repo/build_openroad.sh"
cp "${REPO_ROOT}/dev_env.sh" "$TMP/local_repo/dev_env.sh"
cat > "$TMP/local_bin/bazelisk" <<'EOF'
#!/usr/bin/env bash
printf 'bazelisk %s %s\n' "$(basename "$PWD")" "$*" >> "${LOCAL_LOG:?}"
EOF
chmod +x "$TMP/local_bin/bazelisk"
cat > "$TMP/local_repo/etc/yosys/install_licenses.sh" <<'EOF'
#!/usr/bin/env bash
printf 'install_licenses yosys %s\n' "$*" >> "${LOCAL_LOG:?}"
EOF
cat > "$TMP/local_repo/etc/kepler-formal/install_licenses.sh" <<'EOF'
#!/usr/bin/env bash
printf 'install_licenses kepler %s\n' "$*" >> "${LOCAL_LOG:?}"
EOF
chmod +x "$TMP/local_repo/etc/yosys/install_licenses.sh" "$TMP/local_repo/etc/kepler-formal/install_licenses.sh"

LOCAL_LOG="$TMP/local.log" PATH="$TMP/local_bin:$PATH" \
    bash "$TMP/local_repo/build_openroad.sh" --no_init --local --skip_openroad \
    --threads 2 --with-verific "$TMP/fake_verific" --install-path "$TMP/install" >/dev/null
want_verific="--config=verific --repo_env=VERIFIC_DIR=$(cd "$TMP/fake_verific" && pwd)"
if ! grep -Fq "bazelisk yosys run --jobs=2 ${want_verific} //:install -- $TMP/install/yosys" "$TMP/local.log"; then
    echo "FAIL: bazelisk run args mismatch:" >&2
    cat "$TMP/local.log" >&2
    exit 1
fi
if ! grep -Fq "install_licenses yosys $TMP/install/yosys ${want_verific}" "$TMP/local.log"; then
    echo "FAIL: install_licenses.sh args mismatch:" >&2
    cat "$TMP/local.log" >&2
    exit 1
fi
echo "PASS: build_openroad.sh --local --with-verific forwards config to bazelisk and install_licenses.sh"

# 4. synth_preamble.tcl verific branch checks
if command -v tclsh >/dev/null 2>&1; then
    cat > "$TMP/test_synth_preamble.tcl" <<'TCL'
proc run_case {files inc defs} {
  set ::calls {}
  set ::surgery_runs 0
  set ::env(VERILOG_FILES) $files
  set ::env(VERILOG_INCLUDE_DIRS) $inc
  set ::env(VERILOG_DEFINES) $defs
  read_design_sources
  return [list $::surgery_runs $::calls]
}
proc yosys {args} {}
proc erase_non_stage_variables {args} {}
proc env_var_or_empty {v} { expr { [info exists ::env($v)] ? $::env($v) : "" } }
proc auto_memories_blackboxes {} { return {} }
proc auto_memories_names {f} { return {} }
proc log_cmd {cmd args} {
  lappend ::calls [list LOG_CMD $cmd {*}$args]
  uplevel 1 [list $cmd {*}$args]
}
proc verific {args} {
  lappend ::calls [list VERIFIC {*}$args]
}
proc synth_verilog_files {} {
  incr ::surgery_runs
  return $::env(VERILOG_FILES)
}

set tmpdir [exec mktemp -d]
close [open "$tmpdir/util.tcl" w]
file mkdir "$tmpdir/memories"
close [open "$tmpdir/memories/check_blackboxed.tcl" w]
close [open "$tmpdir/memories/max_bits.tcl" w]
close [open "$tmpdir/memories/drop_parameters.tcl" w]
close [open "$tmpdir/synth_stdcells.tcl" w]

set ::env(SCRIPTS_DIR) $tmpdir
set ::env(OBJECTS_DIR) $tmpdir
set ::env(SYNTH_NETLIST_FILES) ""
set ::env(SYNTH_HDL_FRONTEND) "verific"
set ::env(DESIGN_NAME) "top"
set ::env(SYNTH_BLACKBOXES) ""
set ::env(ABC_SCRIPT) ""
set ::env(ABC_AREA) 0
set ::env(LIB_FILES) ""
set ::env(SYNTH_MACRO_LIBS) ""
set ::env(DONT_USE_CELLS) ""
set ::env(BLOCKS) ""
set ::env(ABC_DRIVER_CELL) "BUF"
set ::env(ABC_LOAD_IN_FF) "1"

source "$::env(REPO_ROOT)/flow/scripts/synth_preamble.tcl"

# Pure VHDL with uppercase .VHD and Verilog inc/defines set
lassign [run_case [list "TOP.VHD" "sub.vhdl"] "/some/inc" "-D FOO=1"] runs calls
if {$runs != 1} { error "expected 1 synth_verilog_files call, got $runs" }
foreach c $calls {
  if {[string match "*-vlog-*" $c] || [string match "*-sv2012*" $c]} {
    error "unexpected Verilog command on pure VHDL: $c"
  }
}
if {[lsearch -exact $calls {LOG_CMD verific -vhdl TOP.VHD sub.vhdl}] < 0} {
  error "missing logged verific -vhdl call"
}

# Mixed VHDL and SV with documented -D NAME and -DNAME=VAL define forms
lassign [run_case [list "a.VHDL" "b.sv"] "/some/inc" "-D USE_ASAP7 -DFOO=1 BAR=2"] runs2 calls2
if {$runs2 != 1} { error "expected 1 synth_verilog_files call, got $runs2" }
if {[lsearch -exact $calls2 {LOG_CMD verific -vhdl a.VHDL}] < 0} { error "missing -vhdl" }
if {[lsearch -exact $calls2 {LOG_CMD verific -vlog-incdir /some/inc}] < 0} { error "missing -vlog-incdir" }
if {[lsearch -exact $calls2 {LOG_CMD verific -vlog-define USE_ASAP7 FOO=1 BAR=2}] < 0} {
  error "missing normalized -vlog-define call; got: $calls2"
}
if {[lsearch -exact $calls2 {LOG_CMD verific -sv2012 b.sv}] < 0} { error "missing -sv2012" }
if {[lsearch -exact $calls2 {LOG_CMD verific -import -no-split-complex-ports top}] < 0} { error "missing -import" }

file delete -force $tmpdir
puts "PASS: synth_preamble.tcl verific branch checks"
TCL
    REPO_ROOT="$REPO_ROOT" tclsh "$TMP/test_synth_preamble.tcl"
elif [[ "${CI:-}" == "true" || "${CI:-}" == "1" ]]; then
    echo "FAIL: tclsh is required in CI to test flow/scripts/synth_preamble.tcl" >&2
    exit 1
else
    echo "SKIP: tclsh not installed; skipped flow/scripts/synth_preamble.tcl checks"
fi
