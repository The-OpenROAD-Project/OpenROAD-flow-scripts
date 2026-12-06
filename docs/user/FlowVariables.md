# Variables for the OpenROAD Flow Scripts

Variables are used in the OpenROAD flow to define various
platform, design and tool specific variables to allow finer control and
user overrides at various flow stages.

These are normally defined in the `config.mk` file located in the platform and design-specific directories, but can also be defined on the command line or via environment variables. For example:

- Command line: `make PLACE_DENSITY=0.5`
- Environment variable: `export PLACE_DENSITY=0.5`

This works provided that `config.mk` has defined it as a default value using the `export PLACE_DENSITY?=0.4` syntax.

The actual value used is determined by the priority rules set by `make`:

1. **Makefile Definitions**: Variables defined in the `Makefile` or included files are used when they are defined using the no-override `=` operator, `export PLACE_DENSITY=0.4` syntax. The priority within the included files is the `DESIGN_CONFIG` file, then `Makefile` definitions and finally platform(PDK) defined variables.
2. **Command Line**: Variables defined on the command line take the highest priority in overriding defaults.
3. **Environment Variables**: Variables exported in the shell environment are used if not overridden by the command line.
4. **Default Values**: Variables defined with the `?=` operator in the `Makefile` are used only if the variable is not already defined elsewhere.

To change the arguments ORFS passes to an OpenROAD command, see
[Command Arguments](./CommandArguments.md).

## Effects of variables

The variables for ORFS are not fully independent and can interact in complex ways. Small changes to a combination of variables can have large consequences, such as on macro placement, which can lead to vastly different quality of results.

Due to the large number of variables, some of which are continuous and require long runtimes, other discrete, it is not feasible to perform an exhaustive end-to-end search for the best combination of variables.

Instead, the following approaches are used to determine reasonable values, up to a point of diminishing returns:

- **Experience**: Leveraging domain expertise to set initial values.
- **AI**: Using machine learning techniques to explore variable combinations.
- **Parameter Sweeps**: Testing a smaller subset of variables to identify optimal ranges.

These values are then set in configuration files and kept under source control alongside the RTL input.

## Types of variables

Variables values are set in ORFS scripts or `config.mk` files and are kept in source control together with configuration files and RTL.

It is an ongoing effort to move variables upwards in the categories below.

| Category           | Definition                                                                 | User Involvement                       | Examples                                | Automation Potential       | Notes                                                                 |
|--------------------|----------------------------------------------------------------------------|----------------------------------------|-----------------------------------------|-----------------------------|-----------------------------------------------------------------------|
| **Trivial**         | Automatically determined by tool with near-optimal results.              | None (unless debugging)                | Buffer sizing, default layers           | **High** – can be hidden     | Best if invisible; surfaced only in debug or verbose mode.           |
| **Easy**            | Requires input, but easy to tune using reports or visuals.               | Moderate – copy/edit from reports      | `PLACE_DENSITY`   | **Medium–High**              | Smooth response curves, intuitive tuning.                            |
| **Complex**           |  Small changes in values may result in large effects. | High – requires multiple runs/sweeps   | `CTS_DISTANCE_BUF`, small changes can have large effects on skew and quality of results. Small changes to independent inputs, such as RTL, can invalidate earlier "good values".  | **Low–Medium**               | Needs scripted sweeps and statistical evaluation.                    |

## Platform

These variables must be defined in the platform specific config file
located in the OpenROAD-flow-scripts directory of
`./flow/platforms/<PLATFORM>/config.mk`

Note: The variable `PLATFORM_DIR` is set by default based on the `PLATFORM`
variable. For OpenROAD Flow Scripts we have the following public platforms:

-   `sky130hd`
-   `sky130hs`
-   `nangate45`
-   `asap7`

## Platform Specific Variables


The table below lists the complete set of variables used in each of the
public platforms supported by the OpenROAD flow.


Note:
-   = indicates default definition assigned by the tool
-   ?= indicates that the variable value may be reassigned with design `config.mk`

## Design Specific Configuration Variables


### Required Variables

Required variables must be defined in the design configuration
file for each design located in the OpenROAD-flow-scripts directory of
`./flow/designs/<PLATFORM>/<DESIGN_NAME>/config.mk`

### Optional Variables

These are optional variables that may be over-ridden/appended with
default value from the platform `config.mk` by defining in the design
configuration file.

# Automatically generated tables from flow/scripts/variables.yaml
## Variables in alphabetic order


