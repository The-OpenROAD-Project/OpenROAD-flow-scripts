# OpenROAD-flow-scripts (ORFS) agent context

See `README.md` for the general ORFS guide.

A change to `flow/scripts/*.tcl` is written and reviewed against every rule in `docs/contrib/TclContract.md`.

`etc/openroad/MODULE.bazel` pins the OpenROAD (OR) engine, which Bazel fetches, with the patches ORFS carries on it in `etc/openroad/patches/`; see `etc/openroad/README.md`. For C++/Tcl development, clone OpenROAD and refer to its `AGENTS.md`.

A change to `flow/Makefile`, `flow/scripts/*.mk`, `flow/scripts/*.tcl`, `flow/scripts/variables.yaml`, `flow/platforms/*/config.mk` or `flow/designs/**/config.mk` is checked against every rule in `docs/contrib/MakefileContract.md`.
