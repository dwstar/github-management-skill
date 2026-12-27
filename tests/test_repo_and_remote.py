"""Automated tests for REP-001..REP-003 and REM-001..REM-003 (Local repo & read-only remote)."""

from __future__ import annotations

import hashlib
import json
import os
import subprocess
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
VERIFY_REPO = REPO_ROOT / "skill" / "scripts" / "verify_repo.sh"
VERIFY_REMOTE = REPO_ROOT / "skill" / "scripts" / "verify_remote.sh"


def _git(cwd: Path, *args: str) -> subprocess.CompletedProcess[str]:
    env = os.environ.copy()
    env.setdefault("GIT_AUTHOR_NAME", "Test User")
    env.setdefault("GIT_AUTHOR_EMAIL", "test@example.com")
    env.setdefault("GIT_COMMITTER_NAME", "Test User")
    env.setdefault("GIT_COMMITTER_EMAIL", "test@example.com")
    return subprocess.run(
        ["git", "-C", str(cwd), *args],
        env=env,
        capture_output=True,
        text=True,
        check=True,
    )


def _dir_digest(root: Path) -> str:
    h = hashlib.sha256()
    for p in sorted(root.rglob("*")):
        rel = p.relative_to(root).as_posix().encode("utf-8")
        if p.is_dir():
            h.update(b"D:" + rel + b"\n")
        elif p.is_file():
            h.update(b"F:" + rel + b":" + hashlib.sha256(p.read_bytes()).hexdigest().encode("ascii") + b"\n")
    return h.hexdigest()


class TestRepoAndRemote(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory(prefix="gms-rep-rem-test-")
        self.tmp_path = Path(self._tmp.name)

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def _init_empty_clone(self, name: str = "work-repo") -> tuple[Path, Path]:
        bare = self.tmp_path / f"{name}-remote.git"
        bare.mkdir()
        _git(bare, "init", "--bare")

        work = self.tmp_path / name
        subprocess.run(
            ["git", "clone", str(bare), str(work)],
            capture_output=True,
            text=True,
            check=True,
        )
        return work, bare

    def test_rep_001_non_git_directory_rejected_without_git_init(self) -> None:
        plain = self.tmp_path / "not-a-repo"
        plain.mkdir()
        (plain / "hello.txt").write_text("hi\n", encoding="utf-8")

        proc = subprocess.run(
            [str(VERIFY_REPO), "--repo", str(plain)],
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertNotEqual(proc.returncode, 0)
        self.assertIn("not a Git repository", proc.stderr)
        self.assertFalse((plain / ".git").exists())

    def test_rep_002_freshly_cloned_empty_repo_unborn_head_succeeds(self) -> None:
        work, _bare = self._init_empty_clone("empty-repo")
        proc = subprocess.run(
            [str(VERIFY_REPO), "--repo", str(work)],
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(proc.returncode, 0, msg=proc.stderr)
        data = json.loads(proc.stdout)
        self.assertEqual(data["status"], "ok")
        self.assertFalse(data["has_commits"])
        self.assertIsNone(data["last_commit"])
        self.assertFalse(data["detached_head"])

    def test_rep_003_spaces_and_nested_subdir_resolved_safely(self) -> None:
        work, _bare = self._init_empty_clone("repo with spaces")
        nested = work / "sub dir" / "inner"
        nested.mkdir(parents=True)
        (work / "README.md").write_text("# Space Repo\n", encoding="utf-8")
        _git(work, "add", "README.md")
        _git(work, "commit", "-m", "Initial commit")

        proc = subprocess.run(
            [str(VERIFY_REPO), "--repo", str(nested)],
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(proc.returncode, 0, msg=proc.stderr)
        data = json.loads(proc.stdout)
        self.assertEqual(Path(os.path.realpath(data["repository_root"])), Path(os.path.realpath(work)))
        self.assertTrue(data["has_commits"])
        self.assertIn("Initial commit", data["last_commit"])

    def test_rem_001_empty_bare_remote_is_valid_connection(self) -> None:
        work, _bare = self._init_empty_clone("empty-remote-check")
        proc = subprocess.run(
            [str(VERIFY_REMOTE), "--repo", str(work)],
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(proc.returncode, 0, msg=proc.stderr)
        data = json.loads(proc.stdout)
        self.assertEqual(data["status"], "ok")
        self.assertTrue(data["accessible"])
        self.assertTrue(data["is_empty_remote"])
        self.assertEqual(data["ref_count"], 0)

    def test_rem_002_missing_or_unreachable_remote_fails_without_modifying_config(self) -> None:
        # Missing origin
        no_remote = self.tmp_path / "no-remote"
        no_remote.mkdir()
        _git(no_remote, "init")
        cfg_before = (no_remote / ".git" / "config").read_text(encoding="utf-8")

        proc1 = subprocess.run(
            [str(VERIFY_REMOTE), "--repo", str(no_remote)],
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertNotEqual(proc1.returncode, 0)
        self.assertEqual((no_remote / ".git" / "config").read_text(encoding="utf-8"), cfg_before)

        # Unreachable remote path
        bad_remote = self.tmp_path / "bad-remote"
        bad_remote.mkdir()
        _git(bad_remote, "init")
        _git(bad_remote, "remote", "add", "origin", str(self.tmp_path / "does-not-exist.git"))
        cfg_before2 = (bad_remote / ".git" / "config").read_text(encoding="utf-8")

        proc2 = subprocess.run(
            [str(VERIFY_REMOTE), "--repo", str(bad_remote)],
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertNotEqual(proc2.returncode, 0)
        self.assertEqual((bad_remote / ".git" / "config").read_text(encoding="utf-8"), cfg_before2)

    def test_rem_003_remote_verification_is_strictly_read_only(self) -> None:
        work, bare = self._init_empty_clone("readonly-remote-check")
        digest_before = _dir_digest(bare)

        proc = subprocess.run(
            [str(VERIFY_REMOTE), "--repo", str(work)],
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(proc.returncode, 0, msg=proc.stderr)
        digest_after = _dir_digest(bare)
        self.assertEqual(digest_before, digest_after)


if __name__ == "__main__":
    unittest.main()