| Variable | Description | Default |
| --- | --- | --- |
| <a name="ABC_AREA"></a>ABC_AREA| Strategies for Yosys ABC synthesis: Area/Speed. Default ABC_SPEED.| 0|
| <a name="ABC_DRIVER_CELL"></a>ABC_DRIVER_CELL| Default driver cell used during ABC synthesis.| |
| <a name="ABC_LOAD_IN_FF"></a>ABC_LOAD_IN_FF| During synthesis set_load value used.| |
| <a name="ABC_SCRIPT"></a>ABC_SCRIPT| Replaces the ABC script synthesis runs, so that a design can vendor and change it. Ignored when SYNTH_WRAPPED_OPERATORS or SWAP_ARITH_OPERATORS is set: abc_new then maps each arithmetic operator with its own script.| |
| <a name="ABSTRACT_SOURCE"></a>ABSTRACT_SOURCE| Which .odb file to use to create abstract| 6_final|
| <a name="ADDER_MAP_FILE"></a>ADDER_MAP_FILE| Optional mapping file supplied to Yosys to map adders| |
| <a name="ADDITIONAL_FAST_LIBS"></a>ADDITIONAL_FAST_LIBS| Hardened macro library files for the fast corner, on a platform that keeps one liberty list per corner (see CORNERS). The platform config adds them to its FAST_LIB_FILES, as ihp-sg13g2 does. With BLOCKS, the fast corner timing model of each block is appended.| |
| <a name="ADDITIONAL_FILES"></a>ADDITIONAL_FILES| Additional files to be added to `make issue` archive.| |
| <a name="ADDITIONAL_GDS"></a>ADDITIONAL_GDS| Hardened macro GDS files listed here.| |
| <a name="ADDITIONAL_LEFS"></a>ADDITIONAL_LEFS| Hardened macro LEF view files listed here. The LEF information of the macros is immutable and used throughout all stages. Stored in the .odb file.| |
| <a name="ADDITIONAL_LIBS"></a>ADDITIONAL_LIBS| Hardened macro library files listed here. The library information is immutable and used throughout all stages. Not stored in the .odb file.| |
| <a name="ADDITIONAL_MEMORIES"></a>ADDITIONAL_MEMORIES| Experimental. Space-separated list of user-supplied `.memories` files (the memories.json JSON schema) merged onto the set AUTO_MEMORIES detects — to force-convert a memory the idiomatic gate rejects, or to describe one the scanner cannot find. See docs/user/AutoMemories.md.| |
| <a name="ADDITIONAL_SITES"></a>ADDITIONAL_SITES| Passed as -additional_sites to initialize_floorplan.| |
| <a name="ADDITIONAL_SLOW_LIBS"></a>ADDITIONAL_SLOW_LIBS| Hardened macro library files for the slow corner, on a platform that keeps one liberty list per corner (see CORNERS). The platform config adds them to its SLOW_LIB_FILES, as ihp-sg13g2 does. With BLOCKS, the slow corner timing model of each block is appended.| |
| <a name="ADDITIONAL_TYP_LIBS"></a>ADDITIONAL_TYP_LIBS| Hardened macro library files for the typical corner, on a platform that keeps one liberty list per corner (see CORNERS). The platform config adds them to its TYP_LIB_FILES, as ihp-sg13g2 does. With BLOCKS, the typical corner timing model of each block is appended.| |
| <a name="ASAP7_USE_VT"></a>ASAP7_USE_VT| A space separated list of VT options to use with the ASAP7 standard cell library: RVT, LVT, SLVT.| RVT|
| <a name="AUTO_MEMORIES"></a>AUTO_MEMORIES| Experimental. When set to 1, memories that yosys infers in the RTL (`$mem_v2` cells, module boundary only) are detected pre-synthesis, inventoried in `$(RESULTS_DIR)/memories.json`, and — when idiomatic as an SRAM macro — given generated .lib/.lef views under `$(RESULTS_DIR)/memories/`. Synthesis blackboxes those modules and all later stages read the generated views, so an existing design gets macro-based results without a memory compiler. Supported for the asap7 platform only. See docs/user/AutoMemories.md.| 0|
| <a name="AUTO_MEMORIES_DIR"></a>AUTO_MEMORIES_DIR| Directory every step reads AUTO_MEMORIES' generated views and lists from, synthesis included. Synthesis writes them to its own $(RESULTS_DIR)/memories, the default; with make, leave it there. For a build system that runs a stage of one variant on another variant's synthesis (e.g. bazel-orfs), which sets it for each step it runs, synthesis included, to the memories of the variant that synthesised them. Like AUTO_MEMORIES, not tied to stages: every step that reads the views needs it, the abstract among them.| |
| <a name="AUTO_MEMORIES_MACRO_PLACE"></a>AUTO_MEMORIES_MACRO_PLACE| Experimental. Space-separated list of module names of AUTO_MEMORIES_REGFILES register files to place as macros, blackboxed in synthesis and placed by the macro placer (and, in `mode netlist`, dissolved after macro placement). A register file not listed is inlined: its generated netlist of standard cells replaces the module's body in synthesis, and its cells are placed, sized and buffered with the rest of the design -- the better shape for a small design, where a macro's outline and channels cost more core than the array saves. A name no spec builds stops the build. Requires AUTO_MEMORIES=1.| |
| <a name="AUTO_MEMORIES_REGFILES"></a>AUTO_MEMORIES_REGFILES| Experimental. Space-separated list of register-file spec files, one per RTL module to build as a register file of placed standard cells rather than synthesise to flops. Each spec names its module, words, bits, read and write ports by the RTL's own port names, and the cells. memories/regfile_ram.py checks the spec against the module's ports and has OpenROAD's generate_ram build it as `<module>_ram`, under `$(RESULTS_DIR)/memories/`, with a wrapper in the module's place. A module named in AUTO_MEMORIES_MACRO_PLACE is blackboxed like an AUTO_MEMORIES macro and placed as one; any other is inlined as its generated netlist. A placed spec in `mode netlist` then dissolves into its cells after macro placement: its core FIRM where the macro was placed, in the macro's orientation, its periphery left to placement. Every register file appears in memories.json with kind `regfile`. Requires AUTO_MEMORIES=1.| |
| <a name="BALANCE_ROWS"></a>BALANCE_ROWS (deprecated)| Balance rows during placement. Instead of BALANCE_ROWS=1, write `BALANCE_ROW_USAGE_ARGS = 1`.| 0|
| <a name="BALANCE_ROW_USAGE_ARGS"></a>BALANCE_ROW_USAGE_ARGS| Edits to the arguments the flow passes to `balance_row_usage`, in the grammar of docs/user/CommandArguments.md: `-option value`, `-flag`, `~-option`, `1`/`0`, each optionally scoped `stage:` or `stage.call:`.| |
| <a name="BLOCKS"></a>BLOCKS| Blocks used as hard macros in a hierarchical flow. Do note that you have to specify block-specific inputs file in the directory mentioned by Makefile.| |
| <a name="BUFFER_PORTS_ARGS"></a>BUFFER_PORTS_ARGS| Edits to the arguments the flow passes to `buffer_ports`, in the grammar of docs/user/CommandArguments.md: `-option value`, `-flag`, `~-option`, `1`/`0`, each optionally scoped `stage:` or `stage.call:`.| |
| <a name="CACHED_REPORTS"></a>CACHED_REPORTS| List of pre-existing report files to copy into the reports directory before synthesis. Used when reusing prior synthesis results with SYNTH_NETLIST_FILES.| |
| <a name="CAP_MARGIN"></a>CAP_MARGIN (deprecated)| Specifies a capacitance margin when fixing max capacitance violations. This option allows you to overfix. Instead, write `REPAIR_DESIGN_ARGS = -cap_margin <value>`.| |
| <a name="CDL_FILE"></a>CDL_FILE| CDL master netlist file used as the -masters argument to write_cdl for generating Circuit Description Language output.| |
| <a name="CDL_FILES"></a>CDL_FILES| Insert additional Circuit Description Language (`.cdl`) netlist files.| |
| <a name="CELL_PAD_IN_SITES_DETAIL_PLACEMENT"></a>CELL_PAD_IN_SITES_DETAIL_PLACEMENT| Cell padding on both sides in site widths to ease routability in detail placement.| 0|
| <a name="CELL_PAD_IN_SITES_GLOBAL_PLACEMENT"></a>CELL_PAD_IN_SITES_GLOBAL_PLACEMENT| Cell padding on both sides in site widths to ease routability during global placement.| 0|
| <a name="CLKGATE_MAP_FILE"></a>CLKGATE_MAP_FILE| Optional mapping file supplied to Yosys to map clock gating cells| |
| <a name="CLOCK_TREE_SYNTHESIS_ARGS"></a>CLOCK_TREE_SYNTHESIS_ARGS| Edits to the arguments the flow passes to `clock_tree_synthesis`, in the grammar of docs/user/CommandArguments.md: `-option value`, `-flag`, `~-option`, `1`/`0`, each optionally scoped `stage:` or `stage.call:`.| |
| <a name="CLUSTER_FLOPS"></a>CLUSTER_FLOPS (deprecated)| Enable clustering of flip-flops into multi-bit flip-flops, if the platform PDK includes multi-bit flip-flops Instead of CLUSTER_FLOPS=1, write `CLUSTER_FLOPS_ARGS = 1`.| 0|
| <a name="CLUSTER_FLOPS_ARGS"></a>CLUSTER_FLOPS_ARGS| Edits to the arguments the flow passes to `cluster_flops`, in the grammar of docs/user/CommandArguments.md: `-option value`, `-flag`, `~-option`, `1`/`0`, each optionally scoped `stage:` or `stage.call:`.| |
| <a name="CORE_AREA"></a>CORE_AREA| The core area specified as a list of lower-left and upper-right corners in microns (X1 Y1 X2 Y2).| |
| <a name="CORE_ASPECT_RATIO"></a>CORE_ASPECT_RATIO| The core aspect ratio (height / width). This variable is only used when `CORE_UTILIZATION` is set.| 1.0|
| <a name="CORE_MARGIN"></a>CORE_MARGIN| The margin between the core area and die area, specified in microns. Allowed values are either one value for all margins or a set of four values, one for each margin. The order of the four values are: `{bottom top left right}`. This variable is only used when `CORE_UTILIZATION` is set.| 1.0|
| <a name="CORE_UTILIZATION"></a>CORE_UTILIZATION| The core utilization percentage (0-100).| |
| <a name="CORNER"></a>CORNER| PVT corner library selection. Only available for ASAP7 and GF180 PDKs.| |
| <a name="CORNERS"></a>CORNERS| List of timing corner names for multi-corner analysis (e.g. "slow fast"). When set, liberty files are loaded per corner using uppercase <CORNER>_LIB_FILES environment variables (e.g. corner "slow" reads SLOW_LIB_FILES) and timing models are generated per corner.| |
| <a name="CTS_ARGS"></a>CTS_ARGS (deprecated)| Override `clock_tree_synthesis` arguments. Instead, write `CLOCK_TREE_SYNTHESIS_ARGS, with only what differs from the flow's arguments`.| |
| <a name="CTS_BUF_DISTANCE"></a>CTS_BUF_DISTANCE (deprecated)| Distance (in microns) between buffers. Instead, write `CLOCK_TREE_SYNTHESIS_ARGS = -distance_between_buffers <value>`.| |
| <a name="CTS_BUF_LIST"></a>CTS_BUF_LIST (deprecated)| List of cells used to construct the clock tree. Overrides buffer inference. Instead, write `CLOCK_TREE_SYNTHESIS_ARGS = -buf_list <value>`.| |
| <a name="CTS_CLUSTER_DIAMETER"></a>CTS_CLUSTER_DIAMETER (deprecated)| Maximum diameter (in microns) of sink cluster. Instead, write `CLOCK_TREE_SYNTHESIS_ARGS = -sink_clustering_max_diameter <value>`.| |
| <a name="CTS_CLUSTER_SIZE"></a>CTS_CLUSTER_SIZE (deprecated)| Maximum number of sinks per cluster. Instead, write `CLOCK_TREE_SYNTHESIS_ARGS = -sink_clustering_size <value>`.| |
| <a name="CTS_LIB_NAME"></a>CTS_LIB_NAME (deprecated)| Name of the Liberty library to use in selecting the clock buffers. Instead, write `CLOCK_TREE_SYNTHESIS_ARGS = -library <value>`.| |
| <a name="CTS_USEFUL_SKEW"></a>CTS_USEFUL_SKEW| Enable useful skew during the CTS balancing phase.| 0|
| <a name="DESIGN_NAME"></a>DESIGN_NAME| The name of the top-level module of the design.| |
| <a name="DESIGN_NICKNAME"></a>DESIGN_NICKNAME| DESIGN_NICKNAME just changes the directory name that ORFS outputs to be DESIGN_NICKNAME instead of DESIGN_NAME in case DESIGN_NAME is unwieldy or conflicts with a different design.| |
| <a name="DETAILED_METRICS"></a>DETAILED_METRICS (deprecated)| If set, then calls report_metrics prior to repair operations in the CTS and global route stages Instead of DETAILED_METRICS=1, write `REPORT_METRICS_ARGS = cts:1 grt:1`.| 0|
| <a name="DETAILED_PLACEMENT_ARGS"></a>DETAILED_PLACEMENT_ARGS| Edits to the arguments the flow passes to `detailed_placement`, in the grammar of docs/user/CommandArguments.md: `-option value`, `-flag`, `~-option`, `1`/`0`, each optionally scoped `stage:` or `stage.call:`.| |
| <a name="DETAILED_ROUTE_ARGS"></a>DETAILED_ROUTE_ARGS| Edits to the arguments the flow passes to `detailed_route`, in the grammar of docs/user/CommandArguments.md: `-option value`, `-flag`, `~-option`, `1`/`0`, each optionally scoped `stage:` or `stage.call:`. Until it is removed, a value that is a plain command line, with no `~`, run switch `1` or `0`, or scope, replaces the flow's arguments, as it always has.| |
| <a name="DETAILED_ROUTE_END_ITERATION"></a>DETAILED_ROUTE_END_ITERATION (deprecated)| Maximum number of iterations. Instead, write `DETAILED_ROUTE_ARGS = -droute_end_iter <value>`.| 64|
| <a name="DETAIL_PLACEMENT_ARGS"></a>DETAIL_PLACEMENT_ARGS (deprecated)| Specify arguments to every detailed_placement call: the one in placement and the re-legalizations after clock tree synthesis, after repair in CTS and after the repairs in global route. A legalizer chosen here (-use_diamond_legalizer, -max_displacement) is therefore the one every stage uses. Instead, write `DETAILED_PLACEMENT_ARGS = <value>`.| |
| <a name="DFF_LIB_FILE"></a>DFF_LIB_FILE| Single Liberty file for flip-flop technology mapping (dfflibmap) during synthesis. Takes precedence over DFF_MAP_FILE when set.| |
| <a name="DFF_MAP_FILE"></a>DFF_MAP_FILE| Optional mapping file supplied to Yosys to map D flip-flops| |
| <a name="DIE_AREA"></a>DIE_AREA| The die area specified as a list of lower-left and upper-right corners in microns (X1 Y1 X2 Y2).| |
| <a name="DISABLE_VIA_GEN"></a>DISABLE_VIA_GEN (deprecated)| Passed as -disable_via_gen to detailed_route. Instead of DISABLE_VIA_GEN=1, write `DETAILED_ROUTE_ARGS = -disable_via_gen`.| |
| <a name="DONT_BUFFER_PORTS"></a>DONT_BUFFER_PORTS (deprecated)| Do not buffer input/output ports during floorplanning. Instead of DONT_BUFFER_PORTS=1, write `BUFFER_PORTS_ARGS = 0`.| 0|
| <a name="DONT_USE_CELLS"></a>DONT_USE_CELLS| Dont use cells eases pin access in detailed routing.| |
| <a name="DPO_MAX_DISPLACEMENT"></a>DPO_MAX_DISPLACEMENT (deprecated)| Specifies how far an instance can be moved when optimizing. Instead, write `IMPROVE_PLACEMENT_ARGS = -max_displacement <value>`.| 5 1|
| <a name="EARLY_SIZING_CAP_RATIO"></a>EARLY_SIZING_CAP_RATIO| Ratio between the input pin capacitance and the output pin load during initial gate sizing.| |
| <a name="ENABLE_DPO"></a>ENABLE_DPO (deprecated)| Enable detail placement with improve_placement feature. Instead of ENABLE_DPO=0, write `IMPROVE_PLACEMENT_ARGS = 0`.| 1|
| <a name="ENABLE_PLACE_REPAIR_TIMING"></a>ENABLE_PLACE_REPAIR_TIMING (deprecated)| Run repair_timing during the placement resize stage using placement parasitics. Disabled by default; pre-CTS setup/hold repair is skipped unless this is set to 1. Instead of ENABLE_PLACE_REPAIR_TIMING=1, write `REPAIR_TIMING_ARGS = place:1`.| 0|
| <a name="ENABLE_RESISTANCE_AWARE"></a>ENABLE_RESISTANCE_AWARE (deprecated)| Passed as -resistance_aware to global_route. Instead of ENABLE_RESISTANCE_AWARE=1, write `GLOBAL_ROUTE_ARGS = -resistance_aware`.| |
| <a name="FASTROUTE_TCL"></a>FASTROUTE_TCL| Specifies a Tcl script with commands to run before FastRoute.| |
| <a name="FILL_CELLS"></a>FILL_CELLS| Fill cells are used to fill empty sites. If not set or empty, fill cell insertion is skipped.| |
| <a name="FILL_CONFIG"></a>FILL_CONFIG| JSON rule file for metal fill during chip finishing.| |
| <a name="FLOORPLAN_DEF"></a>FLOORPLAN_DEF| Use the DEF file to initialize floorplan. Mutually exclusive with FOOTPRINT or DIE_AREA/CORE_AREA or CORE_UTILIZATION.| |
| <a name="FLOW_INPUT_VARIANT"></a>FLOW_INPUT_VARIANT| Flow variant a stage reads the previous stage's result from, the .odb and the .sdc beside it. Defaults to FLOW_VARIANT. A variant forked off another sets it to that variant for the first stage it runs, then leaves it at the default: the shared stages run once, and the fork writes only its own results. A stage's later steps read the stage's own results. A stage stops when its input is in both variants. With AUTO_MEMORIES=1, AUTO_MEMORIES_DIR names the memories of the variant that synthesised them, for every stage the fork runs.| |
| <a name="FLOW_VARIANT"></a>FLOW_VARIANT| Flow variant to use, used in the flow variant directory name.| base|
| <a name="FOOTPRINT"></a>FOOTPRINT| Custom footprint definition file for ICeWall-based floorplan initialization. Mutually exclusive with FLOORPLAN_DEF or DIE_AREA/CORE_AREA or CORE_UTILIZATION.| |
| <a name="FOOTPRINT_TCL"></a>FOOTPRINT_TCL| Specifies a Tcl script with custom footprint-related commands for floorplan setup.| |
| <a name="GDS_ALLOW_EMPTY"></a>GDS_ALLOW_EMPTY| Single regular expression of module names of macros that have no .gds file| |
| <a name="GDS_FILES"></a>GDS_FILES| Path to platform GDS files.| |
| <a name="GLOBAL_CONNECT_TCL"></a>GLOBAL_CONNECT_TCL| File path to the add_global_connection rules that connect the supply pins of the instances to the supply nets. Sourced at floorplan right after the netlist is loaded, before any step can mark an instance dont_touch; the rules are kept in the database. The platform's file by default; a design whose PDN_TCL names other supply nets sets its own. PDN_TCL defines the grids.| |
| <a name="GLOBAL_PLACEMENT_ARGS"></a>GLOBAL_PLACEMENT_ARGS| Edits to the arguments the flow passes to `global_placement`, in the grammar of docs/user/CommandArguments.md: `-option value`, `-flag`, `~-option`, `1`/`0`, each optionally scoped `stage:` or `stage.call:`.| |
| <a name="GLOBAL_ROUTE_ARGS"></a>GLOBAL_ROUTE_ARGS| Edits to the arguments the flow passes to `global_route`, in the grammar of docs/user/CommandArguments.md: `-option value`, `-flag`, `~-option`, `1`/`0`, each optionally scoped `stage:` or `stage.call:`. Edits the first global_route; the incremental ones after repair take -allow_congestion from it.| -congestion_report_iter_step 5 -verbose|
| <a name="GLOBAL_ROUTE_CUGR_ADJUSTMENT_SCALE"></a>GLOBAL_ROUTE_CUGR_ADJUSTMENT_SCALE| Multiplies every routing layer's global routing adjustment, from ROUTING_LAYER_ADJUSTMENT or FASTROUTE_TCL, when CUGR is the global router, from 0 (no adjustment) to 1 (unchanged). CUGR charges via demand and follows the design rules more closely than FastRoute, so it may need less capacity held back. The scaled adjustments are saved in the global routing database, so antenna repair after detailed routing uses them too.| 0.5|
| <a name="GLOBAL_ROUTE_USE_CUGR"></a>GLOBAL_ROUTE_USE_CUGR| Passed as -use_cugr to global_route. Uses CUGR as the global routing solver instead of FastRoute. FastRoute is the default; the gt2n, ihp-sg13g2, nangate45, sky130hd and sky130hs platforms use CUGR.| 0|
| <a name="GND_NETS_VOLTAGES"></a>GND_NETS_VOLTAGES| Used for IR Drop calculation.| |
| <a name="GPL_KEEP_OVERFLOW"></a>GPL_KEEP_OVERFLOW| Passed as -keep_resize_below_overflow to global_placement. Only used when GPL_TIMING_DRIVEN is enabled.| |
| <a name="GPL_PLACE_IOS"></a>GPL_PLACE_IOS| Place IO pins together with the cells in global placement (-place_ios).| 0|
| <a name="GPL_RANDOM_SEED"></a>GPL_RANDOM_SEED (deprecated)| Specifies a random seed for global placement.  Useful for perturbation studies. Instead, write `GLOBAL_PLACEMENT_ARGS = -random_seed <value>`.| |
| <a name="GPL_ROUTABILITY_DRIVEN"></a>GPL_ROUTABILITY_DRIVEN (deprecated)| Specifies whether the placer should use routability driven placement. Instead of GPL_ROUTABILITY_DRIVEN=0, write `GLOBAL_PLACEMENT_ARGS = ~-routability_driven`.| 1|
| <a name="GPL_TIMING_DRIVEN"></a>GPL_TIMING_DRIVEN| Specifies whether the placer should use timing driven placement.| 1|
| <a name="GRT_SEED"></a>GRT_SEED| Specifies a random seed for global routing.  Useful for perturbation studies.| |
| <a name="GUI_TIMING"></a>GUI_TIMING| Load timing information when opening GUI. For large designs, this can be quite time consuming. Useful to disable when investigating non-timing aspects like floorplan, placement, routing, etc.| 1|
| <a name="HOLD_SLACK_MARGIN"></a>HOLD_SLACK_MARGIN (deprecated)| Specifies a time margin for the slack when fixing hold violations. This option allows you to overfix or underfix (negative value, terminate retiming before 0 or positive slack). floorplan.tcl uses min of HOLD_SLACK_MARGIN and 0 (default hold slack margin). This avoids overrepair in floorplan for hold by default, but allows skipping hold repair using a negative HOLD_SLACK_MARGIN. Exiting timing repair early is useful in exploration where the .sdc has a fixed clock period at the design's target clock period and where HOLD/SETUP_SLACK_MARGIN is used to avoid overrepair (extremely long running times) when exploring different parameter settings. When an ideal clock is used, that is before CTS, a clock insertion delay of 0 is used in timing paths. This creates a mismatch between macros that have a .lib file from after CTS, when the clock is propagated. To mitigate this, OpenSTA will use subtract the clock insertion delay of macros when calculating timing with ideal clock. Provided that min_clock_tree_path and max_clock_tree_path are in the .lib file, which is the case for macros built with OpenROAD. This is less accurate than if OpenROAD had created a placeholder clock tree for timing estimation purposes prior to CTS. There will inevitably be inaccuracies in the timing calculation prior to CTS. Use a slack margin that is low enough, even negative, to avoid overrepair. Inaccuracies in the timing prior to CTS can also lead to underrepair, but there no obvious and simple way to avoid underrapir in these cases. Overrepair can lead to excessive runtimes in repair or too much buffering being added, which can present itself as congestion of hold cells or buffer cells. Another use of SETUP/HOLD_SLACK_MARGIN is design parameter exploration when trying to find the minimum clock period for a design. The SDC_FILE for a design can be quite complicated and instead of modifying the clock period in the SDC_FILE, which can be non-trivial, the clock period can be fixed at the target frequency and the SETUP/HOLD_SLACK_MARGIN can be swept to find a plausible current minimum clock period. Instead, write `REPAIR_TIMING_ARGS = -hold_margin <value>`.| 0|
| <a name="IMPROVE_PLACEMENT_ARGS"></a>IMPROVE_PLACEMENT_ARGS| Edits to the arguments the flow passes to `improve_placement`, in the grammar of docs/user/CommandArguments.md: `-option value`, `-flag`, `~-option`, `1`/`0`, each optionally scoped `stage:` or `stage.call:`.| |
| <a name="INFER_CLKGATES"></a>INFER_CLKGATES| Enables Yosys clock gate inference. By default, it uses the Liberty cell definitions to determine clock gating cell. The selection can be overridden using the POS_CLKGATE_AND_PORTS and/or NEG_CLKGATE_AND_PORTS variables. Every stage reads it: a platform may make the clock gating cells it inserts usable for OpenROAD through DONT_USE_CELLS, as asap7 does.| 0|
| <a name="INFER_CLKGATES_EXCLUDE"></a>INFER_CLKGATES_EXCLUDE| Space-separated Yosys module name patterns whose flip-flops INFER_CLKGATES leaves ungated, e.g. a module whose enable logic is timing-critical. Only modules that still exist at clock gate inference can be excluded, see SYNTH_HIERARCHICAL and SYNTH_KEEP_MODULES.| |
| <a name="INFER_CLKGATES_MIN_NET_SIZE"></a>INFER_CLKGATES_MIN_NET_SIZE| Minimum number of flip-flops sharing a clock and enable for INFER_CLKGATES to replace their enable with a clock gating cell. Smaller groups keep their enable flip-flops. Unset gates every group.| |
| <a name="IO_CONSTRAINTS"></a>IO_CONSTRAINTS| File path to the IO constraints .tcl file. Also used for manual placement.| |
| <a name="IO_PLACER_H"></a>IO_PLACER_H| A list of metal layers on which the I/O pins are placed horizontally (top and bottom of the die).| |
| <a name="IO_PLACER_V"></a>IO_PLACER_V| A list of metal layers on which the I/O pins are placed vertically (sides of the die).| |
| <a name="IR_DROP_LAYER"></a>IR_DROP_LAYER| Default metal layer to report IR drop.| |
| <a name="KEEP_VARS"></a>KEEP_VARS| Feature toggle to keep intermediate variables during the flow. This is useful for the single-run flow, where all stages of the flow are run in a single OpenROAD instance.| 0|
| <a name="KLAYOUT_DRC_FILE"></a>KLAYOUT_DRC_FILE| The KLayout DRC deck `make drc` runs. A `.py` deck runs with the klayout Python module; a Ruby deck (`.lydrc`) is deprecated and needs the KLayout application. Empty when the platform has no deck.| |
| <a name="KLAYOUT_LVS_FILE"></a>KLAYOUT_LVS_FILE| The KLayout LVS deck `make lvs` runs. A `.py` deck runs with the klayout Python module; a Ruby deck (`.lylvs`) is deprecated and needs the KLayout application. Empty when the platform has no deck.| |
| <a name="KLAYOUT_TECH_FILE"></a>KLAYOUT_TECH_FILE| A mapping from LEF/DEF to GDS using the KLayout tool.| |
| <a name="LATCH_MAP_FILE"></a>LATCH_MAP_FILE| Optional mapping file supplied to Yosys to map latches| |
| <a name="LAYER_PARASITICS_FILE"></a>LAYER_PARASITICS_FILE| Path to per layer parasitics file. Defaults to $(PLATFORM_DIR)/setRC.tcl.| |
| <a name="LEC_AUX_VERILOG_FILES"></a>LEC_AUX_VERILOG_FILES| Additional Verilog files (e.g. blackbox stubs) to include in generated netlists for formal equivalence checks.| |
| <a name="LEC_CHECK"></a>LEC_CHECK| Perform formal equivalence checks between before and after netlists. This checks CTS repair timing and the initial synthesis netlist against the final netlist. If this fails, report an issue to OpenROAD.| $(if $(wildcard $(KEPLER_FORMAL_EXE)),1,0)|
| <a name="LIB_FILES"></a>LIB_FILES| A Liberty file of the standard cell library with PVT characterization, input and output characteristics, timing and power definitions for each cell.| |
| <a name="LIB_MODEL"></a>LIB_MODEL| Selects between NLDM and CCS timing models for the ASAP7 platform. Valid values: NLDM (default), CCS. Used in flow/platforms/asap7/config.mk to pick the LIB_DIR subdirectory and accumulate the corresponding $(CORNER)_$(LIB_MODEL)_LIB_FILES list. With CCS the prima delay calculator is used from the global routing stage on, where the parasitics come from global routing; placement and CTS use the table delay calculator on their estimates.| NLDM|
| <a name="MACRO_PLACEMENT_TCL"></a>MACRO_PLACEMENT_TCL| Specifies the path of a TCL file on how to place macros manually. The user may choose to place just some of the macros in the design. The macro placer will handle the remaining unplaced macros. Note that using the macro placement file generated by the macro placer will not result in the same global placement as actually running the macro placer: the macro placement file does not contain the locations that the macro placer generates for the standard cells, and those locations impact global placement.| |
| <a name="MACRO_ROWS_HALO_X"></a>MACRO_ROWS_HALO_X| Horizontal distance between the edge of the macro and the beginning of the rows created by tapcell. Only available for ASAP7 PDK and GF180/uart-blocks design.| |
| <a name="MACRO_ROWS_HALO_Y"></a>MACRO_ROWS_HALO_Y| Vertical distance between the edge of the macro and the beginning of the rows created by tapcell. Only available for ASAP7 PDK and GF180/uart-blocks design.| |
| <a name="MACRO_WRAPPERS"></a>MACRO_WRAPPERS| The wrapper file that replaces existing macros with their wrapped version.| |
| <a name="MAKE_TRACKS"></a>MAKE_TRACKS| Tcl file that defines add routing tracks to a floorplan.| |
| <a name="MATCH_CELL_FOOTPRINT"></a>MATCH_CELL_FOOTPRINT| Enforce sizing operations to only swap cells that have the same layout boundary.| 0|
| <a name="MAX_PLACE_STEP_COEF"></a>MAX_PLACE_STEP_COEF| Sets the maximum phi coefficient (pcof_max / µ_k Upper Bound) for global placement optimization. This parameter controls the step size upper bound in the RePlAce Nesterov optimization algorithm. Higher values allow more aggressive optimization but may risk divergence. Valid range: 1.00-1.20| 1.05|
| <a name="MAX_REPAIR_ANTENNAS_ITER_DRT"></a>MAX_REPAIR_ANTENNAS_ITER_DRT| Defines the maximum number of iterations post-detailed routing repair antennas will run.| 5|
| <a name="MAX_REPAIR_ANTENNAS_ITER_GRT"></a>MAX_REPAIR_ANTENNAS_ITER_GRT (deprecated)| Defines the maximum number of iterations post global routing repair antennas will run. Instead, write `REPAIR_ANTENNAS_ARGS = grt:-iterations <value>`.| 5|
| <a name="MAX_ROUTING_LAYER"></a>MAX_ROUTING_LAYER| The highest metal layer name to be used in routing.| |
| <a name="MIN_BUF_CELL_AND_PORTS"></a>MIN_BUF_CELL_AND_PORTS| Used to insert a buffer cell to pass through wires. Used in synthesis.| |
| <a name="MIN_CLK_ROUTING_LAYER"></a>MIN_CLK_ROUTING_LAYER| The lowest metal layer name to be used for clock-net routing in global routing. Used in flow/platforms/*/fastroute.tcl as the lower bound of `set_routing_layers -clock`. Typically higher than MIN_ROUTING_LAYER so clock nets prefer the upper, lower-RC layers. No `stages:` list because floorplan.tcl also `source`s the platform fastroute.tcl.| |
| <a name="MIN_PLACE_STEP_COEF"></a>MIN_PLACE_STEP_COEF| Sets the minimum phi coefficient (pcof_min / µ_k Lower Bound) for global placement optimization. This parameter controls the step size lower bound in the RePlAce Nesterov optimization algorithm. Lower values may improve convergence but can increase runtime. Valid range: 0.95-1.05| 0.95|
| <a name="MIN_ROUTING_LAYER"></a>MIN_ROUTING_LAYER| The lowest metal layer name to be used in routing.| |
| <a name="NEG_CLKGATE_AND_PORTS"></a>NEG_CLKGATE_AND_PORTS| Specifies the active low enable clock gating cell and port names when used in conjunction with the INFER_CLKGATES variable. Format is "cell_name enable_port:master_clock:gated_clock"| |
| <a name="NUM_CORES"></a>NUM_CORES| Passed to `openroad -threads $(NUM_CORES)`, defaults to numbers of cores in system as determined by system specific code in Makefile, `nproc` is tried first. OpenROAD does not limit itself to this number of cores across OpenROAD running instances, which can lead to overprovisioning in contexts such as bazel-orfs where there could be many routing, or place jobs running at the same time.| |
| <a name="OPENROAD_HIERARCHICAL"></a>OPENROAD_HIERARCHICAL| Feature toggle to enable to run OpenROAD in hierarchical mode, otherwise considered flat. Will eventually be the default and this option will be retired.| 0|
| <a name="OPT_POST_GRT_WNS"></a>OPT_POST_GRT_WNS| Optimize WNS after global routing by additional repair_timing that uses VT swap and wire rerouting only to minimize placement and routing disturbance| 1|
| <a name="OR_K"></a>OR_K (deprecated)| Passed as -or_k to detailed routing. Instead, write `DETAILED_ROUTE_ARGS = -or_k <value>`.| |
| <a name="OR_SEED"></a>OR_SEED (deprecated)| Passed as -or_seed to detailed routing. Instead, write `DETAILED_ROUTE_ARGS = -or_seed <value>`.| |
| <a name="PDN_TCL"></a>PDN_TCL| File path which has a set of power grid policies used by pdn to be applied to the design, such as layers to use, stripe width and spacing to generate the actual metal straps.| |
| <a name="PLACE_DENSITY"></a>PLACE_DENSITY| The desired average placement density of cells: 1.0 = dense, 0.0 = widely spread. The intended effort is also communicated by this parameter. Use a low value for faster builds and higher value for better quality of results. If a too low value is used, the placer will not be able to place all cells and a recommended minimum placement density can be found in the logs. A too high value can lead to excessive runtimes, even timeouts and subtle failures in the flow after placement, such as in CTS or global routing when timing repair fails. The default is platform specific.| |
| <a name="PLACE_DENSITY_LB_ADDON"></a>PLACE_DENSITY_LB_ADDON| Check the lower boundary of the PLACE_DENSITY and add PLACE_DENSITY_LB_ADDON if it exists.| |
| <a name="PLACE_PINS_ARGS"></a>PLACE_PINS_ARGS| Edits to the arguments the flow passes to `place_pins`, in the grammar of docs/user/CommandArguments.md: `-option value`, `-flag`, `~-option`, `1`/`0`, each optionally scoped `stage:` or `stage.call:`.| |
| <a name="PLACE_SITE"></a>PLACE_SITE| Placement site for core cells defined in the technology LEF file.| |
| <a name="PLATFORM"></a>PLATFORM| Specifies process design kit or technology node to be used.| |
| <a name="PLATFORM_ARGS"></a>PLATFORM_ARGS| A platform's defaults for command arguments, in the grammar of docs/user/CommandArguments.md, each edit starting with the command it is for, as in `rtl_macro_placer:-halo_width 5`. They rank above the flow's own arguments and below a design's <COMMAND>_ARGS.| |
| <a name="PLATFORM_TCL"></a>PLATFORM_TCL| Specifies a Tcl script with commands to run before loading design.| |
| <a name="POST_CTS_TCL"></a>POST_CTS_TCL| Specifies a Tcl script with commands to run after CTS is completed.| |
| <a name="POST_DENSITY_FILL_TCL"></a>POST_DENSITY_FILL_TCL| Specifies a Tcl script with commands to run after density fill.| |
| <a name="POST_DETAIL_PLACE_TCL"></a>POST_DETAIL_PLACE_TCL| Specifies a Tcl script with commands to run after detailed placement.| |
| <a name="POST_DETAIL_ROUTE_TCL"></a>POST_DETAIL_ROUTE_TCL| Specifies a Tcl script with commands to run after detailed route.| |
| <a name="POST_FILLCELL_TCL"></a>POST_FILLCELL_TCL| Specifies a Tcl script with commands to run after fillcell insertion.| |
| <a name="POST_FINAL_REPORT_TCL"></a>POST_FINAL_REPORT_TCL| Specifies a Tcl script with commands to run after final report generation.| |
| <a name="POST_FLOORPLAN_TCL"></a>POST_FLOORPLAN_TCL| Specifies a Tcl script with commands to run after floorplan is completed.| |
| <a name="POST_GLOBAL_PLACE_SKIP_IO_TCL"></a>POST_GLOBAL_PLACE_SKIP_IO_TCL| Specifies a Tcl script with commands to run after global placement (skip IO).| |
| <a name="POST_GLOBAL_PLACE_TCL"></a>POST_GLOBAL_PLACE_TCL| Specifies a Tcl script with commands to run after global placement.| |
| <a name="POST_GLOBAL_ROUTE_TCL"></a>POST_GLOBAL_ROUTE_TCL| Specifies a Tcl script with commands to run after global route.| |
| <a name="POST_IO_PLACEMENT_TCL"></a>POST_IO_PLACEMENT_TCL| Specifies a Tcl script with commands to run after IO placement.| |
| <a name="POST_MACRO_PLACE_TCL"></a>POST_MACRO_PLACE_TCL| Specifies a Tcl script with commands to run after macro placement.| |
| <a name="POST_PDN_TCL"></a>POST_PDN_TCL| Specifies a Tcl script with commands to run after PDN generation.| |
| <a name="POST_RESIZE_TCL"></a>POST_RESIZE_TCL| Specifies a Tcl script with commands to run after resize.| |
| <a name="POST_SYNTH_TCL"></a>POST_SYNTH_TCL| Specifies a Tcl script with commands to run after synthesis ODB generation.| |
| <a name="POST_TAPCELL_TCL"></a>POST_TAPCELL_TCL| Specifies a Tcl script with commands to run after tapcell.| |
| <a name="POS_CLKGATE_AND_PORTS"></a>POS_CLKGATE_AND_PORTS| Specifies the active high enable clock gating cell and port names when used in conjunction with the INFER_CLKGATES variable. Format is "cell_name enable_port:master_clock:gated_clock"| |
| <a name="POWER_FILE_SCOPE"></a>POWER_FILE_SCOPE| The SAIF or VCD scope of the current design. Typically the test bench name and design under the test instance name. Scope levels are separated with '/'.| |
| <a name="PRE_CTS_TCL"></a>PRE_CTS_TCL| Specifies a Tcl script with commands to run before CTS.| |
| <a name="PRE_DENSITY_FILL_TCL"></a>PRE_DENSITY_FILL_TCL| Specifies a Tcl script with commands to run before density fill.| |
| <a name="PRE_DETAIL_PLACE_TCL"></a>PRE_DETAIL_PLACE_TCL| Specifies a Tcl script with commands to run before detailed placement.| |
| <a name="PRE_DETAIL_ROUTE_TCL"></a>PRE_DETAIL_ROUTE_TCL| Specifies a Tcl script with commands to run before detailed route.| |
| <a name="PRE_FILLCELL_TCL"></a>PRE_FILLCELL_TCL| Specifies a Tcl script with commands to run before fillcell insertion.| |
| <a name="PRE_FINAL_REPORT_TCL"></a>PRE_FINAL_REPORT_TCL| Specifies a Tcl script with commands to run before final report generation.| |
| <a name="PRE_FLOORPLAN_TCL"></a>PRE_FLOORPLAN_TCL| Specifies a Tcl script with commands to run before floorplan.| |
| <a name="PRE_GLOBAL_PLACE_SKIP_IO_TCL"></a>PRE_GLOBAL_PLACE_SKIP_IO_TCL| Specifies a Tcl script with commands to run before global placement (skip IO).| |
| <a name="PRE_GLOBAL_PLACE_TCL"></a>PRE_GLOBAL_PLACE_TCL| Specifies a Tcl script with commands to run before global placement.| |
| <a name="PRE_GLOBAL_ROUTE_TCL"></a>PRE_GLOBAL_ROUTE_TCL| Specifies a Tcl script with commands to run before global route.| |
| <a name="PRE_IO_PLACEMENT_TCL"></a>PRE_IO_PLACEMENT_TCL| Specifies a Tcl script with commands to run before IO placement.| |
| <a name="PRE_MACRO_PLACE_TCL"></a>PRE_MACRO_PLACE_TCL| Specifies a Tcl script with commands to run before macro placement.| |
| <a name="PRE_PDN_TCL"></a>PRE_PDN_TCL| Specifies a Tcl script with commands to run before PDN generation.| |
| <a name="PRE_RESIZE_TCL"></a>PRE_RESIZE_TCL| Specifies a Tcl script with commands to run before resize.| |
| <a name="PRE_SYNTH_TCL"></a>PRE_SYNTH_TCL| Specifies a Tcl script with commands to run before synthesis ODB generation.| |
| <a name="PRE_TAPCELL_TCL"></a>PRE_TAPCELL_TCL| Specifies a Tcl script with commands to run before tapcell.| |
| <a name="PROCESS"></a>PROCESS| Technology node or process in use.| |
| <a name="PWR_NETS_VOLTAGES"></a>PWR_NETS_VOLTAGES| Used for IR Drop calculation.| |
| <a name="RCX_RULES"></a>RCX_RULES| RC Extraction rules file path.| |
| <a name="RECOVER_POWER"></a>RECOVER_POWER| Specifies how many percent of paths with positive slacks can be slowed for power savings [0-100].| 0|
| <a name="REMOVE_CELLS_FOR_LEC"></a>REMOVE_CELLS_FOR_LEC| String patterns directly passed to write_verilog -remove_cells <> for lec checks.| |
| <a name="REPAIR_ANTENNAS_ARGS"></a>REPAIR_ANTENNAS_ARGS| Edits to the arguments the flow passes to `repair_antennas`, in the grammar of docs/user/CommandArguments.md: `-option value`, `-flag`, `~-option`, `1`/`0`, each optionally scoped `stage:` or `stage.call:`.| |
| <a name="REPAIR_DESIGN_ARGS"></a>REPAIR_DESIGN_ARGS| Edits to the arguments the flow passes to `repair_design`, in the grammar of docs/user/CommandArguments.md: `-option value`, `-flag`, `~-option`, `1`/`0`, each optionally scoped `stage:` or `stage.call:`.| |
| <a name="REPAIR_PDN_VIA_LAYER"></a>REPAIR_PDN_VIA_LAYER (deprecated)| Remove power grid vias which generate DRC violations after detailed routing. Instead, write `DETAILED_ROUTE_ARGS = -repair_pdn_vias <value>`.| |
| <a name="REPAIR_TIE_FANOUT_ARGS"></a>REPAIR_TIE_FANOUT_ARGS| Edits to the arguments the flow passes to `repair_tie_fanout`, in the grammar of docs/user/CommandArguments.md: `-option value`, `-flag`, `~-option`, `1`/`0`, each optionally scoped `stage:` or `stage.call:`.| |
| <a name="REPAIR_TIMING_ARGS"></a>REPAIR_TIMING_ARGS| Edits to the arguments the flow passes to `repair_timing`, in the grammar of docs/user/CommandArguments.md: `-option value`, `-flag`, `~-option`, `1`/`0`, each optionally scoped `stage:` or `stage.call:`.| |
| <a name="REPORT_CLOCK_SKEW"></a>REPORT_CLOCK_SKEW| Report clock skew as part of reporting metrics, starting at CTS, before which there is no clock skew. This metric can be quite time-consuming, so it can be useful to disable.| 1|
| <a name="REPORT_ENDPOINT_SLACK"></a>REPORT_ENDPOINT_SLACK| If set to 1, write the setup and hold slack of every timing endpoint at the end of every flow step (e.g. 3_3_place_gp) to $REPORTS_DIR/<step>_endpoint_slack.json. These snapshots can be compared across steps with flow/util/endpointSlack.py. See docs/contrib/EndpointSlackTracking.md.| 0|
| <a name="REPORT_METRICS_ARGS"></a>REPORT_METRICS_ARGS| Edits to the arguments the flow passes to `report_metrics`, in the grammar of docs/user/CommandArguments.md: `-option value`, `-flag`, `~-option`, `1`/`0`, each optionally scoped `stage:` or `stage.call:`.| |
| <a name="ROUTING_LAYER_ADJUSTMENT"></a>ROUTING_LAYER_ADJUSTMENT| Adjusts routing layer capacities to manage congestion and improve detailed routing. High values ease detailed routing but risk excessive detours and long global routing times, while low values reduce global routing failure but can complicate detailed routing. The global routing running time normally reduces dramatically (entirely design specific, but going from hours to minutes has been observed) when the value is low (such as 0.10). Sometimes, global routing will succeed with lower values and fail with higher values. Exploring results with different values can help shed light on the problem. Start with a too low value, such as 0.10, and bisect to value that works by doing multiple global routing runs. As a last resort, `make global_route_issue` and using the tools/OpenROAD/etc/whittle.py can be useful to debug global routing errors. If there is something specific that is impossible to route, such as a clock line over a macro, global routing will terminate with DRC errors routes that could have been routed were it not for the specific impossible routes. whittle.py should weed out the possible routes and leave a minimal failing case that pinpoints the problem.| 0.5|
| <a name="RTLMP_AREA_WT"></a>RTLMP_AREA_WT (deprecated)| Weight for the area of the current floorplan. Instead, write `RTL_MACRO_PLACER_ARGS = -area_weight <value>`.| 0.1|
| <a name="RTLMP_ARGS"></a>RTLMP_ARGS (deprecated)| Overrides all other RTL macro placer arguments. Instead, write `RTL_MACRO_PLACER_ARGS, with only what differs from the flow's arguments`.| |
| <a name="RTLMP_BOUNDARY_WT"></a>RTLMP_BOUNDARY_WT (deprecated)| Weight for the boundary or how far the hard macro clusters are from boundaries. Instead, write `RTL_MACRO_PLACER_ARGS = -boundary_weight <value>`.| 50.0|
| <a name="RTLMP_FENCE_LX"></a>RTLMP_FENCE_LX (deprecated)| Defines the lower left X coordinate for the global fence bounding box in microns. Instead, write `RTL_MACRO_PLACER_ARGS = -fence_lx <value>`.| 0.0|
| <a name="RTLMP_FENCE_LY"></a>RTLMP_FENCE_LY (deprecated)| Defines the lower left Y coordinate for the global fence bounding box in microns. Instead, write `RTL_MACRO_PLACER_ARGS = -fence_ly <value>`.| 0.0|
| <a name="RTLMP_FENCE_UX"></a>RTLMP_FENCE_UX (deprecated)| Defines the upper right X coordinate for the global fence bounding box in microns. Instead, write `RTL_MACRO_PLACER_ARGS = -fence_ux <value>`.| 0.0|
| <a name="RTLMP_FENCE_UY"></a>RTLMP_FENCE_UY (deprecated)| Defines the upper right Y coordinate for the global fence bounding box in microns. Instead, write `RTL_MACRO_PLACER_ARGS = -fence_uy <value>`.| 0.0|
| <a name="RTLMP_KEEP_CLUSTERING"></a>RTLMP_KEEP_CLUSTERING (deprecated)| Set to 1 to store the RTL macro placer's clustering hierarchy in the ODB as nested dbGroups. Instead of RTLMP_KEEP_CLUSTERING=1, write `RTL_MACRO_PLACER_ARGS = -keep_clustering_data`.| 0|
| <a name="RTLMP_MAX_INST"></a>RTLMP_MAX_INST (deprecated)| Maximum number of standard cells in a cluster. If unset, rtl_macro_placer will calculate a value based on the design attributes. Instead, write `RTL_MACRO_PLACER_ARGS = -max_num_inst <value>`.| |
| <a name="RTLMP_MAX_LEVEL"></a>RTLMP_MAX_LEVEL (deprecated)| Maximum depth of the physical hierarchy tree. Instead, write `RTL_MACRO_PLACER_ARGS = -max_num_level <value>`.| 2|
| <a name="RTLMP_MAX_MACRO"></a>RTLMP_MAX_MACRO (deprecated)| Maximum number of macros in a cluster. If unset, rtl_macro_placer will calculate a value based on the design attributes. Instead, write `RTL_MACRO_PLACER_ARGS = -max_num_macro <value>`.| |
| <a name="RTLMP_MIN_AR"></a>RTLMP_MIN_AR (deprecated)| Specifies the minimum aspect ratio (height/width). Instead, write `RTL_MACRO_PLACER_ARGS = -min_ar <value>`.| 0.33|
| <a name="RTLMP_MIN_CHANNEL_SIZE"></a>RTLMP_MIN_CHANNEL_SIZE (deprecated)| Minimum channel width and height between macros (microns), given as one value for both, or two values "width height". Instead, write `RTL_MACRO_PLACER_ARGS = -min_channel_size <value>`.| |
| <a name="RTLMP_MIN_INST"></a>RTLMP_MIN_INST (deprecated)| Minimum number of standard cells in a cluster. If unset, rtl_macro_placer will calculate a value based on the design attributes. Instead, write `RTL_MACRO_PLACER_ARGS = -min_num_inst <value>`.| |
| <a name="RTLMP_MIN_MACRO"></a>RTLMP_MIN_MACRO (deprecated)| Minimum number of macros in a cluster. If unset, rtl_macro_placer will calculate a value based on the design attributes. Instead, write `RTL_MACRO_PLACER_ARGS = -min_num_macro <value>`.| |
| <a name="RTLMP_NOTCH_WT"></a>RTLMP_NOTCH_WT (deprecated)| Weight for the notch, or the existence of dead space that cannot be used for placement and routing. Instead, write `RTL_MACRO_PLACER_ARGS = -notch_weight <value>`.| 50.0|
| <a name="RTLMP_OUTLINE_WT"></a>RTLMP_OUTLINE_WT (deprecated)| Weight for violating the fixed outline constraint, meaning that all clusters should be placed within the shape of their parent cluster. Instead, write `RTL_MACRO_PLACER_ARGS = -outline_weight <value>`.| 100.0|
| <a name="RTLMP_PIN_AWARE_CHANNELS"></a>RTLMP_PIN_AWARE_CHANNELS (deprecated)| Set to 1 to trim macro channels based on the pin locations of macros, instead of using full channels. Requires RTLMP_MIN_CHANNEL_SIZE to also be set. Defaults to 1 whenever RTLMP_MIN_CHANNEL_SIZE is set and this variable is not explicitly set to 0. Instead of RTLMP_PIN_AWARE_CHANNELS=0, write `RTL_MACRO_PLACER_ARGS = ~-pin_aware_channels`.| 1|
| <a name="RTLMP_RPT_DIR"></a>RTLMP_RPT_DIR (deprecated)| Path to the directory where reports are saved. Instead, write `RTL_MACRO_PLACER_ARGS = -report_directory <value>`.| $(OBJECTS_DIR)/rtlmp|
| <a name="RTLMP_WIRELENGTH_WT"></a>RTLMP_WIRELENGTH_WT (deprecated)| Weight for half-perimiter wirelength. Instead, write `RTL_MACRO_PLACER_ARGS = -wirelength_weight <value>`.| 100.0|
| <a name="RTL_MACRO_PLACER_ARGS"></a>RTL_MACRO_PLACER_ARGS| Edits to the arguments the flow passes to `rtl_macro_placer`, in the grammar of docs/user/CommandArguments.md: `-option value`, `-flag`, `~-option`, `1`/`0`, each optionally scoped `stage:` or `stage.call:`.| |
| <a name="RUN_LOG_NAME_STEM"></a>RUN_LOG_NAME_STEM| Stem of the log file name, the log file will be named `$(LOG_DIR)/$(RUN_LOG_NAME_STEM).log`.| run|
| <a name="RUN_SCRIPT"></a>RUN_SCRIPT| Path to script to run from `make run`, python or tcl script detected by .py or .tcl extension.| |
| <a name="SAIF_FILE"></a>SAIF_FILE| Specifies the Switching Activity Interchange Format (SAIF) file containing pin activities and duty cycles for use in power calculation.| |
| <a name="SC_LEF"></a>SC_LEF| Path to technology standard cell LEF file.| |
| <a name="SDC_FILE"></a>SDC_FILE| The path to design constraint (SDC) file.| |
| <a name="SEAL_GDS"></a>SEAL_GDS| Seal macro to place around the design.| |
| <a name="SEC_CHECK"></a>SEC_CHECK| Perform a sequential equivalence check between the initial synthesis netlist and final netlist with the Kepler Formal PDR engine. If this fails, report an issue to OpenROAD.| 0|
| <a name="SETUP_MOVE_SEQUENCE"></a>SETUP_MOVE_SEQUENCE (deprecated)| Passed as -sequence to repair_timing. This should be a string of move keywords separated by commas. Instead, write `REPAIR_TIMING_ARGS = -sequence <value>`.| |
| <a name="SETUP_REPAIR_PHASES"></a>SETUP_REPAIR_PHASES (deprecated)| Passed as -phases to repair_timing. This should be a string of setup repair phase names separated by spaces. Set to PARALLEL_EVAL to repair setup timing with the experimental parallel evaluation policy. When unset, repair_timing runs its default phases. Instead, write `REPAIR_TIMING_ARGS = -phases <value>`.| |
| <a name="SETUP_SLACK_MARGIN"></a>SETUP_SLACK_MARGIN (deprecated)| Specifies a time margin for the slack when fixing setup violations. This option allows you to overfix or underfix(negative value, terminate retiming before 0 or positive slack). See HOLD_SLACK_MARGIN for more details. Instead, write `REPAIR_TIMING_ARGS = -setup_margin <value>`.| 0|
| <a name="SIG_MAP_FILE"></a>SIG_MAP_FILE| Signal map file for ICeWall-based floorplan initialization: the signal each pad of the FOOTPRINT file connects to.| |
| <a name="SKIP_ANTENNA_REPAIR"></a>SKIP_ANTENNA_REPAIR (deprecated)| Skips antenna repair entirely. Instead of SKIP_ANTENNA_REPAIR=1, write `REPAIR_ANTENNAS_ARGS = grt:0`.| 0|
| <a name="SKIP_ANTENNA_REPAIR_POST_DRT"></a>SKIP_ANTENNA_REPAIR_POST_DRT (deprecated)| Skips antenna repair post-detailed routing. Instead of SKIP_ANTENNA_REPAIR_POST_DRT=1, write `REPAIR_ANTENNAS_ARGS = route:0`.| 0|
| <a name="SKIP_BUFFER_REMOVAL"></a>SKIP_BUFFER_REMOVAL (deprecated)| Passed as -skip_buffer_removal to repair_timing. Do not remove buffers as a transform to fix timing violations (default: allow buffer removal). Instead of SKIP_BUFFER_REMOVAL=1, write `REPAIR_TIMING_ARGS = -skip_buffer_removal`.| |
| <a name="SKIP_CRIT_VT_SWAP"></a>SKIP_CRIT_VT_SWAP (deprecated)| Do not perform VT swap on critical cells to improve QoR (default: do critical VT swap). This is an additional VT swap on critical cells that remain near the end of setup fixing. If SKIP_VT_SWAP is set to 1, this also disables critical cell VT swap. Instead of SKIP_CRIT_VT_SWAP=1, write `REPAIR_TIMING_ARGS = -skip_crit_vt_swap`.| |
| <a name="SKIP_CTS_REPAIR_TIMING"></a>SKIP_CTS_REPAIR_TIMING (deprecated)| Skipping CTS repair, which can take a long time, can be useful in architectural exploration or when getting CI up and running. Instead of SKIP_CTS_REPAIR_TIMING=1, write `REPAIR_TIMING_ARGS = cts:0`.| 0|
| <a name="SKIP_DETAILED_ROUTE"></a>SKIP_DETAILED_ROUTE| Skips detailed route.| 0|
| <a name="SKIP_FLOORPLAN_REPAIR_TIMING"></a>SKIP_FLOORPLAN_REPAIR_TIMING (deprecated)| Skipping floorplan repair which sometimes does too much optimization too early. Instead of SKIP_FLOORPLAN_REPAIR_TIMING=1, write `REPAIR_TIMING_ARGS = floorplan:0`.| 0|
| <a name="SKIP_GATE_CLONING"></a>SKIP_GATE_CLONING (deprecated)| Do not use gate cloning transform to fix timing violations (default: use gate cloning). Instead of SKIP_GATE_CLONING=1, write `REPAIR_TIMING_ARGS = -skip_gate_cloning`.| |
| <a name="SKIP_INCREMENTAL_REPAIR"></a>SKIP_INCREMENTAL_REPAIR| Skip incremental repair in global route.| 0|
| <a name="SKIP_LAST_GASP"></a>SKIP_LAST_GASP (deprecated)| Do not use last gasp optimization to fix timing violations (default: use gate last gasp). Instead of SKIP_LAST_GASP=1, write `REPAIR_TIMING_ARGS = -skip_last_gasp`.| |
| <a name="SKIP_PIN_SWAP"></a>SKIP_PIN_SWAP (deprecated)| Do not use pin swapping as a transform to fix timing violations (default: use pin swapping). Instead of SKIP_PIN_SWAP=1, write `REPAIR_TIMING_ARGS = -skip_pin_swap`.| |
| <a name="SKIP_REPAIR_TIE_FANOUT"></a>SKIP_REPAIR_TIE_FANOUT (deprecated)| Skip repair_tie_fanout at floorplan step. Instead of SKIP_REPAIR_TIE_FANOUT=1, write `REPAIR_TIE_FANOUT_ARGS = 0`.| 0|
| <a name="SKIP_REPORT_METRICS"></a>SKIP_REPORT_METRICS (deprecated)| If set to 1, then metrics, report_metrics does nothing. Useful to speed up builds. Instead of SKIP_REPORT_METRICS=1, write `REPORT_METRICS_ARGS = 0`.| 0|
| <a name="SKIP_VT_SWAP"></a>SKIP_VT_SWAP (deprecated)| Do not perform VT swap to improve QoR (default: do VT swap). Instead of SKIP_VT_SWAP=1, write `REPAIR_TIMING_ARGS = -skip_vt_swap`.| |
| <a name="SLEW_MARGIN"></a>SLEW_MARGIN (deprecated)| Specifies a slew margin when fixing max slew violations. This option allows you to overfix. Instead, write `REPAIR_DESIGN_ARGS = -slew_margin <value>`.| |
| <a name="SWAP_ARITH_OPERATORS"></a>SWAP_ARITH_OPERATORS| Improve timing QoR by swapping ALU and MULT arithmetic operators.| 0|
| <a name="SYNTH_ARGS"></a>SYNTH_ARGS| Optional synthesis variables for yosys.| |
| <a name="SYNTH_BLACKBOXES"></a>SYNTH_BLACKBOXES| List of cells treated as a black box by Yosys. With Bazel, this can be used to run synthesis in parallel for the large modules of the design. Non-existant modules are ignored silently, useful when listing modules statically, even if modules come and go dynamically.| |
| <a name="SYNTH_BLACKBOXES_FILE"></a>SYNTH_BLACKBOXES_FILE| Path to a file with more modules to treat as black boxes, one name per line, added to SYNTH_BLACKBOXES. For a parallel synthesis whose list is too long for one environment variable: Linux caps one at 128 KiB.| |
| <a name="SYNTH_CANONICALIZE_TCL"></a>SYNTH_CANONICALIZE_TCL| Specifies a Tcl script with commands to run as part of the synth canonicalize step.| |
| <a name="SYNTH_CHECKPOINT"></a>SYNTH_CHECKPOINT| Path to a Yosys RTLIL checkpoint to read in place of the default canonicalization checkpoint at the start of synth.tcl. Intended for parallel synthesis flows that reuse a checkpoint taken after coarse synthesis and `keep_hierarchy` have already been decided, so each partition skips that common prefix. Leave unset for the normal flow.| |
| <a name="SYNTH_GUT"></a>SYNTH_GUT| Load design and remove all internal logic before doing synthesis. This is useful when creating a mock .lef abstract that has a smaller area than the amount of logic would allow. bazel-orfs uses this to mock SRAMs, for instance.| 0|
| <a name="SYNTH_HDL_FRONTEND"></a>SYNTH_HDL_FRONTEND| Select an alternative language frontend to ingest the design. Available option is "slang". If the variable is empty, design is read with the Yosys read_verilog command.| |
| <a name="SYNTH_HIERARCHICAL"></a>SYNTH_HIERARCHICAL| Enable to Synthesis hierarchically, otherwise considered flat synthesis.| 0|
| <a name="SYNTH_HIER_SEPARATOR"></a>SYNTH_HIER_SEPARATOR| Separator used for the synthesis flatten stage.| .|
| <a name="SYNTH_INSBUF"></a>SYNTH_INSBUF| Insert input buffers on top-level input ports during synthesis. Useful to disable when doing parallel synthesis and concatenating netlists later as we're generating netlists of submodules.| 1|
| <a name="SYNTH_KEEP_MOCKED_MEMORIES"></a>SYNTH_KEEP_MOCKED_MEMORIES| When `SYNTH_MOCK_LARGE_MEMORIES=1`, setting this to 1, will keep mocked memories (not flattening them). This preserves some of the access logic complexity and avoids optimizations outside of the mocked memory.| 1|
| <a name="SYNTH_KEEP_MODULES"></a>SYNTH_KEEP_MODULES| Mark modules to keep from getting removed in flattening. When the whole design is synthesized, a name that matches no module of the design stops synthesis. In a partition of a parallel synthesis (SYNTH_CHECKPOINT set) a kept module of another partition is not in the partition's checkpoint, and its name is skipped.| |
| <a name="SYNTH_MEMORY_MAX_BITS"></a>SYNTH_MEMORY_MAX_BITS| Maximum number of bits for memory synthesis. Ideally, real RAM or realistic fakeram should be used for RAMs much larger than 1024 bits. To temporarily ignore the RAM concerns and investigate other aspects of the design, consider setting `SYNTH_MOCK_LARGE_MEMORIES=1`, or adjusting `SYNTH_MEMORY_MAX_BITS`. ROMs, inferred memories with no write port, are not counted: a ROM holds constants that synthesis maps to logic like any other, and it goes through the normal flow. The limit is there so that a read/write memory, which belongs in a macro (`AUTO_MEMORIES`, fakeram) or a mock, does not go undetected into flip-flops; raising it to admit a large ROM would let read/write memories of that size through too.| 4096|
| <a name="SYNTH_MINIMUM_KEEP_SIZE"></a>SYNTH_MINIMUM_KEEP_SIZE| For hierarchical synthesis, we keep modules of larger area than given by this variable and flatten smaller modules. The area unit used is the size of a basic nand2 gate from the platform's standard cell library. The default value is platform specific.| 0|
| <a name="SYNTH_MOCK_LARGE_MEMORIES"></a>SYNTH_MOCK_LARGE_MEMORIES| Reduce Yosys inferred memories larger than SYNTH_MEMORY_MAX_BITS to 1 row. Yosys will generally infer memories from behavioral Verilog code, whether the memories are in standalone modules or instantiated within some larger module. fakeram and empty Verilog memories(blackboxes) of memories will not be inferred memories by Yosys and are therefore not affected by this variable. This is useful and convenient to separate the concern of instantiating and placing memories from investigating other issues with a design, though it comes at the expense of the increased accuracy that using realistic fakemem would provide. Memories with a single 1 row will of course have unrealistically good timing and area characteristics, but timing will still correctly terminate in a register. Large port memories, typically register files, will still have the retain a lot of the port logic that can be useful to investigate issues. This can be especially useful during development of designs where the behavioral model comes first and suitable memories are matched up when the design RTL is stable. A typical use case would be Chisel which will generate a behavioral model for a memories with the required clocks, ports, etc. in addition to a computer readable file with the specification of the memories that is used to [automatically](https://chipyard.readthedocs.io/en/stable/Tools/Barstools.html/) match up suitable memory macros later in the flow. During an architectural screening study, a large range of memory configurations can be investigated quickly with this option, without getting bogged down in the concern of how to realize the memories in silicon for emphemral RTL configurations that exist only long enough to run through the ORFS flow to create a table of some characteristics of a design configuration.| 0|
| <a name="SYNTH_NETLIST_FILES"></a>SYNTH_NETLIST_FILES| Skips synthesis and uses the supplied netlist files. If the netlist files contains duplicate modules, which can happen when using hierarchical synthesis on indvidual netlist files and combining here, subsequent modules are silently ignored and only the first module is used.| |
| <a name="SYNTH_OPERATIONS_ARGS"></a>SYNTH_OPERATIONS_ARGS| Extra arguments appended to the Yosys synth command operations list. When set, replaces the default Kogge-Stone adder extra-map.| |
| <a name="SYNTH_OPT_HIER"></a>SYNTH_OPT_HIER| Optimize constants across hierarchical boundaries.| 0|
| <a name="SYNTH_REPEATABLE_BUILD"></a>SYNTH_REPEATABLE_BUILD| License to prune anything that makes builds less repeatable, typically used with Bazel to ensure that builds are bit-for-bit identical so that caching works optimally. Removes debug information that encodes paths, timestamps, etc.| 0|
| <a name="SYNTH_RETIME_MODULES"></a>SYNTH_RETIME_MODULES| *This is an experimental option and may cause adverse effects.* *No effort has been made to check if the retimed RTL is logically equivalent to the non-retimed RTL.* List of modules to apply automatic retiming to. These modules must not get dissolved and as such they should either be the top module or be included in SYNTH_KEEP_MODULES. Each entry is a glob over the modules left after flattening, and an entry that matches none of them is an error. The slang frontend names a kept module `Name$<path>`, which `Name*` matches. The main use case is to quickly identify if performance can be improved by manually retiming the input RTL. Retiming will treat module ports like register endpoints/startpoints. The objective function of retiming isn't informed by SDC, even the clock period is ignored. As such, retiming will optimize for best delay at potentially high register number cost. Automatic retiming can produce suboptimal results as its timing model is crude and it doesn't find the optimal distribution of registers on long pipelines. See OR discussion  # 8080.| |
| <a name="SYNTH_SKIP_KEEP"></a>SYNTH_SKIP_KEEP| Only meaningful together with SYNTH_CHECKPOINT. When set, signals that the supplied checkpoint is still canonical RTLIL (coarse synth and `keep_hierarchy` have not been run yet), so synth.tcl runs the full coarse+fine synthesis flattened. When unset and SYNTH_CHECKPOINT is used, synth.tcl assumes the checkpoint already has coarse synth + `keep_hierarchy` done and resumes from `coarse:fine`.| 0|
| <a name="SYNTH_SLANG_ARGS"></a>SYNTH_SLANG_ARGS| Additional arguments passed to the slang frontend during synthesis.| |
| <a name="SYNTH_USE_SYN"></a>SYNTH_USE_SYN| If set to 1, run synthesis using the "syn" tool built into OpenROAD (the synth_syn.tcl flow) instead of the default Yosys-based flow. Defaults to 0 (Yosys flow).| 0|
| <a name="SYNTH_VERILOG_SURGERY"></a>SYNTH_VERILOG_SURGERY| RTL surgery as a step of the flow: a script that copies VERILOG_FILES and edits the copies before synthesis reads them, so vendored RTL stays byte-identical to upstream and the OpenROAD- and PDK-specific changes live in one script next to the design's config.mk. Typical surgery gives a memory or register file a module of its own that AUTO_MEMORIES can convert, maps a clock gate onto the platform's, rewrites a pragma for the frontend, or removes a simulation construct. A new upstream version is then a plain copy: the surgery reapplies, or stops where upstream moved. Best on generated or regular RTL (firtool, sv2v, netlists); a text edit cannot see the meaning of include files, macros, packages or `bind`. As the RTL is read (canonicalization, memory extraction, and the SYNTH_USE_SYN frontend), it runs with SYNTH_VERILOG_SURGERY_ARGS, then `--out-dir $(OBJECTS_DIR)/surgery --` and the VERILOG_FILES (by PYTHON_EXE when it ends in .py), and writes one copy per source under the same file name; synthesis reads the copies. Input file names must be unique. Diff a copy against its original to see exactly what the surgery changed. The script should fail when it does not recognise its input; a failing script, or a copy it did not write, stops synthesis.| |
| <a name="SYNTH_VERILOG_SURGERY_ARGS"></a>SYNTH_VERILOG_SURGERY_ARGS| Arguments to SYNTH_VERILOG_SURGERY, before the ones the flow adds.| |
| <a name="SYNTH_WRAPPED_ADDERS"></a>SYNTH_WRAPPED_ADDERS| Specify the adder modules that can be used for synthesis, separated by commas. The default adder module is determined by the first element of this variable.| |
| <a name="SYNTH_WRAPPED_MULTIPLIERS"></a>SYNTH_WRAPPED_MULTIPLIERS| Specify the multiplier modules that can be used for synthesis, separated by commas. The default multiplier module is determined by the first element of this variable.| |
| <a name="SYNTH_WRAPPED_OPERATORS"></a>SYNTH_WRAPPED_OPERATORS| Synthesize multiple architectural options for each arithmetic operator in the design. These options are available for switching among in later stages of the flow.| 0|
| <a name="TAPCELL_TCL"></a>TAPCELL_TCL| Path to Endcap and Welltie cells file.| |
| <a name="TAP_CELL_NAME"></a>TAP_CELL_NAME| Name of the cell to use in tap cell insertion.| |
| <a name="TECH_LEF"></a>TECH_LEF| A technology LEF file of the PDK that includes all relevant information regarding metal layers, vias, and spacing requirements.| |
| <a name="TIEHI_CELL_AND_PORT"></a>TIEHI_CELL_AND_PORT| Tie high cells used in Yosys synthesis to replace a logical 1 in the Netlist.| |
| <a name="TIELO_CELL_AND_PORT"></a>TIELO_CELL_AND_PORT| Tie low cells used in Yosys synthesis to replace a logical 0 in the Netlist.| |
| <a name="TIE_SEPARATION"></a>TIE_SEPARATION (deprecated)| Distance separating tie high/low instances from the load. Instead, write `REPAIR_TIE_FANOUT_ARGS = -separation <value>`.| 0|
| <a name="TNS_END_PERCENT"></a>TNS_END_PERCENT (deprecated)| Default TNS_END_PERCENT value for post CTS timing repair. Try fixing all violating endpoints by default (reduce to 5% for runtime). Specifies how many percent of violating paths to fix [0-100]. Worst path will always be fixed. Instead, write `REPAIR_TIMING_ARGS = -repair_tns <value>`.| 100|
| <a name="UNSET_ABC9_BOX_CELLS"></a>UNSET_ABC9_BOX_CELLS| List of cells to unset the abc9_box attribute on| |
| <a name="USE_FILL"></a>USE_FILL| Whether to perform metal density filling.| 0|
| <a name="VCD_FILE"></a>VCD_FILE| Specifies the Value Change Dump (VCD) file containing pin activities and duty cycles for use in power calculation.| |
| <a name="VERILOG_DEFINES"></a>VERILOG_DEFINES| Preprocessor defines passed to the language frontend. Example: `-D HPDCACHE_ASSERT_OFF`| |
| <a name="VERILOG_FILES"></a>VERILOG_FILES| The path to the design Verilog/SystemVerilog files providing a description of modules.| |
| <a name="VERILOG_INCLUDE_DIRS"></a>VERILOG_INCLUDE_DIRS| Specifies the include directories for the Verilog input files.| |
| <a name="VERILOG_TOP_PARAMS"></a>VERILOG_TOP_PARAMS| Apply toplevel params (if exist). Passed in as a list of key value pairs in tcl syntax; separated by spaces: PARAM1 VALUE1 PARAM2 VALUE2| |
| <a name="VIA_IN_PIN_MAX_LAYER"></a>VIA_IN_PIN_MAX_LAYER| Passed as -via_in_pin_top_layer to pin_access and detailed_route.| |
| <a name="VIA_IN_PIN_MIN_LAYER"></a>VIA_IN_PIN_MIN_LAYER| Passed as -via_in_pin_bottom_layer to pin_access and detailed_route.| |
| <a name="WIRE_LOAD_MODEL"></a>WIRE_LOAD_MODEL| Name of a Liberty wire_load group applied with set_wire_load_model whenever open.tcl reads timing. OpenSTA applies a wire-load model only to nets without parasitics, so it gives wire delay to timing read before placement and leaves placed and routed timing unaffected. An unknown name is an error. Empty, the default, applies none. A platform whose libraries define no wire_load group can supply one in a Liberty file listed in ADDITIONAL_LIBS.| |
| <a name="WRITE_ODB_AND_SDC_EACH_STAGE"></a>WRITE_ODB_AND_SDC_EACH_STAGE| Save out .sdc and .odb file after each stage, useful to disable when using a single OpenROAD instance to run all stages of the flow.| 1|
| <a name="WRITE_ON_FAILURE"></a>WRITE_ON_FAILURE| If set to 1, a step that fails writes the design as it was at the failure to $RESULTS_DIR/<step>-failed.odb and .sdc, then fails with the original error. `make web_<step>-failed.odb` opens it, e.g. `make web_3_3_place_gp-failed.odb`. Set to 0 where writing a large design on failure costs too much time or disk.| 1|
| <a name="YOSYS_FLAGS"></a>YOSYS_FLAGS| Flags to pass to yosys.| -v 3|
## synth variables

- [ABC_AREA](#ABC_AREA)
- [ABC_DRIVER_CELL](#ABC_DRIVER_CELL)
- [ABC_LOAD_IN_FF](#ABC_LOAD_IN_FF)
- [ABC_SCRIPT](#ABC_SCRIPT)
- [ADDER_MAP_FILE](#ADDER_MAP_FILE)
- [ADDITIONAL_MEMORIES](#ADDITIONAL_MEMORIES)
- [AUTO_MEMORIES_MACRO_PLACE](#AUTO_MEMORIES_MACRO_PLACE)
- [AUTO_MEMORIES_REGFILES](#AUTO_MEMORIES_REGFILES)
- [BLOCKS](#BLOCKS)
- [CACHED_REPORTS](#CACHED_REPORTS)
- [CLKGATE_MAP_FILE](#CLKGATE_MAP_FILE)
- [DFF_LIB_FILE](#DFF_LIB_FILE)
- [DFF_MAP_FILE](#DFF_MAP_FILE)
- [INFER_CLKGATES_EXCLUDE](#INFER_CLKGATES_EXCLUDE)
- [INFER_CLKGATES_MIN_NET_SIZE](#INFER_CLKGATES_MIN_NET_SIZE)
- [LATCH_MAP_FILE](#LATCH_MAP_FILE)
- [LEC_AUX_VERILOG_FILES](#LEC_AUX_VERILOG_FILES)
- [LEC_CHECK](#LEC_CHECK)
- [MIN_BUF_CELL_AND_PORTS](#MIN_BUF_CELL_AND_PORTS)
- [NEG_CLKGATE_AND_PORTS](#NEG_CLKGATE_AND_PORTS)
- [POST_SYNTH_TCL](#POST_SYNTH_TCL)
- [POS_CLKGATE_AND_PORTS](#POS_CLKGATE_AND_PORTS)
- [PRE_SYNTH_TCL](#PRE_SYNTH_TCL)
- [REPORT_ENDPOINT_SLACK](#REPORT_ENDPOINT_SLACK)
- [REPORT_METRICS_ARGS](#REPORT_METRICS_ARGS)
- [SDC_FILE](#SDC_FILE)
- [SEC_CHECK](#SEC_CHECK)
- [SKIP_REPORT_METRICS](#SKIP_REPORT_METRICS)
- [SYNTH_ARGS](#SYNTH_ARGS)
- [SYNTH_BLACKBOXES](#SYNTH_BLACKBOXES)
- [SYNTH_BLACKBOXES_FILE](#SYNTH_BLACKBOXES_FILE)
- [SYNTH_CANONICALIZE_TCL](#SYNTH_CANONICALIZE_TCL)
- [SYNTH_CHECKPOINT](#SYNTH_CHECKPOINT)
- [SYNTH_GUT](#SYNTH_GUT)
- [SYNTH_HDL_FRONTEND](#SYNTH_HDL_FRONTEND)
- [SYNTH_HIERARCHICAL](#SYNTH_HIERARCHICAL)
- [SYNTH_HIER_SEPARATOR](#SYNTH_HIER_SEPARATOR)
- [SYNTH_INSBUF](#SYNTH_INSBUF)
- [SYNTH_KEEP_MOCKED_MEMORIES](#SYNTH_KEEP_MOCKED_MEMORIES)
- [SYNTH_KEEP_MODULES](#SYNTH_KEEP_MODULES)
- [SYNTH_MEMORY_MAX_BITS](#SYNTH_MEMORY_MAX_BITS)
- [SYNTH_MINIMUM_KEEP_SIZE](#SYNTH_MINIMUM_KEEP_SIZE)
- [SYNTH_MOCK_LARGE_MEMORIES](#SYNTH_MOCK_LARGE_MEMORIES)
- [SYNTH_NETLIST_FILES](#SYNTH_NETLIST_FILES)
- [SYNTH_OPERATIONS_ARGS](#SYNTH_OPERATIONS_ARGS)
- [SYNTH_OPT_HIER](#SYNTH_OPT_HIER)
- [SYNTH_REPEATABLE_BUILD](#SYNTH_REPEATABLE_BUILD)
- [SYNTH_RETIME_MODULES](#SYNTH_RETIME_MODULES)
- [SYNTH_SKIP_KEEP](#SYNTH_SKIP_KEEP)
- [SYNTH_SLANG_ARGS](#SYNTH_SLANG_ARGS)
- [SYNTH_USE_SYN](#SYNTH_USE_SYN)
- [SYNTH_VERILOG_SURGERY](#SYNTH_VERILOG_SURGERY)
- [SYNTH_VERILOG_SURGERY_ARGS](#SYNTH_VERILOG_SURGERY_ARGS)
- [SYNTH_WRAPPED_ADDERS](#SYNTH_WRAPPED_ADDERS)
- [SYNTH_WRAPPED_MULTIPLIERS](#SYNTH_WRAPPED_MULTIPLIERS)
- [TIEHI_CELL_AND_PORT](#TIEHI_CELL_AND_PORT)
- [TIELO_CELL_AND_PORT](#TIELO_CELL_AND_PORT)
- [UNSET_ABC9_BOX_CELLS](#UNSET_ABC9_BOX_CELLS)
- [VERILOG_DEFINES](#VERILOG_DEFINES)
- [VERILOG_FILES](#VERILOG_FILES)
- [VERILOG_INCLUDE_DIRS](#VERILOG_INCLUDE_DIRS)
- [VERILOG_TOP_PARAMS](#VERILOG_TOP_PARAMS)
- [YOSYS_FLAGS](#YOSYS_FLAGS)

## floorplan variables

- [ADDITIONAL_SITES](#ADDITIONAL_SITES)
- [CELL_PAD_IN_SITES_DETAIL_PLACEMENT](#CELL_PAD_IN_SITES_DETAIL_PLACEMENT)
- [CELL_PAD_IN_SITES_GLOBAL_PLACEMENT](#CELL_PAD_IN_SITES_GLOBAL_PLACEMENT)
- [CORE_AREA](#CORE_AREA)
- [CORE_ASPECT_RATIO](#CORE_ASPECT_RATIO)
- [CORE_MARGIN](#CORE_MARGIN)
- [CORE_UTILIZATION](#CORE_UTILIZATION)
- [DIE_AREA](#DIE_AREA)
- [FLOORPLAN_DEF](#FLOORPLAN_DEF)
- [FLOW_INPUT_VARIANT](#FLOW_INPUT_VARIANT)
- [FOOTPRINT](#FOOTPRINT)
- [FOOTPRINT_TCL](#FOOTPRINT_TCL)
- [GLOBAL_CONNECT_TCL](#GLOBAL_CONNECT_TCL)
- [HOLD_SLACK_MARGIN](#HOLD_SLACK_MARGIN)
- [IO_CONSTRAINTS](#IO_CONSTRAINTS)
- [MACRO_PLACEMENT_TCL](#MACRO_PLACEMENT_TCL)
- [MACRO_ROWS_HALO_X](#MACRO_ROWS_HALO_X)
- [MACRO_ROWS_HALO_Y](#MACRO_ROWS_HALO_Y)
- [MACRO_WRAPPERS](#MACRO_WRAPPERS)
- [MAKE_TRACKS](#MAKE_TRACKS)
- [MATCH_CELL_FOOTPRINT](#MATCH_CELL_FOOTPRINT)
- [MAX_ROUTING_LAYER](#MAX_ROUTING_LAYER)
- [MIN_ROUTING_LAYER](#MIN_ROUTING_LAYER)
- [PDN_TCL](#PDN_TCL)
- [PLACE_DENSITY](#PLACE_DENSITY)
- [PLACE_DENSITY_LB_ADDON](#PLACE_DENSITY_LB_ADDON)
- [PLACE_SITE](#PLACE_SITE)
- [POST_FLOORPLAN_TCL](#POST_FLOORPLAN_TCL)
- [POST_MACRO_PLACE_TCL](#POST_MACRO_PLACE_TCL)
- [POST_PDN_TCL](#POST_PDN_TCL)
- [POST_TAPCELL_TCL](#POST_TAPCELL_TCL)
- [PRE_FLOORPLAN_TCL](#PRE_FLOORPLAN_TCL)
- [PRE_MACRO_PLACE_TCL](#PRE_MACRO_PLACE_TCL)
- [PRE_PDN_TCL](#PRE_PDN_TCL)
- [PRE_TAPCELL_TCL](#PRE_TAPCELL_TCL)
- [REPAIR_TIE_FANOUT_ARGS](#REPAIR_TIE_FANOUT_ARGS)
- [REPAIR_TIMING_ARGS](#REPAIR_TIMING_ARGS)
- [REPORT_ENDPOINT_SLACK](#REPORT_ENDPOINT_SLACK)
- [REPORT_METRICS_ARGS](#REPORT_METRICS_ARGS)
- [ROUTING_LAYER_ADJUSTMENT](#ROUTING_LAYER_ADJUSTMENT)
- [RTLMP_AREA_WT](#RTLMP_AREA_WT)
- [RTLMP_ARGS](#RTLMP_ARGS)
- [RTLMP_BOUNDARY_WT](#RTLMP_BOUNDARY_WT)
- [RTLMP_FENCE_LX](#RTLMP_FENCE_LX)
- [RTLMP_FENCE_LY](#RTLMP_FENCE_LY)
- [RTLMP_FENCE_UX](#RTLMP_FENCE_UX)
- [RTLMP_FENCE_UY](#RTLMP_FENCE_UY)
- [RTLMP_KEEP_CLUSTERING](#RTLMP_KEEP_CLUSTERING)
- [RTLMP_MAX_INST](#RTLMP_MAX_INST)
- [RTLMP_MAX_LEVEL](#RTLMP_MAX_LEVEL)
- [RTLMP_MAX_MACRO](#RTLMP_MAX_MACRO)
- [RTLMP_MIN_AR](#RTLMP_MIN_AR)
- [RTLMP_MIN_CHANNEL_SIZE](#RTLMP_MIN_CHANNEL_SIZE)
- [RTLMP_MIN_INST](#RTLMP_MIN_INST)
- [RTLMP_MIN_MACRO](#RTLMP_MIN_MACRO)
- [RTLMP_NOTCH_WT](#RTLMP_NOTCH_WT)
- [RTLMP_OUTLINE_WT](#RTLMP_OUTLINE_WT)
- [RTLMP_PIN_AWARE_CHANNELS](#RTLMP_PIN_AWARE_CHANNELS)
- [RTLMP_RPT_DIR](#RTLMP_RPT_DIR)
- [RTLMP_WIRELENGTH_WT](#RTLMP_WIRELENGTH_WT)
- [RTL_MACRO_PLACER_ARGS](#RTL_MACRO_PLACER_ARGS)
- [SETUP_MOVE_SEQUENCE](#SETUP_MOVE_SEQUENCE)
- [SETUP_REPAIR_PHASES](#SETUP_REPAIR_PHASES)
- [SETUP_SLACK_MARGIN](#SETUP_SLACK_MARGIN)
- [SIG_MAP_FILE](#SIG_MAP_FILE)
- [SKIP_BUFFER_REMOVAL](#SKIP_BUFFER_REMOVAL)
- [SKIP_CRIT_VT_SWAP](#SKIP_CRIT_VT_SWAP)
- [SKIP_FLOORPLAN_REPAIR_TIMING](#SKIP_FLOORPLAN_REPAIR_TIMING)
- [SKIP_GATE_CLONING](#SKIP_GATE_CLONING)
- [SKIP_LAST_GASP](#SKIP_LAST_GASP)
- [SKIP_PIN_SWAP](#SKIP_PIN_SWAP)
- [SKIP_REPAIR_TIE_FANOUT](#SKIP_REPAIR_TIE_FANOUT)
- [SKIP_REPORT_METRICS](#SKIP_REPORT_METRICS)
- [SKIP_VT_SWAP](#SKIP_VT_SWAP)
- [TAPCELL_TCL](#TAPCELL_TCL)
- [TIEHI_CELL_AND_PORT](#TIEHI_CELL_AND_PORT)
- [TIELO_CELL_AND_PORT](#TIELO_CELL_AND_PORT)
- [TIE_SEPARATION](#TIE_SEPARATION)
- [TNS_END_PERCENT](#TNS_END_PERCENT)

## place variables

- [BALANCE_ROWS](#BALANCE_ROWS)
- [BALANCE_ROW_USAGE_ARGS](#BALANCE_ROW_USAGE_ARGS)
- [BUFFER_PORTS_ARGS](#BUFFER_PORTS_ARGS)
- [CELL_PAD_IN_SITES_DETAIL_PLACEMENT](#CELL_PAD_IN_SITES_DETAIL_PLACEMENT)
- [CELL_PAD_IN_SITES_GLOBAL_PLACEMENT](#CELL_PAD_IN_SITES_GLOBAL_PLACEMENT)
- [CLUSTER_FLOPS](#CLUSTER_FLOPS)
- [CLUSTER_FLOPS_ARGS](#CLUSTER_FLOPS_ARGS)
- [DETAILED_PLACEMENT_ARGS](#DETAILED_PLACEMENT_ARGS)
- [DETAIL_PLACEMENT_ARGS](#DETAIL_PLACEMENT_ARGS)
- [DONT_BUFFER_PORTS](#DONT_BUFFER_PORTS)
- [DPO_MAX_DISPLACEMENT](#DPO_MAX_DISPLACEMENT)
- [EARLY_SIZING_CAP_RATIO](#EARLY_SIZING_CAP_RATIO)
- [ENABLE_DPO](#ENABLE_DPO)
- [ENABLE_PLACE_REPAIR_TIMING](#ENABLE_PLACE_REPAIR_TIMING)
- [FLOORPLAN_DEF](#FLOORPLAN_DEF)
- [FLOW_INPUT_VARIANT](#FLOW_INPUT_VARIANT)
- [GLOBAL_PLACEMENT_ARGS](#GLOBAL_PLACEMENT_ARGS)
- [GPL_KEEP_OVERFLOW](#GPL_KEEP_OVERFLOW)
- [GPL_PLACE_IOS](#GPL_PLACE_IOS)
- [GPL_RANDOM_SEED](#GPL_RANDOM_SEED)
- [GPL_ROUTABILITY_DRIVEN](#GPL_ROUTABILITY_DRIVEN)
- [GPL_TIMING_DRIVEN](#GPL_TIMING_DRIVEN)
- [IMPROVE_PLACEMENT_ARGS](#IMPROVE_PLACEMENT_ARGS)
- [IO_PLACER_H](#IO_PLACER_H)
- [IO_PLACER_V](#IO_PLACER_V)
- [MATCH_CELL_FOOTPRINT](#MATCH_CELL_FOOTPRINT)
- [MAX_PLACE_STEP_COEF](#MAX_PLACE_STEP_COEF)
- [MAX_ROUTING_LAYER](#MAX_ROUTING_LAYER)
- [MIN_PLACE_STEP_COEF](#MIN_PLACE_STEP_COEF)
- [MIN_ROUTING_LAYER](#MIN_ROUTING_LAYER)
- [PLACE_DENSITY](#PLACE_DENSITY)
- [PLACE_DENSITY_LB_ADDON](#PLACE_DENSITY_LB_ADDON)
- [PLACE_PINS_ARGS](#PLACE_PINS_ARGS)
- [POST_DETAIL_PLACE_TCL](#POST_DETAIL_PLACE_TCL)
- [POST_GLOBAL_PLACE_SKIP_IO_TCL](#POST_GLOBAL_PLACE_SKIP_IO_TCL)
- [POST_GLOBAL_PLACE_TCL](#POST_GLOBAL_PLACE_TCL)
- [POST_IO_PLACEMENT_TCL](#POST_IO_PLACEMENT_TCL)
- [POST_RESIZE_TCL](#POST_RESIZE_TCL)
- [PRE_DETAIL_PLACE_TCL](#PRE_DETAIL_PLACE_TCL)
- [PRE_GLOBAL_PLACE_SKIP_IO_TCL](#PRE_GLOBAL_PLACE_SKIP_IO_TCL)
- [PRE_GLOBAL_PLACE_TCL](#PRE_GLOBAL_PLACE_TCL)
- [PRE_IO_PLACEMENT_TCL](#PRE_IO_PLACEMENT_TCL)
- [PRE_RESIZE_TCL](#PRE_RESIZE_TCL)
- [REPAIR_DESIGN_ARGS](#REPAIR_DESIGN_ARGS)
- [REPAIR_TIMING_ARGS](#REPAIR_TIMING_ARGS)
- [REPORT_ENDPOINT_SLACK](#REPORT_ENDPOINT_SLACK)
- [REPORT_METRICS_ARGS](#REPORT_METRICS_ARGS)
- [ROUTING_LAYER_ADJUSTMENT](#ROUTING_LAYER_ADJUSTMENT)
- [SETUP_REPAIR_PHASES](#SETUP_REPAIR_PHASES)
- [SKIP_REPORT_METRICS](#SKIP_REPORT_METRICS)
- [TNS_END_PERCENT](#TNS_END_PERCENT)

## cts variables

- [CELL_PAD_IN_SITES_DETAIL_PLACEMENT](#CELL_PAD_IN_SITES_DETAIL_PLACEMENT)
- [CLOCK_TREE_SYNTHESIS_ARGS](#CLOCK_TREE_SYNTHESIS_ARGS)
- [CTS_ARGS](#CTS_ARGS)
- [CTS_BUF_DISTANCE](#CTS_BUF_DISTANCE)
- [CTS_BUF_LIST](#CTS_BUF_LIST)
- [CTS_CLUSTER_DIAMETER](#CTS_CLUSTER_DIAMETER)
- [CTS_CLUSTER_SIZE](#CTS_CLUSTER_SIZE)
- [CTS_LIB_NAME](#CTS_LIB_NAME)
- [CTS_USEFUL_SKEW](#CTS_USEFUL_SKEW)
- [DETAILED_METRICS](#DETAILED_METRICS)
- [DETAILED_PLACEMENT_ARGS](#DETAILED_PLACEMENT_ARGS)
- [DETAIL_PLACEMENT_ARGS](#DETAIL_PLACEMENT_ARGS)
- [FLOW_INPUT_VARIANT](#FLOW_INPUT_VARIANT)
- [HOLD_SLACK_MARGIN](#HOLD_SLACK_MARGIN)
- [LEC_AUX_VERILOG_FILES](#LEC_AUX_VERILOG_FILES)
- [LEC_CHECK](#LEC_CHECK)
- [MATCH_CELL_FOOTPRINT](#MATCH_CELL_FOOTPRINT)
- [POST_CTS_TCL](#POST_CTS_TCL)
- [PRE_CTS_TCL](#PRE_CTS_TCL)
- [REPAIR_TIMING_ARGS](#REPAIR_TIMING_ARGS)
- [REPORT_CLOCK_SKEW](#REPORT_CLOCK_SKEW)
- [REPORT_ENDPOINT_SLACK](#REPORT_ENDPOINT_SLACK)
- [REPORT_METRICS_ARGS](#REPORT_METRICS_ARGS)
- [SETUP_MOVE_SEQUENCE](#SETUP_MOVE_SEQUENCE)
- [SETUP_REPAIR_PHASES](#SETUP_REPAIR_PHASES)
- [SETUP_SLACK_MARGIN](#SETUP_SLACK_MARGIN)
- [SKIP_BUFFER_REMOVAL](#SKIP_BUFFER_REMOVAL)
- [SKIP_CRIT_VT_SWAP](#SKIP_CRIT_VT_SWAP)
- [SKIP_CTS_REPAIR_TIMING](#SKIP_CTS_REPAIR_TIMING)
- [SKIP_GATE_CLONING](#SKIP_GATE_CLONING)
- [SKIP_LAST_GASP](#SKIP_LAST_GASP)
- [SKIP_PIN_SWAP](#SKIP_PIN_SWAP)
- [SKIP_REPORT_METRICS](#SKIP_REPORT_METRICS)
- [SKIP_VT_SWAP](#SKIP_VT_SWAP)
- [TNS_END_PERCENT](#TNS_END_PERCENT)

## grt variables

- [CELL_PAD_IN_SITES_DETAIL_PLACEMENT](#CELL_PAD_IN_SITES_DETAIL_PLACEMENT)
- [DETAILED_METRICS](#DETAILED_METRICS)
- [DETAILED_PLACEMENT_ARGS](#DETAILED_PLACEMENT_ARGS)
- [DETAIL_PLACEMENT_ARGS](#DETAIL_PLACEMENT_ARGS)
- [ENABLE_RESISTANCE_AWARE](#ENABLE_RESISTANCE_AWARE)
- [FLOW_INPUT_VARIANT](#FLOW_INPUT_VARIANT)
- [GLOBAL_ROUTE_ARGS](#GLOBAL_ROUTE_ARGS)
- [GLOBAL_ROUTE_CUGR_ADJUSTMENT_SCALE](#GLOBAL_ROUTE_CUGR_ADJUSTMENT_SCALE)
- [GLOBAL_ROUTE_USE_CUGR](#GLOBAL_ROUTE_USE_CUGR)
- [GRT_SEED](#GRT_SEED)
- [HOLD_SLACK_MARGIN](#HOLD_SLACK_MARGIN)
- [MAX_REPAIR_ANTENNAS_ITER_GRT](#MAX_REPAIR_ANTENNAS_ITER_GRT)
- [MAX_ROUTING_LAYER](#MAX_ROUTING_LAYER)
- [MIN_ROUTING_LAYER](#MIN_ROUTING_LAYER)
- [OPT_POST_GRT_WNS](#OPT_POST_GRT_WNS)
- [POST_GLOBAL_ROUTE_TCL](#POST_GLOBAL_ROUTE_TCL)
- [PRE_GLOBAL_ROUTE_TCL](#PRE_GLOBAL_ROUTE_TCL)
- [REPAIR_ANTENNAS_ARGS](#REPAIR_ANTENNAS_ARGS)
- [REPAIR_DESIGN_ARGS](#REPAIR_DESIGN_ARGS)
- [REPAIR_TIMING_ARGS](#REPAIR_TIMING_ARGS)
- [REPORT_CLOCK_SKEW](#REPORT_CLOCK_SKEW)
- [REPORT_ENDPOINT_SLACK](#REPORT_ENDPOINT_SLACK)
- [REPORT_METRICS_ARGS](#REPORT_METRICS_ARGS)
- [ROUTING_LAYER_ADJUSTMENT](#ROUTING_LAYER_ADJUSTMENT)
- [SETUP_MOVE_SEQUENCE](#SETUP_MOVE_SEQUENCE)
- [SETUP_REPAIR_PHASES](#SETUP_REPAIR_PHASES)
- [SETUP_SLACK_MARGIN](#SETUP_SLACK_MARGIN)
- [SKIP_ANTENNA_REPAIR](#SKIP_ANTENNA_REPAIR)
- [SKIP_BUFFER_REMOVAL](#SKIP_BUFFER_REMOVAL)
- [SKIP_CRIT_VT_SWAP](#SKIP_CRIT_VT_SWAP)
- [SKIP_GATE_CLONING](#SKIP_GATE_CLONING)
- [SKIP_INCREMENTAL_REPAIR](#SKIP_INCREMENTAL_REPAIR)
- [SKIP_LAST_GASP](#SKIP_LAST_GASP)
- [SKIP_PIN_SWAP](#SKIP_PIN_SWAP)
- [SKIP_REPORT_METRICS](#SKIP_REPORT_METRICS)
- [SKIP_VT_SWAP](#SKIP_VT_SWAP)
- [TNS_END_PERCENT](#TNS_END_PERCENT)
- [VIA_IN_PIN_MAX_LAYER](#VIA_IN_PIN_MAX_LAYER)
- [VIA_IN_PIN_MIN_LAYER](#VIA_IN_PIN_MIN_LAYER)

## route variables

- [DETAILED_ROUTE_ARGS](#DETAILED_ROUTE_ARGS)
- [DETAILED_ROUTE_END_ITERATION](#DETAILED_ROUTE_END_ITERATION)
- [DISABLE_VIA_GEN](#DISABLE_VIA_GEN)
- [FILL_CELLS](#FILL_CELLS)
- [FLOW_INPUT_VARIANT](#FLOW_INPUT_VARIANT)
- [MATCH_CELL_FOOTPRINT](#MATCH_CELL_FOOTPRINT)
- [MAX_REPAIR_ANTENNAS_ITER_DRT](#MAX_REPAIR_ANTENNAS_ITER_DRT)
- [MAX_ROUTING_LAYER](#MAX_ROUTING_LAYER)
- [MIN_ROUTING_LAYER](#MIN_ROUTING_LAYER)
- [OR_K](#OR_K)
- [OR_SEED](#OR_SEED)
- [POST_DETAIL_ROUTE_TCL](#POST_DETAIL_ROUTE_TCL)
- [POST_FILLCELL_TCL](#POST_FILLCELL_TCL)
- [PRE_DETAIL_ROUTE_TCL](#PRE_DETAIL_ROUTE_TCL)
- [PRE_FILLCELL_TCL](#PRE_FILLCELL_TCL)
- [REPAIR_ANTENNAS_ARGS](#REPAIR_ANTENNAS_ARGS)
- [REPORT_CLOCK_SKEW](#REPORT_CLOCK_SKEW)
- [REPORT_ENDPOINT_SLACK](#REPORT_ENDPOINT_SLACK)
- [REPORT_METRICS_ARGS](#REPORT_METRICS_ARGS)
- [ROUTING_LAYER_ADJUSTMENT](#ROUTING_LAYER_ADJUSTMENT)
- [SKIP_ANTENNA_REPAIR_POST_DRT](#SKIP_ANTENNA_REPAIR_POST_DRT)
- [SKIP_DETAILED_ROUTE](#SKIP_DETAILED_ROUTE)
- [SKIP_REPORT_METRICS](#SKIP_REPORT_METRICS)
- [VIA_IN_PIN_MAX_LAYER](#VIA_IN_PIN_MAX_LAYER)
- [VIA_IN_PIN_MIN_LAYER](#VIA_IN_PIN_MIN_LAYER)

## final variables

- [ADDITIONAL_GDS](#ADDITIONAL_GDS)
- [CDL_FILE](#CDL_FILE)
- [FLOW_INPUT_VARIANT](#FLOW_INPUT_VARIANT)
- [GDS_ALLOW_EMPTY](#GDS_ALLOW_EMPTY)
- [GND_NETS_VOLTAGES](#GND_NETS_VOLTAGES)
- [KLAYOUT_DRC_FILE](#KLAYOUT_DRC_FILE)
- [KLAYOUT_LVS_FILE](#KLAYOUT_LVS_FILE)
- [LEC_AUX_VERILOG_FILES](#LEC_AUX_VERILOG_FILES)
- [LEC_CHECK](#LEC_CHECK)
- [MAX_ROUTING_LAYER](#MAX_ROUTING_LAYER)
- [MIN_ROUTING_LAYER](#MIN_ROUTING_LAYER)
- [POST_DENSITY_FILL_TCL](#POST_DENSITY_FILL_TCL)
- [POST_FINAL_REPORT_TCL](#POST_FINAL_REPORT_TCL)
- [PRE_DENSITY_FILL_TCL](#PRE_DENSITY_FILL_TCL)
- [PRE_FINAL_REPORT_TCL](#PRE_FINAL_REPORT_TCL)
- [PWR_NETS_VOLTAGES](#PWR_NETS_VOLTAGES)
- [REPORT_CLOCK_SKEW](#REPORT_CLOCK_SKEW)
- [REPORT_ENDPOINT_SLACK](#REPORT_ENDPOINT_SLACK)
- [REPORT_METRICS_ARGS](#REPORT_METRICS_ARGS)
- [ROUTING_LAYER_ADJUSTMENT](#ROUTING_LAYER_ADJUSTMENT)
- [SEC_CHECK](#SEC_CHECK)
- [SKIP_DETAILED_ROUTE](#SKIP_DETAILED_ROUTE)
- [SKIP_REPORT_METRICS](#SKIP_REPORT_METRICS)

## All stages variables

- [ASAP7_USE_VT](#ASAP7_USE_VT)
- [CORNERS](#CORNERS)
- [INFER_CLKGATES](#INFER_CLKGATES)
- [KEEP_VARS](#KEEP_VARS)
- [NUM_CORES](#NUM_CORES)
- [OPENROAD_HIERARCHICAL](#OPENROAD_HIERARCHICAL)
- [PLATFORM_ARGS](#PLATFORM_ARGS)
- [SWAP_ARITH_OPERATORS](#SWAP_ARITH_OPERATORS)
- [SYNTH_WRAPPED_OPERATORS](#SYNTH_WRAPPED_OPERATORS)
- [WRITE_ODB_AND_SDC_EACH_STAGE](#WRITE_ODB_AND_SDC_EACH_STAGE)
- [WRITE_ON_FAILURE](#WRITE_ON_FAILURE)

## generate_abstract variables

- [ABSTRACT_SOURCE](#ABSTRACT_SOURCE)
- [SKIP_DETAILED_ROUTE](#SKIP_DETAILED_ROUTE)

## Uncategorized variables

- [ADDITIONAL_FAST_LIBS](#ADDITIONAL_FAST_LIBS)
- [ADDITIONAL_FILES](#ADDITIONAL_FILES)
- [ADDITIONAL_LEFS](#ADDITIONAL_LEFS)
- [ADDITIONAL_LIBS](#ADDITIONAL_LIBS)
- [ADDITIONAL_SLOW_LIBS](#ADDITIONAL_SLOW_LIBS)
- [ADDITIONAL_TYP_LIBS](#ADDITIONAL_TYP_LIBS)
- [AUTO_MEMORIES](#AUTO_MEMORIES)
- [AUTO_MEMORIES_DIR](#AUTO_MEMORIES_DIR)
- [CAP_MARGIN](#CAP_MARGIN)
- [CDL_FILES](#CDL_FILES)
- [CORNER](#CORNER)
- [DESIGN_NAME](#DESIGN_NAME)
- [DESIGN_NICKNAME](#DESIGN_NICKNAME)
- [DONT_USE_CELLS](#DONT_USE_CELLS)
- [FASTROUTE_TCL](#FASTROUTE_TCL)
- [FILL_CONFIG](#FILL_CONFIG)
- [FLOW_VARIANT](#FLOW_VARIANT)
- [GDS_FILES](#GDS_FILES)
- [GUI_TIMING](#GUI_TIMING)
- [IR_DROP_LAYER](#IR_DROP_LAYER)
- [KLAYOUT_TECH_FILE](#KLAYOUT_TECH_FILE)
- [LAYER_PARASITICS_FILE](#LAYER_PARASITICS_FILE)
- [LIB_FILES](#LIB_FILES)
- [LIB_MODEL](#LIB_MODEL)
- [MIN_CLK_ROUTING_LAYER](#MIN_CLK_ROUTING_LAYER)
- [PLATFORM](#PLATFORM)
- [PLATFORM_TCL](#PLATFORM_TCL)
- [POWER_FILE_SCOPE](#POWER_FILE_SCOPE)
- [PROCESS](#PROCESS)
- [RCX_RULES](#RCX_RULES)
- [RECOVER_POWER](#RECOVER_POWER)
- [REMOVE_CELLS_FOR_LEC](#REMOVE_CELLS_FOR_LEC)
- [REPAIR_PDN_VIA_LAYER](#REPAIR_PDN_VIA_LAYER)
- [RUN_LOG_NAME_STEM](#RUN_LOG_NAME_STEM)
- [RUN_SCRIPT](#RUN_SCRIPT)
- [SAIF_FILE](#SAIF_FILE)
- [SC_LEF](#SC_LEF)
- [SEAL_GDS](#SEAL_GDS)
- [SLEW_MARGIN](#SLEW_MARGIN)
- [TAP_CELL_NAME](#TAP_CELL_NAME)
- [TECH_LEF](#TECH_LEF)
- [USE_FILL](#USE_FILL)
- [VCD_FILE](#VCD_FILE)
- [WIRE_LOAD_MODEL](#WIRE_LOAD_MODEL)

