#!/usr/bin/env bash
# Regression tests for macOS local build checks in build_openroad.sh
# and removed -cmake handling in etc/DependencyInstaller.sh.

set -euo pipefail

if [[ "${OSTYPE:-}" != "darwin"* ]]; then
    echo "SKIP: darwin host required (OSTYPE=${OSTYPE:-unset})"
    exit 0
fi

repo_dir="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd -P)"
tmp_dir="$(mktemp -d)"
trap 'rm -rf "$tmp_dir"' EXIT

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

    cat > "$case_dir/bin/brew" <<EOF
#!/usr/bin/env bash
if [[ "\${1:-}" == "--prefix" && -n "\${2:-}" ]]; then
    if [[ -d "$case_dir/brew/\$2" ]]; then
        printf '%s\n' "$case_dir/brew/\$2"
        exit 0
    fi
    exit 1
fi
exit 1
EOF

    cat > "$case_dir/bin/cmake" <<EOF
#!/usr/bin/env bash
printf '%s\n' "\$PATH" > "$case_dir/cmake_path.txt"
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
        PATH="$case_dir/bin:/usr/bin:/bin:/usr/sbin:/sbin" "$BASH" ./build_openroad.sh "$@"
    )
}

# Case 1: --local --skip_openroad needs only brew bison and flex (no or-tools/qt@5/tcl-tk@8/icu4c).
c1="$tmp_dir/case1"
setup_fixture "$c1" "bison flex"
run_case "$c1" --local --skip_openroad --no_init >"$c1/out.log" 2>&1
grep -q "^$c1/brew/bison/bin:$c1/brew/flex/bin:" "$c1/cmake_path.txt"

# Case 2: --local --openroad_only does not build Yosys and needs no Yosys brew packages.
c2="$tmp_dir/case2"
setup_fixture "$c2" ""
run_case "$c2" --local --openroad_only --no_init >"$c2/out.log" 2>&1
test -f "$c2/openroad_build_args.txt"
test ! -f "$c2/cmake_args.txt"

# Case 3: --local --skip_openroad still fails cleanly when bison is missing.
c3="$tmp_dir/case3"
setup_fixture "$c3" "flex"
if run_case "$c3" --local --skip_openroad --no_init >"$c3/out.log" 2>&1; then
    echo "FAIL: expected missing bison to fail" >&2
    exit 1
fi
grep -q "bison not found or broken" "$c3/out.log"

# Case 4: etc/DependencyInstaller.sh -cmake reports that the CMake build was removed.
c4="$tmp_dir/case4"
mkdir -p "$c4"
if bash "$repo_dir/etc/DependencyInstaller.sh" -cmake -all >"$c4/out.log" 2>&1; then
    echo "FAIL: expected -cmake to fail" >&2
    exit 1
fi
grep -qi "CMake build was removed" "$c4/out.log"

echo "PASS: all darwin build_openroad.sh and -cmake tests passed"
