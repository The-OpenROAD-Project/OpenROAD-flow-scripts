#!/usr/bin/env bash
# Regression tests for local build checks in build_openroad.sh (no Homebrew or
# CMake required for BCR Yosys, carried OpenROAD patches) and removed -cmake
# handling in etc/DependencyInstaller.sh.

set -euo pipefail

repo_dir="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd -P)"
tmp_dir="$(mktemp -d)"
tmp_dir="$(cd "$tmp_dir" && pwd -P)"
trap 'rm -rf "$tmp_dir"' EXIT

fail_with_log() {
    local label="$1"
    local log_file="$2"
    echo "FAIL: $label" >&2
    if [[ -f "$log_file" ]]; then
        cat "$log_file" >&2
    fi
    exit 1
}

# Case 1 (OS-independent): etc/DependencyInstaller.sh -cmake alone rejects CMake
# without invoking downstream installers.
c_cmake="$tmp_dir/case_cmake"
mkdir -p "$c_cmake"
if "$BASH" "$repo_dir/etc/DependencyInstaller.sh" -cmake >"$c_cmake/out.log" 2>&1; then
    fail_with_log "expected -cmake alone to fail" "$c_cmake/out.log"
fi
if ! grep -qi "CMake build was removed" "$c_cmake/out.log"; then
    fail_with_log "missing CMake removal message for -cmake" "$c_cmake/out.log"
fi

# Case 2 (OS-independent): isolated fixture verifies -cmake -all and -all -cmake
# fail inside ORFS DependencyInstaller.sh before touching OpenROAD's installer.
for flag_order in "-cmake -all" "-all -cmake"; do
    c_cmake_all="$tmp_dir/case_cmake_${flag_order// /_}"
    mkdir -p "$c_cmake_all/etc" "$c_cmake_all/tools/OpenROAD/etc"
    cp "$repo_dir/etc/DependencyInstaller.sh" "$c_cmake_all/etc/DependencyInstaller.sh"
    cat > "$c_cmake_all/tools/OpenROAD/etc/DependencyInstaller.sh" <<EOF
#!/usr/bin/env bash
echo "DOWNSTREAM_INVOKED" > "$c_cmake_all/downstream.txt"
exit 1
EOF
    chmod +x "$c_cmake_all/tools/OpenROAD/etc/DependencyInstaller.sh"
    # shellcheck disable=SC2086
    if "$BASH" "$c_cmake_all/etc/DependencyInstaller.sh" $flag_order >"$c_cmake_all/out.log" 2>&1; then
        fail_with_log "expected ${flag_order} to fail" "$c_cmake_all/out.log"
    fi
    if [[ -f "$c_cmake_all/downstream.txt" ]]; then
        fail_with_log "ORFS installer must reject ${flag_order} before calling OpenROAD installer" "$c_cmake_all/out.log"
    fi
    if ! grep -qi "CMake build was removed" "$c_cmake_all/out.log"; then
        fail_with_log "missing CMake removal message for ${flag_order}" "$c_cmake_all/out.log"
    fi
done

setup_fixture() {
    local case_dir="$1"
    local with_brew_cmake="$2"
    mkdir -p "$case_dir/bin" "$case_dir/tools/OpenROAD/etc" "$case_dir/etc/yosys" "$case_dir/etc/kepler-formal"
    cp "$repo_dir/build_openroad.sh" "$case_dir/build_openroad.sh"
    cp "$repo_dir/dev_env.sh" "$case_dir/dev_env.sh"
    chmod +x "$case_dir/build_openroad.sh"

    if [[ "$with_brew_cmake" == "yes" ]]; then
        cat > "$case_dir/bin/brew" <<EOF
#!/usr/bin/env bash
printf '%s\n' "\$*" >> "$case_dir/brew_calls.txt"
exit 1
EOF

        cat > "$case_dir/bin/cmake" <<EOF
#!/usr/bin/env bash
printf '%s\n' "\$*" >> "$case_dir/cmake_args.txt"
exit 1
EOF
        chmod +x "$case_dir/bin/brew" "$case_dir/bin/cmake"
    fi

    cat > "$case_dir/bin/bazelisk" <<EOF
#!/usr/bin/env bash
printf '%s %s\n' "\$(basename "\$PWD")" "\$*" >> "$case_dir/bazelisk_calls.txt"
printf '%s\n' "\${CMAKE_PREFIX_PATH:-}" > "$case_dir/bazelisk_cmake_prefix_path.txt"
exit 0
EOF

    cat > "$case_dir/tools/OpenROAD/etc/Build.sh" <<EOF
#!/usr/bin/env bash
printf '%s\n' "\$*" > "$case_dir/openroad_build_args.txt"
printf '%s\n' "\${CMAKE_PREFIX_PATH:-}" > "$case_dir/openroad_cmake_prefix_path.txt"
exit 0
EOF

    cat > "$case_dir/etc/yosys/install_licenses.sh" <<EOF
#!/usr/bin/env bash
printf 'yosys %s\n' "\$*" >> "$case_dir/license_calls.txt"
exit 0
EOF

    cat > "$case_dir/etc/kepler-formal/install_licenses.sh" <<EOF
#!/usr/bin/env bash
printf 'kepler-formal %s\n' "\$*" >> "$case_dir/license_calls.txt"
exit 0
EOF

    chmod +x \
        "$case_dir/bin/bazelisk" \
        "$case_dir/tools/OpenROAD/etc/Build.sh" \
        "$case_dir/etc/yosys/install_licenses.sh" \
        "$case_dir/etc/kepler-formal/install_licenses.sh"
}

