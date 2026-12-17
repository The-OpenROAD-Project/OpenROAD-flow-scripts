# OpenROAD

`build_openroad.sh --local` builds OpenROAD and installs it into
`tools/install/OpenROAD` from this folder:

```shell
etc/install_tool.sh openroad tools/install/OpenROAD
```

which runs, in this folder:

```shell
bazelisk run //:install -- "$(pwd)/../../tools/install/OpenROAD"
./install_licenses.sh "$(pwd)/../../tools/install/OpenROAD"
```

ORFS is not a Bazel project. This folder only pins OpenROAD, the
patches ORFS carries on it and the compiler, and installs them. Bazel
fetches the OpenROAD commit that `MODULE.bazel` pins, with the OpenSTA
that OpenROAD's `openroad/sta` submodule pins, applies `patches/`, and
builds the command-line `openroad` as OpenROAD's own `etc/Build.sh`
does, with OpenROAD's public remote cache. Bazelisk is the only thing
the build needs on the host: Bazel downloads the compiler and every
library.

| Path | What |
| --- | --- |
| `bin/openroad` | OpenROAD, with the web viewer (`openroad -web`, `make web_<stage>`) and no Qt GUI |
| `share/openroad/man/` | OpenROAD's man pages |
| `share/openroad/licenses/` | The license notices of every module in `openroad`, from `install_licenses.sh` |

`openroad -version` prints the pinned commit and the number of carried
patches, such as `827cd06aa933+1-patches`; set `OPENROAD_VERSION` to
print something else.

## Bump OpenROAD

Change `commit` in the `git_override` in `MODULE.bazel` to a commit on
OpenROAD's master; the weekly `github-actions-cron-update-OR.yml`
workflow does this and opens a pull request. Then:

- run `bazelisk build //:install` here: a carried patch that no longer
  applies fails the build. Drop a patch that the new commit already has
  (it says when it retires), or refresh it against the new commit;
- compare `MODULE.bazel`'s root-only settings, and `.bazelrc`, with
  OpenROAD's `MODULE.bazel` and `.bazelrc` at the new commit. Overrides,
  toolchain registrations and some extension settings are honored only
  in the root module, and OpenROAD's `.bazelrc` is not read when OpenROAD
  is a dependency, so the ones the build needs are repeated here.

## Carry a patch

A change to OpenROAD, or to OpenSTA as a patch to `openroad/sta`, can be
tested on ORFS's designs in ORFS's CI before it is proposed upstream,
with no submodule to bump:

1. Write the change as a patch against the pinned commit, applying with
   `-p1` at the root of OpenROAD's source tree, for example with
   `git format-patch -1` in an OpenROAD checkout at that commit.
2. Put it in `patches/` as `openroad-NNNN-<what>.patch`, with a header
   that says what it fixes, that it is not upstreamed, and when it
   retires.
3. Add it to `patches = [...]` in the `git_override` in `MODULE.bazel`.

A pull request on ORFS with the patch then runs ORFS's CI with it. The
patch retires at the bump onto an OpenROAD that has the change.

| Patch | Retires when |
| --- | --- |
| `openroad-0001-no-qt.patch`: no Qt in the build, so the module graph needs no `qt-bazel` | OpenROAD's Bazel build makes Qt optional |
| `boost-icl-0001-interval-lookup-icl-54.patch`: OpenROAD's own boost.icl fix, which only the root module can apply | A boost.icl release with boostorg/icl#54 is in the Bazel Central Registry |

## Local development

To build an OpenROAD checkout instead of the pinned commit:

```shell
cd /path/to/OpenROAD
git apply /path/to/OpenROAD-flow-scripts/etc/openroad/patches/openroad-*.patch
cd /path/to/OpenROAD-flow-scripts
./build_openroad.sh --local --openroad_only \
    --openroad-args '--override_module=openroad=/path/to/OpenROAD'
```

`--override_module` (or a `local_path_override` in `MODULE.bazel`, see
the comment there) applies no patches, hence the `git apply`. The
checkout's own `.bazelrc` is not read either; this folder's is. Edit,
rerun, and Bazel rebuilds what changed.

## macOS and aarch64

`build_openroad.sh --local` takes the same path on macOS, and on aarch64
Linux, where the downloaded clang is registered as well. Neither
combination has been tested here; reports and pull requests are welcome.

## How this maps to the submodule

| `tools/OpenROAD`, before | Here |
| --- | --- |
| A git submodule, checked out with `git submodule update --init --recursive` | The commit in `MODULE.bazel`; Bazel fetches it, OpenSTA included, into `~/.cache/bazel` |
| A weekly workflow that bumps the submodule | The same workflow changes the commit in `MODULE.bazel` |
| `build_openroad.sh --or_branch`, `--or_repo`, `--latest` | Change `commit` or `remote` in `MODULE.bazel`, or build a checkout with `--override_module` |
| `tools/OpenROAD/etc/Build.sh` | `bazelisk run //:install` here |
| `tools/OpenROAD/etc/DependencyInstaller.sh` | Nothing: bazelisk, from `etc/DependencyInstaller.sh -common`, is all the build needs |
| Changes to OpenROAD tested on ORFS only after they merge and the submodule moves | Patches in `patches/`, tested in an ORFS pull request |
