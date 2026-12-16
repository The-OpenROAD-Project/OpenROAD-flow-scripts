# Using Pre-built Binaries

## Install KLayout and Yosys
The GDS file, DRC and LVS use KLayout's Python module, installed with the
other Python packages from `etc/requirements-common_lock.txt`, or alone
with `pip install klayout`. The KLayout application is needed only for a
deprecated Ruby DRC/LVS deck (see [KLayoutPythonDecks.md](KLayoutPythonDecks.md)),
the gallery and the viewers:
[KLayout](https://www.klayout.de/build.html).

- [Yosys>=0.72](https://github.com/YosysHQ/oss-cad-suite-build/blob/master/README.md#installation) (see also [Run the Flow with Your Own Yosys](OwnYosys.md))

## Install OpenROAD
Download pre-built binaries with self-contained dependencies
from [OpenROAD VaultLink](https://vaultlink.precisioninno.com/).

Thanks to [Precision Innovations](https://precisioninno.com/) for hosting and maintaining these binaries.

Pre-built binaries are available for these platforms:
- Ubuntu 26.04
- Ubuntu 24.04

Use the following steps to download:

Step 1: Open [OpenROAD VaultLink](https://vaultlink.precisioninno.com/).

Step 2: Download the `.deb` package for your Ubuntu version.

Step 3: Install the package with `apt`.
        For example, on Ubuntu 26.04:

```shell
sudo apt install ./openroad_<version>_amd64-ubuntu-26.04.deb
```

## Verify Installation
You may clone the OpenROAD-flow-scripts repository non-recursively.

```
git clone https://github.com/The-OpenROAD-Project/OpenROAD-flow-scripts.git
```

Export path variables accordingly.

```
# these variables are used in flow/Makefile. Do make sure the yosys path is sourced.
export OPENROAD_EXE=$(command -v openroad)
export YOSYS_EXE=$(command -v yosys)

yosys -help
yosys -p "slang_version"
openroad -help
cd flow
make
make gui_final
```
