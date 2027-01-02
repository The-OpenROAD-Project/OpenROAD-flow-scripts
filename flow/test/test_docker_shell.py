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

    def test_missing_option_arguments_fail_with_diagnostic(self):
        for option in ("-i", "--image", "-p", "--port", "--pids-limit"):
            with self.subTest(option=option):
                result = self.docker_shell(option)
                self.assertNotEqual(result.returncode, 0)
                self.assertIn(
                    f"Error: {option} requires an argument", result.stderr.splitlines()
                )
                self.assertNotIn("docker --version", result.stderr)
                self.assertEqual(result.stdout, "")

    def test_value_options_still_forward_arguments(self):
        for image_option in ("-i", "--image"):
            for port_option in ("-p", "--port"):
                with self.subTest(image_option=image_option, port_option=port_option):
                    result = self.docker_shell(
                        image_option,
                        "openroad/orfs:test",
                        port_option,
                        "127.0.0.1:8265:8265",
                        "--pids-limit",
                        "256",
                        "make",
                    )
                    self.assertEqual(result.returncode, 0, result.stderr)
                    docker_cmd = shlex.split(result.stdout.splitlines()[-1])
                    self.assertIn("openroad/orfs:test", docker_cmd)
                    self.assertEqual(
                        docker_cmd[docker_cmd.index("-p") + 1], "127.0.0.1:8265:8265"
                    )
                    self.assertEqual(
                        docker_cmd[docker_cmd.index("--pids-limit") + 1], "256"
                    )

    def test_empty_image_value_preserves_environment_fallback(self):
        result = self.docker_shell("--image", "", OR_IMAGE="openroad/orfs:test")
        self.assertEqual(result.returncode, 0, result.stderr)
        docker_cmd = shlex.split(result.stdout.splitlines()[-1])
        self.assertIn("openroad/orfs:test", docker_cmd)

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
