"""Automated tests for SEC-001..SEC-005, COM-001..COM-004, and SAF-001..SAF-002."""

from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
TOOLS_DIR = REPO_ROOT / "tools"
if str(TOOLS_DIR) not in sys.path:
    sys.path.insert(0, str(TOOLS_DIR))

from harness_manager import install_skill

TESTS_DIR = Path(__file__).resolve().parent
if str(TESTS_DIR) not in sys.path:
    sys.path.insert(0, str(TESTS_DIR))

from gitleaks_stub import install_gitleaks_stub, with_gitleaks_stub

VERIFY_REPO = REPO_ROOT / "skill" / "scripts" / "verify_repo.sh"
VERIFY_REMOTE = REPO_ROOT / "skill" / "scripts" / "verify_remote.sh"
SECURITY_AUDIT = REPO_ROOT / "skill" / "scripts" / "security_audit.py"
SAFE_COMMIT = REPO_ROOT / "skill" / "scripts" / "safe_commit.py"

# Dynamically assembled synthetic sentinel tokens so this test file itself never embeds literal token strings
SENTINEL_GH_TOKEN = "ghp_" + "Sent1nelT0kenValue9876543210AbCd"
SENTINEL_PEM_HEADER = "-----BEGIN " + "RSA PRIVATE KEY-----"
SENTINEL_PASSWORD = "UltraSecretValue9988776655"


_GITLEAKS_STUB: Path | None = None


def _git_env(extra_path: Path | None = None) -> dict[str, str]:
    env = os.environ.copy()
    env["GIT_AUTHOR_NAME"] = "Test User"
    env["GIT_AUTHOR_EMAIL"] = "test@example.com"
    env["GIT_COMMITTER_NAME"] = "Test User"
    env["GIT_COMMITTER_EMAIL"] = "test@example.com"
    if extra_path is not None:
        env["PATH"] = f"{extra_path}:{env.get('PATH', '')}"
    if _GITLEAKS_STUB is not None:
        env = with_gitleaks_stub(env, _GITLEAKS_STUB)
    return env


def _git(cwd: Path, *args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["git", "-C", str(cwd), *args],
        env=_git_env(),
        capture_output=True,
        text=True,
        check=True,
    )


