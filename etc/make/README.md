# GNU make

To bump make, change the version in `MODULE.bazel`.

`build_openroad.sh --local` and `setup.sh` install GNU make into
`tools/install/make/bin/make` from this folder, and `flow/make` runs it:

```shell
cd etc/make
bazelisk run //:install -- "$(pwd)/../../tools/install/make"
./install_licenses.sh "$(pwd)/../../tools/install/make"
```

ORFS is not a Bazel project. This folder only pins make, from the
[Bazel Central Registry](https://registry.bazel.build/modules/make), and
the compiler, a downloaded clang with a hermetic sysroot on x86-64 and
aarch64 Linux. On macOS Bazel uses Xcode's clang.

`install_licenses.sh` copies the license notices of every module in the
binary to `share/make/licenses/<module>/`.
