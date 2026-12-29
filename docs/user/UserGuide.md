# User Guide

[OpenROAD-flow-scripts](https://github.com/The-OpenROAD-Project/OpenROAD-flow-scripts) (ORFS) automates RTL-to-GDSII physical design with three core open-source tools:

1. [Yosys](https://github.com/The-OpenROAD-Project/yosys): logic synthesis.
2. [OpenROAD](https://github.com/The-OpenROAD-Project/OpenROAD): floorplanning through detailed routing.
3. [KLayout](https://www.klayout.de/): GDS merge, DRC, and LVS (public PDKs), all with its Python module.

## Repository layout

The repository has two main directories:

1. `tools/`: Yosys and [OpenROAD](https://github.com/The-OpenROAD-Project/OpenROAD) sources (Git submodules), plus other flow tools such as AutoTuner.
2. `flow/`: Makefile recipes, stage scripts, public platform files, and reference designs.

## Installation and setup

Choose the installation method that fits your environment:

- [Docker Shell](DockerShell.md) and [Build Using Docker](BuildWithDocker.md): run or build containerized ORFS images (see also [Claude Code in Docker](ClaudeCode.md)).
- [Build Using Pre-built Binaries](BuildWithPrebuilt.md): install the pre-built OpenROAD package along with Yosys and KLayout's Python module.
- [bazel-orfs](https://github.com/The-OpenROAD-Project/bazel-orfs): run and customize the flow on Linux with Bazel (requires Bazelisk).
- [Build Locally](BuildLocally.md): compile the toolchain from source on a supported Linux host (see also [Run the Flow with Your Own Yosys](OwnYosys.md)).
- [Build Using WSL](BuildWithWSL.md): set up Docker or local builds on Windows Subsystem for Linux.

## Running and configuring the flow

- [Flow Tutorial](../tutorials/FlowTutorial.md): walk through running a design from RTL to GDSII.
- [Adding New Designs](AddingNewDesign.md): create a configuration for your own design.
- [Flow Variables](FlowVariables.md): reference for Makefile and stage environment variables.
- [Generated Memory Macros (`AUTO_MEMORIES`)](AutoMemories.md): configure automatic memory macro generation.
- [KLayout DRC and LVS Decks in Python](KLayoutPythonDecks.md): run and write Python-based DRC and LVS decks.
- [Tips on Building Large Designs](LargeDesigns.md): detect and handle inferred memories that expand to flip-flops during synthesis.
- [3D Hybrid Bonding Yield Flow](ThreeDFlow.md): run the 3D hybrid bonding flow.
- [Metrics](../contrib/Metrics.md): check QoR metrics against the CI dashboard baseline with `make metadata`.
- [Automated Clock Tightening](ClockTightening.md): tighten a clock period from completed-run setup metrics with timing recheck.
- [AutoTuner](InstructionsForAutoTuner.md): run automated hyperparameter search and sweeps.

## Additional references

- [FAQs](FAQS.md): common questions and troubleshooting.
- [OpenROAD Documentation](https://openroad.readthedocs.io/en/latest/): command reference, man pages, and module guides for the OpenROAD application.
