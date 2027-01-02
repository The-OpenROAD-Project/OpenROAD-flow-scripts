#!/usr/bin/env python3
"""docker_shell mounts the host working directory at /work and runs make
in the image's flow directory. A relative DESIGN_CONFIG that exists on the
host is mapped to its /work path, so make reads the host design and not a
copy in the image.

The tests run docker_shell with --dry-run and a fake docker command, so no
container runs. They inspect or replay the printed Docker command and execute
the container shell command locally with temporary setup paths.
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

    def docker_command(self, *args, **env):
        """Return the Docker command, without the X11 setup instructions."""
        result = self.docker_shell(*args, **env)
        self.assertEqual(result.returncode, 0, result.stderr)
        docker_cmd = shlex.split(result.stdout.split("\n", 2)[2])
        self.assertIn(f"{self.host}:/work:Z", docker_cmd)
        self.stderr = result.stderr
        return docker_cmd

    def container_command(self, *args, **env):
        """Return the command after the Docker image name."""
        docker_cmd = self.docker_command(*args, **env)
        shell = docker_cmd[docker_cmd.index("openroad/orfs:latest") + 1 :]
        self.assertEqual(shell[:2], ["bash", "-c"])
        return shell

    def container_script(self, *args, **env):
        """Return the bash -c script passed to the container."""
        return self.container_command(*args, **env)[2]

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

    def run_container_script(self, *args):
        """Exercise the emitted shell command locally with temporary setup paths."""
        shell = self.container_command(*args)
        shell[2] = (
            shell[2]
            .replace(
                "mkdir /tmp/xdg-run",
                f"mkdir -p {shlex.quote(os.path.join(self.tmp, 'xdg-run'))}",
                1,
            )
            .replace("/OpenROAD-flow-scripts/flow", shlex.quote(self.host), 1)
        )
        return subprocess.run(
            shell,
            env=self.env,
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
        )

    def add_executable(self, name, source):
        path = os.path.join(self.tmp, "bin", name)
        with open(path, "w") as f:
            f.write(source)
        os.chmod(path, 0o755)

    def test_shell_syntax_still_works_by_default(self):
        result = self.run_container_script("printf first && printf second")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout, "firstsecond")

    def test_exec_preserves_literal_arguments(self):
        result = self.run_container_script(
            "--exec", "--", "printf", "[%s]", "two words", "$HOME", ";", ""
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout, "[two words][$HOME][;][]")

    def test_exec_preserves_config_mapping(self):
        self.add_file("host/designs/my design/config.mk")
        command = self.container_command(
            "--exec", "make", "DESIGN_CONFIG=designs/my design/config.mk"
        )
        self.assertEqual(
            command[4:],
            [
                "make",
                "DESIGN_CONFIG=/work/designs/my design/config.mk",
                "DESIGN_HOME=/work/designs",
            ],
        )

    def test_exec_keeps_user_design_home(self):
        self.add_file("host/designs/my design/config.mk")
        command = self.container_command(
            "--exec",
            "make",
            "DESIGN_HOME=/work/my designs",
            "DESIGN_CONFIG=designs/my design/config.mk",
        )
        self.assertEqual(
            command[4:],
            [
                "make",
                "DESIGN_HOME=/work/my designs",
                "DESIGN_CONFIG=/work/designs/my design/config.mk",
            ],
        )

    def test_exec_without_command_launches_bash(self):
        for args in (("--exec",), ("--exec", "--")):
            with self.subTest(args=args):
                command = self.container_command(*args)
                self.assertEqual(command[4:], ["bash"])
                result = self.run_container_script(*args)
                self.assertEqual(result.returncode, 0, result.stderr)

    def test_exec_after_command_is_not_a_launcher_option(self):
        self.add_executable("make", '#!/bin/sh\nprintf "[%s]" "$@"\n')
        result = self.run_container_script("make", "--exec")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout, "[--exec]")

    def test_exec_accepts_option_like_executable_after_separator(self):
        self.add_executable("-l", "#!/bin/sh\nprintf executable\n")
        result = self.run_container_script("--exec", "--", "-l")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout, "executable")

    def test_exec_sources_image_environment(self):
        with open(os.path.join(self.tmp, "env.sh"), "w") as f:
            f.write('export DOCKER_SHELL_TEST_MARKER=sourced\necho "OPENROAD: test"\n')
        result = self.run_container_script(
            "--exec", "bash", "-c", 'printf "%s" "$DOCKER_SHELL_TEST_MARKER"'
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout, "OPENROAD: test\nsourced")

    def test_exec_dry_run_preserves_arguments_when_replayed(self):
        args = ("printf", "[%s]", "~", "K=~", "'quoted'", "$HOME", ";", "", "a\nb")
        result = self.docker_shell("--exec", "--", *args)
        self.assertEqual(result.returncode, 0, result.stderr)

        # Execute just the printed Docker command with a recording stub,
        # not the X11 setup command or a real container engine.
        marker = os.path.join(self.tmp, "docker-argv")
        self.add_executable(
            "docker", '#!/bin/sh\nprintf "%s\\0" "$@" > "$DOCKER_SHELL_TEST_REPLAY"\n'
        )
        replay = subprocess.run(
            ["bash", "-c", result.stdout.split("\n", 2)[2]],
            env=dict(self.env, DOCKER_SHELL_TEST_REPLAY=marker),
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
        )
        self.assertEqual(replay.returncode, 0, replay.stderr)
        with open(marker, "rb") as f:
            forwarded = f.read().decode().split("\0")[:-1]
        self.assertEqual(forwarded[-len(args) :], list(args))

    def test_exec_explicit_shell_and_exit_status(self):
        result = self.run_container_script(
            "--exec", "bash", "-c", "printf first && printf second; exit 19"
        )
        self.assertEqual(result.returncode, 19, result.stderr)
        self.assertEqual(result.stdout, "firstsecond")


if __name__ == "__main__":
    unittest.main()