setup_clean_bin() {
    local dest="$1"
    mkdir -p "$dest"
    local tool tool_path
    for tool in bash env dirname readlink find tee basename; do
        tool_path="$(command -v "$tool")"
        ln -s "$tool_path" "$dest/$tool"
    done
    for tool in nproc sysctl; do
        if tool_path="$(command -v "$tool" 2>/dev/null)"; then
            ln -s "$tool_path" "$dest/$tool"
        fi
    done
}

# Capture through a synchronous `cat` pipeline so bash waits for the background
# `tee` process substitution started by build_openroad.sh::__logging before
# assertions inspect out.log. `set -o pipefail` preserves build_openroad.sh's
# exit status.
run_case() {
    local case_dir="$1"
    local path_env="$2"
    shift 2
    (
        cd "$case_dir"
        CMAKE_PREFIX_PATH="/custom/prefix" \
            PATH="$path_env" \
            "$BASH" ./build_openroad.sh "$@"
    ) 2>&1 | cat >"$case_dir/out.log"
}

# Case 3: --local --skip_openroad installs Yosys and kepler-formal with bazelisk,
# preserves CMAKE_PREFIX_PATH, and invokes neither brew nor cmake.
c3="$tmp_dir/case3"
setup_fixture "$c3" "yes"
run_case "$c3" "$c3/bin:/usr/bin:/bin:/usr/sbin:/sbin" --local --skip_openroad --no_init || fail_with_log "case3 --skip_openroad failed" "$c3/out.log"
grep -q "^yosys run .*//:install -- $c3/tools/install/yosys$" "$c3/bazelisk_calls.txt" || fail_with_log "case3 did not install Yosys via bazelisk" "$c3/bazelisk_calls.txt"
grep -q "^kepler-formal run .*//:install -- $c3/tools/install/kepler-formal$" "$c3/bazelisk_calls.txt" || fail_with_log "case3 did not install kepler-formal via bazelisk" "$c3/bazelisk_calls.txt"
grep -q "^yosys $c3/tools/install/yosys$" "$c3/license_calls.txt" || fail_with_log "case3 did not install Yosys licenses" "$c3/license_calls.txt"
grep -q "^kepler-formal $c3/tools/install/kepler-formal$" "$c3/license_calls.txt" || fail_with_log "case3 did not install kepler-formal licenses" "$c3/license_calls.txt"
grep -qx "/custom/prefix" "$c3/bazelisk_cmake_prefix_path.txt" || fail_with_log "case3 clobbered CMAKE_PREFIX_PATH" "$c3/bazelisk_cmake_prefix_path.txt"
test ! -f "$c3/brew_calls.txt" || fail_with_log "case3 unexpectedly invoked brew" "$c3/brew_calls.txt"
test ! -f "$c3/cmake_args.txt" || fail_with_log "case3 unexpectedly invoked cmake" "$c3/cmake_args.txt"

# Case 4: --local --openroad_only invokes Build.sh without touching brew, cmake, or bazelisk.
c4="$tmp_dir/case4"
setup_fixture "$c4" "yes"
run_case "$c4" "$c4/bin:/usr/bin:/bin:/usr/sbin:/sbin" --local --openroad_only --no_init || fail_with_log "case4 --openroad_only failed" "$c4/out.log"
test -f "$c4/openroad_build_args.txt" || fail_with_log "case4 did not invoke OpenROAD Build.sh" "$c4/out.log"
grep -qx "/custom/prefix" "$c4/openroad_cmake_prefix_path.txt" || fail_with_log "case4 clobbered CMAKE_PREFIX_PATH" "$c4/openroad_cmake_prefix_path.txt"
test ! -f "$c4/brew_calls.txt" || fail_with_log "case4 unexpectedly invoked brew" "$c4/brew_calls.txt"
test ! -f "$c4/cmake_args.txt" || fail_with_log "case4 unexpectedly invoked cmake" "$c4/cmake_args.txt"
test ! -f "$c4/bazelisk_calls.txt" || fail_with_log "case4 unexpectedly invoked bazelisk" "$c4/bazelisk_calls.txt"

