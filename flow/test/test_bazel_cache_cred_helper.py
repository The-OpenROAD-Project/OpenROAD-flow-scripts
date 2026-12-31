#!/usr/bin/env python3
"""Tests for docker/bazel-cache-cred-helper and Dockerfile.builder secret mounts."""

import json
import os
import stat
import subprocess
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
CRED_HELPER = REPO_ROOT / "docker" / "bazel-cache-cred-helper"
DOCKERFILE_BUILDER = REPO_ROOT / "docker" / "Dockerfile.builder"
DOCKERIGNORE = REPO_ROOT / ".dockerignore"


class TestBazelCacheCredHelper(unittest.TestCase):
    def _run_helper(
        self,
        secret_path,
        *,
        args=("get",),
        stdin_text='{"uri":"grpcs://cache.example.test:443"}\n',
    ):
        env = dict(os.environ)
        env["BAZEL_CACHE_AUTH_FILE"] = str(secret_path)
        return subprocess.run(
            [str(CRED_HELPER), *args],
            input=stdin_text,
            env=env,
            capture_output=True,
            text=True,
            check=False,
        )

    def test_helper_is_executable(self):
        self.assertTrue(CRED_HELPER.is_file(), f"missing {CRED_HELPER}")
        self.assertTrue(CRED_HELPER.stat().st_mode & stat.S_IXUSR)

    def test_present_token_without_newline(self):
        with tempfile.TemporaryDirectory() as tmp:
            secret = Path(tmp) / "token"
            secret.write_bytes(b"eyJhbGciOiJFZERTQSJ9.payload.sig")
            res = self._run_helper(secret)
            self.assertEqual(res.returncode, 0, res.stderr)
            self.assertEqual(res.stderr, "")
            self.assertEqual(
                json.loads(res.stdout),
                {
                    "headers": {
                        "Authorization": ["Bearer eyJhbGciOiJFZERTQSJ9.payload.sig"]
                    }
                },
            )

    def test_token_with_trailing_newlines(self):
        for raw in (
            b"secret-token-lf\n",
            b"secret-token-crlf\r\n",
            b"secret-token-multi\n\n",
        ):
            expected = raw.decode().rstrip("\r\n")
            with self.subTest(raw=raw), tempfile.TemporaryDirectory() as tmp:
                secret = Path(tmp) / "token"
                secret.write_bytes(raw)
                res = self._run_helper(secret)
                self.assertEqual(res.returncode, 0, res.stderr)
                self.assertEqual(res.stderr, "")
                self.assertEqual(
                    json.loads(res.stdout),
                    {"headers": {"Authorization": [f"Bearer {expected}"]}},
                )

    def test_empty_and_whitespace_only_files_return_empty_json(self):
        for raw in (b"", b"\n", b"\r\n", b"   \n"):
            with self.subTest(raw=raw), tempfile.TemporaryDirectory() as tmp:
                secret = Path(tmp) / "token"
                secret.write_bytes(raw)
                res = self._run_helper(secret)
                self.assertEqual(res.returncode, 0, res.stderr)
                self.assertEqual(res.stderr, "")
                self.assertEqual(json.loads(res.stdout), {})

    def test_missing_file_returns_empty_json(self):
        with tempfile.TemporaryDirectory() as tmp:
            res = self._run_helper(Path(tmp) / "does-not-exist")
            self.assertEqual(res.returncode, 0, res.stderr)
            self.assertEqual(res.stderr, "")
            self.assertEqual(json.loads(res.stdout), {})

    def test_inherited_shell_options_do_not_show_the_token(self):
        with tempfile.TemporaryDirectory() as tmp:
            # A relative name that cat would read as an option.
            (Path(tmp) / "-n").write_text("traced-secret\n", encoding="utf-8")
            res = subprocess.run(
                ["bash", str(CRED_HELPER), "get"],
                input="{}\n",
                cwd=tmp,
                env=dict(os.environ, SHELLOPTS="xtrace", BAZEL_CACHE_AUTH_FILE="-n"),
                capture_output=True,
                text=True,
                check=False,
            )
        self.assertEqual(res.returncode, 0, res.stderr)
        self.assertNotIn("traced-secret", res.stderr)
        self.assertEqual(
            json.loads(res.stdout),
            {"headers": {"Authorization": ["Bearer traced-secret"]}},
        )

    def test_special_json_characters_are_escaped(self):
        token = 'tok&with"quote\\slash'
        with tempfile.TemporaryDirectory() as tmp:
            secret = Path(tmp) / "token"
            secret.write_text(token + "\n", encoding="utf-8")
            res = self._run_helper(secret)
            self.assertEqual(res.returncode, 0, res.stderr)
            self.assertEqual(
                json.loads(res.stdout),
                {"headers": {"Authorization": [f"Bearer {token}"]}},
            )

    def test_invalid_tokens_fail_without_leaking_secret(self):
        cases = (
            ("embedded_newline", b"first-secret-part\nsecond-secret-part\n"),
            ("nul_bytes", b"first-secret\x00second-secret\x00"),
            ("leading_space", b" leading-secret\n"),
            ("embedded_space", b"Bearer embedded-secret\n"),
        )
        for label, raw in cases:
            with self.subTest(case=label), tempfile.TemporaryDirectory() as tmp:
                secret = Path(tmp) / "token"
                secret.write_bytes(raw)
                res = self._run_helper(secret)
                self.assertEqual(res.returncode, 1, res.stderr)
                self.assertEqual(res.stdout, "")
                self.assertIn("invalid token", res.stderr)
                self.assertNotIn("secret", res.stderr.replace("secret file", ""))

    def test_drains_large_stdin_and_accepts_no_args(self):
        with tempfile.TemporaryDirectory() as tmp:
            secret = Path(tmp) / "token"
            secret.write_text("drain-token\n", encoding="utf-8")
            stdin_file = Path(tmp) / "stdin.json"
            payload = json.dumps(
                {"uri": "grpcs://cache.example.test/" + "a" * 262144}
            ).encode("utf-8")
            stdin_file.write_bytes(payload)
            env = dict(os.environ, BAZEL_CACHE_AUTH_FILE=str(secret))
            with stdin_file.open("rb") as fh:
                res = subprocess.run(
                    [str(CRED_HELPER)],
                    stdin=fh,
                    env=env,
                    capture_output=True,
                    text=True,
                    check=False,
                )
                consumed = fh.tell()
            self.assertEqual(res.returncode, 0, res.stderr)
            self.assertEqual(consumed, len(payload))
            self.assertEqual(
                json.loads(res.stdout),
                {"headers": {"Authorization": ["Bearer drain-token"]}},
            )

    def test_rejects_unknown_subcommand_and_non_regular_paths(self):
        with tempfile.TemporaryDirectory() as tmp:
            secret = Path(tmp) / "token"
            secret.write_text("ok-token", encoding="utf-8")
            bad_cmd = self._run_helper(secret, args=("put",))
            self.assertNotEqual(bad_cmd.returncode, 0)
            self.assertEqual(bad_cmd.stdout, "")

            dir_res = self._run_helper(Path(tmp))
            self.assertNotEqual(dir_res.returncode, 0)
            self.assertEqual(dir_res.stdout, "")

            dangling = Path(tmp) / "dangling"
            dangling.symlink_to(Path(tmp) / "missing-target")
            link_res = self._run_helper(dangling)
            self.assertNotEqual(link_res.returncode, 0)
            self.assertEqual(link_res.stdout, "")

            if os.geteuid() != 0:
                unreadable = Path(tmp) / "unreadable"
                unreadable.write_text("hidden-token", encoding="utf-8")
                unreadable.chmod(0o000)
                try:
                    perm_res = self._run_helper(unreadable)
                finally:
                    unreadable.chmod(0o600)
                self.assertNotEqual(perm_res.returncode, 0)
                self.assertEqual(perm_res.stdout, "")
                self.assertNotIn("hidden-token", perm_res.stderr)


