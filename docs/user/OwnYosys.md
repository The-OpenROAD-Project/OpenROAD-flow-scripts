# Run the Flow with Your Own Yosys

The flow runs the Yosys that `YOSYS_EXE` names. By default that is the
Yosys that `build_openroad.sh` installs in `tools/install/yosys`; set
`YOSYS_EXE` to run another build, for example one with a commercial
frontend.

## What `YOSYS_EXE` needs

- A Yosys install: `bin/yosys`, with `bin/yosys-abc` and `share/yosys`
  next to it, as `cmake --install` lays them out.
- Tcl support built in: the flow runs Yosys with `-c`. Verify that
  `with_tcl` is enabled in the CMake feature summary, or that `yosys -h`
  lists `-c`.
- The Yosys version that `etc/yosys/MODULE.bazel` pins (0.72 or newer).
  The flow scripts are tested with that version only.
- `YOSYS_EXE` is a command line, so a wrapper can come first, as in
  `YOSYS_EXE="valgrind /opt/yosys/bin/yosys"`.

One Yosys serves every `SYNTH_HDL_FRONTEND` value: `read_slang` is built
into Yosys since 0.67, so `SYNTH_HDL_FRONTEND=slang` needs no plugin, and
the commercial frontend is there when that Yosys is built with it.

## Point the flow at it

Locally, from the repository root:

``` shell
source ./env.sh
export YOSYS_EXE=<prefix>/bin/yosys
cd flow
make DESIGN_CONFIG=./designs/nangate45/gcd/config.mk FLOW_VARIANT=own-yosys synth
```

`YOSYS_EXE` overrides the Yosys from `etc/yosys` that `env.sh` puts on `PATH`.
Make does not track `YOSYS_EXE` or `SYNTH_HDL_FRONTEND` as synthesis
prerequisites, so use a distinct `FLOW_VARIANT` or run `make ... clean_synth`
before re-running synthesis on an existing variant.

In Docker, `flow/util/docker_shell` mounts the directory it is started
from at `/work` and passes `YOSYS_EXE` into the container, see
[Docker Shell utility](DockerShell.md). Put the install below that
directory and name its path inside the container:

``` shell
cd flow
YOSYS_EXE=/work/<install>/bin/yosys util/docker_shell make FLOW_VARIANT=own-yosys
```

`util/docker_shell` forwards `YOSYS_EXE` from the host environment, not
flow variables such as `SYNTH_HDL_FRONTEND`. Pass flow variables as
`make` arguments (for example
`util/docker_shell make SYNTH_HDL_FRONTEND=slang`) or set them in
`config.mk`.

Build that Yosys for the image's operating system (`ubuntu:26.04`), so
that it finds its shared libraries there.

## Build a Yosys with a commercial frontend

Build it outside ORFS, following Yosys's own instructions:
[Building from Source](https://github.com/YosysHQ/yosys#building-from-source)
and the frontend vendor's notes on building it into Yosys. Check out the
Yosys release tag of the version above and install with a prefix:

``` shell
git clone --recurse-submodules https://github.com/YosysHQ/yosys
cd yosys
git checkout <tag> && git submodule update --init --recursive
cmake -B build . -DCMAKE_BUILD_TYPE=Release -DCMAKE_INSTALL_PREFIX=<prefix>
cmake --build build --parallel $(nproc)
cmake --install build
```

Add the frontend's CMake options to the first `cmake` command, then set
`YOSYS_EXE=<prefix>/bin/yosys` and `SYNTH_HDL_FRONTEND` (see
`flow/scripts/synth_preamble.tcl` for supported values) to select it.

### Migrating from the ORFS build options

ORFS no longer builds Yosys from source; it installs the Yosys that
`etc/yosys` pins. The options that built the commercial frontend into
that Yosys now stop with an error that points here.

| Old option | Replacement |
| --- | --- |
| The `build_openroad.sh` option that built Yosys with the commercial frontend from its source folder | Build that Yosys as above and set `YOSYS_EXE` |
| The `Dockerfile.builder` build argument that passed the frontend's source folder | Build that Yosys for the image's operating system (`ubuntu:26.04`), mount it with `util/docker_shell`, and set `YOSYS_EXE` |
| `--yosys-args` and `--yosys-args-overwrite` | Options on the `cmake` command above |

## VHDL

ORFS has no VHDL sources, and its synthesis scripts
(`flow/scripts/synth_preamble.tcl`) have no VHDL or `ghdl` frontend
branch. The Microwatt design in `flow/designs/sky130hd/microwatt` is
written in VHDL, and its core in `flow/designs/src/microwatt/microwatt.v`
is Verilog that GHDL and Yosys produced outside ORFS.

The open-source VHDL frontend for Yosys is
[ghdl-yosys-plugin](https://github.com/ghdl/ghdl-yosys-plugin)
(GPL-3.0), a plugin `ghdl.so` that Yosys loads with `plugin -i ghdl`.
To run a VHDL design through ORFS today, convert it to Verilog outside
ORFS with GHDL and Yosys (as done for Microwatt) and pass the generated
Verilog to the flow.
