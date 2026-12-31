# Contributing to OpenROAD-flow-scripts

Thank you for contributing to OpenROAD-flow-scripts (ORFS).
For setup, flow conventions, and workflow details, see the existing guides:

- [README](README.md): installation options (Docker, pre-built binaries, `bazel-orfs`, and local builds)
- [Getting Involved](docs/contrib/GettingInvolved.md): ways to contribute, licensing, and DCO sign-off
- [Developer Guide](docs/contrib/DeveloperGuide.md): flow development, platform bring-up, adding designs, and `run_command.py`
- [Git Quickstart](docs/contrib/GitGuide.md) and [Forking OpenROAD](docs/contrib/GitGuideAdapter.md): Git workflow and submodule setup
- [Tcl Contract](docs/contrib/TclContract.md): rules for `flow/scripts/*.tcl`
- [Makefile Contract](docs/contrib/MakefileContract.md): rules for `flow/Makefile`, `flow/scripts/*.mk`, `flow/scripts/variables.yaml`, and `config.mk`
- [CI Guide](docs/contrib/CI.md): Jenkins pipelines, failure triage, and cross-repo merge order
- [Metrics](docs/contrib/Metrics.md): QoR dashboard checks and `make metadata`
- [Code of Conduct](docs/contrib/CODE_OF_CONDUCT.md): community standards
- [AGENTS.md](AGENTS.md): fast local test and lint commands

Engine changes to OpenROAD C++ or Tcl commands belong in [The-OpenROAD-Project/OpenROAD](https://github.com/The-OpenROAD-Project/OpenROAD).

## Review priorities

Reviews are prioritized in this order:

### 1. Correctness and loud failures

ORFS favors loud, early failures over silent wrong results.
A change to `flow/scripts/*.tcl` must follow every rule in [Tcl Contract](docs/contrib/TclContract.md).
A change to `flow/Makefile`, `flow/scripts/*.mk`, `flow/scripts/*.tcl`, `flow/scripts/variables.yaml`, `flow/platforms/*/config.mk`, or `flow/designs/**/config.mk` must follow every rule in [Makefile Contract](docs/contrib/MakefileContract.md).

- Do not hide missing files, unset variables, or tool errors behind silent fallbacks.
- Do not change result file names or formats under `RESULTS_DIR` as a side effect.
- Keep refactors and cleanups separate from behavior changes.

### 2. Quality of results (QoR) impact

Validate any change that can affect synthesis, floorplanning, placement, clock tree synthesis, routing, timing, or other physical design metrics.

- Use `make metadata` (or `make metadata-synth` for synthesis-only changes) to compare metrics against the QoR dashboard baseline.
- See [Metrics](docs/contrib/Metrics.md) for local dashboard checks and [CI Guide](docs/contrib/CI.md) for interpreting CI metric failures.
- Explain expected QoR changes in the pull request description.
- Validate claimed QoR improvements across multiple designs, not a single design.
  Use multiple platforms too, unless the improvement is technology-specific.

### 3. Testing

Add or update tests for code and script changes.
See [AGENTS.md](AGENTS.md#fast-local-tests) for the exact commands of the Python and shell tests:

- Python flow tests in `flow/test/` (`test_*.py`), which public Jenkins runs in the `utils` stage.
- Standalone unit tests in `flow/util/genMetrics_test.py` and `flow/scripts/memories/`.
- Shell tests in `docker/test-claude-sh.sh` when changing `claude.sh`, `env.sh`, or `docker/*claude*.sh`.

When changing stage scripts, Makefiles, platforms, or designs, also run the flow on the affected designs and platforms.
In `flow/`, run `make DESIGN_CONFIG=./designs/<platform>/<design>/config.mk`.

### 4. Formatting, lint, and version sync

Jenkins runs blocking source checks (`Source checks`) on every pull request in `CI-Public/pr-head` and `CI-Public/pr-merge`:

- Python formatting with `black` (pinned in [.github/requirements/black.in](.github/requirements/black.in)).
- Tcl formatting and lint with `tclfmt` and `tclint` (pinned in [.github/requirements/requirements.in](.github/requirements/requirements.in), configured in [tclint.toml](tclint.toml)).
- Flow variables YAML formatting and docs sync with `yamlfix` (pinned in [.github/requirements/requirements.in](.github/requirements/requirements.in), configured in [yamlfix.toml](yamlfix.toml)) and `flow/scripts/generate-variables-docs.py` against [docs/user/FlowVariables.md](docs/user/FlowVariables.md).

Run these commands locally before pushing so lint errors surface immediately instead of waiting for the full Jenkins build.
See [AGENTS.md](AGENTS.md#formatting-and-lint-checks) for the exact commands.

When updating the `tools/OpenROAD` submodule commit, run `etc/sync-bazel-version.sh` so `.bazelversion`, `etc/kepler-formal/.bazelversion`, and `etc/yosys/.bazelversion` match `tools/OpenROAD/.bazelversion`.
The `Bazel version` GitHub Actions workflow checks this on every pull request.

### 5. Process

- Sign off every commit for DCO (`git commit -s`).
  The `DCO` GitHub check enforces this requirement.
- Wait for CI checks to turn green before requesting review (`CI-Public/pr-head`, `CI-Public/pr-merge`, Read the Docs, and GitHub Actions checks).
  If a `CI-Public` check fails without naming the cause on GitHub, open the Jenkins build log and check the `Source checks` and `utils` stages.
  If the only failure is an expected QoR metric change, explain it in the pull request description and then request review.
  See [CI Guide](docs/contrib/CI.md#failing-tests).
- Keep pull requests focused on one bug or feature, and put formatting fixes in separate commits.
- Check `git status` before committing to avoid unintended updates to the `tools/OpenROAD`, `tools/yosys`, and `tools/YAP` submodules.
- For changes spanning both OpenROAD and ORFS, follow the merge order in [CI Guide](docs/contrib/CI.md#merge-order-for-a-change-in-both-repositories) and merge the OpenROAD pull request first.
- Reference an open issue for non-trivial changes.

## For AI/LLM code reviewers

Automated and AI reviewers should follow the priority order above and the hard stops in [.gemini/styleguide.md](.gemini/styleguide.md), [Tcl Contract](docs/contrib/TclContract.md), and [Makefile Contract](docs/contrib/MakefileContract.md).

Specific guidance:

- Be concise and omit unsolicited pull request summaries.
- Do not flag formatting or lint issues already checked by `black`, `tclfmt`, `tclint`, or `yamlfix`.
- Do not suggest guarding variables that have defaults in `flow/scripts/variables.yaml` or adding silent fallbacks for missing files or tool errors.
- Ground every finding in the current repository and tool behavior before commenting.
- Flag QoR-affecting changes that lack validation or explanation.
- Keep comments in scope and skip vendored PDK files or upstream copies.

## License

The build and run scripts in this repository use the BSD-3-Clause license.
See [LICENSE_BUILD_RUN_SCRIPTS](LICENSE_BUILD_RUN_SCRIPTS).
The tools, platforms, and designs used by the flow have their own licenses.
See [README](README.md#license).
