#!/usr/bin/env python3
"""Tests for ORFS installer helper scripts and DockerHelper overrides."""

import base64
import os
import shutil
import stat
import subprocess
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
DOCKER_HELPER = REPO_ROOT / "etc" / "DockerHelper.sh"
DOCKER_TAG = REPO_ROOT / "etc" / "DockerTag.sh"
VERIFY_SCRIPT = REPO_ROOT / "test" / "installer" / "verify.sh"
LOCAL_SCRIPT = REPO_ROOT / "test" / "installer" / "local.sh"


class TestDockerHelper(unittest.TestCase):
    def _run_helper(self, args, extra_env=None):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            repo = root / "repo"
            (repo / "etc").mkdir(parents=True)
            (repo / "tools" / "OpenROAD" / "etc").mkdir(parents=True)
            shutil.copy2(DOCKER_HELPER, repo / "etc" / "DockerHelper.sh")
            (repo / "tools" / "OpenROAD" / "etc" / "DependencyInstaller.sh").write_text(
                "#!/bin/sh\n"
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

    def test_dev_builds_without_yosys_submodule_and_forwards_ci_option(self):
        for extra_args, expected_options in (
            (["-ci"], "options=-ci"),
            ([], "options="),
        ):
            with self.subTest(extra_args=extra_args):
                res, docker_args = self._run_helper(
                    [
                        "create",
                        "-os=ubuntu26.04",
                        "-target=dev",
                        "-tag=inst-2",
                        *extra_args,
                    ]
                )
                self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
                self.assertIn(expected_options, docker_args)
                self.assertEqual(
                    docker_args.count("fromImage=ubuntu:26.04"), 1, docker_args
                )


class TestDockerTag(unittest.TestCase):
    @staticmethod
    def _isolated_git_env():
        env = {
            key: val for key, val in os.environ.items() if not key.startswith("GIT_")
        }
        env["GIT_CONFIG_GLOBAL"] = os.devnull
        env["GIT_CONFIG_NOSYSTEM"] = "1"
        return env

    def _make_tag_repo(self, root):
        repo = root / "repo"
        files = {
            "docker/Dockerfile.builder": "FROM base\n",
            "docker/Dockerfile.dev": "FROM ubuntu:26.04\n",
            "Dockerfile": "FROM base\n",
            "etc/DependencyInstaller.sh": "#!/bin/sh\n",
            "etc/requirements-common_lock.txt": "pyyaml==6.0\n",
            "etc/requirements-pip_lock.txt": "pip==25.0\n",
            "tools/OpenROAD/etc/DependencyInstaller.sh": "#!/bin/sh\n",
            "build_openroad.sh": "#!/bin/sh\n",
            "dev_env.sh": "#!/bin/sh\n",
            ".dockerignore": "build_openroad.log\n",
            "etc/yosys/MODULE.bazel": 'module(name = "orfs_yosys")\n',
            "etc/kepler-formal/MODULE.bazel": 'module(name = "orfs_kepler")\n',
            "tools/FakeRAM2.0/run.py": "#!/usr/bin/env python3\n",
        }
        for rel_path, content in files.items():
            path = repo / rel_path
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(content, encoding="utf-8")
        shutil.copy2(DOCKER_TAG, repo / "etc" / "DockerTag.sh")

        env = self._isolated_git_env()
        for git_args in (
            ["init", "-q"],
            ["add", "-f", "--", *files.keys(), "etc/DockerTag.sh"],
            [
                "-c",
                "user.name=test",
                "-c",
                "user.email=test@example.com",
                "-c",
                "commit.gpgsign=false",
                "commit",
                "-qm",
                "init",
            ],
        ):
            res = subprocess.run(
                ["git", *git_args],
                cwd=repo,
                env=env,
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
        return repo

    def _run_tag(self, repo, flag):
        res = subprocess.run(
            ["bash", str(repo / "etc" / "DockerTag.sh"), flag],
            cwd=repo,
            env=self._isolated_git_env(),
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
        tag = res.stdout.strip()
        self.assertRegex(tag, r"^[0-9a-f]{6}$")
        return tag

    def test_tools_tag_tracks_root_dockerignore(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = self._make_tag_repo(Path(tmp))
            dev_tag = self._run_tag(repo, "-dev")
            base_tools_tag = self._run_tag(repo, "-tools")
            self.assertNotEqual(dev_tag, base_tools_tag)

            (repo / ".dockerignore").write_text(
                "build_openroad.log\nextra/\n", encoding="utf-8"
            )
            self.assertNotEqual(self._run_tag(repo, "-tools"), base_tools_tag)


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
                'if [ "$#" -eq 2 ] && [ "$1" = "-p" ] && [ "$2" = "plugin -i slang; slang_version" ]; then\n'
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
            env = self._clean_installer_env(
                bin_dir,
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

    @staticmethod
    def _clean_installer_env(bin_dir, **extra):
        env = dict(
            os.environ,
            PATH=f"{bin_dir}{os.pathsep}{os.environ['PATH']}",
            **extra,
        )
        for key in (
            "INSTALLER_USER_BAZELRC",
            "INSTALLER_BAZEL_CACHE_CA",
            "INSTALLER_BAZEL_CACHE_AUTH",
        ):
            if key not in extra:
                env.pop(key, None)
        return env

    @staticmethod
    def _run_container_decoder(container_script, stdin_bytes, dest_root, env_flags):
        start = container_script.index("# BEGIN_STDIN_DECODER")
        end = container_script.index("# END_STDIN_DECODER")
        decoder = container_script[start:end]
        etc_dir = dest_root / "etc"
        secrets_dir = dest_root / "run" / "secrets"
        etc_dir.mkdir(parents=True, exist_ok=True)
        secrets_dir.mkdir(parents=True, exist_ok=True)
        decoder = decoder.replace(
            "/etc/orfs-installer.bazelrc", str(etc_dir / "orfs-installer.bazelrc")
        ).replace("/run/secrets", str(secrets_dir))
        env = {**os.environ, **env_flags}
        return subprocess.run(
            ["bash", "-euo", "pipefail", "-c", decoder],
            input=stdin_bytes,
            env=env,
            capture_output=True,
            check=False,
        )

    def test_local_runner_passes_optional_user_bazelrc(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            clone = root / "clone"
            (clone / "test" / "installer").mkdir(parents=True)
            (clone / ".git").mkdir()
            shutil.copy2(LOCAL_SCRIPT, clone / "test" / "installer" / "local.sh")

            bin_dir = root / "bin"
            bin_dir.mkdir()
            log_file = root / "docker.log"
            stdin_file = root / "docker.stdin"
            fake_docker = bin_dir / "docker"
            fake_docker.write_text(
                "#!/bin/sh\n"
                f'printf "%s\\0" "$@" > "{log_file}"\n'
                f'cat > "{stdin_file}"\n'
            )
            fake_docker.chmod(0o755)

            base_env = self._clean_installer_env(bin_dir)

            def run_local(rc_value=None, **extra_env):
                log_file.unlink(missing_ok=True)
                stdin_file.unlink(missing_ok=True)
                env = {**base_env, "CDPATH": ".", **extra_env}
                if rc_value is not None:
                    env["INSTALLER_USER_BAZELRC"] = rc_value
                return subprocess.run(
                    ["bash", "clone/test/installer/local.sh", "ubuntu:24.04", "4"],
                    cwd=root,
                    env=env,
                    stdin=subprocess.DEVNULL,
                    capture_output=True,
                    text=True,
                    check=False,
                )

            res = run_local()
            self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
            plain_args = log_file.read_text().split("\0")
            image = plain_args.index("ubuntu:24.04")
            self.assertIn(f"{clone}:/src:ro", plain_args)
            self.assertNotIn("--interactive", plain_args)
            script = plain_args[-2]
            syntax = subprocess.run(
                ["bash", "-n"],
                input=script,
                text=True,
                capture_output=True,
                check=False,
            )
            self.assertEqual(syntax.returncode, 0, syntax.stderr)
            self.assertLess(
                script.index("# END_STDIN_DECODER"),
                script.index("apt-get update"),
            )
            self.assertIn(
                "install -o orfs -g orfs -m 0600 /etc/orfs-installer.bazelrc /home/orfs/.bazelrc",
                script,
            )

            (root / "elsewhere" / "inner").mkdir(parents=True)
            (root / "link").symlink_to(root / "elsewhere" / "inner")
            (root / "rc").write_text("common --color=yes\n")
            names = (
                "cfg dir/installer.bazelrc",
                "elsewhere/rc",
                "a,ro",
                'a"b',
                "a\nb",
                "a\rb",
                "a\n",
                "dir\n/rc",
                "-rc",
            )
            for index, name in enumerate(names):
                path = root / name
                path.parent.mkdir(exist_ok=True)
                path.write_text(f"common --test_env=CASE={index}\n")

            for idx, rc_value in enumerate(
                (*names, str(root / names[0]), "link/../rc")
            ):
                with self.subTest(rc_value=rc_value):
                    res = run_local(rc_value)
                    self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
                    # Execute the real container-side bash decoder against the bundle.
                    decode_dir = root / f"decode-rc-{idx}"
                    dec = self._run_container_decoder(
                        script,
                        stdin_file.read_bytes(),
                        decode_dir,
                        {"HAS_INSTALLER_USER_BAZELRC": "1"},
                    )
                    self.assertEqual(
                        dec.returncode, 0, dec.stderr.decode("utf-8", "replace")
                    )
                    self.assertEqual(
                        (decode_dir / "etc" / "orfs-installer.bazelrc").read_text(),
                        (root / rc_value).read_text(),
                    )
                    # The arguments must not depend on the path of the file.
                    self.assertEqual(
                        log_file.read_text().split("\0"),
                        plain_args[:image]
                        + ["-e", "HAS_INSTALLER_USER_BAZELRC=1", "--interactive"]
                        + plain_args[image:],
                    )

            for rc_value in ("missing.bazelrc", str(root)):
                with self.subTest(rc_value=rc_value):
                    res = run_local(rc_value)
                    self.assertEqual(res.returncode, 2)
                    self.assertIn("must be a readable file", res.stderr)
                    self.assertFalse(log_file.exists())

            # The file opens, but reading it fails.
            broken_dir = root / "broken-bin"
            broken_dir.mkdir()
            (broken_dir / "cat").write_text("#!/bin/sh\nexit 1\n")
            (broken_dir / "cat").chmod(0o755)
            res = run_local("rc", PATH=f"{broken_dir}{os.pathsep}{base_env['PATH']}")
            self.assertEqual(res.returncode, 2)
            self.assertIn("must be a readable file", res.stderr)
            self.assertFalse(log_file.exists())

    def test_local_runner_passes_optional_tls_ca_and_cache_auth_secrets(self):
        cred_helper = REPO_ROOT / "docker" / "bazel-cache-cred-helper"
        self.assertTrue(cred_helper.exists(), f"missing {cred_helper}")
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            clone = root / "clone"
            (clone / "test" / "installer").mkdir(parents=True)
            (clone / "docker").mkdir(parents=True)
            (clone / ".git").mkdir()
            shutil.copy2(LOCAL_SCRIPT, clone / "test" / "installer" / "local.sh")
            shutil.copy2(cred_helper, clone / "docker" / "bazel-cache-cred-helper")

            bin_dir = root / "bin"
            bin_dir.mkdir()
            log_file = root / "docker.log"
            stdin_file = root / "docker.stdin"
            fake_docker = bin_dir / "docker"
            fake_docker.write_text(
                "#!/bin/sh\n"
                f'printf "%s\\0" "$@" > "{log_file}"\n'
                f'cat > "{stdin_file}"\n'
            )
            fake_docker.chmod(0o755)

            base_env = self._clean_installer_env(bin_dir)

            rc_path = root / "cfg dir" / "installer.bazelrc"
            rc_path.parent.mkdir()
            rc_text = (
                "common --remote_cache=grpcs://cache.example.internal:443\n"
                "common --tls_certificate=/run/secrets/bazel-cache-ca\n"
                "common --credential_helper=cache.example.internal="
                "/usr/local/bin/bazel-cache-cred-helper\n"
            )
            rc_path.write_text(rc_text)

            ca_path = root / "a,b" / "ca.pem"
            ca_path.parent.mkdir()
            ca_text = (
                "-----BEGIN CERTIFICATE-----\n"
                "MIIBIjANBgkqhkiG9w0BAQEFAAOCAQ8AMIIBCgKCAQEAtest\n"
                "-----END CERTIFICATE-----\n"
            )
            ca_path.write_text(ca_text)

            auth_path = root / 'q"dir' / "token.jwt"
            auth_path.parent.mkdir()
            auth_token = "eyJhbGciOiJFZERTQSJ9.eyJzdWIiOiJkZXYifQ.sigvalue"
            auth_path.write_text(auth_token)

            def run_local(**extra_env):
                log_file.unlink(missing_ok=True)
                stdin_file.unlink(missing_ok=True)
                return subprocess.run(
                    ["bash", "clone/test/installer/local.sh", "ubuntu:24.04", "4"],
                    cwd=root,
                    env={**base_env, **extra_env},
                    stdin=subprocess.DEVNULL,
                    capture_output=True,
                    text=True,
                    check=False,
                )

            # All three files plus SHELLOPTS=xtrace must not leak the token.
            res = run_local(
                INSTALLER_USER_BAZELRC=str(rc_path),
                INSTALLER_BAZEL_CACHE_CA=str(ca_path),
                INSTALLER_BAZEL_CACHE_AUTH=str(auth_path),
                SHELLOPTS="xtrace",
            )
            self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
            self.assertNotIn(auth_token, res.stdout)
            self.assertNotIn(auth_token, res.stderr)
            b64_token = base64.b64encode(auth_token.encode("utf-8")).decode("ascii")
            self.assertNotIn(b64_token, res.stdout)
            self.assertNotIn(b64_token, res.stderr)

            args = log_file.read_text().split("\0")
            for secret_or_path in (
                auth_token,
                str(rc_path),
                str(ca_path),
                str(auth_path),
            ):
                self.assertFalse(
                    any(secret_or_path in arg for arg in args),
                    f"leaked {secret_or_path!r} in docker args",
                )
            self.assertIn("--interactive", args)
            self.assertIn("--tmpfs", args)
            self.assertIn("/run/secrets:mode=0755", args)
            self.assertIn("HAS_INSTALLER_USER_BAZELRC=1", args)
            self.assertIn("HAS_INSTALLER_BAZEL_CACHE_CA=1", args)
            self.assertIn("HAS_INSTALLER_BAZEL_CACHE_AUTH=1", args)

            script = args[-2]
            self.assertIn("chmod 0444 /run/secrets/bazel-cache-ca", script)
            self.assertIn("chown orfs:orfs /run/secrets/bazel-cache-auth", script)
            self.assertIn("chmod 0400 /run/secrets/bazel-cache-auth", script)
            self.assertIn(
                "install -o root -g root -m 0755 /src/docker/bazel-cache-cred-helper /usr/local/bin/bazel-cache-cred-helper",
                script,
            )

            # Execute the real bash decoder from container_script on the emitted bundle.
            dec_all = root / "decode-all"
            dec_res = self._run_container_decoder(
                script,
                stdin_file.read_bytes(),
                dec_all,
                {
                    "HAS_INSTALLER_USER_BAZELRC": "1",
                    "HAS_INSTALLER_BAZEL_CACHE_CA": "1",
                    "HAS_INSTALLER_BAZEL_CACHE_AUTH": "1",
                },
            )
            self.assertEqual(
                dec_res.returncode, 0, dec_res.stderr.decode("utf-8", "replace")
            )
            self.assertEqual(
                (dec_all / "etc" / "orfs-installer.bazelrc").read_text(), rc_text
            )
            self.assertEqual(
                (dec_all / "run" / "secrets" / "bazel-cache-ca").read_text(), ca_text
            )
            self.assertEqual(
                (dec_all / "run" / "secrets" / "bazel-cache-auth").read_text(),
                auth_token,
            )
            self.assertEqual(
                (dec_all / "run" / "secrets" / "bazel-cache-auth").stat().st_mode
                & 0o777,
                0o600,
            )

            # Decoder fails fast on empty, truncated (missing END), missing item, or unknown item.
            b64_ca = base64.b64encode(ca_text.encode("utf-8")).decode("ascii")
            for label, payload, flags, expected_err in (
                (
                    "empty",
                    b"",
                    {"HAS_INSTALLER_BAZEL_CACHE_AUTH": "1"},
                    "Truncated installer stdin bundle",
                ),
                (
                    "truncated-no-end",
                    f"auth {b64_token}\n".encode("ascii"),
                    {"HAS_INSTALLER_BAZEL_CACHE_AUTH": "1"},
                    "Truncated installer stdin bundle",
                ),
                (
                    "missing-declared-item",
                    b"END\n",
                    {"HAS_INSTALLER_BAZEL_CACHE_CA": "1"},
                    "Missing ca in installer stdin bundle",
                ),
                (
                    "unknown-item",
                    f"ca {b64_ca}\nbogus Zm9v\nEND\n".encode("ascii"),
                    {"HAS_INSTALLER_BAZEL_CACHE_CA": "1"},
                    "Unexpected installer stdin item: bogus",
                ),
            ):
                with self.subTest(decoder_error=label):
                    bad_dec = self._run_container_decoder(
                        script, payload, root / f"decode-err-{label}", flags
                    )
                    self.assertEqual(bad_dec.returncode, 2)
                    self.assertIn(
                        expected_err, bad_dec.stderr.decode("utf-8", "replace")
                    )

            # Auth-only works without bazelrc or CA.
            auth_only = run_local(INSTALLER_BAZEL_CACHE_AUTH=str(auth_path))
            self.assertEqual(
                auth_only.returncode, 0, auth_only.stdout + auth_only.stderr
            )
            ao_args = log_file.read_text().split("\0")
            self.assertIn("HAS_INSTALLER_BAZEL_CACHE_AUTH=1", ao_args)
            self.assertNotIn("HAS_INSTALLER_BAZEL_CACHE_CA=1", ao_args)
            self.assertNotIn("HAS_INSTALLER_USER_BAZELRC=1", ao_args)
            self.assertIn("/run/secrets:mode=0755", ao_args)
            ao_dec = self._run_container_decoder(
                ao_args[-2],
                stdin_file.read_bytes(),
                root / "decode-auth-only",
                {"HAS_INSTALLER_BAZEL_CACHE_AUTH": "1"},
            )
            self.assertEqual(ao_dec.returncode, 0)
            self.assertEqual(
                (
                    root / "decode-auth-only" / "run" / "secrets" / "bazel-cache-auth"
                ).read_text(),
                auth_token,
            )

            # Auth inside the repository checkout (direct file or symlink, including
            # trailing-newline names) is rejected.
            in_repo_auth = clone / "leaked-token.jwt"
            in_repo_auth.write_text(auth_token)
            ext_link_to_repo = root / "link-into-repo.jwt"
            ext_link_to_repo.symlink_to(in_repo_auth)
            ext_nl_link_to_repo = root / "link-into-repo\n"
            ext_nl_link_to_repo.symlink_to(in_repo_auth)
            repo_link_to_ext = clone / "link-out.jwt"
            repo_link_to_ext.symlink_to(auth_path)
            for label, bad_auth in (
                ("inside-repo", in_repo_auth),
                ("symlink-into-repo", ext_link_to_repo),
                ("newline-symlink-into-repo", ext_nl_link_to_repo),
                ("symlink-inside-repo", repo_link_to_ext),
            ):
                with self.subTest(rejected_auth=label):
                    bad = run_local(INSTALLER_BAZEL_CACHE_AUTH=str(bad_auth))
                    self.assertEqual(bad.returncode, 2)
                    self.assertIn("repository checkout", bad.stderr)
                    self.assertFalse(log_file.exists())

            # Missing or directory CA/auth paths fail fast before invoking docker.
            for env_var in ("INSTALLER_BAZEL_CACHE_CA", "INSTALLER_BAZEL_CACHE_AUTH"):
                for label, bad_path in (
                    ("missing", root / "missing-file"),
                    ("directory", root),
                ):
                    with self.subTest(var=env_var, kind=label):
                        bad = run_local(**{env_var: str(bad_path)})
                        self.assertEqual(bad.returncode, 2)
                        self.assertIn("must be a readable file", bad.stderr)
                        self.assertFalse(log_file.exists())

            # CA-only works even when docker/bazel-cache-cred-helper is absent.
            (clone / "docker" / "bazel-cache-cred-helper").unlink()
            ca_only = run_local(INSTALLER_BAZEL_CACHE_CA=str(ca_path))
            self.assertEqual(ca_only.returncode, 0, ca_only.stdout + ca_only.stderr)
            co_args = log_file.read_text().split("\0")
            self.assertIn("HAS_INSTALLER_BAZEL_CACHE_CA=1", co_args)
            self.assertNotIn("HAS_INSTALLER_BAZEL_CACHE_AUTH=1", co_args)
            self.assertIn("/run/secrets:mode=0755", co_args)
            co_dec = self._run_container_decoder(
                co_args[-2],
                stdin_file.read_bytes(),
                root / "decode-ca-only",
                {"HAS_INSTALLER_BAZEL_CACHE_CA": "1"},
            )
            self.assertEqual(co_dec.returncode, 0)
            self.assertEqual(
                (
                    root / "decode-ca-only" / "run" / "secrets" / "bazel-cache-ca"
                ).read_text(),
                ca_text,
            )

            # Missing docker/bazel-cache-cred-helper still fails when auth is requested.
            missing_helper = run_local(INSTALLER_BAZEL_CACHE_AUTH=str(auth_path))
            self.assertEqual(missing_helper.returncode, 2)
            self.assertIn("bazel-cache-cred-helper", missing_helper.stderr)
            self.assertFalse(log_file.exists())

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
