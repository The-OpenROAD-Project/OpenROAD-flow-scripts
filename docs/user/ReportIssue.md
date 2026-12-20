# Reproduce and Debug a Run

This page shows how to pack a flow run, replay one step of it on another
machine, open a step in the GUI, and clean up the files that a run leaves
behind.
Run all commands from the `flow` directory.

## Pack a run with report_issue

<!--
If you change this section, check the internal pack-a-run section and update it if needed:
https://github.com/The-OpenROAD-Project-private/internal-documentation/blob/master/development/debugging.md#pack-a-run
-->

The `<script>_issue` make targets pack a run into one tar file.
`<script>` is the name of a Tcl script in `flow/scripts`, without `.tcl`.
For example:

``` shell
cd OpenROAD-flow-scripts/flow
make DESIGN_CONFIG=./designs/nangate45/gcd/config.mk final_report_issue
make DESIGN_CONFIG=./designs/nangate45/gcd/config.mk global_place_issue
```

The first command packs the last flow step (`final_report.tcl`).
The second packs the global placement step (`global_place.tcl`).
Type `make` and press Tab to list all `*_issue` targets.

Run the flow up to the step before you pack it.
The tar file holds the `logs`, `objects`, `reports`, and `results` of the run,
so the step has the inputs it needs.

The tar file is written to `WORK_HOME` (the current directory by default).
Its name is `<script>_<ISSUE_TAG>.tar.gz`.
The default tag is `<DESIGN_NICKNAME>_<PLATFORM>_<FLOW_VARIANT>_<date>`, for
example `final_report_gcd_nangate45_base_2026-01-31_10-15.tar.gz`.
The tar file also holds these items:

- the design config and the platform `config*.mk` files
- the files that the config variables point to, such as `VERILOG_FILES`,
  `SDC_FILE`, `LIB_FILES`, `SC_LEF`, and `TECH_LEF`
- `scripts`, the flow scripts
- `vars-<design>-<platform>-<variant>.sh`, `.tcl`, and `.gdb`, which set every
  flow variable of the run
- `run-me-<design>-<platform>-<variant>.sh`, which runs the packed step

These variables change what goes into the tar file.
Set them on the `make` command line or in the environment.

| Variable | Effect |
| --- | --- |
| `ISSUE_TAG` | Replaces the default tag in the tar file name. |
| `COPY_ISSUE` | Also copies the tar file to this directory. |
| `FULL_ISSUE` | Packs the whole design and platform directories. |
| `EXCLUDE_PLATFORM` | Omits platform file variables, platform scripts (`*.tcl`, `*.sdc`, `*.cfg`), and files under `PLATFORM_DIR`, and removes `.lib`, `.lef`, and `.tlef` members while keeping non-platform design `.lib`, `.lef`, and `.tlef` files. Platform configuration files and design results remain, and `FULL_ISSUE` can retain other platform files. This option does not make a private-platform archive safe to publish. |
| `PRESERVE_PATHS` | Skips path rewrites for `WORK_HOME`, `/workspace`, and `/platforms` in the `vars-*` files. Checkout paths still use `FLOW_HOME`, and `SCRIPTS_DIR` is still rewritten. |

Check the content of the tar file before you share it.
Remove any file that you may not publish.

## Replay a packed run

<!--
If you change this section or its subsections, check the internal replay-a-run section and update it if needed:
https://github.com/The-OpenROAD-Project-private/internal-documentation/blob/master/development/debugging.md#replay-a-run
-->

Unpack the tar file in an empty directory and enter the directory that it
creates:

``` shell
tar xzf final_report_gcd_nangate45_base_2026-01-31_10-15.tar.gz
cd final_report_gcd_nangate45_base_2026-01-31_10-15
```

`openroad` (or `yosys` for a synthesis step) must be on your `PATH`.
In a source build, run `source ./env.sh` from the ORFS root first.
Return to the extracted run directory after you set up the tools.
For every replay, including Docker runs, clear any inherited `FLOW_HOME` before you run the generated script so it uses the archived files:

``` shell
unset FLOW_HOME
```

Run the packed step with its generated script.
The script changes to its own directory and loads the `vars-*.sh` file:

``` shell
./run-me-gcd-nangate45-base.sh
```

For OpenROAD steps, the generated command stays at the Tcl prompt after the step finishes.
Enter this command at the prompt to close OpenROAD:

``` tcl
exit
```

The archive has the inputs for this step, but no flow Makefile.
To run other flow steps, use an ORFS checkout with the required design and platform files.

To run the step under `gdb`, set `GDB` to any value.
This works for OpenROAD steps only:

``` shell
GDB=1 ./run-me-gcd-nangate45-base.sh
```

### Debug a step in the GUI

To open the GUI for a packed step, edit the `openroad` line in the
`run-me-*.sh` file and add `-gui`:

