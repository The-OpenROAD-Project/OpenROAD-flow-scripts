# OpenROAD patches carried by ORFS

`tools/OpenROAD` pins the OpenROAD commit that ORFS builds.
`build_openroad.sh` applies every `patches/*.patch` here to it, in name
order, before it builds OpenROAD with OpenROAD's own `etc/Build.sh`. The
Docker builder runs the same step.

Carrying a patch is optional. An OpenROAD change can still take the usual
route: merge it in OpenROAD, then bump `tools/OpenROAD`. A patch adds two
more routes:

- **Patch first, then upstream.** An ORFS pull request carries the
  OpenROAD change as a patch, and ORFS CI shows its effect on every
  design. The change then goes to OpenROAD as a pull request.
- **Carried while upstream reviews.** An open OpenROAD pull request is
  carried here so ORFS can use it before it merges.

Either way, the patch is deleted in the bump that brings its change in.

## Adding a patch

Make the change in `tools/OpenROAD`, then:

```sh
git -C tools/OpenROAD diff > etc/openroad/patches/0001-<what-it-fixes>.patch
```

A commit made in `tools/OpenROAD` works too, with
`git -C tools/OpenROAD format-patch -1 --stdout`. Start the patch with a
few lines saying what it fixes and which OpenROAD pull request, if any,
carries it upstream; `git apply` ignores text before the first `diff`.

## Bumping tools/OpenROAD

On each run, `build_openroad.sh`:

- skips a patch that is already applied, by an earlier run or because the
  new commit contains it: delete that patch file in the bump;
- stops with `FLW-0041` and names a patch that neither applies nor is
  applied: rebase it onto the new commit, or delete it.

A run leaves the patches applied in `tools/OpenROAD`. To return it to the
pinned commit:

```sh
git -C tools/OpenROAD checkout -- . && git -C tools/OpenROAD clean -fd
```
