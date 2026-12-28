"""Automated tests for Gitleaks gates and local hook installation."""

from __future__ import annotations

import json
import os
import stat
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

TESTS_DIR = Path(__file__).resolve().parent
REPO_ROOT = TESTS_DIR.parent
if str(TESTS_DIR) not in sys.path:
    sys.path.insert(0, str(TESTS_DIR))

from gitleaks_stub import install_gitleaks_stub, with_gitleaks_stub

GITLEAKS_SCAN = REPO_ROOT / "skill" / "scripts" / "gitleaks_scan.py"
INSTALL_HOOKS = REPO_ROOT / "skill" / "scripts" / "install_hooks.py"
SECURITY_AUDIT = REPO_ROOT / "skill" / "scripts" / "security_audit.py"
SENTINEL_SECRET = "SHOULD_NEVER_BE_PRINTED_BY_SKILL"


def _git_env() -> dict[str, str]:
    env = os.environ.copy()
    env["GIT_AUTHOR_NAME"] = "Test User"
    env["GIT_AUTHOR_EMAIL"] = "test@example.com"
    env["GIT_COMMITTER_NAME"] = "Test User"
    env["GIT_COMMITTER_EMAIL"] = "test@example.com"
    return env


def _git(cwd: Path, *args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["git", "-C", str(cwd), *args],
        env=_git_env(),
        capture_output=True,
        text=True,
        check=True,
    )


