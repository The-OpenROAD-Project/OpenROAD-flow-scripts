# Yosys

To bump Yosys, update `yosys`, the matching `abc`, and the `sv-elab`
release closest to the target Yosys's `frontends/slang/lib` commit in
`MODULE.bazel`.
Update the Yosys input in `flake.nix` (and `flake.lock`), and update
`test/mock_verific` if Yosys's `frontends/verific` API calls changed.

`build_openroad.sh --local` installs Yosys into `tools/install/yosys`
from this folder:

```shell
cd etc/yosys
bazelisk run //:install -- "$(pwd)/../../tools/install/yosys"
./install_licenses.sh "$(pwd)/../../tools/install/yosys"
```

ORFS is not a Bazel project. This folder only pins Yosys, the slang
plugin and the compiler, and installs them:

| Path | What |
| --- | --- |
| `bin/yosys` | Yosys, from the [Bazel Central Registry](https://registry.bazel.build/modules/yosys) |
| `bin/yosys-abc` | The ABC that Yosys runs for the `abc` and `abc9` passes |
| `share/yosys/` | Techlibs and the other files Yosys reads with `+/` |
| `share/yosys/plugins/slang.so` | [sv-elab](https://registry.bazel.build/modules/sv-elab), loaded by `plugin -i slang` for `read_slang` |
| `share/yosys/tcl/` | Tcl's script library, see `patches/` |
| `share/yosys/licenses/` | The license notices of every module in the above, from `install_licenses.sh` |

Yosys finds `share/yosys` and `yosys-abc` relative to the executable path
(searching `PATH` when invoked by name and resolving symlinks when no
`share` directory sits beside the symlink).
The install can be moved or copied.

## Carried patches

`patches/` holds the patches ORFS applies on top of the registry's
Yosys and abc, one file per patch.
A `NNNN-abc-*.patch` file applies to abc (and is rewritten to `abc/` by
`flake.nix`), while a `NNNN-bazel-*.patch` file applies only to the
registry's Bazel build of Yosys and is skipped by `flake.nix`.
Each says what it fixes and when it can be deleted.

| Patch | Retires when |
| --- | --- |
| `0001-tcl-library-in-share.patch`: `Tcl_Init()` finds Tcl's script library in `share/yosys/tcl` | The registry's Yosys ships Tcl's script library |
| `0002-bazel-verific-option.patch`: `--@yosys//:enable_verific` and `--@yosys//:verific_library`, for `--config=verific` | The registry's Yosys has the same options |
| `0003-bazel-proc-self-dirname-path-lookup.patch`: search `PATH` in `proc_self_dirname()` when `argv[0]` has no slash | The registry's `self_dirname_from_argv0.patch` searches `PATH` |
| `0004-abc-reverse-levels-exact.patch`: `src/` hunks of berkeley-abc/abc#630 as merged, applied to abc, reverse levels stay exact across `Aig_ObjReplace` | The registry's abc includes berkeley-abc/abc@564d3abc |

`.bazelrc` also builds abc with `ABC_NO_HISTORY`, as Yosys's own build
does, so that `yosys-abc` writes no `abc.history` into the working
directory. That line goes when the registry's abc sets it.

## Verific

`build_openroad.sh --with-verific <path>`, or Docker Buildx with
`--build-arg withVerific=1 --build-context verific=<path>` (`<path>`
outside the repository or in `.dockerignore`'d `tools/verific`), builds
Yosys with the Verific frontend from a Verific folder, as Yosys's CMake
build does with `YOSYS_VERIFIC_DIR`:

```shell
cd etc/yosys
bazelisk run --config=verific --repo_env=VERIFIC_DIR=<path> //:install -- <prefix>
./install_licenses.sh <prefix> --config=verific --repo_env=VERIFIC_DIR=<path>
```

`build_openroad.sh --clean` and `--clean-force` exclude `tools/verific`,
though keeping your canonical Verific copy outside the repository is still
recommended.

`--config=verific` sets `--platform_suffix=verific` and clears
`--disk_cache`, `--remote_cache`, `--remote_executor`, and `--bes_backend`
in `.bazelrc`, so Verific inputs and outputs stay in a separate
`bazel-out` tree and never leave the local machine.

`verific.bzl` makes the folder a Bazel repository and includes only an
explicit allowlist of Verific library components consumed by Yosys
(`containers`, `database`, `edif`, `extensions`, `hier_tree`, `pct`,
`synlib`, `util`, `verilog`, `vhdl`). Unlike upstream
`YosysVerific.cmake`, which links every library directory except
`commands/`, this ignores non-library release directories such as
`commands/` and `tclmain/` while exposing sibling headers included by
core components. When a component has C++ sources, Bazel compiles them with
the same downloaded clang and `libc++` sysroot as Yosys. Otherwise it
links `<component>/<component>-linux.a` (`-mac.a` on macOS) whole
(prebuilt archives must match the toolchain's C++ standard library ABI).
The components present select the frontend's features (`verilog`, `vhdl`,
`hier_tree`, ...). Its `vhdl_packages/vdbs_<standard>` are installed into
`share/yosys/verific/vhdl_vdbs_<standard>`. GNU Readline (GPLv3) is
disabled in `.bazelrc` for both Yosys and `yosys-abc`.
`patches/0002-bazel-verific-option.patch` adds the build options to the
registry's Yosys and links Verific only into `frontend_verific` (not
`slang.so`).

The flow reads Verilog and VHDL with it when `SYNTH_HDL_FRONTEND` is
`verific`: the `.vhd` and `.vhdl` files in `VERILOG_FILES` with
`verific -vhdl`, the others with `verific -sv2012`.

### The mock, and what public CI tests

Public CI has no Verific. `test/mock_verific` is a mock of the parts of
its interface that Yosys's frontend uses, written from Yosys's
`frontends/verific` sources only. It reads one design,
`flow/designs/src/hello-vhdl` (`y <= a xor b`), and stops with
`mock Verific: <function> is not mocked` on anything else. CI builds
Yosys with it and runs:

```shell
cd etc/yosys
bazelisk test --config=mock_verific //test:all
```

and synthesises `flow/designs/asap7/hello-vhdl` with that Yosys. This
tests the build option, the install and the flow's `verific` branch,
not Verific: never install a Yosys built with the mock.

## Other Yosys builds

To run the flow with any other Yosys build, see
[Run the Flow with Your Own Yosys](../../docs/user/OwnYosys.md).

## macOS

`build_openroad.sh --local` takes the same path on macOS, where Bazel
builds Yosys with Xcode's clang: the downloaded clang is registered for
Linux only. That combination has not been tested. Reports and pull
requests are welcome.

## How this maps to `DependencyInstaller.sh`

| `DependencyInstaller.sh`, `build_openroad.sh` before | Here |
| --- | --- |
| A pinned CMake from Kitware when the OS's is too old | bazelisk runs the Bazel named in `.bazelversion` |
| Bison built from a pinned tarball on EL8, flex from the OS | `bison` and `flex` modules in Yosys's `MODULE.bazel` |
| Tcl, libffi and zlib development packages from the OS | `bazel_dep` versions in Yosys's `MODULE.bazel`, linked statically |
| Readline development package from the OS | Disabled in `.bazelrc` for Yosys and `yosys-abc` |
| `gcc-toolset-13` on EL8 and `libstdc++-N-dev` on Ubuntu for C++20 | A pinned clang and sysroot, downloaded on x86-64 and aarch64 Linux |
| `tools/yosys` and the submodules inside it (abc, slang, ...) | The versions in `MODULE.bazel`; sources are checked against their checksums and cached in `~/.cache/bazel` |
| A weekly workflow that bumps the `tools/yosys` submodule | Updating the `yosys`, `abc`, and `sv-elab` versions in `MODULE.bazel` |