class TestSecurityCommitAndSafety(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory(prefix="gms-sec-com-test-")
        self.tmp_path = Path(self._tmp.name)
        self.approval_dir = self.tmp_path / "approvals"
        self.gitleaks_stub = install_gitleaks_stub(self.tmp_path / "stub-bin")
        global _GITLEAKS_STUB
        _GITLEAKS_STUB = self.gitleaks_stub

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def _new_repo(self, name: str = "target-repo", *, with_initial_commit: bool = True) -> tuple[Path, Path]:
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
        if with_initial_commit:
            (work / ".gitignore").write_text(".DS_Store\n.env\n", encoding="utf-8")
            (work / "README.md").write_text("# Target Repo\n", encoding="utf-8")
            _git(work, "add", ".gitignore", "README.md")
            _git(work, "commit", "-m", "Initial clean commit")
        return work, bare

    def _run_audit(
        self,
        repo: Path,
        visibility: str = "public",
        *,
        write_approval: bool = False,
        script_path: Path = SECURITY_AUDIT,
        env: dict[str, str] | None = None,
    ) -> subprocess.CompletedProcess[str]:
        cmd = [
            sys.executable,
            str(script_path),
            "--repo",
            str(repo),
            "--visibility",
            visibility,
            "--approval-dir",
            str(self.approval_dir),
            "--json",
        ]
        if write_approval:
            cmd.append("--write-approval")
        return subprocess.run(
            cmd,
            env=env or _git_env(),
            capture_output=True,
            text=True,
            check=False,
        )

    def _run_commit(
        self,
        repo: Path,
        approval_file: Path | None,
        message: str,
        *,
        confirm: bool = True,
        script_path: Path = SAFE_COMMIT,
        env: dict[str, str] | None = None,
    ) -> subprocess.CompletedProcess[str]:
        cmd = [
            sys.executable,
            str(script_path),
            "--repo",
            str(repo),
            "--message",
            message,
            "--json",
        ]
        if approval_file is not None:
            cmd.extend(["--approval-file", str(approval_file)])
        if confirm:
            cmd.append("--confirm-commit")
        return subprocess.run(
            cmd,
            env=env or _git_env(),
            capture_output=True,
            text=True,
            check=False,
        )

    def test_sec_001_working_tree_and_staged_secrets_classified_and_blocked(self) -> None:
        repo, _ = self._new_repo("sec001")
        (repo / "config.py").write_text(f'TOKEN = "{SENTINEL_GH_TOKEN}"\n', encoding="utf-8")
        (repo / "settings.py").write_text(f'db_password = "{SENTINEL_PASSWORD}"\n', encoding="utf-8")

        # Public blocks both confirmed secret and suspected issue
        proc_pub = self._run_audit(repo, "public")
        self.assertNotEqual(proc_pub.returncode, 0)
        data_pub = json.loads(proc_pub.stdout)
        self.assertFalse(data_pub["audit_passed"])
        self.assertGreaterEqual(data_pub["counts"]["confirmed secret"], 1)
        self.assertGreaterEqual(data_pub["counts"]["suspected issue"], 1)

        # Remove confirmed secret, keep only suspected issue: Public blocks, Private flags without blocking
        (repo / "config.py").unlink()
        proc_pub2 = self._run_audit(repo, "public")
        self.assertNotEqual(proc_pub2.returncode, 0)
        proc_priv = self._run_audit(repo, "private")
        self.assertEqual(proc_priv.returncode, 0, msg=proc_priv.stderr)
        data_priv = json.loads(proc_priv.stdout)
        self.assertGreaterEqual(data_priv["counts"]["suspected issue"], 1)

    def test_sec_002_staged_index_secret_caught_even_if_deleted_from_worktree(self) -> None:
        repo, _ = self._new_repo("sec002")
        leak = repo / "app.py"
        leak.write_text(f'API = "{SENTINEL_GH_TOKEN}"\n', encoding="utf-8")
        _git(repo, "add", "app.py")

        # Attacker/user deletes secret from working tree without re-staging (classic TOCTOU bypass)
        leak.write_text('API = "clean"\n', encoding="utf-8")

        proc = self._run_audit(repo, "public", write_approval=True)
        self.assertNotEqual(proc.returncode, 0)
        data = json.loads(proc.stdout)
        self.assertFalse(data["audit_passed"])
        self.assertIsNone(data["approval_file"])
        self.assertTrue(
            any(
                f["location"] == "staged_index" and f["classification"] == "confirmed secret"
                for f in data["findings"]
            )
        )

    def test_sec_003_sensitive_file_in_gitignore_but_already_tracked_is_blocked(self) -> None:
        repo, _ = self._new_repo("sec003")
        # .env is listed in .gitignore, but force-added into Git tracking
        env_file = repo / ".env"
        env_file.write_text("APP_MODE=prod\n", encoding="utf-8")
        _git(repo, "add", "-f", ".env")

        proc = self._run_audit(repo, "private")
        self.assertNotEqual(proc.returncode, 0)
        data = json.loads(proc.stdout)
        self.assertFalse(data["audit_passed"])
        self.assertTrue(
            any(
                f["path"] == ".env"
                and f["classification"] == "detected issue"
                and f["tracked_despite_gitignore"] is True
                for f in data["findings"]
            )
        )

    def test_sec_004_deleted_secret_in_git_history_reported_without_blocking_commit(self) -> None:
        repo, _ = self._new_repo("sec004")
        key_file = repo / "old_key.txt"
        key_file.write_text(f"{SENTINEL_PEM_HEADER}\nfakebody\n", encoding="utf-8")
        _git(repo, "add", "old_key.txt")
        _git(repo, "commit", "-m", "Accidentally add key")

        # Remove file in a later commit; working tree and index are now clean
        key_file.unlink()
        _git(repo, "add", "-A")
        _git(repo, "commit", "-m", "Remove key file")

        proc = self._run_audit(repo, "public")
        self.assertEqual(proc.returncode, 0, msg=proc.stderr + proc.stdout)
        data = json.loads(proc.stdout)
        self.assertTrue(data["audit_passed"])
        self.assertFalse(data["history_findings_block_commit"])
        hist_findings = [
            f for f in data["findings"]
            if f["location"] == "git_history" and f["classification"] == "confirmed secret"
        ]
        self.assertTrue(hist_findings)
        self.assertIsNotNone(hist_findings[0]["commit"])

    def test_sec_005_redaction_contract_never_prints_secret_values(self) -> None:
        repo, _ = self._new_repo("sec005")
        (repo / "leak.txt").write_text(
            f"{SENTINEL_GH_TOKEN}\n{SENTINEL_PEM_HEADER}\ndb_password={SENTINEL_PASSWORD}\n",
            encoding="utf-8",
        )
        proc = self._run_audit(repo, "public", write_approval=True)
        self.assertNotEqual(proc.returncode, 0)
        combined = proc.stdout + "\n" + proc.stderr
        for sentinel in (SENTINEL_GH_TOKEN, SENTINEL_PEM_HEADER, SENTINEL_PASSWORD):
            self.assertNotIn(sentinel, combined)

    def test_com_001_002_003_004_commit_guard_approval_binding_and_preservation(self) -> None:
        repo, _ = self._new_repo("com-flow")
        (repo / "feature.py").write_text("def greet():\n    return 'hello'\n", encoding="utf-8")
        unrelated = repo / "README.md"
        unrelated.write_text("# Target Repo\nUnrelated unstaged edit by user.\n", encoding="utf-8")
        unrelated_hash_before = hashlib.sha256(unrelated.read_bytes()).hexdigest()

        _git(repo, "add", "feature.py")

        # COM-001: Commit without approval file fails closed
        proc_no_approval = self._run_commit(repo, None, "Add feature", confirm=True)
        self.assertNotEqual(proc_no_approval.returncode, 0)

        # Issue valid approval token for exact staged state
        audit_proc = self._run_audit(repo, "public", write_approval=True)
        self.assertEqual(audit_proc.returncode, 0, msg=audit_proc.stderr)
        audit_data = json.loads(audit_proc.stdout)
        approval_path = Path(audit_data["approval_file"])
        self.assertTrue(approval_path.is_file())
        # Approval file must live outside the target repository
        self.assertNotIn(str(repo), str(approval_path))

        # COM-003: Commit without explicit --confirm-commit fails closed
        proc_no_confirm = self._run_commit(repo, approval_path, "Add feature", confirm=False)
        self.assertNotEqual(proc_no_confirm.returncode, 0)
        self.assertIn("--confirm-commit", proc_no_confirm.stderr)

        # COM-002: Modifying staged content after approval invalidates token and blocks commit
        (repo / "feature.py").write_text("def greet():\n    return 'modified'\n", encoding="utf-8")
        _git(repo, "add", "feature.py")
        proc_stale = self._run_commit(repo, approval_path, "Add feature", confirm=True)
        self.assertNotEqual(proc_stale.returncode, 0)
        self.assertIn("Staged content changed", proc_stale.stderr)

        # Re-audit updated staged content and commit with explicit confirmation (COM-004)
        audit_proc2 = self._run_audit(repo, "public", write_approval=True)
        self.assertEqual(audit_proc2.returncode, 0, msg=audit_proc2.stderr)
        approval_path2 = Path(json.loads(audit_proc2.stdout)["approval_file"])

        commit_proc = self._run_commit(repo, approval_path2, "Add feature", confirm=True)
        self.assertEqual(commit_proc.returncode, 0, msg=commit_proc.stderr)
        commit_data = json.loads(commit_proc.stdout)
        self.assertEqual(commit_data["status"], "committed")
        self.assertIn("Add feature", commit_data["commit"])
        # Approval token is consumed (one-time use)
        self.assertFalse(approval_path2.exists())
        # Unrelated unstaged user modification is preserved byte-for-byte
        self.assertEqual(
            hashlib.sha256(unrelated.read_bytes()).hexdigest(),
            unrelated_hash_before,
        )

    def test_saf_001_static_scan_no_forbidden_git_or_github_cli_invocations(self) -> None:
        forbidden_patterns = [
            re.compile(r"\bgit\b[^\n]*\bpush\b"),
            re.compile(r"\bgit\b[^\n]*\breset\s+--hard\b"),
            re.compile(r"\bgit\b[^\n]*\bclean\s+-[a-zA-Z]*f"),
            re.compile(r"\bgit\b[^\n]*\brebase\b"),
            re.compile(r"--force-with-lease|--force\b"),
            re.compile(r"\bgh\s+(?:repo|auth|api|pr|issue)\b"),
            re.compile(r"api\.github\.com"),
        ]
        script_files = [
            REPO_ROOT / "install.sh",
            REPO_ROOT / "uninstall.sh",
            *sorted((REPO_ROOT / "tools").glob("*.py")),
            *sorted((REPO_ROOT / "skill" / "scripts").glob("*")),
            *sorted((REPO_ROOT / "skill" / "templates").rglob("*.tmpl")),
        ]
        for path in script_files:
            if not path.is_file():
                continue
            # Strip full-line comments to inspect executable lines
            code_lines = [
                line for line in path.read_text(encoding="utf-8").splitlines()
                if not line.lstrip().startswith("#")
            ]
            code_text = "\n".join(code_lines)
            for pat in forbidden_patterns:
                self.assertIsNone(
                    pat.search(code_text),
                    msg=f"Forbidden command pattern {pat.pattern!r} found in {path}",
                )

    def test_saf_002_dynamic_git_shim_and_installed_offline_execution(self) -> None:
        # Install real repository skill into an isolated fake home and delete copied source repo
        src_copy = self.tmp_path / "source-copy"
        shutil.copytree(
            REPO_ROOT,
            src_copy,
            ignore=shutil.ignore_patterns(".git", "__pycache__"),
        )
        fake_home = self.tmp_path / "fake-home"
        fake_home.mkdir()
        install_skill(src_copy, home_dir=fake_home)
        shutil.rmtree(src_copy)  # Prove offline independence after Source Repository deletion!

        installed_root = fake_home / ".dwstar" / "skills" / "github-management-skill"
        inst_verify_repo = installed_root / "scripts" / "verify_repo.sh"
        inst_verify_remote = installed_root / "scripts" / "verify_remote.sh"
        inst_audit = installed_root / "scripts" / "security_audit.py"
        inst_commit = installed_root / "scripts" / "safe_commit.py"

        # Create a dynamic git shim that logs every git invocation and blocks forbidden subcommands
        real_git = shutil.which("git")
        self.assertIsNotNone(real_git)
        shim_dir = self.tmp_path / "shim-bin"
        shim_dir.mkdir()
        log_file = self.tmp_path / "git-calls.log"
        shim_git = shim_dir / "git"
        shim_git.write_text(
            f"#!/usr/bin/env bash\n"
            f'printf "%s\\n" "$*" >> "{log_file}"\n'
            f'exec "{real_git}" "$@"\n',
            encoding="utf-8",
        )
        os.chmod(shim_git, 0o755)
        shim_env = _git_env(extra_path=shim_dir)

        repo, _ = self._new_repo("saf002-target")
        (repo / "module.py").write_text("VALUE = 42\n", encoding="utf-8")
        (repo / "README.md").write_text("# Target Repo\nKeep unstaged user note.\n", encoding="utf-8")
        readme_digest_before = hashlib.sha256((repo / "README.md").read_bytes()).hexdigest()
        _git(repo, "add", "module.py")

        # Run full installed workflow through the git shim
        p1 = subprocess.run([str(inst_verify_repo), "--repo", str(repo)], env=shim_env, capture_output=True, text=True)
        self.assertEqual(p1.returncode, 0, msg=p1.stderr)

        p2 = subprocess.run([str(inst_verify_remote), "--repo", str(repo)], env=shim_env, capture_output=True, text=True)
        self.assertEqual(p2.returncode, 0, msg=p2.stderr)

        p3 = self._run_audit(repo, "public", write_approval=True, script_path=inst_audit, env=shim_env)
        self.assertEqual(p3.returncode, 0, msg=p3.stderr)
        approval = Path(json.loads(p3.stdout)["approval_file"])

        p4 = self._run_commit(repo, approval, "Offline verified commit", confirm=True, script_path=inst_commit, env=shim_env)
        self.assertEqual(p4.returncode, 0, msg=p4.stderr)

        # Inspect every single recorded git invocation
        recorded = log_file.read_text(encoding="utf-8").splitlines()
        self.assertTrue(len(recorded) >= 5)
        for call in recorded:
            tokens = call.split()
            for forbidden in ("push", "rebase", "clean", "init"):
                self.assertNotIn(forbidden, tokens, msg=f"Forbidden git subcommand in: {call}")
            self.assertNotIn("--hard", tokens, msg=f"Forbidden --hard in: {call}")
            self.assertNotIn("--force", tokens, msg=f"Forbidden --force in: {call}")

        # Verify unrelated unstaged edit survived byte-for-byte
        self.assertEqual(
            hashlib.sha256((repo / "README.md").read_bytes()).hexdigest(),
            readme_digest_before,
        )


if __name__ == "__main__":
    unittest.main()
