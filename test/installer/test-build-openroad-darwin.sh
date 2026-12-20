#!/usr/bin/env bash
# Regression tests for macOS local build checks in build_openroad.sh
# and removed -cmake handling in etc/DependencyInstaller.sh.

set -euo pipefail

repo_dir="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd -P)"
tmp_dir="$(mktemp -d)"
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

# Case 2 (OS-independent): isolated fixture verifies -cmake -all fails inside
# ORFS DependencyInstaller.sh before touching tools/OpenROAD/etc/DependencyInstaller.sh.
c_cmake_all="$tmp_dir/case_cmake_all"
mkdir -p "$c_cmake_all/etc" "$c_cmake_all/tools/OpenROAD/etc"
cp "$repo_dir/etc/DependencyInstaller.sh" "$c_cmake_all/etc/DependencyInstaller.sh"
cat > "$c_cmake_all/tools/OpenROAD/etc/DependencyInstaller.sh" <<EOF
#!/usr/bin/env bash
echo "DOWNSTREAM_INVOKED" > "$c_cmake_all/downstream.txt"
exit 1
EOF
chmod +x "$c_cmake_all/tools/OpenROAD/etc/DependencyInstaller.sh"
if "$BASH" "$c_cmake_all/etc/DependencyInstaller.sh" -cmake -all >"$c_cmake_all/out.log" 2>&1; then
    fail_with_log "expected -cmake -all to fail" "$c_cmake_all/out.log"
fi
if [[ -f "$c_cmake_all/downstream.txt" ]]; then
    fail_with_log "ORFS installer must reject -cmake before calling OpenROAD installer" "$c_cmake_all/out.log"
fi
if ! grep -qi "CMake build was removed" "$c_cmake_all/out.log"; then
    fail_with_log "missing CMake removal message for -cmake -all" "$c_cmake_all/out.log"
fi

if [[ "${OSTYPE:-}" != "darwin"* ]]; then
    echo "PASS: OS-independent -cmake tests passed (darwin build_openroad.sh cases skipped on ${OSTYPE:-unset})"
    exit 0
fi

setup_fixture() {
    local case_dir="$1"
    local brew_packages="$2"
    mkdir -p "$case_dir/bin" "$case_dir/tools/OpenROAD/etc" "$case_dir/etc/kepler-formal" "$case_dir/brew"
    cp "$repo_dir/build_openroad.sh" "$case_dir/build_openroad.sh"
    cp "$repo_dir/dev_env.sh" "$case_dir/dev_env.sh"
    chmod +x "$case_dir/build_openroad.sh"

    for pkg in $brew_packages; do
        mkdir -p "$case_dir/brew/$pkg/bin" "$case_dir/brew/$pkg/lib" "$case_dir/brew/$pkg/include"
    done

    # Mimic real Homebrew: `brew --prefix <formula>` prints a path and exits 0
    # even when the formula is not installed (testing the `! -d ".../bin"` guard).
    cat > "$case_dir/bin/brew" <<EOF
#!/usr/bin/env bash
printf '%s\n' "\$*" >> "$case_dir/brew_calls.txt"
if [[ "\${1:-}" == "--prefix" && -n "\${2:-}" ]]; then
    printf '%s\n' "$case_dir/brew/\$2"
    exit 0
fi
exit 1
EOF

    cat > "$case_dir/bin/cmake" <<EOF
#!/usr/bin/env bash
printf '%s\n' "\$PATH" > "$case_dir/cmake_path.txt"
printf '%s\n' "\${CMAKE_PREFIX_PATH:-}" > "$case_dir/cmake_prefix_path.txt"
printf '%s\n' "\$*" >> "$case_dir/cmake_args.txt"
exit 0
EOF

    cat > "$case_dir/bin/bazelisk" <<'EOF'
#!/usr/bin/env bash
exit 0
EOF

    cat > "$case_dir/tools/OpenROAD/etc/Build.sh" <<EOF
#!/usr/bin/env bash
printf '%s\n' "\$*" > "$case_dir/openroad_build_args.txt"
exit 0
EOF

    cat > "$case_dir/etc/kepler-formal/install_licenses.sh" <<'EOF'
#!/usr/bin/env bash
exit 0
EOF

    chmod +x \
        "$case_dir/bin/brew" \
        "$case_dir/bin/cmake" \
        "$case_dir/bin/bazelisk" \
        "$case_dir/tools/OpenROAD/etc/Build.sh" \
        "$case_dir/etc/kepler-formal/install_licenses.sh"
}

