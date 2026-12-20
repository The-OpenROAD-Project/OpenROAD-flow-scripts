#!/usr/bin/env python3
"""Tests for ORFS installer helper scripts and DockerHelper overrides."""

import os
import shutil
import stat
import subprocess
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
DOCKER_HELPER = REPO_ROOT / "etc" / "DockerHelper.sh"
VERIFY_SCRIPT = REPO_ROOT / "test" / "installer" / "verify.sh"
LOCAL_SCRIPT = REPO_ROOT / "test" / "installer" / "local.sh"


class TestDockerHelper(unittest.TestCase):
    def _run_helper(self, args, extra_env=None):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            repo = root / "repo"
            (repo / "etc").mkdir(parents=True)
            (repo / "tools" / "OpenROAD" / "etc").mkdir(parents=True)
            (repo / "tools" / "yosys" / "docs" / "source").mkdir(parents=True)
            shutil.copy2(DOCKER_HELPER, repo / "etc" / "DockerHelper.sh")
            (repo / "tools" / "OpenROAD" / "etc" / "DependencyInstaller.sh").write_text(
                "#!/bin/sh\n"
            )
            (repo / "tools" / "yosys" / "docs" / "source" / "conf.py").write_text(
                'yosys_ver = "0.49"\n'
            )
            tag_script = repo / "etc" / "DockerTag.sh"
            tag_script.write_text("#!/bin/sh\necho dev123\n")
            tag_script.chmod(0o755)

            bin_dir = root / "bin"
            bin_dir.mkdir()
            log_file = root / "docker.log"
            fake_docker = bin_dir / "docker"
            fake_docker.write_text(
                "#!/bin/sh\n" f'printf "%s\\n" "$@" > "{log_file}"\n'
            )
            fake_docker.chmod(0o755)

            env = dict(os.environ)
            env["PATH"] = f"{bin_dir}{os.pathsep}{env['PATH']}"
            for key in (
                "IMAGE_NAME_OVERRIDE",
                "FROM_IMAGE_OVERRIDE",
                "FROM_IMAGE_TAG_OVERRIDE",
                "YOSYS_VERSION_OVERRIDE",
            ):
                env.pop(key, None)
            if extra_env:
                env.update(extra_env)

            res = subprocess.run(
                ["bash", str(repo / "etc" / "DockerHelper.sh"), *args],
                cwd=repo,
                env=env,
                capture_output=True,
                text=True,
                check=False,
            )
            docker_args = log_file.read_text().splitlines() if log_file.exists() else []
            return res, docker_args

    def test_builder_supports_from_image_tag_override_and_no_duplicate_build_args(self):
        res, docker_args = self._run_helper(
            [
                "create",
                "-os=ubuntu24.04",
                "-target=builder",
                "-tag=inst-1",
                "-threads=8",
                "-buildArgs=--cache-from=reg/img:latest",
            ],
            extra_env={
                "IMAGE_NAME_OVERRIDE": "reg/flow-ubuntu24.04-builder",
                "FROM_IMAGE_OVERRIDE": "reg/flow-ubuntu24.04-dev",
                "FROM_IMAGE_TAG_OVERRIDE": "dev-custom",
            },
        )
        self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
        self.assertEqual(
            docker_args.count("--cache-from=reg/img:latest"), 1, docker_args
        )
        self.assertEqual(docker_args.count("numThreads=8"), 1, docker_args)
        self.assertIn("fromImage=reg/flow-ubuntu24.04-dev:dev-custom", docker_args)
        self.assertIn("reg/flow-ubuntu24.04-builder:inst-1", docker_args)

    def test_dev_supports_yosys_version_override(self):
        for raw, expected in (("v0.99", "v0.99"), ("0.99", "v0.99")):
            with self.subTest(raw=raw):
                res, docker_args = self._run_helper(
                    ["create", "-os=ubuntu26.04", "-target=dev", "-tag=inst-2", "-ci"],
                    extra_env={"YOSYS_VERSION_OVERRIDE": raw},
                )
                self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
                self.assertIn(f"options=-ci -yosys-ver={expected}", docker_args)
                self.assertEqual(
                    docker_args.count("fromImage=ubuntu:26.04"), 1, docker_args
                )


