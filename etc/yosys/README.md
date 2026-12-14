# Yosys

To bump Yosys, change the version in `MODULE.bazel`.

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

Yosys finds `share/yosys` and `yosys-abc` relative to the path it was
started by, so run it by its path, as the flow does with `YOSYS_EXE`.
The install can be moved or copied.

## Carried patches

`patches/` holds the patches ORFS applies on top of the registry's
Yosys, one file per patch. Each says what it fixes and when it can be
deleted.

| Patch | Retires when |
| --- | --- |
| `0001-tcl-library-in-share.patch`: `Tcl_Init()` finds Tcl's script library in `share/yosys/tcl` | The registry's Yosys ships Tcl's script library |
| `0002-dfflibmap-rank-cells-by-area-first.patch`: YosysHQ/yosys#6657 as merged, `dfflibmap` ranks flip-flops by area first | `MODULE.bazel` pins a Yosys release that contains YosysHQ/yosys#6657 |

`.bazelrc` also builds abc with `ABC_NO_HISTORY`, as Yosys's own build
does, so that `yosys-abc` writes no `abc.history` into the working
directory. That line goes when the registry's abc sets it.

## Other Yosys builds

The registry's Yosys has no commercial frontend. To run the flow with a
Yosys that has one, or any other Yosys build, see
[Run the Flow with Your Own Yosys](../../docs/user/OwnYosys.md).

## macOS

`build_openroad.sh --local` takes the same path on macOS, where Bazel
builds Yosys with Xcode's clang: the downloaded clang is registered for
Linux only. That combination has not been tested; reports and pull
requests are welcome.

## How this maps to `DependencyInstaller.sh`

| `DependencyInstaller.sh`, `build_openroad.sh` before | Here |
| --- | --- |
| A pinned CMake from Kitware when the OS's is too old | bazelisk runs the Bazel named in `.bazelversion` |
| Bison built from a pinned tarball on EL8, flex from the OS | `bison` and `flex` modules in Yosys's `MODULE.bazel` |
| Tcl, readline, libffi and zlib development packages from the OS | `bazel_dep` versions in Yosys's `MODULE.bazel`, linked statically |
| `gcc-toolset-13` on EL8 and `libstdc++-N-dev` on Ubuntu for C++20 | A pinned clang and sysroot, downloaded on x86-64 and aarch64 Linux |
| `tools/yosys` and the submodules inside it (abc, slang, ...) | The versions in `MODULE.bazel`; sources are checked against their checksums and cached in `~/.cache/bazel` |
| A weekly workflow that bumps the `tools/yosys` submodule | A one-line change to the version in `MODULE.bazel` |
