# Build from sources locally

## Clone and Install Dependencies

The `setup.sh` script installs all of the dependencies, including OpenROAD dependencies, if they are not already installed.

Supported configurations are: Ubuntu 26.04 and Ubuntu 24.04.

``` shell
git clone --recursive https://github.com/The-OpenROAD-Project/OpenROAD-flow-scripts
cd OpenROAD-flow-scripts
sudo ./setup.sh
```

`setup.sh` installs the Python packages the flow uses, the `klayout`
module that writes GDS among them, into a virtual environment in `.venv`,
which `env.sh` puts first on `PATH`.
These packages need Python 3.12 or newer.
If an existing `.venv` uses an older Python version, move it aside.
Make sure `python3` is Python 3.12 or newer, then run `sudo ./setup.sh` again to create a new `.venv`.

## Build

``` shell
./build_openroad.sh --local
```

This builds OpenROAD from `tools/OpenROAD` and installs Yosys and
kepler-formal from the versions that `etc/yosys` and `etc/kepler-formal`
pin; see the `README.md` in each. Bazel downloads the compiler and the
libraries they need, so `setup.sh` installs no compiler.

A Yosys built with a commercial frontend is not part of ORFS. To use one,
build it and point `YOSYS_EXE` at it; `SYNTH_HDL_FRONTEND` selects the
frontend.
:::{Note}
There is a `build_openroad.log` file that is generated with every
build in the main directory. In case of filing issues, it can be uploaded
in the "Relevant log output" section of OpenROAD-flow-scripts repo
[issue form](https://github.com/The-OpenROAD-Project/OpenROAD-flow-scripts/issues/new?assignees=&labels=&template=bug_report_with_orfs.yml).
:::

## Verify Installation

The binaries should be available on your `$PATH` after setting
up the environment. `./make` in `flow/` runs RTL-GDSII generation for default design `gcd` with `nangate45` PDK.
`./make` runs the GNU make that `build_openroad.sh` and `setup.sh` install from `etc/make`; plain `make` still works where GNU make is installed.

``` shell
source ./env.sh
yosys -help
yosys -p "plugin -i slang; slang_version"
openroad -help
cd flow
./make
```

You can view final layout images in OpenROAD GUI using this command.

``` shell
./make gui_final
```

![gcd_final.webp](../images/gcd_final.webp)

## Compiling and debugging in Visual Studio Code

Set up environment variables using `dev_env.sh`, then start Visual Studio Code.

``` shell
. ./dev_env.sh
code tools/OpenROAD/
```