class TestInstallerScripts(unittest.TestCase):
    def _make_verify_fixture(
        self, *, fail_klayout=False, fail_slang=False, python_path=None
    ):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        repo = Path(tmp.name).resolve() / "orfs"
        (repo / "test" / "installer").mkdir(parents=True)
        (repo / "flow").mkdir(parents=True)
        (repo / ".venv" / "bin").mkdir(parents=True)
        (repo / "fakebin").mkdir(parents=True)

        shutil.copy2(VERIFY_SCRIPT, repo / "test" / "installer" / "verify.sh")

        venv_python = repo / ".venv" / "bin" / "python3"
        venv_python.write_text(
            "#!/bin/sh\n"
            "set -eu\n"
            'if [ "${1:-}" = "-c" ] && [ "${2:-}" = "import klayout.db" ]; then\n'
            f"    exit {1 if fail_klayout else 0}\n"
            "fi\n"
            "exit 1\n"
        )
        venv_python.chmod(0o755)

        reported_python = python_path or str(venv_python)
        (repo / "env.sh").write_text(f'export PATH="{repo / "fakebin"}:$PATH"\n')

        for name, body in {
            "openroad": '#!/bin/sh\nset -eu\ntest "$#" -eq 1 && test "$1" = "-help"\n',
            "yosys": (
                "#!/bin/sh\n"
                "set -eu\n"
                'if [ "$#" -eq 1 ] && [ "$1" = "-help" ]; then exit 0; fi\n'
                'if [ "$#" -eq 2 ] && [ "$1" = "-p" ] && [ "$2" = "slang_version" ]; then\n'
                f"    exit {1 if fail_slang else 0}\n"
                "fi\n"
                'echo "unexpected yosys args: $*" >&2\n'
                "exit 2\n"
            ),
            "make": (
                "#!/bin/sh\n"
                "set -eu\n"
                'for arg in "$@"; do\n'
                '    if [ "$arg" = "print-PYTHON_EXE" ]; then\n'
                f'        printf "PYTHON_EXE: %s\\n" "{reported_python}"\n'
                "        exit 0\n"
                "    fi\n"
                '    if [ "$arg" = "DESIGN_CONFIG=./designs/nangate45/gcd/config.mk" ]; then\n'
                "        echo gcd_ran\n"
                "        exit 0\n"
                "    fi\n"
                "done\n"
                "exit 1\n"
            ),
        }.items():
            tool = repo / "fakebin" / name
            tool.write_text(body)
            tool.chmod(0o755)

        return repo

    def test_verify_local_passes_and_checks_venv_and_flow(self):
        self.assertTrue(VERIFY_SCRIPT.exists(), f"missing {VERIFY_SCRIPT}")
        self.assertTrue(VERIFY_SCRIPT.stat().st_mode & stat.S_IXUSR)
        repo = self._make_verify_fixture()
        env = dict(os.environ)
        env.pop("VIRTUAL_ENV", None)
        res = subprocess.run(
            ["bash", str(repo / "test" / "installer" / "verify.sh"), "--local"],
            env=env,
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
        self.assertIn("gcd_ran", res.stdout)

    def test_verify_rejects_extra_arguments(self):
        repo = self._make_verify_fixture()
        res = subprocess.run(
            [
                "bash",
                str(repo / "test" / "installer" / "verify.sh"),
                "--local",
                "--extra",
            ],
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(res.returncode, 2)

    def test_verify_local_rejects_preset_virtual_env_and_wrong_python(self):
        self.assertTrue(VERIFY_SCRIPT.exists(), f"missing {VERIFY_SCRIPT}")
        repo = self._make_verify_fixture()
        env = dict(os.environ, VIRTUAL_ENV="/opt/other-venv")
        res = subprocess.run(
            ["bash", str(repo / "test" / "installer" / "verify.sh"), "--local"],
            env=env,
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertNotEqual(res.returncode, 0)

        wrong_py_repo = self._make_verify_fixture(python_path="/usr/bin/python3")
        env2 = dict(os.environ)
        env2.pop("VIRTUAL_ENV", None)
        res2 = subprocess.run(
            [
                "bash",
                str(wrong_py_repo / "test" / "installer" / "verify.sh"),
                "--local",
            ],
            env=env2,
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertNotEqual(res2.returncode, 0)

    def test_verify_docker_accepts_system_venv_and_catches_klayout_or_slang_failure(
        self,
    ):
        self.assertTrue(VERIFY_SCRIPT.exists(), f"missing {VERIFY_SCRIPT}")
        repo = self._make_verify_fixture()
        env = dict(os.environ, VIRTUAL_ENV="/opt/orfs-python")
        res = subprocess.run(
            ["bash", str(repo / "test" / "installer" / "verify.sh"), "--docker"],
            env=env,
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(res.returncode, 0, res.stdout + res.stderr)

        bad_klayout = self._make_verify_fixture(fail_klayout=True)
        res_k = subprocess.run(
            ["bash", str(bad_klayout / "test" / "installer" / "verify.sh")],
            env=env,
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertNotEqual(res_k.returncode, 0)

        bad_slang = self._make_verify_fixture(fail_slang=True)
        res_s = subprocess.run(
            ["bash", str(bad_slang / "test" / "installer" / "verify.sh")],
            env=env,
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertNotEqual(res_s.returncode, 0)

    def test_local_runner_mounts_repo_git_mirrors_and_rejects_worktrees(self):
        self.assertTrue(LOCAL_SCRIPT.exists(), f"missing {LOCAL_SCRIPT}")
        self.assertTrue(LOCAL_SCRIPT.stat().st_mode & stat.S_IXUSR)
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            clone = root / "clone"
            (clone / "test" / "installer").mkdir(parents=True)
            (clone / ".git").mkdir()
            shutil.copy2(LOCAL_SCRIPT, clone / "test" / "installer" / "local.sh")

            bin_dir = root / "bin"
            bin_dir.mkdir()
            mirrors = root / "git-mirrors"
            mirrors.mkdir()
            log_file = root / "docker.log"
            fake_docker = bin_dir / "docker"
            fake_docker.write_text(
                "#!/bin/sh\n" f'printf "%s\\n" "$@" > "{log_file}"\n'
            )
            fake_docker.chmod(0o755)
            env = dict(
                os.environ,
                PATH=f"{bin_dir}{os.pathsep}{os.environ['PATH']}",
                GIT_MIRRORS_DIR=str(mirrors),
                LOCAL_INSTALLER_ADD_SYS_RESOURCE="1",
                LOCAL_INSTALLER_CPUS="12",
                LOCAL_INSTALLER_MEMORY="46g",
            )
            res = subprocess.run(
                [
                    "bash",
                    str(clone / "test" / "installer" / "local.sh"),
                    "ubuntu:24.04",
                    "12",
                ],
                env=env,
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
            raw = log_file.read_text()
            args = raw.splitlines()
            self.assertIn(f"{clone}:/src:ro", args)
            self.assertIn(f"{mirrors}:{mirrors}:ro", args)
            self.assertIn("--cap-add=SYS_RESOURCE", args)
            self.assertIn("--cpus=12", args)
            self.assertIn("--memory=46g", args)
            self.assertIn("ubuntu:24.04", args)
            self.assertIn("NUM_THREADS=12", args)
            self.assertIn("git clean -ffdx", raw)
            self.assertIn("DEBIAN_FRONTEND=noninteractive ./setup.sh", raw)
            self.assertIn(
                'env -u VIRTUAL_ENV HOME=/home/orfs NUM_THREADS="$NUM_THREADS" NUM_CORES="$NUM_THREADS"',
                raw,
            )

            # Verify GNU/POSIX env accepts the exact option-before-assignment order.
            env_check = subprocess.run(
                [
                    "env",
                    "-u",
                    "VIRTUAL_ENV",
                    "HOME=/home/orfs",
                    "NUM_THREADS=12",
                    "sh",
                    "-c",
                    'test -z "${VIRTUAL_ENV:-}" && test "$HOME" = /home/orfs && test "$NUM_THREADS" = 12',
                ],
                env=dict(os.environ, VIRTUAL_ENV="/stale/venv"),
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(env_check.returncode, 0, env_check.stderr)

            bad = subprocess.run(
                [
                    "bash",
                    str(clone / "test" / "installer" / "local.sh"),
                    "ubuntu:22.04",
                    "12",
                ],
                env=env,
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertNotEqual(bad.returncode, 0)

            worktree = root / "worktree"
            (worktree / "test" / "installer").mkdir(parents=True)
            (worktree / ".git").write_text("gitdir: /host/only/path\n")
            shutil.copy2(LOCAL_SCRIPT, worktree / "test" / "installer" / "local.sh")
            wt_res = subprocess.run(
                [
                    "bash",
                    str(worktree / "test" / "installer" / "local.sh"),
                    "ubuntu:24.04",
                    "12",
                ],
                env=env,
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(wt_res.returncode, 2)
            self.assertIn("worktree", wt_res.stderr)

    def test_build_openroad_darwin_and_cmake_rejection(self):
        script = REPO_ROOT / "test" / "installer" / "test-build-openroad-darwin.sh"
        res = subprocess.run(
            ["bash", str(script)],
            cwd=REPO_ROOT,
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(res.returncode, 0, res.stdout + res.stderr)


if __name__ == "__main__":
    unittest.main()
