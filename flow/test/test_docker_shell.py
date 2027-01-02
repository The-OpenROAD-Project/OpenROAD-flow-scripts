#!/usr/bin/env python3
"""docker_shell mounts the host working directory at /work and runs make
in the image's flow directory. A relative DESIGN_CONFIG that exists on the
host is mapped to its /work path, so make reads the host design and not a
copy in the image.

The tests use a fake docker command, so no container runs. They read the
command that docker_shell prints or the arguments received by fake docker.
"""

import os
import shlex
import shutil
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

    def docker_shell(self, *args, dry_run=True, **env):
        command = [DOCKER_SHELL]
        if dry_run:
            command.append("--dry-run")
        return subprocess.run(
            command + list(args),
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

    def setup_fake_container(self):
        self.bin_dir = os.path.join(self.tmp, "bin")
        docker = os.path.join(self.bin_dir, "docker")
        with open(docker, "w") as f:
            f.write(
                "#!/bin/sh\n"
                'if [ "$1" = --version ]; then\n'
                '    echo "${FAKE_DOCKER_VERSION:-Docker version 27.0.0, build fake}"\n'
                "else\n"
                '    printf "%s\\n" "$@"\n'
                "fi\n"
            )
        os.symlink(docker, os.path.join(self.bin_dir, "podman"))

    def test_no_x11_removes_only_x11_arguments(self):
        self.setup_fake_container()
        for version in ("Docker version 27.0.0", "podman version 5.0.0"):
            with self.subTest(engine=version):
                env = {"DISPLAY": "localhost:10.0", "FAKE_DOCKER_VERSION": version}
                gui = self.docker_shell("--port", "8265:8265", "make", **env)
                headless = self.docker_shell(
                    "--no-x11", "--port", "8265:8265", "make", **env
                )
                self.assertEqual(gui.returncode, 0, gui.stderr)
                self.assertEqual(headless.returncode, 0, headless.stderr)
                gui_lines = gui.stdout.splitlines()
                headless_lines = headless.stdout.splitlines()
                self.assertEqual(len(gui_lines), 3)
                self.assertIn("xauth nlist 'localhost:10.0'", gui_lines[1])
                self.assertEqual(len(headless_lines), 1)
                gui_args = shlex.split(gui_lines[-1])

                # All other arguments, including XDG_RUNTIME_DIR, the user
                # mapping, port forwarding and the command, stay unchanged.
                for option, value in (
                    ("-e", "LIBGL_ALWAYS_SOFTWARE=1"),
                    ("-e", "QT_X11_NO_MITSHM=1"),
                    ("-e", "DISPLAY=localhost:10.0"),
                    ("-e", "QT_XKB_CONFIG_ROOT=/usr/share/X11/xkb"),
                    ("-v", "/tmp/.X11-unix:/tmp/.X11-unix"),
                    ("-v", "/tmp/.docker.xauth.dry-run:/tmp/.docker.xauth.dry-run"),
                    ("-e", "XAUTHORITY=/tmp/.docker.xauth.dry-run"),
                ):
                    index = gui_args.index(value)
                    self.assertEqual(gui_args[index - 1], option)
                    del gui_args[index - 1 : index + 1]
                headless_args = shlex.split(headless_lines[0])
                self.assertEqual(headless_args, gui_args)
                self.assertIn("XDG_RUNTIME_DIR=/tmp/xdg-run", headless_args)
                runtime_dir_index = headless_args.index("XDG_RUNTIME_DIR=/tmp/xdg-run")
                self.assertEqual(headless_args[runtime_dir_index - 1], "-e")
                self.assertIn("--network", headless_args)
                network_index = headless_args.index("--network")
                self.assertEqual(headless_args[network_index + 1], "host")
                if version.startswith("podman"):
                    self.assertIn("--privileged", gui_args)
                    self.assertIn("--userns=keep-id", gui_args)

    def test_no_x11_launches_without_xauth(self):
        self.setup_fake_container()
        # Preserve PATH lookup order and all commands except xauth. Only
        # directories containing xauth need a filtered copy.
        filtered_path = []
        for index, entry in enumerate(self.env["PATH"].split(os.pathsep)):
            source = os.path.abspath(os.path.join(self.host, entry))
            if not os.path.lexists(os.path.join(source, "xauth")):
                filtered_path.append(source)
                continue
            mirror = os.path.join(self.tmp, f"path-{index}")
            os.makedirs(mirror)
            for command in os.listdir(source):
                if command != "xauth":
                    os.symlink(
                        os.path.join(source, command), os.path.join(mirror, command)
                    )
            filtered_path.append(mirror)
        path = os.pathsep.join(filtered_path)
        self.assertIsNone(shutil.which("xauth", path=path))
        for version in ("Docker version 27.0.0", "podman version 5.0.0"):
            with self.subTest(engine=version):
                env = {"PATH": path, "FAKE_DOCKER_VERSION": version}
                default = self.docker_shell("make", dry_run=False, **env)
                self.assertNotEqual(default.returncode, 0)
                self.assertIn("xauth", default.stderr.lower())
                self.assertEqual(default.stdout, "")
                result = self.docker_shell("--no-x11", "make", dry_run=False, **env)
                self.assertEqual(result.returncode, 0, result.stderr)
                dry_run = self.docker_shell("--no-x11", "make", **env)
                self.assertEqual(dry_run.returncode, 0, dry_run.stderr)
                self.assertEqual(
                    result.stdout.splitlines(), shlex.split(dry_run.stdout)[1:]
                )

    def test_no_x11_after_command_boundary_is_forwarded(self):
        for args, expected in (
            (("make", "--no-x11"), "make --no-x11"),
            (("--", "--no-x11"), "--no-x11"),
        ):
            with self.subTest(args=args):
                result = self.docker_shell(*args, DISPLAY="localhost:10.0")
                self.assertEqual(result.returncode, 0, result.stderr)
                lines = result.stdout.splitlines()
                self.assertEqual(len(lines), 3)
                self.assertIn("xauth nlist 'localhost:10.0'", lines[1])
                docker_cmd = shlex.split(lines[-1])
                self.assertIn("DISPLAY=localhost:10.0", docker_cmd)
                self.assertEqual(docker_cmd[-1].rsplit(";", 1)[-1].strip(), expected)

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
