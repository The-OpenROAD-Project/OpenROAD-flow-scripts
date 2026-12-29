# Automated clock tightening

`make tighten_clock` proposes a shorter period for each primary clock whose setup slack is above a target.
`make update_sdc_clocks` runs the same checks and writes the accepted periods into the source SDC file (`SDC_FILE`).
The default target is -5% of the new period.
Neither command lengthens a clock period.

## Per-clock setup metrics

`flow/scripts/report_metrics.tcl` records setup and hold worst slack separately and writes per-clock setup worst slack for every clock in the design.
For each clock, `clock_setup_worst_slack` checks all constrained setup (`-path_delay max`) timing paths launched by (`-from`) or captured by (`-to`) that clock.

- The stage report (`$(REPORTS_DIR)/6_finish.rpt`, etc.) includes a `report_clock_setup_slack` section listing each clock, its period, and its `setup_ws` (or `unconstrained` when no constrained setup paths exist).
- The stage metrics JSON (`$(LOG_DIR)/6_report.json`, etc.) records `timing__setup__ws__clock:<clock>` for each constrained clock and omits unconstrained clocks.

## Commands

Run either command after a completed stage (by default `finish`).
Neither target starts the flow or has Make prerequisites.

To inspect a proposal without editing `SDC_FILE`:

```shell
cd flow
make DESIGN_CONFIG=designs/nangate45/ibex/config.mk tighten_clock
```

To propose shorter periods and update `SDC_FILE` in place:

```shell
cd flow
make DESIGN_CONFIG=designs/nangate45/ibex/config.mk update_sdc_clocks
```

To tighten from an earlier completed stage such as global route:

```shell
cd flow
make DESIGN_CONFIG=designs/nangate45/ibex/config.mk \
  TIGHTEN_STAGE=globalroute \
  tighten_clock
```

You can also run `flow/util/tighten_clock.py` directly outside Make by passing `--source-sdc`, `--lib`, and `--spef` (when the checkpoint is placed or routed):

```shell
python3 flow/util/tighten_clock.py \
  --logs flow/logs/nangate45/ibex/base \
  --reports flow/reports/nangate45/ibex/base \
  --results flow/results/nangate45/ibex/base \
  --source-sdc flow/designs/nangate45/ibex/constraint.sdc \
  --lib flow/platforms/nangate45/lib/NangateOpenCellLibrary_typical.lib \
  --spef flow/results/nangate45/ibex/base/6_final.spef \
  --output-sdc flow/results/nangate45/ibex/base/tightened_clks.sdc \
  --report-json flow/reports/nangate45/ibex/base/clock_tightening.json
```

Prefer Make when platform RC estimation is needed (for example at `globalroute`, `cts`, or `detailedplace`, or when `6_final.spef` is absent), because Make exports the platform libraries and RC rules automatically.

### Make variables and CLI options

- `TIGHTEN_SLACK_PERCENT` (`--slack-percent`): target setup slack in percent of the new period, strictly between -100 and 100 (default `-5`).
  Use a positive value to keep setup margin.
- `TIGHTEN_MIN_STEP_PERCENT` (`--min-step-percent`): smallest period reduction in percent to accept, from 0 to below 100 (default `1`).
- `TIGHTEN_CLOCK` (`--clock`): one primary clock to process.
  When empty, the workflow processes every primary clock in name order.
- `TIGHTEN_LINKED_CLOCKS` (`--linked-clock`): clocks with the same period that must move together with `TIGHTEN_CLOCK`.
  Requires `TIGHTEN_CLOCK`.
- `TIGHTEN_STAGE` (`--stage`): completed stage to inspect (`finish`, `globalroute`, `cts`, or `detailedplace`; default `finish`).
- `TIGHTEN_MIN_PERIOD` (`--min-period`): lower limit for the candidate period.
  Requires `TIGHTEN_CLOCK`.
- `--source-sdc`: path to the source SDC file (passed as `$(SDC_FILE)` by Make).
- `--apply`: replace the source SDC atomically when one or more clocks tighten (passed only by `make update_sdc_clocks`).

## How the workflow edits the source SDC

Instead of writing a flat post-route SDC, the workflow locates the lines in `SDC_FILE` that control each primary clock and edits only those numbers.

