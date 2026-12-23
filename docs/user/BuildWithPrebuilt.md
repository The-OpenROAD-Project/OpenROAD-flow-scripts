# Using Pre-built Binaries

## Install KLayout and Yosys
The GDS file, DRC and LVS use KLayout's Python module, installed with the
other Python packages from `etc/requirements-common_lock.txt`, or alone
with `pip install klayout`. The KLayout application is needed only for a
deprecated Ruby DRC/LVS deck (see [KLayoutPythonDecks.md](KLayoutPythonDecks.md)),
the gallery and the viewers:
[KLayout](https://www.klayout.de/build.html).

- [Yosys>=0.68](https://github.com/YosysHQ/oss-cad-suite-build/blob/master/README.md#installation) (see also [Run the Flow with Your Own Yosys](OwnYosys.md))

## Install OpenROAD

Pre-built Linux x86_64 binaries of OpenROAD are published on `The-OpenROAD-Project/OpenROAD` [GitHub Releases](https://github.com/The-OpenROAD-Project/OpenROAD/releases) as quarterly releases and daily pre-releases.
Each release provides a `.deb` package, an `.rpm` package, a `.tar.gz` archive, and a `SHA256SUMS` file.

Download the package for your platform and `SHA256SUMS` from [GitHub Releases](https://github.com/The-OpenROAD-Project/OpenROAD/releases).
Verify the download checksum before installing:

```shell
sha256sum -c --ignore-missing SHA256SUMS
```

### Debian and Ubuntu (`.deb`)

Supported platforms: Debian 12 and 13, and Ubuntu 22.04, 24.04, and 26.04.
The `.deb` package uses a distro-agnostic filename (`openroad_<version>_amd64.deb`).

Update the package index and install the package:

```shell
sudo apt-get update
sudo apt-get install ./openroad_<version>_amd64.deb
```

### RHEL and Rocky Linux (`.rpm`)

Supported platforms: RHEL and Rocky Linux 8, 9, and 10.
Quarterly `.rpm` filenames look like `openroad-26Q4-1.x86_64.rpm`, while daily pre-releases use a dot before the git hash instead of a hyphen (for example, `openroad-26Q4-4713.gc17e13f496.x86_64.rpm` versus `openroad_26Q4-4713-gc17e13f496_amd64.deb`).

On RHEL or Rocky Linux 8, enable EPEL first so `xcb-util-cursor` is available.
For example, on Rocky Linux 8:

```shell
sudo dnf install -y epel-release
```

Install the `.rpm` package:

```shell
sudo dnf install ./openroad-<rpm-version>.x86_64.rpm
```

### Other Linux x86_64 systems (`.tar.gz`)

Extract the `.tar.gz` archive into `~/.local` without `sudo`:

```shell
mkdir -p ~/.local
tar --no-overwrite-dir --strip-components=1 -xzf openroad-<version>-linux-x86_64.tar.gz -C ~/.local
export PATH="$HOME/.local/bin:$PATH"
```

Add `$HOME/.local/bin` to your shell `PATH` so `openroad` is available in new shells without `sudo`.
This archive still requires runtime X11/XCB, D-Bus, Fontconfig, and xkbcommon libraries on the host, even for CLI commands.
See [OpenROAD Build with Prebuilt Binaries](https://github.com/The-OpenROAD-Project/OpenROAD/blob/master/docs/user/Build.md#build-with-prebuilt-binaries) for details.

## Verify Installation
You may clone the OpenROAD-flow-scripts repository non-recursively.

```
git clone https://github.com/The-OpenROAD-Project/OpenROAD-flow-scripts.git
cd OpenROAD-flow-scripts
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
