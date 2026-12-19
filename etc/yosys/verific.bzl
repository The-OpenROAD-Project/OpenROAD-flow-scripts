"""The Verific libraries for Yosys's Verific frontend, from VERIFIC_DIR.

`bazelisk run --config=verific //:install -- <prefix>` with VERIFIC_DIR
set to a Verific folder builds Yosys with the Verific frontend, as
Yosys's CMake build does with YOSYS_VERIFIC_DIR. See README.md.

Only the Verific library components that Yosys consumes are included
(`_COMPONENTS`), so non-library directories in a Verific release such as
`commands/` and `tclmain/` are ignored. When a component directory has
C++ sources, Bazel compiles them with the same hermetic clang/libc++
toolchain as Yosys. Otherwise, `<component>/<component>-linux.a`
(`-mac.a` on macOS) is linked whole (prebuilt archives must match the
toolchain's C++ standard library ABI). The components present select the
frontend's features, the VERIFIC_*_SUPPORT defines.
"""

# As Yosys's frontends/verific/CMakeLists.txt.
_FEATURES = {
    "edif": "VERIFIC_EDIF_SUPPORT",
    "extensions": "YOSYSHQ_VERIFIC_EXTENSIONS",
    "hier_tree": "VERIFIC_HIER_TREE_SUPPORT",
    "synlib": "VERIFIC_LIBERTY_SUPPORT",
    "verilog": "VERIFIC_SYSTEMVERILOG_SUPPORT",
    "vhdl": "VERIFIC_VHDL_SUPPORT",
}

# Explicit allowlist of Verific library components consumed by Yosys's
# frontends/verific. Excludes non-library or unused release directories
# such as commands/, tclmain/, hdl_encrypt/, hdl_file_sort/, verilog_nl/.
_COMPONENTS = [
    "containers",
    "database",
    "edif",
    "extensions",
    "hier_tree",
    "pct",
    "synlib",
    "util",
    "verilog",
    "vhdl",
]

_MISSING_VERIFIC_DIR_BUILD = """\
load("@rules_cc//cc:defs.bzl", "cc_library")

package(default_visibility = ["//visibility:public"])

genrule(
    name = "missing_verific_dir",
    outs = ["missing_verific_dir.cc"],
    cmd = (
        "echo 'ERROR: --config=verific needs VERIFIC_DIR, the Verific folder: " +
        "VERIFIC_DIR=<path> bazelisk run --config=verific //:install -- <prefix>' >&2; exit 1"
    ),
)

cc_library(
    name = "verific",
    srcs = [":missing_verific_dir"],
)

filegroup(
    name = "vhdl_packages",
    srcs = [],
)
"""

def _verific_repository_impl(rctx):
    verific_dir = rctx.getenv("VERIFIC_DIR", "")
    if not verific_dir:
        # Keep unconfigured `bazel query` / `bazel fetch` working when
        # VERIFIC_DIR is unset; fail only when a build selects @verific.
        rctx.file("BUILD.bazel", _MISSING_VERIFIC_DIR_BUILD)
        return

    # A relative VERIFIC_DIR is relative to this module, as in .bazelrc.
    if verific_dir.startswith("/"):
        root = rctx.path(verific_dir)
    else:
        root = rctx.workspace_root.get_child(verific_dir)
    if not root.exists:
        fail("VERIFIC_DIR {} does not exist".format(verific_dir))
    suffix = "-mac.a" if rctx.os.name.startswith("mac") else "-linux.a"

    components = []
    header_only_dirs = []
    for entry in sorted(root.readdir(), key = lambda p: p.basename):
        name = entry.basename
        if not entry.is_dir:
            continue
        if name in _COMPONENTS:
            sources = [p for p in entry.readdir() if p.basename.endswith(".cpp")]
            library = entry.get_child(name + suffix)
            if sources or library.exists:
                rctx.symlink(entry, name)

                # Prefer C++ sources when present so Verific builds with the same
                # hermetic clang/libc++ toolchain as Yosys.
                components.append((name, not sources))
                continue
        if name not in ["commands", "tclmain"]:
            # Core Verific sources (such as util/RuntimeFlags.cpp) include
            # sibling headers via relative paths like "../verilog_nl/*.h" or
            # headers from unlicensed optional components. Expose their
            # headers in :headers without compiling or linking them.
            headers = [p for p in entry.readdir() if p.basename.endswith(".h")]
            if headers:
                rctx.symlink(entry, name)
                header_only_dirs.append(name)
    if not components:
        fail("VERIFIC_DIR {} has no supported component ({}) with sources or <name>/<name>{}".format(
            verific_dir,
            ", ".join(_COMPONENTS),
            suffix,
        ))

    build = [
        'load("@rules_cc//cc:defs.bzl", "cc_import", "cc_library")',
        "",
        'package(default_visibility = ["//visibility:public"])',
        "",
    ]
    for name, prebuilt in components:
        if prebuilt:
            # Linked whole, as Yosys's CMake build links it.
            build += [
                "cc_import(",
                '    name = "{}",'.format(name),
                '    static_library = "{}/{}{}",'.format(name, name, suffix),
                "    alwayslink = True,",
                ")",
                "",
            ]
        else:
            build += [
                "cc_library(",
                '    name = "{}",'.format(name),
                '    srcs = glob(["{}/*.cpp"]),'.format(name),
                '    deps = [":headers"],',
                "    alwayslink = True,",
                ")",
                "",
            ]
    names = [name for name, _ in components]
    hdr_dirs = names + header_only_dirs
    build += [
        "# Verific's headers include each other across components.",
        "cc_library(",
        '    name = "headers",',
        "    hdrs = glob([{}], allow_empty = True),".format(", ".join(['"{}/*.h"'.format(n) for n in hdr_dirs])),
        "    includes = [{}],".format(", ".join(['"{}"'.format(n) for n in names])),
        ")",
        "",
        "cc_library(",
        '    name = "verific",',
        "    defines = [{}],".format(", ".join(['"{}"'.format(_FEATURES[n]) for n in names if n in _FEATURES])),
        '    deps = [":headers", {}],'.format(", ".join(['":{}"'.format(n) for n in names])),
        ")",
        "",
        "# The VHDL packages the vhdl component reads at run time, installed",
        "# into share/yosys/verific/vhdl_vdbs_<standard>. Allowlist only",
        "# compiled .vdb files so source or license files never enter runfiles.",
        "filegroup(",
        '    name = "vhdl_packages",',
        "    srcs = glob([",
        '        "vhdl_packages/vdbs_1987/**/*.vdb",',
        '        "vhdl_packages/vdbs_1993/**/*.vdb",',
        '        "vhdl_packages/vdbs_2008/**/*.vdb",',
        '        "vhdl_packages/vdbs_2019/**/*.vdb",',
        "    ], allow_empty = True),",
        ")",
    ]
    if root.get_child("vhdl_packages").exists:
        rctx.symlink(root.get_child("vhdl_packages"), "vhdl_packages")
    rctx.file("BUILD.bazel", "\n".join(build) + "\n")

verific_repository = repository_rule(
    implementation = _verific_repository_impl,
    local = True,
    doc = "The Verific libraries in VERIFIC_DIR, for --config=verific.",
)
