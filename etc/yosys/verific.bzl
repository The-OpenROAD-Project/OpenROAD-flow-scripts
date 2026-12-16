"""The Verific libraries for Yosys's Verific frontend, from VERIFIC_DIR.

`bazelisk run --config=verific //:install -- <prefix>` with VERIFIC_DIR
set to a Verific folder builds Yosys with the Verific frontend, as
Yosys's CMake build does with YOSYS_VERIFIC_DIR. See README.md.

Like Yosys's CMake build, every folder `<component>` that holds
`<component>/<component>-linux.a` (`-mac.a` on macOS) is a component:
its headers are on the include path and its library is linked whole. A
component that has sources and no library is compiled from them, which
is how the mock in test/mock_verific is built. The components present
select the frontend's features, the VERIFIC_*_SUPPORT defines.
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

# Yosys's CMake build leaves out the Tcl command interface.
_SKIPPED = ["commands"]

def _verific_repository_impl(rctx):
    verific_dir = rctx.getenv("VERIFIC_DIR", "")
    if not verific_dir:
        fail("--config=verific needs VERIFIC_DIR, the Verific folder: " +
             "VERIFIC_DIR=<path> bazelisk run --config=verific //:install -- <prefix>")

    # A relative VERIFIC_DIR is relative to this module, as in .bazelrc.
    if verific_dir.startswith("/"):
        root = rctx.path(verific_dir)
    else:
        root = rctx.workspace_root.get_child(verific_dir)
    if not root.exists:
        fail("VERIFIC_DIR {} does not exist".format(verific_dir))
    suffix = "-mac.a" if rctx.os.name.startswith("mac") else "-linux.a"

    components = []
    for entry in sorted(root.readdir(), key = lambda p: p.basename):
        name = entry.basename
        if not entry.is_dir or name in _SKIPPED:
            continue
        library = entry.get_child(name + suffix)
        sources = [p for p in entry.readdir() if p.basename.endswith(".cpp")]
        if not library.exists and not sources:
            continue
        rctx.symlink(entry, name)
        components.append((name, library.exists))
    if not components:
        fail("VERIFIC_DIR {} has no component: no <name>/<name>{} and no sources".format(verific_dir, suffix))

    build = [
        'load("@rules_cc//cc:defs.bzl", "cc_import", "cc_library")',
        "",
        "package(default_visibility = [\"//visibility:public\"])",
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
    build += [
        "# Verific's headers include each other across components.",
        "cc_library(",
        '    name = "headers",',
        "    hdrs = glob([{}]),".format(", ".join(['"{}/*.h"'.format(n) for n in names])),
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
        "# into share/yosys/verific/vhdl_vdbs_<standard>.",
        "filegroup(",
        '    name = "vhdl_packages",',
        '    srcs = glob(["vhdl_packages/vdbs_*/**"], allow_empty = True),',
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