class TestDockerfileBuilderMounts(unittest.TestCase):
    def _stage_text(self, stage_name):
        text = DOCKERFILE_BUILDER.read_text(encoding="utf-8")
        marker = f"AS {stage_name}\n"
        start = text.index(marker) + len(marker)
        next_from = text.find("\nFROM ", start)
        return text[start:] if next_from == -1 else text[start:next_from]

    def test_tools_builder_stays_isolated_without_bazel_secrets_or_caches(self):
        tools_stage = self._stage_text("orfs-tools-builder")
        for forbidden in (
            "bazelrc",
            "bazel-cache-auth",
            "bazel-cache-ca",
            "bazel-cache-cred-helper",
            "type=secret",
            "type=cache",
        ):
            self.assertNotIn(forbidden, tools_stage)

    def test_openroad_builder_installs_helper_mounts_and_exit_cleanup(self):
        or_stage = self._stage_text("orfs-openroad-builder")
        self.assertIn(
            "COPY --link --chmod=0755 docker/bazel-cache-cred-helper /usr/local/bin/bazel-cache-cred-helper",
            or_stage,
        )
        for required in (
            "--mount=type=cache,target=/root/.cache/bazel-disk-cache",
            "--mount=type=cache,target=/root/.cache/bazel-repository-cache",
            "--mount=type=cache,target=/root/.cache/bazelisk",
            "--mount=type=secret,id=bazelrc,target=/OpenROAD-flow-scripts/tools/OpenROAD/user.bazelrc,mode=0400,required=false",
            "--mount=type=secret,id=bazel-cache-auth,target=/run/secrets/bazel-cache-auth,mode=0400,required=false",
            "--mount=type=secret,id=bazel-cache-ca,target=/run/secrets/bazel-cache-ca,mode=0444,required=false",
            "trap cleanup EXIT",
            "bazelisk shutdown",
            "rm -rf /root/.cache/bazel tools/OpenROAD/bazel-* tools/OpenROAD/build build_openroad.log",
        ):
            self.assertIn(required, or_stage)
        self.assertEqual(or_stage.count("trap cleanup EXIT"), 1)
        # The trap comes after the argument checks, so a failed check does not
        # start Bazelisk through the cleanup.
        self.assertIn(
            'trap cleanup EXIT\nOPENROAD_VERSION="${openroadVersion}" \\\n'
            "./build_openroad.sh",
            or_stage,
        )

    def test_dockerignore_excludes_user_bazelrc_paths(self):
        lines = {
            line.strip()
            for line in DOCKERIGNORE.read_text(encoding="utf-8").splitlines()
            if line.strip() and not line.lstrip().startswith("#")
        }
        self.assertIn("user.bazelrc", lines)
        self.assertIn("tools/OpenROAD/user.bazelrc", lines)


if __name__ == "__main__":
    unittest.main()
