# Metrics

The [OpenROAD-flow-scripts](https://github.com/The-OpenROAD-Project/OpenROAD-flow-scripts)
repository contains source files (e.g., LEF/DEF, Verilog, SDC, Liberty,
RC extraction) and configuration files (e.g. `config.mk`) that enable the user to run
a small set of example designs through our complete RTL-to-GDS flow.

To keep track of the quality of the results, every CI run uploads its metrics
to the [QoR dashboard](https://dashboard.precisioninno.com). The dashboard
stores one rule per tracked metric and design (a comparison direction and a
tolerance), and judges a run against a real baseline build: the `master`
build at the run's merge base by default. That check is the QoR gate in
`make metadata`.

The values a run is measured against are collected by
`flow/util/genMetrics.py` into `$(REPORTS_DIR)/metadata.json`
(`reports/<platform>/<design>/<variant>/metadata.json`). That file is generated
output — it is not committed. `flow/util/checkQorMetrics.py` sends its numeric
values to the dashboard and reports the verdict.

## Checking against the dashboard

The evaluation checks key metrics (e.g., worst slack, number of DRCs) to
ensure that changes do not degrade the results.

After you make a significant change — e.g., fixing a bug in a piece of code, or
changing a configuration variable such as `PLACE_DENSITY` — review the results
and compare them against the baseline. To perform the check, run:

``` shell
cd OpenROAD-flow-scripts/flow
# clean_metadata is only required if you need to re-run the check
make [clean_metadata] metadata
```

`make metadata` runs three steps in order: `finish` (the full flow),
`metadata-generate` (write `metadata.json`), and `metadata-check` (send it to
the dashboard). The check log is written to
`$(REPORTS_DIR)/metadata-check.log`. It has a table of every evaluated rule
with the baseline value, the current value, the limit, the delta and a
`PASS`/`FAIL` status, lists the failed rules again below it, and ends with a
`QoR check: PASS`, `FAIL`, `INCONCLUSIVE`, or `ERROR` line.

A `FAIL` verdict fails the target. So does `ERROR`, which means
`metadata.json` was missing, malformed, or held no numeric metric, or that a
`DASHBOARD_MERGE_BASE` ref gave no merge base (see below). An
`INCONCLUSIVE` verdict does not fail the target: the dashboard had no
baseline for the design, evaluated nothing, or could not be reached, so the
check did not run. Read the `[WARN]` lines to see which. Pass `--strict` to
`checkQorMetrics.py` to get distinct exit codes instead (2 inconclusive,
3 unreachable).

The check runs as the commit `metadata.json` records. The dashboard searches
its default baseline pipelines in order and takes a `master` build that has the
design: the one at the commit's merge base with `master`. A commit on `master`
is its own merge base, so a run of a `master` commit, such as a downloaded CI
artifact, is compared against that commit's own build.

The dashboard finds the merge base through GitHub.
When the commit is in your checkout and no local remote-tracking ref contains it, the check computes the merge base locally and pins the baseline to that build.
By default, it uses `refs/remotes/upstream/master` if that ref names a commit, else `refs/remotes/origin/master`.
The report warns with the merge base and its ref because an outdated ref can move the baseline.
If a local remote-tracking ref contains the commit, the dashboard selects the baseline.
The dashboard also selects the baseline if the checkout lacks the commit or the run has no commit.
If Git cannot check remote containment, the checker warns and sends the run unpinned.

If the default ref has no merge base with the commit, the checker warns and sends the run unpinned.
If a run needs a local pin and the ref you set with `DASHBOARD_MERGE_BASE` or `--merge-base` does not exist or shares no history with the commit, the checker reports `ERROR` and skips that run's request.
In a sweep, the other runs are still checked and the final verdict is `ERROR`.

When the pinned merge base has no build of the design, the check is sent again
without the pin. When the dashboard has no `master` build at the merge base, or
no merge base, it compares against the latest `master` build instead (the
latest one before the commit, if it knows the commit's date). That build may
be newer than the commit's base, so changes merged since then can show up as
regressions or hide real ones, and the result moves with `master`. The report
warns whenever this happens; set `DASHBOARD_BASE_COMMIT` to compare against an
exact build instead.

These environment variables shape the comparison:

- `DASHBOARD_API_KEY` grants access to private platforms. With it, a private
  design is resolved like a public one: the dashboard's default baseline
  pipelines include the private ones, and only a caller with a key can see
  their builds. Without it, a private design has no baseline and reports as
  inconclusive, not as an authentication error.
- `DASHBOARD_JOB_NAME` checks the run as a build of that CI pipeline instead,
  with the pipeline's rules for the branch checked out in this repository: the
  previous build on a trunk branch such as `master`, the merge base on any
  other branch. It is meant for CI jobs, which also set `DASHBOARD_BRANCH` and
  `DASHBOARD_COMMIT` (or pass `--branch` and `--commit`) since their checkout
  has no branch. Earlier versions of the check used it to pick the pipeline
  that holds a private platform's baseline; that is no longer needed, so leave
  it unset for a local run, private or not. With it set, an unpushed commit is
  not pinned to its local merge base.
- `DASHBOARD_MERGE_BASE` (`--merge-base`) names the ref used to compute the merge base of a local commit that no remote-tracking ref contains.
  The default is `refs/remotes/upstream/master` when that ref names a commit, else `refs/remotes/origin/master`.
  Set it if your project remote has another name, or set it to `none` to leave unpushed commits to the dashboard.
  `DASHBOARD_BASE_COMMIT`, `DASHBOARD_JOB_NAME` or `DASHBOARD_OFFLINE_CACHE` disables local pinning.
- `DASHBOARD_BASE_COMMIT` (`--base-commit`) pins the baseline to the build of
  that commit. Nothing else is tried: if that commit has no build of the
  design, the check is inconclusive.
- `DASHBOARD_API_URL` (`--api-url`) points the check at another deployment and
  takes precedence over `--beta`.

If you only changed synthesis, you can gate a synthesis-only run, without
running the rest of the flow. Only the `synth__` and `constraints__` metrics
are sent, so only their rules are evaluated:

``` shell
make metadata-synth
```

To check every run under `reports/` at once, call the script directly:

``` shell
cd OpenROAD-flow-scripts/flow
./util/checkQorMetrics.py                     # sweep, log in reports/inline-check.log
./util/checkQorMetrics.py --base-commit <sha> # pin the baseline build
./util/checkQorMetrics.py --quiet             # leave out the per-metric table
```

If the check reports a failed rule, review it to make sure the change in
metrics is expected and justifiable. If so, say so in the pull request: the
baseline moves with `master`, so a merged change becomes the new baseline
without a file update. Rule tolerances live in the dashboard, not in this
repository.

## Checking without network access

This is for a site that cannot reach the dashboard. It is not the normal
path: the saved baseline does not move with `master`, and the saved rules do
not follow changes made in the dashboard.

On a machine that can reach the dashboard, run the check as usual and save
the replies:

``` shell
cd OpenROAD-flow-scripts/flow
make metadata DASHBOARD_SAVE_CACHE=/path/to/qor-cache  # one design
./util/checkQorMetrics.py --save-cache /path/to/qor-cache  # every run under reports/
```

This writes `/path/to/qor-cache/<platform>/<design>/<variant>.json`. Each
file holds the baseline build and, for every rule, the baseline value and
the limit. The dashboard computes a limit from the baseline and the rule
only, never from the run that it checks, so the saved limit gives the same
verdict for a later run. The dashboard returns only the rules for the
metrics that it receives, so save from a full `metadata.json`.
`--save-cache` does not accept `--only-prefix`, so `make metadata-synth`
fails while `DASHBOARD_SAVE_CACHE` is set. Only a `PASS` or `FAIL`
reply is saved. A run with no reply, no baseline, or nothing evaluated
(for example, a private platform with no `DASHBOARD_API_KEY`) keeps its
earlier cache file, and so does a nightly pass that compared nothing.
A `PASS` or `FAIL` reply that claims to have compared rules must include a baseline build and at least one usable rule.
A reply with an unsupported rule or missing comparison data keeps the earlier file and fails the check.
A cache file that cannot be written fails the check.

Copy the directory to the offline site and check against it:

``` shell
make metadata DASHBOARD_OFFLINE_CACHE=/path/to/qor-cache
./util/checkQorMetrics.py --offline-cache /path/to/qor-cache
```

An empty `DASHBOARD_OFFLINE_CACHE` or `DASHBOARD_SAVE_CACHE` turns the
option off, as for the other variables. The report and the verdict line
are the same as online, except for the metrics that the saved run did not
send (see below). The header says
that the check ran offline. Each run names the saved baseline build and the
date it was saved. A run that has no cache file reports "no baseline", the
same as a design that the dashboard does not know. To update the baseline,
save the cache again.

The cache fixes the baseline, so an offline check ignores `DASHBOARD_JOB_NAME`, `DASHBOARD_BRANCH` and `DASHBOARD_MERGE_BASE`.
It refuses `--base-commit` (`DASHBOARD_BASE_COMMIT`), `--api-url` (`DASHBOARD_API_URL`) and `--beta`.
The cache has no rule for a metric that the saved run did not send, for example a metric that was not finite then.
If such a metric is in a later run, that run is `INCONCLUSIVE` unless a saved rule fails.
Save the cache again to judge it.
An unreadable or invalid cache file reports `ERROR`.
A valid cache file has a baseline build and at least one rule with a baseline value and limit.

## Removed: rules files (`rules-<variant>.json`)

Before the dashboard check, each design directory held a
`rules-<variant>.json` file with absolute limits, and
`flow/util/checkMetadata.py` compared `metadata.json` against it. Those
files, that script, `flow/util/genRuleFile.py`, and the `RULES_JSON`
variable were removed, and so were the make targets `update_ok`,
`update_rules`, and `update_rules_force`. Rule tolerances live in the
dashboard, so there is nothing to regenerate locally after an accepted QoR
change.

## Removed: golden metadata (`metadata-<variant>-ok.json`)

A design directory could also hold a `metadata-<variant>-ok.json` copy of a
known-good `metadata.json`, written by `make update_metadata`. Only
`flow/util/genReportTable.py` read it, to color a golden-versus-current
metrics table in the CI report. That table and the golden files were
removed; the script now writes only the per-design image galleries.
`make update_metadata` is a stub that prints a deprecation warning. The
baseline for a run is the `master` build on the dashboard.