run_case() {
    local case_dir="$1"
    shift
    (
        cd "$case_dir"
        CMAKE_PREFIX_PATH="/custom/prefix" \
            PATH="$case_dir/bin:/usr/bin:/bin:/usr/sbin:/sbin" \
            "$BASH" ./build_openroad.sh "$@"
    )
}

# Case 3: --local --skip_openroad queries only bison and flex, puts both on PATH,
# and preserves an existing CMAKE_PREFIX_PATH.
c3="$tmp_dir/case3"
setup_fixture "$c3" "bison flex"
run_case "$c3" --local --skip_openroad --no_init >"$c3/out.log" 2>&1 || fail_with_log "case3 --skip_openroad failed" "$c3/out.log"
grep -q "^$c3/brew/bison/bin:$c3/brew/flex/bin:" "$c3/cmake_path.txt" || fail_with_log "case3 PATH missing bison/flex" "$c3/cmake_path.txt"
grep -qx "/custom/prefix" "$c3/cmake_prefix_path.txt" || fail_with_log "case3 clobbered CMAKE_PREFIX_PATH" "$c3/cmake_prefix_path.txt"
if grep -qE "or-tools|qt@5|tcl-tk|icu4c" "$c3/brew_calls.txt"; then
    fail_with_log "case3 queried obsolete brew formulas" "$c3/brew_calls.txt"
fi

# Case 4: --local --openroad_only invokes Build.sh without querying brew at all.
c4="$tmp_dir/case4"
setup_fixture "$c4" ""
run_case "$c4" --local --openroad_only --no_init >"$c4/out.log" 2>&1 || fail_with_log "case4 --openroad_only failed" "$c4/out.log"
test -f "$c4/openroad_build_args.txt" || fail_with_log "case4 did not invoke OpenROAD Build.sh" "$c4/out.log"
test ! -f "$c4/cmake_args.txt" || fail_with_log "case4 unexpectedly ran Yosys cmake" "$c4/out.log"
test ! -f "$c4/brew_calls.txt" || fail_with_log "case4 unexpectedly invoked brew" "$c4/brew_calls.txt"

# Case 5: missing bison fails fast before OpenROAD Build.sh runs.
c5="$tmp_dir/case5"
setup_fixture "$c5" "flex"
if run_case "$c5" --local --no_init >"$c5/out.log" 2>&1; then
    fail_with_log "case5 expected missing bison to fail" "$c5/out.log"
fi
grep -q "bison not found or broken" "$c5/out.log" || fail_with_log "case5 missing bison diagnostic" "$c5/out.log"
test ! -f "$c5/openroad_build_args.txt" || fail_with_log "case5 should fail fast before OpenROAD Build.sh" "$c5/out.log"

# Case 6: missing flex fails cleanly with a flex diagnostic.
c6="$tmp_dir/case6"
setup_fixture "$c6" "bison"
if run_case "$c6" --local --skip_openroad --no_init >"$c6/out.log" 2>&1; then
    fail_with_log "case6 expected missing flex to fail" "$c6/out.log"
fi
grep -q "flex not found or broken" "$c6/out.log" || fail_with_log "case6 missing flex diagnostic" "$c6/out.log"

echo "PASS: all darwin build_openroad.sh and -cmake tests passed"