1. **Fast path:** if the stage metrics already show that every selected clock is at or below the target, has a step smaller than `TIGHTEN_MIN_STEP_PERCENT`, or has no setup slack metrics, the workflow reports `kept` and does not start OpenROAD.
2. **Baseline and stale check:** OpenROAD loads the checkpoint with the unchanged `SDC_FILE` and measures every clock period, waveform, and setup worst slack.
   If the source SDC periods or baseline slacks disagree with the checkpoint SDC or stage metrics, all clocks are kept and nothing is written.
3. **Candidate line discovery:** the workflow tests candidate `set <var> <number>` and `create_clock -period <number>` lines in OpenROAD to see which clocks move.
   For a `create_clock -period` line without `TIGHTEN_LINKED_CLOCKS`, it also includes the companion virtual clock (`vclk_<clock>`, or `vclk` and `v<clock>` when the design has one primary and one virtual clock).
   When no single line controls a clock, or when moved clocks do not scale by the same factor, the clock keeps its period and the report lists the line numbers.
4. **Candidate period and recheck:** for all moved clocks with constrained setup paths (including generated clocks), the workflow computes the shortest period that keeps every moved clock at or above the target fraction `t = TIGHTEN_SLACK_PERCENT / 100`, applies a `1e-4` rounding guard, and rounds up to four significant digits.
   A new OpenROAD process loads the checkpoint with the edited source SDC and verifies that only the moved clocks changed, their waveforms scaled cleanly, and every constrained clock `c` in the design satisfies `after_c >= min(before_c, t * p_c) - 1e-6 * p_c`.
5. **Outputs:** `make tighten_clock` writes the edited copy to `$(RESULTS_DIR)/tightened_clks.sdc` and leaves `SDC_FILE` unchanged.
   `make update_sdc_clocks` verifies that `SDC_FILE` did not change during the run and replaces it atomically, preserving symbolic links, file permissions, comments, variables, I/O delay expressions, and `set_clock_latency`.

### Shared SDC files and hierarchical blocks

Multiple designs or variants can point to the same source SDC file (for example `asap7/riscv32i` and `asap7/riscv32i-mock-sram`, or `gf180/aes` and `gf180/aes-hybrid`).
Because the tool cannot detect every design that shares a file, `make update_sdc_clocks` prints the updated file path and warns that other designs or blocks may use it.
In a hierarchical design, updating the top-level `SDC_FILE` does not modify the SDC files of child blocks.
After `SDC_FILE` changes, the next `make` run restarts from synthesis, and a second `make update_sdc_clocks` without a new run stops at the stale check.

## Reports and fixed-limit paths

Each run removes any previous `tightened_clks.sdc` and `clock_tightening.json` before starting.
`$(REPORTS_DIR)/clock_tightening.json` uses schema version 2 and records the stage, target, minimum step, source SDC path and SHA-256, output SDC path, `applied` flag, and a `clocks` list with one entry per selected primary clock.
The file is written atomically as `pending` before baseline measurement and updated after each clock.

Each clock entry records `moved_clocks`, `source_lines`, `status` (`tightened`, `kept`, `failed`, or `pending`), `original_period`, `measured_slack`, `target_slack`, `candidate_period`, `rechecked_slack`, `slack_sensitivity`, `final_period`, and `reason`.
`slack_sensitivity` is `(measured_slack - rechecked_slack) / (original_period - candidate_period)` after a recheck, and `null` when no recheck ran.
A primary clock tightened together with an earlier clock reports that leader clock's `slack_sensitivity`.

- When `slack_sensitivity` is below `0.05`, a fixed limit (such as `set_max_delay`) sets the worst path instead of the clock period.
  The step is accepted because no clock gets worse, and the report warns you to inspect that path before tightening again.
- When slack falls faster than the period (for example on a multi-cycle path or an unlinked cross-clock path), the recheck rejects the period and names the failing clock and its limit.
  Try `TIGHTEN_LINKED_CLOCKS` or a higher `TIGHTEN_MIN_PERIOD`.
- One step does not always reach the target slack when paths scale slower than the clock period (for example half-cycle paths or I/O delays scaled by the period).
- Hold slack is not checked by this workflow.
  Review both setup and hold timing after a fresh place and route run.

## Testing

`flow/test/test_tighten_clock.py` covers candidate period math, source SDC discovery and byte-preserving edits, schema-2 reports, Make targets, and end-to-end OpenROAD verification when `OPENROAD_EXE` or `openroad` is available:

```shell
python3 flow/test/test_tighten_clock.py
```
