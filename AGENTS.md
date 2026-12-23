# OpenROAD-flow-scripts (ORFS) agent context

See `README.md` for the general ORFS guide.

A change to `flow/scripts/*.tcl` is written and reviewed against every rule in `docs/contrib/TclContract.md`.

The OpenROAD (OR) engine source resides in `tools/OpenROAD/` (git submodule).
For C++/Tcl development, refer to `tools/OpenROAD/AGENTS.md`.

A change to `flow/Makefile`, `flow/scripts/*.mk`, `flow/scripts/*.tcl`, `flow/scripts/variables.yaml`, `flow/platforms/*/config.mk` or `flow/designs/**/config.mk` is checked against every rule in `docs/contrib/MakefileContract.md`.

## Fast local tests

Run the flow Python test suite (`.github/workflows/github-actions-cron-util-test.yml`):

```bash
(cd flow/test && for f in test_*.py; do python3 "$f" || exit 1; done)
```

Install `etc/requirements-common_lock.txt` when running in a fresh virtual environment.
Tests that invoke `make` (`test_klayout_make.py`, `test_make_design_config.py`, `test_openroad_exe.py`, `test_sub_make_args.py`) require `python3` on `PATH` to have PyYAML.
Run a single file directly, for example `python3 flow/test/test_run_command.py`.

Run the standalone `flow/util` and memory-script unit tests (standard library only):

```bash
python3 flow/util/genMetrics_test.py
python3 -m unittest discover -s flow/scripts/memories -p '*_test.py' -v
```

For changes to `claude.sh`, `env.sh`, or `docker/*claude*.sh`, run `bash docker/test-claude-sh.sh`.

## Formatting and lint checks

Match the pinned tool versions in `.github/workflows/black.yaml` and `.github/requirements/requirements.in`:

- Python formatting (`black` pinned in `.github/workflows/black.yaml`): `black --check .`
- Tcl formatting and lint (`tclint` pinned in `.github/requirements/requirements.in`, config `tclint.toml`, workflow `.github/workflows/github-actions-lint-tcl.yml`): `tclfmt --check .` and `tclint .`
- Flow variables YAML and docs sync (`yamlfix` pinned in `.github/requirements/requirements.in`, config `yamlfix.toml`, workflow `.github/workflows/github-actions-yaml-test.yml`): `python3 flow/scripts/generate-variables-docs.py && git diff --exit-code docs/user/FlowVariables.md` and `yamlfix --check -c yamlfix.toml flow/scripts/variables.yaml`

## Bazel and submodules

`.bazelversion`, `etc/kepler-formal/.bazelversion`, and `etc/yosys/.bazelversion` pin the Bazel version used via `bazelisk`.
They must match `tools/OpenROAD/.bazelversion`.
Run `etc/sync-bazel-version.sh` after you change the `tools/OpenROAD` submodule commit.

`tools/OpenROAD`, `tools/yosys`, and `tools/YAP` are git submodules declared in `.gitmodules`.
Fresh worktrees leave submodules uninitialized until you initialize them explicitly.
Check `git status` before committing so you do not stage unintended submodule gitlink changes.
