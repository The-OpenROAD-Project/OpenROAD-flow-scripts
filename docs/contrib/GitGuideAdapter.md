### Forking OpenROAD

`etc/openroad/MODULE.bazel` pins the OpenROAD that OpenROAD-flow-scripts
builds, by commit, and lists the patches it carries on it in
`etc/openroad/patches/`. If your contribution requires changes to
OpenROAD, either:

1. carry the change as a patch in `etc/openroad/patches/`, as
   `etc/openroad/README.md` describes. A pull request on
   OpenROAD-flow-scripts then tests it on the flow's designs in CI before
   it is proposed to OpenROAD; or

2. fork [OpenROAD](https://github.com/The-OpenROAD-Project/OpenROAD) on
   GitHub and point the `git_override` in `etc/openroad/MODULE.bazel` at
   your fork and commit:

```shell
    commit = "<a commit on your fork>",
    remote = "https://github.com/your-user-name/OpenROAD.git",
```

To build a local OpenROAD checkout instead, see "Local development" in
`etc/openroad/README.md`.

