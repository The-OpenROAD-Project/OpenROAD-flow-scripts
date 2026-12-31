# Build from sources using Docker

:::{Note}
This document describes how to build your own Docker image.
If your goal is to use the latest version of OpenROAD-Flow-Scripts,
please refer to the [Docker Shell](./DockerShell.md) documentation.
:::

## Prerequisites

- For this method you only need to install
[Docker](https://docs.docker.com/engine/install) on your machine.
- Ensure that you have sufficient memory allocated to the Virtual Machine (VM)
as per our system [requirements](../index2.md#system-requirements). Refer to
this [Docker guide](https://docs.docker.com/config/containers/resource_constraints/) for setting CPU cores and memory limits.

:::{Warning}
The `build_openroad.sh` will use the host number of CPUs to compile `openroad`.

Please check your Docker daemon setup to make sure all host CPUs are
available. If you are not sure, you can check with the command below. If
the output number is different from the number of CPUs from your machine,
then is recommended that you restrict the number of CPUs used by the scripts
(see instructions below).
:::

``` shell
docker run --rm ubuntu:26.04 nproc
```

### Build Using Docker from pre-built binaries

Pre-built Linux x86_64 binaries of OpenROAD (`.deb`, `.rpm`, and `.tar.gz`) are published on [GitHub Releases](https://github.com/The-OpenROAD-Project/OpenROAD/releases).
Using a pre-built package avoids compiling OpenROAD from source.

Start an interactive container using a supported OS image, such as `ubuntu:26.04`:

```shell
docker run -it ubuntu:26.04
```

A clean `ubuntu:26.04` container runs as `root` and does not include `sudo`, `curl`, `ca-certificates`, or a populated `apt` package cache.
Inside the container, install `curl` and `ca-certificates`, resolve the latest release tag from GitHub Releases, download the `.deb` package and `SHA256SUMS`, verify the checksum, install OpenROAD, and check the version:

```shell
apt-get update && apt-get install -y curl ca-certificates
VERSION=$(curl -fsSL "https://api.github.com/repos/The-OpenROAD-Project/OpenROAD/releases?per_page=1" | grep -oE '"tag_name": *"[^"]+"' | cut -d'"' -f4 | sed -n '1p')
curl -fSLO "https://github.com/The-OpenROAD-Project/OpenROAD/releases/download/${VERSION}/openroad_${VERSION}_amd64.deb"
curl -fSLO "https://github.com/The-OpenROAD-Project/OpenROAD/releases/download/${VERSION}/SHA256SUMS"
sha256sum -c --ignore-missing SHA256SUMS
apt-get install -y "./openroad_${VERSION}_amd64.deb"
openroad -version
```

To pin a specific release, set `VERSION=<tag>` instead.

For `.rpm`, `.tar.gz`, and host installation steps, see [Using Pre-built Binaries](./BuildWithPrebuilt.md).

The root `Dockerfile` assembles a runtime image from the published Ubuntu 26.04 development image, flow tools, and OpenROAD installation.
Build it without compiling the tools:

```shell
docker build -t openroad/orfs-local .
```

### Build Using Docker from sources

Alternatively, if you would like the latest commits from the OpenROAD repositories,
do follow the instructions below.


#### Clone and Build

The following instructions build the docker image with Ubuntu 26.04 as the base OS:


``` shell
git clone --recursive https://github.com/The-OpenROAD-Project/OpenROAD-flow-scripts
cd OpenROAD-flow-scripts
./build_openroad.sh
```

You can restrict the number of CPUs with the `-t|--threads N` argument:

``` shell
./build_openroad.sh --threads N
```

## Verify Installation

The binaries are only available from inside a Docker container. Here is an example of starting a container from the created Docker image.

``` shell
docker run --rm -it -u $(id -u ${USER}):$(id -g ${USER}) -v $(pwd)/flow:/OpenROAD-flow-scripts/flow openroad/orfs
```

Then, inside docker:

``` shell
source ./env.sh
yosys -help
yosys -p "plugin -i slang; slang_version"
openroad -help
cd flow
make
exit
```

Alternatively you may also use the `docker_shell` utility as follows.
It is important that you are in the `flow` directory.

```shell
cd flow
util/docker_shell make
```

## Enable GUI support

To use the GUI feature you will need to start the docker with the
following command,

For Ubuntu users:

```
docker run --rm -it \
           -u $(id -u ${USER}):$(id -g ${USER}) \
           -v $(pwd)/flow:/OpenROAD-flow-scripts/flow \
           -e DISPLAY=${DISPLAY} \
           -v /tmp/.X11-unix:/tmp/.X11-unix \
           -v ${HOME}/.Xauthority:/.Xauthority \
           --network host \
           --security-opt seccomp=unconfined \
           openroad/orfs
```

Alternatively, you may also use the `docker_shell` utility for GUI as follows.
It is important that you are in the `flow` directory.

```shell
cd flow
util/docker_shell gui_final
```

```{note}
`docker_shell` is a helpful utility to automate the
aforementioned Docker commands using the user's parameters.
Do refer to the documentation [here](./DockerShell.md).
```

## Build Docker Image for Different OS

The following instructions build the docker image with a parameterized OS
in two stages. These are for CI and developers that wish to use an OS other
than Ubuntu 26.04; regular users should use the steps from previous sections.
The dev stage installs all dependencies and packages required to run OpenROAD
and OpenROAD Flow Scripts. The build stage generates all binaries needed to run
the flow (i.e., `openroad` and `yosys`).

``` shell
git clone --recursive https://github.com/The-OpenROAD-Project/OpenROAD-flow-scripts
cd OpenROAD-flow-scripts
./etc/DockerHelper.sh create -target=dev -os=$OS_NAME
./etc/DockerHelper.sh create -target=builder -os=$OS_NAME
```

Valid values for `$OS_NAME` are `ubuntu26.04` and `ubuntu24.04`.

`DockerHelper.sh` passes the OpenROAD version from the `tools/OpenROAD` checkout to the builder.
It appends `-dirty` when the checkout has changes to tracked files.