``` shell
openroad -no_init -gui -threads 4 ${SCRIPTS_DIR}/global_place.tcl
```

Then run the script.
The GUI starts and runs the step.
To set a debug level or add a debug command, edit the script in `scripts`
before you run it.

### Time a step

To measure the run time of the step, wrap the `openroad` line of the `run-me-*.sh` file in `time` and add `-exit`:

``` shell
{ time openroad -no_init -threads 4 ${SCRIPTS_DIR}/global_place.tcl -exit; } 2>&1 | tee output.log
```

The `-exit` option closes OpenROAD when the step finishes.
Without it, the measured time includes time spent at the Tcl prompt.

## Open a result in the GUI

<!--
If you change this section, check the internal open-a-result section and update it if needed:
https://github.com/The-OpenROAD-Project-private/internal-documentation/blob/master/development/debugging.md#open-a-result
-->

You do not need a packed run to look at the result of a finished step.
Use the `gui_` targets in the `flow` directory:

``` shell
make DESIGN_CONFIG=./designs/nangate45/gcd/config.mk gui_place
make DESIGN_CONFIG=./designs/nangate45/gcd/config.mk gui_final
```

The short names are `synth`, `floorplan`, `place`, `cts`, `grt`, `route`, and
`final`.
You can also name a `.odb`, `.def`, or `.v` file in the results directory, for
example `gui_3_place.odb`.
The `open_` targets start the tool without the GUI, and the `web_` targets
start the web viewer.

To load a saved database by hand, start `openroad -gui` and run `read_db` on a file in `results/<platform>/<design>/<variant>`.

To keep several runs of one design side by side, set `FLOW_VARIANT`.
See the `FLOW_VARIANT` entry in [Flow Variables](FlowVariables.md).

## Clean up

<!--
If you change this section, check the internal clean-up section and update it if needed:
https://github.com/The-OpenROAD-Project-private/internal-documentation/blob/master/development/debugging.md#clean-up
-->

| Target | Removes |
| --- | --- |
| `make clean_issues` | The `<script>_*.tar.gz` archives for the current flow scripts, plus `vars*.sh`, `vars*.tcl`, `vars*.gdb`, and `run-me*.sh`, in the current directory. |
| `make clean_metadata` | `metadata*.*` and `design-dir.txt` in the run's reports directory. |
| `make clean_binary_libs` | `WORK_HOME/objects/binary_libs` and `write_binary_libs.log` in the run's logs directory. |
| `make clean_synth` | `1_*`, `mem*.json`, and the `memories` directory in results, `synth_*` in reports, `1_*` in logs, and the files in `SYNTH_STATS` if set. |
| `make clean_floorplan` | `2_*floorplan*.odb`, `2_*floorplan*.sdc`, `2_*.v`, and `2_*.def` in results, plus `2_*` in reports and logs. |
| `make clean_resize` | Only `3_4_place_resized.odb` in the run's results directory. |
| `make clean_place` | `3_*place*.odb`, `3_*place*.sdc`, `3_*.def`, and `3_*.v` in results, plus `3_*` in reports and logs. |
| `make clean_cts` | `4_*cts*.odb`, `4_*cts*.sdc`, `4_*.v`, and `4_*.def` in results, plus `4_*` in reports and logs. |
| `make clean_route` | `route.guide`, `output_guide.mod`, `updated_clks.sdc`, `5_*.odb`, `5_*.sdc`, `5_*.def`, and `5_*.v` in results, plus `5_*` in reports and logs. |
| `make clean_finish` | `6_*.gds`, `6_*.oas`, `6_*.odb`, `6_*.v`, `6_*.def`, `6_*.sdc`, and `6_*.spef` in results, `6_*.rpt` in reports, and `6_*` in logs. |
| `make clean_abstract` | `<DESIGN_NAME>.lib` and `<DESIGN_NAME>.lef` in the run's results directory. |
| `make clean_all` | Everything selected by `clean_synth`, `clean_floorplan`, `clean_place`, `clean_cts`, `clean_route`, `clean_finish`, `clean_metadata`, and `clean_abstract`, plus `write_binary_libs*.log` in logs and the run's objects directory. |
| `make nuke` | The `results`, `logs`, `reports`, and `objects` directories in `WORK_HOME`, the files selected by `clean_issues`, and `OBJECTS_DIR/copyright.txt`. |

The step targets apply to the selected platform, design, and `FLOW_VARIANT`.
Their file patterns do not select every file in the run directories.

Set `DESIGN_CONFIG` for `clean_all` and the step targets to select the design to clean.
Without it, they clean the default `nangate45/gcd` design.
`make clean` does nothing except print a hint.
Use `nuke` with care because it removes the results of every design in `WORK_HOME`.