class TestGitleaksAndHooks(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory(prefix="gms-glk-hook-test-")
        self.tmp_path = Path(self._tmp.name)
        self.stub = install_gitleaks_stub(self.tmp_path / "stub-bin")
        self.env = with_gitleaks_stub(_git_env(), self.stub)

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def _new_repo(self, name: str) -> Path:
        bare = self.tmp_path / f"{name}-remote.git"
        bare.mkdir()
        _git(bare, "init", "--bare")
        work = self.tmp_path / name
        subprocess.run(
            ["git", "clone", str(bare), str(work)],
            env=_git_env(),
            capture_output=True,
            text=True,
            check=True,
        )
        (work / "README.md").write_text("# Target\n", encoding="utf-8")
        _git(work, "add", "README.md")
        _git(work, "commit", "-m", "Initial commit")
        return work

    def _scan(self, repo: Path, mode: str, *, env: dict[str, str] | None = None, stdin: str = "") -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            [sys.executable, str(GITLEAKS_SCAN), "--repo", str(repo), "--mode", mode, "--json"],
            env=env or self.env,
            input=stdin,
            capture_output=True,
            text=True,
            check=False,
        )

    def test_glk_001_probe_reports_without_blocking(self) -> None:
        repo = self._new_repo("probe")
        env = dict(self.env)
        env["GITLEAKS_STUB_LEAK"] = "1"
        proc = self._scan(repo, "probe", env=env)
        self.assertEqual(proc.returncode, 0, msg=proc.stderr)
        data = json.loads(proc.stdout)
        self.assertEqual(data["status"], "reported")
        self.assertFalse(data["blocking"])
        self.assertNotIn(SENTINEL_SECRET, proc.stdout + proc.stderr)

    def test_glk_002_history_baselines_without_blocking(self) -> None:
        repo = self._new_repo("history")
        env = dict(self.env)
        env["GITLEAKS_STUB_LEAK"] = "1"
        proc = self._scan(repo, "history", env=env)
        self.assertEqual(proc.returncode, 0, msg=proc.stderr)
        data = json.loads(proc.stdout)
        self.assertEqual(data["status"], "reported")
        baseline = Path(data["baseline_path"])
        self.assertTrue(baseline.is_file())
        self.assertTrue(
            Path(os.path.realpath(baseline)).is_relative_to(Path(os.path.realpath(repo / ".git")))
        )
        self.assertNotIn(SENTINEL_SECRET, baseline.read_text(encoding="utf-8"))

    def test_glk_003_staged_blocks_on_finding_or_missing_scanner(self) -> None:
        repo = self._new_repo("staged")
        leak_env = dict(self.env)
        leak_env["GITLEAKS_STUB_LEAK"] = "1"
        blocked = self._scan(repo, "staged", env=leak_env)
        self.assertNotEqual(blocked.returncode, 0)
        self.assertEqual(json.loads(blocked.stdout)["status"], "blocked")

        missing_env = _git_env()
        missing_env["GMS_GITLEAKS_BIN"] = str(self.tmp_path / "missing-gitleaks")
        missing = self._scan(repo, "staged", env=missing_env)
        self.assertNotEqual(missing.returncode, 0)
        missing_data = json.loads(missing.stdout)
        self.assertEqual(missing_data["status"], "blocked")
        self.assertIn("brew install gitleaks", missing_data["install_hint"])
        self.assertIn("does not install Gitleaks automatically", missing_data["install_hint"])

    def test_glk_004_push_blocks_and_never_prints_secret(self) -> None:
        repo = self._new_repo("push-gate")
        sha = _git(repo, "rev-parse", "HEAD").stdout.strip()
        stdin = f"refs/heads/master {sha} refs/heads/master {'0' * 40}\n"
        env = dict(self.env)
        env["GITLEAKS_STUB_LEAK"] = "1"
        proc = self._scan(repo, "push", env=env, stdin=stdin)
        self.assertNotEqual(proc.returncode, 0)
        self.assertEqual(json.loads(proc.stdout)["status"], "blocked")
        self.assertNotIn(SENTINEL_SECRET, proc.stdout + proc.stderr)

    def test_glk_005_history_only_regex_finding_does_not_block_commit_audit(self) -> None:
        repo = self._new_repo("history-audit")
        secret_file = repo / "old_key.txt"
        secret_file.write_text("-----BEGIN " + "RSA PRIVATE KEY-----\nfake\n", encoding="utf-8")
        _git(repo, "add", "old_key.txt")
        _git(repo, "commit", "-m", "Add historical key")
        secret_file.unlink()
        _git(repo, "add", "-A")
        _git(repo, "commit", "-m", "Remove historical key")
        (repo / "clean.py").write_text("VALUE = 1\n", encoding="utf-8")
        _git(repo, "add", "clean.py")

        proc = subprocess.run(
            [
                sys.executable,
                str(SECURITY_AUDIT),
                "--repo",
                str(repo),
                "--visibility",
                "public",
                "--json",
            ],
            env=self.env,
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(proc.returncode, 0, msg=proc.stderr + proc.stdout)
        data = json.loads(proc.stdout)
        self.assertTrue(data["audit_passed"])
        self.assertFalse(data["history_findings_block_commit"])
        self.assertTrue(any(f["location"] == "git_history" for f in data["findings"]))

    def test_glk_006_real_gitleaks_staged_scan_when_installed(self) -> None:
        real_bin = None
        for candidate in ("/opt/homebrew/bin/gitleaks", "/usr/local/bin/gitleaks"):
            if Path(candidate).is_file():
                real_bin = candidate
                break
        if real_bin is None:
            self.skipTest("Real Gitleaks is not installed on this machine")

        repo = self._new_repo("real-gitleaks")
        env = _git_env()
        env["GMS_GITLEAKS_BIN"] = real_bin
        proc = self._scan(repo, "staged", env=env)
        self.assertEqual(proc.returncode, 0, msg=proc.stderr + proc.stdout)
        data = json.loads(proc.stdout)
        self.assertTrue(data["gitleaks_available"])
        self.assertEqual(data["status"], "passed")

    def test_hok_001_preview_does_not_install_hooks(self) -> None:
        repo = self._new_repo("hook-preview")
        proc = subprocess.run(
            [sys.executable, str(INSTALL_HOOKS), "--repo", str(repo), "--json"],
            env=self.env,
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(proc.returncode, 0, msg=proc.stderr)
        data = json.loads(proc.stdout)
        self.assertEqual(data["status"], "preview")
        self.assertFalse((repo / ".git" / "hooks" / "pre-commit").exists())
        self.assertFalse((repo / "pre-commit").exists())

    def test_hok_002_apply_requires_confirmation_and_installs_local_hooks_only(self) -> None:
        repo = self._new_repo("hook-apply")
        denied = subprocess.run(
            [sys.executable, str(INSTALL_HOOKS), "--repo", str(repo), "--apply", "--json"],
            env=self.env,
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertNotEqual(denied.returncode, 0)

        proc = subprocess.run(
            [
                sys.executable,
                str(INSTALL_HOOKS),
                "--repo",
                str(repo),
                "--apply",
                "--confirm-install",
                "--json",
            ],
            env=self.env,
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(proc.returncode, 0, msg=proc.stderr)
        pre_commit = repo / ".git" / "hooks" / "pre-commit"
        pre_push = repo / ".git" / "hooks" / "pre-push"
        self.assertTrue(pre_commit.is_file())
        self.assertTrue(pre_push.is_file())
        self.assertTrue(pre_commit.stat().st_mode & stat.S_IXUSR)
        self.assertFalse((repo / ".githooks").exists())
        self.assertFalse((repo / "pre-commit").exists())
        self.assertIn("github-management-skill managed hook", pre_commit.read_text(encoding="utf-8"))

        hook_env = dict(self.env)
        hook_env["GITLEAKS_STUB_LEAK"] = "1"
        hook_proc = subprocess.run(
            [str(pre_commit)],
            cwd=str(repo),
            env=hook_env,
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertNotEqual(hook_proc.returncode, 0)

    def test_hok_003_unmanaged_existing_hook_is_preserved(self) -> None:
        repo = self._new_repo("hook-preserve")
        existing = repo / ".git" / "hooks" / "pre-commit"
        existing.write_text("#!/usr/bin/env bash\necho custom\n", encoding="utf-8")
        os.chmod(existing, 0o755)
        before = existing.read_text(encoding="utf-8")

        proc = subprocess.run(
            [
                sys.executable,
                str(INSTALL_HOOKS),
                "--repo",
                str(repo),
                "--apply",
                "--confirm-install",
                "--json",
            ],
            env=self.env,
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(proc.returncode, 0, msg=proc.stderr)
        data = json.loads(proc.stdout)
        self.assertIn("pre-commit", data["skipped_hooks"])
        self.assertEqual(existing.read_text(encoding="utf-8"), before)
        self.assertTrue((repo / ".git" / "hooks" / "pre-push").is_file())


if __name__ == "__main__":
    unittest.main()
