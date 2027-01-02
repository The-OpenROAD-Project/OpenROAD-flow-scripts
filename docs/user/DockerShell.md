Building example design using Docker image
==========================================

The `docker_shell` script is used to launch a command using a OpenROAD-flow-scripts docker image.

Also, the current working directory is mapped into the Docker image using the current user's credentials.

Build docker image
------------------

You can skip this step if you would like to use the latest version from the master
branch. If you are developing ORFS/OR, you should build your own image.

```
cd OpenROAD-flow-scripts
./build_openroad.sh
```

Run ORFS using `docker_shell`
-----------------------------

Build an example design and run the GUI:

```
cd flow
util/docker_shell make
util/docker_shell make gui_final
```

You can also launch an interactive bash session:

```
util/docker_shell bash
```

If you need to use a different Docker image than default, override by using the `docker_shell_IMAGE`
environment variable:

```
OR_IMAGE=openroad/orfs:v1234 util/docker_shell make
```

If you have built your OpenROAD Docker image using prebuilt binaries,
you might want to source custom paths for your modules as follows.

```
OR_IMAGE=openroad_prebuilt_image YOSYS_EXE=/oss-cad-suite/bin/yosys util/docker_shell make
```

To build and mount your own Yosys installation (for example with a
commercial frontend), see [Run the Flow with Your Own Yosys](OwnYosys.md).

Using `docker_shell` from outside of `OpenROAD-flow-scripts/flow` folder
------------------------------------------------------------------------

If you have designs you are keeping in a git source repository that is not
a fork of the OpenROAD-flow-scripts git repository, you can still use
the `docker_shell` script.

Two ways to use `docker_shell`

1. Simply invoke it from the ORFS location.
2. Copy the script into your source folder. This would allow you
   to build and publish a Docker image to a private Docker repository
   and lock the ORFS version to the version of your source code. This
   gives you a way to deploy updates of ORFS
   easily, publish a new Docker image, modify the copy of `docker_shell`
   and create a pull request to possibly test your upgrade on your private
   build serves.

Run your own or new designs with `docker_shell`
---------------------------------------------

`docker_shell` mounts your current directory at `/work` inside the container, but runs `make` in the image's built-in flow directory.
When you pass `DESIGN_CONFIG` as a relative path to a file on the host, `docker_shell` changes it to the `/work` path.
For a config under `designs/` in the current directory, it also sets `DESIGN_HOME=/work/designs`, unless your command sets `DESIGN_HOME`.
`docker_shell` prints each change.
Run it from a directory that contains the design, because the container sees only that directory:

```
util/docker_shell make DESIGN_CONFIG=./designs/<platform>/<your_design>/config.mk
```

This is the same as:

```
util/docker_shell make DESIGN_CONFIG=/work/designs/<platform>/<your_design>/config.mk DESIGN_HOME=/work/designs
```

`docker_shell` changes only a `DESIGN_CONFIG=<path>` argument that is a separate word.
It does not change an absolute path, or a relative path that does not exist on the host.
From an ORFS `flow` directory, a built-in design such as `./designs/nangate45/gcd/config.mk` also exists on the host.
The run then reads the config and the `$(DESIGN_HOME)` files from the host, and the platform files from the image.
A path in the config that is relative to the flow directory, such as `./designs/src/...`, still points into the image.

Pass command arguments literally
--------------------------------

By default, `docker_shell` interprets its command as a shell command in the
container. This behavior supports existing invocations such as:

```
util/docker_shell 'make clean_all && make'
```

Use the opt-in `--exec` flag to preserve command argument boundaries instead,
including spaces and shell metacharacters:

```
util/docker_shell --exec -- printf '[%s]' 'two words' '$HOME'
```

The command prints `[two words][$HOME]` without expanding `$HOME` in the
container. When the image's `env.sh` is present, it is sourced first and prints
an `OPENROAD: ...` line to standard output before the command runs.

Normal host-shell quoting still applies. The working directory and environment
setup are unchanged. Host-relative `DESIGN_CONFIG=<path>` arguments are still
rewritten to `/work` paths, and `DESIGN_HOME=/work/designs` may be inserted,
even for commands other than `make`.

The launcher uses `exec` to run an external executable, not to interpret shell
syntax. If no command is specified with `--exec`, the launcher starts Bash.
For shell builtins, assignments such as `FOO=bar make`, or shell operators,
invoke Bash explicitly (for assignments alone, `env FOO=bar make` also works):

```
util/docker_shell --exec bash -c 'make clean_all && make'
```

```
util/docker_shell --exec env FOO=bar make
```

With `--dry-run --exec`, the printed Docker command can be replayed in the host
shell without reinterpreting literal arguments.