# Case 5: --local --no_init succeeds with an isolated PATH containing neither brew nor cmake.
c5="$tmp_dir/case5"
setup_fixture "$c5" "no"
setup_clean_bin "$c5/clean_bin"
run_case "$c5" "$c5/bin:$c5/clean_bin" --local --no_init || fail_with_log "case5 --local failed without brew/cmake" "$c5/out.log"
test -f "$c5/openroad_build_args.txt" || fail_with_log "case5 did not invoke OpenROAD Build.sh" "$c5/out.log"
grep -q "^yosys run .*//:install -- $c5/tools/install/yosys$" "$c5/bazelisk_calls.txt" || fail_with_log "case5 did not install Yosys via bazelisk" "$c5/bazelisk_calls.txt"
grep -q "^kepler-formal run .*//:install -- $c5/tools/install/kepler-formal$" "$c5/bazelisk_calls.txt" || fail_with_log "case5 did not install kepler-formal via bazelisk" "$c5/bazelisk_calls.txt"
grep -q "^yosys $c5/tools/install/yosys$" "$c5/license_calls.txt" || fail_with_log "case5 did not install Yosys licenses" "$c5/license_calls.txt"
grep -q "^kepler-formal $c5/tools/install/kepler-formal$" "$c5/license_calls.txt" || fail_with_log "case5 did not install kepler-formal licenses" "$c5/license_calls.txt"

# Case 6: missing bazelisk fails cleanly with FLW-0034 before running installers.
c6="$tmp_dir/case6"
setup_fixture "$c6" "no"
rm -f "$c6/bin/bazelisk"
setup_clean_bin "$c6/clean_bin"
if run_case "$c6" "$c6/clean_bin" --local --skip_openroad --no_init --threads 2; then
    fail_with_log "case6 expected missing bazelisk to fail" "$c6/out.log"
fi
grep -q "FLW-0034" "$c6/out.log" || fail_with_log "case6 missing FLW-0034 diagnostic" "$c6/out.log"
test ! -f "$c6/license_calls.txt" || fail_with_log "case6 should not run install_licenses.sh without bazelisk" "$c6/license_calls.txt"

# Case 7: carried patches in etc/openroad/patches are applied to tools/OpenROAD
# before Build.sh, skipped when already applied, and stop the build with
# FLW-0041 when one does not apply.
c7="$tmp_dir/case7"
setup_fixture "$c7" "no"
mkdir -p "$c7/etc/openroad/patches"
printf 'pinned\n' > "$c7/tools/OpenROAD/probe.txt"
cat > "$c7/etc/openroad/patches/0001-probe.patch" <<'EOF_PATCH'
Test patch: changes probe.txt.

diff --git a/probe.txt b/probe.txt
--- a/probe.txt
+++ b/probe.txt
@@ -1 +1 @@
-pinned
+patched
EOF_PATCH
run_case "$c7" "$c7/bin:/usr/bin:/bin:/usr/sbin:/sbin" --local --openroad_only --no_init || fail_with_log "case7 build with a carried patch failed" "$c7/out.log"
grep -qx "patched" "$c7/tools/OpenROAD/probe.txt" || fail_with_log "case7 did not apply the carried patch" "$c7/out.log"
grep -q "FLW-0042" "$c7/out.log" || fail_with_log "case7 missing FLW-0042 diagnostic" "$c7/out.log"
test -f "$c7/openroad_build_args.txt" || fail_with_log "case7 did not invoke OpenROAD Build.sh" "$c7/out.log"

# A second run finds the patch applied and builds.
rm -f "$c7/openroad_build_args.txt"
run_case "$c7" "$c7/bin:/usr/bin:/bin:/usr/sbin:/sbin" --local --openroad_only --no_init || fail_with_log "case7 rerun failed" "$c7/out.log"
grep -q "FLW-0040" "$c7/out.log" || fail_with_log "case7 rerun missing FLW-0040 diagnostic" "$c7/out.log"
test -f "$c7/openroad_build_args.txt" || fail_with_log "case7 rerun did not invoke OpenROAD Build.sh" "$c7/out.log"

# A patch that neither applies nor is applied stops before Build.sh.
rm -f "$c7/openroad_build_args.txt"
sed -e 's/^-pinned/-elsewhere/' -e 's/^+patched/+rebased/' "$c7/etc/openroad/patches/0001-probe.patch" > "$c7/etc/openroad/patches/0002-stale.patch"
if run_case "$c7" "$c7/bin:/usr/bin:/bin:/usr/sbin:/sbin" --local --openroad_only --no_init; then
    fail_with_log "case7 expected a stale patch to fail" "$c7/out.log"
fi
grep -q "FLW-0041.*0002-stale.patch" "$c7/out.log" || fail_with_log "case7 missing FLW-0041 naming the stale patch" "$c7/out.log"
test ! -f "$c7/openroad_build_args.txt" || fail_with_log "case7 invoked Build.sh after a stale patch" "$c7/out.log"

echo "PASS: all build_openroad.sh local, -cmake and carried patch tests passed"
