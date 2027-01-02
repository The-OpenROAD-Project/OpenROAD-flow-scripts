#!/usr/bin/env python3
"""docker_shell mounts the host working directory at /work and runs make
in the image's flow directory. A relative DESIGN_CONFIG that exists on the
host is mapped to its /work path, so make reads the host design and not a
copy in the image.

The tests run docker_shell with --dry-run and a fake docker command, so no
container runs. They read the command that docker_shell prints.
"""

import os
import shlex
import subprocess
import tempfile
import unittest

DOCKER_SHELL = os.path.join(
    os.path.dirname(os.path.abspath(__file__)), "..", "util", "docker_shell"
)


class TestDockerShell(unittest.TestCase):
    def setUp(self):
        tmp_dir = tempfile.TemporaryDirectory()
        self.addCleanup(tmp_dir.cleanup)
        self.tmp = os.path.realpath(tmp_dir.name)
        self.host = os.path.join(self.tmp, "host")
        os.makedirs(self.host)

        bin_dir = os.path.join(self.tmp, "bin")
        os.makedirs(bin_dir)
        docker = os.path.join(bin_dir, "docker")
        with open(docker, "w") as f:
            f.write('#!/bin/sh\necho "Docker version 27.0.0, build fake"\n')
        os.chmod(docker, 0o755)
        self.env = dict(os.environ, PATH=bin_dir + os.pathsep + os.environ["PATH"])
        self.env.pop("OR_IMAGE", None)

    def add_file(self, relative_path):
        path = os.path.join(self.tmp, relative_path)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        open(path, "w").close()

    def docker_shell(self, *args, **env):
        return subprocess.run(
            [DOCKER_SHELL, "--dry-run", *args],
            cwd=self.host,
            env=dict(self.env, **env),
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
        )

    def container_script(self, *args, **env):
        """Return the bash -c script that docker_shell passes to the container."""
        result = self.docker_shell(*args, **env)
        self.assertEqual(result.returncode, 0, result.stderr)
        docker_cmd = shlex.split(result.stdout.splitlines()[-1])
        self.assertIn(f"{self.host}:/work:Z", docker_cmd)
        self.stderr = result.stderr
        return docker_cmd[-1]

    def test_relative_design_config_maps_to_work(self):
        self.add_file("host/designs/sky130hd/counter/config.mk")
        # An exported CDPATH must not change how the path resolves.
        script = self.container_script(
            "make", "DESIGN_CONFIG=designs/sky130hd/counter/config.mk", CDPATH="."
        )
        self.assertTrue(
            script.endswith(
                "make DESIGN_CONFIG=/work/designs/sky130hd/counter/config.mk"
                " DESIGN_HOME=/work/designs"
            ),
            script,
        )
        self.assertIn(
            "docker_shell: using DESIGN_CONFIG=/work/designs/sky130hd/counter/config.mk",
            self.stderr,
        )
        self.assertIn("docker_shell: using DESIGN_HOME=/work/designs", self.stderr)

    def test_user_design_home_is_kept(self):
        self.add_file("host/designs/sky130hd/counter/config.mk")
        script = self.container_script(
            "make",
            "DESIGN_HOME=/work/my_designs",
            "DESIGN_CONFIG=designs/sky130hd/counter/config.mk",
        )
        self.assertTrue(
            script.endswith(
                "make DESIGN_HOME=/work/my_designs"
                " DESIGN_CONFIG=/work/designs/sky130hd/counter/config.mk"
            ),
            script,
        )

    def test_config_outside_designs_gets_no_design_home(self):
        self.add_file("host/counter/config.mk")
        script = self.container_script("make", "DESIGN_CONFIG=counter/config.mk")
        self.assertTrue(
            script.endswith("make DESIGN_CONFIG=/work/counter/config.mk"), script
        )

    def test_absolute_and_image_only_paths_are_unchanged(self):
        # Neither path exists on the host, so both refer to the image.
        for config in (
            "/OpenROAD-flow-scripts/flow/designs/nangate45/gcd/config.mk",
            "./designs/nangate45/gcd/config.mk",
        ):
            with self.subTest(config=config):
                script = self.container_script("make", f"DESIGN_CONFIG={config}")
                self.assertTrue(script.endswith(f"make DESIGN_CONFIG={config}"), script)

    def test_config_outside_mount_is_an_error(self):
        self.add_file("elsewhere/config.mk")
        result = self.docker_shell("make", "DESIGN_CONFIG=../elsewhere/config.mk")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn(
            f"DESIGN_CONFIG=../elsewhere/config.mk is outside {self.host}",
            result.stderr,
        )
        self.assertNotIn("run --rm", result.stdout)

    def test_config_symlink_to_outside_mount_is_an_error(self):
        # The container cannot follow a link to a file outside the mount.
        self.add_file("elsewhere/config.mk")
        os.makedirs(os.path.join(self.host, "designs", "counter"))
        os.symlink(
            os.path.join(self.tmp, "elsewhere", "config.mk"),
            os.path.join(self.host, "designs", "counter", "config.mk"),
        )
        result = self.docker_shell("make", "DESIGN_CONFIG=designs/counter/config.mk")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn(
            f"DESIGN_CONFIG=designs/counter/config.mk is outside {self.host}",
            result.stderr,
        )
        self.assertNotIn("run --rm", result.stdout)

    def test_network_none_only_changes_network_mode(self):
        for engine in ("Docker", "podman"):
            with self.subTest(engine=engine):
                docker = os.path.join(self.tmp, "bin", "docker")
                with open(docker, "w") as f:
                    f.write(f'#!/bin/sh\necho "{engine} version 5.0.0"\n')
                default = self.docker_shell("make", DISPLAY=":1")
                explicit_host = self.docker_shell(
                    "--network", "host", "make", DISPLAY=":1"
                )
                isolated = self.docker_shell("--network", "none", "make", DISPLAY=":1")
                self.assertEqual(default.returncode, 0, default.stderr)
                self.assertEqual(explicit_host.returncode, 0, explicit_host.stderr)
                self.assertEqual(explicit_host.stdout, default.stdout)
                self.assertEqual(isolated.returncode, 0, isolated.stderr)
                default_cmd = shlex.split(default.stdout.splitlines()[-1])
                isolated_cmd = shlex.split(isolated.stdout.splitlines()[-1])
                self.assertEqual(default_cmd[0], engine.lower())
                self.assertEqual(default_cmd.count("--network"), 1)
                network_index = default_cmd.index("--network") + 1
                self.assertEqual(default_cmd[network_index], "host")
                default_cmd[network_index] = "none"
                # All other arguments, including X11 and user flags, are unchanged.
                self.assertEqual(isolated_cmd, default_cmd)

    def test_port_forwarding_keeps_host_network(self):
        result = self.docker_shell("--port", "8265:8265", "-p", "8000:8000", "make")
        self.assertEqual(result.returncode, 0, result.stderr)
        cmd = shlex.split(result.stdout.splitlines()[-1])
        flags = cmd[: cmd.index("openroad/orfs:latest")]
        self.assertEqual(flags[flags.index("--network") + 1], "host")
        self.assertEqual(
            [flags[index + 1] for index, flag in enumerate(flags) if flag == "-p"],
            ["8265:8265", "8000:8000"],
        )

    def test_network_none_rejects_port_forwarding(self):
        marker = os.path.join(self.tmp, "docker-called")
        docker = os.path.join(self.tmp, "bin", "docker")
        with open(docker, "w") as f:
            f.write(f"#!/bin/sh\n: > {shlex.quote(marker)}\nexit 1\n")

        for args in (
            ("--network", "none", "--port", "8265:8265"),
            ("-p", "8265:8265", "--network", "none"),
            ("--network", "host", "-p", "8265:8265", "--network", "none"),
        ):
            with self.subTest(args=args):
                result = self.docker_shell(*args, "make")
                self.assertNotEqual(result.returncode, 0)
                self.assertFalse(os.path.exists(marker), "docker was called")
                self.assertIn(
                    "Cannot combine --network none with --port (or -p).",
                    result.stderr.splitlines(),
                )
                self.assertEqual(result.stdout, "")

    def test_network_last_option_wins(self):
        for modes in (("none", "host"), ("host", "none")):
            with self.subTest(modes=modes):
                result = self.docker_shell(
                    "--network", modes[0], "--network", modes[1], "make"
                )
                self.assertEqual(result.returncode, 0, result.stderr)
                cmd = shlex.split(result.stdout.splitlines()[-1])
                self.assertEqual(cmd.count("--network"), 1)
                self.assertEqual(cmd[cmd.index("--network") + 1], modes[1])

        result = self.docker_shell(
            "--network", "none", "-p", "8265:8265", "--network", "host", "make"
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        cmd = shlex.split(result.stdout.splitlines()[-1])
        self.assertEqual(cmd[cmd.index("--network") + 1], "host")
        self.assertEqual(cmd[cmd.index("-p") + 1], "8265:8265")

    def test_invalid_network_modes_rejected_before_engine_detection(self):
        marker = os.path.join(self.tmp, "docker-called")
        docker = os.path.join(self.tmp, "bin", "docker")
        with open(docker, "w") as f:
            f.write(f"#!/bin/sh\n: > {shlex.quote(marker)}\nexit 1\n")
        cases = (
            (("--network",), "Error: --network requires an argument (host or none)"),
            (("--network", ""), "Invalid network mode:  (expected host or none)"),
            (
                ("--network", "bridge"),
                "Invalid network mode: bridge (expected host or none)",
            ),
            (
                ("--network", "invalid", "--network", "host"),
                "Invalid network mode: invalid (expected host or none)",
            ),
        )
        for args, diagnostic in cases:
            with self.subTest(args=args):
                result = self.docker_shell(*args)
                self.assertNotEqual(result.returncode, 0)
                self.assertFalse(os.path.exists(marker), "docker was called")
                self.assertIn(diagnostic, result.stderr.splitlines())
                self.assertEqual(result.stdout, "")

    def test_network_option_boundary(self):
        for args in (("make", "--network", "none"), ("--", "--network", "none")):
            with self.subTest(args=args):
                result = self.docker_shell(*args)
                self.assertEqual(result.returncode, 0, result.stderr)
                cmd = shlex.split(result.stdout.splitlines()[-1])
                self.assertEqual(cmd[cmd.index("--network") + 1], "host")
                self.assertTrue(
                    cmd[-1].endswith(" ".join(a for a in args if a != "--"))
                )

    def test_dotdot_after_directory_symlink_resolves_on_disk(self):
        # designs/x links outside the mount, so designs/x/.. is outside too.
        # A same-named design inside the mount must not be picked instead.
        self.add_file("outside/a/shared/config.mk")
        self.add_file("host/designs/shared/config.mk")
        os.makedirs(os.path.join(self.tmp, "outside", "a", "x"))
        os.symlink(
            os.path.join(self.tmp, "outside", "a", "x"),
            os.path.join(self.host, "designs", "x"),
        )
        result = self.docker_shell(
            "make", "DESIGN_CONFIG=designs/x/../shared/config.mk"
        )
        self.assertNotEqual(result.returncode, 0)
        self.assertIn(
            f"DESIGN_CONFIG=designs/x/../shared/config.mk is outside {self.host}",
            result.stderr,
        )
        self.assertNotIn("run --rm", result.stdout)


if __name__ == "__main__":
    unittest.main()
