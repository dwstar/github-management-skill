"""Automated tests for INS-001 through INS-006 (Installer, upgrader, and uninstaller)."""

from __future__ import annotations

import json
import os
import re
import shutil
import stat
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
TOOLS_DIR = REPO_ROOT / "tools"
if str(TOOLS_DIR) not in sys.path:
    sys.path.insert(0, str(TOOLS_DIR))

from harness_manager import InstallError, install_skill, uninstall_skill
from package_builder import verify_installed_directory


def _prepare_fixture_repo(base_dir: Path, release_status: str = "draft", version: str = "0.1.0") -> Path:
    repo = base_dir / "src-repo"
    (repo / "skill" / "scripts").mkdir(parents=True)
    (repo / "skill" / "policies").mkdir(parents=True)
    (repo / "skill" / "templates").mkdir(parents=True)

    # Copy real install/uninstall/tools so end-to-end shell scripts run against fixture repo
    shutil.copytree(REPO_ROOT / "tools", repo / "tools")
    for fname in ("install.sh", "uninstall.sh"):
        shutil.copy2(REPO_ROOT / fname, repo / fname)

    manifest_text = (REPO_ROOT / "skill-manifest.yaml").read_text(encoding="utf-8")
    manifest_text = re.sub(
        r'(?m)^(\s+)version:\s*"[^"]+"', rf'\1version: "{version}"', manifest_text, count=1
    )
    manifest_text = re.sub(
        r'release_status:\s*"[^"]+"',
        f'release_status: "{release_status}"',
        manifest_text,
        count=1,
    )
    (repo / "skill-manifest.yaml").write_text(manifest_text, encoding="utf-8")

    (repo / "skill" / "SKILL.md").write_text(
        f"---\nname: github-management-skill\ndescription: v{version}\n---\n\n# Skill v{version}\n",
        encoding="utf-8",
    )
    os.chmod(repo / "skill" / "SKILL.md", 0o644)

    script = repo / "skill" / "scripts" / "ping.sh"
    script.write_text("#!/usr/bin/env bash\necho pong\n", encoding="utf-8")
    os.chmod(script, 0o755)
    return repo


class TestInstallUninstall(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory(prefix="gms-ins-test-")
        self.tmp_path = Path(self._tmp.name)
        self.fake_home = self.tmp_path / "fake-home"
        self.fake_home.mkdir()

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def _run_shell(self, script_path: Path, *args: str) -> subprocess.CompletedProcess[str]:
        env = os.environ.copy()
        env["HOME"] = str(self.fake_home)
        return subprocess.run(
            [str(script_path), *args],
            env=env,
            capture_output=True,
            text=True,
            check=False,
        )

    def test_ins_001_draft_rejected_by_default(self) -> None:
        repo = _prepare_fixture_repo(self.tmp_path, release_status="draft")
        proc = self._run_shell(repo / "install.sh")
        self.assertNotEqual(proc.returncode, 0)
        self.assertIn("--allow-draft", proc.stderr)
        self.assertFalse((self.fake_home / ".dwstar").exists())

    def test_ins_002_dev_install_with_allow_draft_and_harness_links(self) -> None:
        repo = _prepare_fixture_repo(self.tmp_path, release_status="draft")
        proc = self._run_shell(repo / "install.sh", "--allow-draft", "--json")
        self.assertEqual(proc.returncode, 0, msg=proc.stderr)

        target = self.fake_home / ".dwstar" / "skills" / "github-management-skill"
        self.assertTrue(target.is_dir())
        self.assertTrue((target / "SKILL.md").is_file())
        self.assertTrue((target / "scripts" / "ping.sh").is_file())
        meta = json.loads((target / ".skill-package-meta.json").read_text(encoding="utf-8"))
        self.assertEqual(meta["version"], "0.1.0")
        self.assertEqual(meta["release_status"], "draft")

        for rel_link in (
            ".agents/skills/github-management-skill",
            ".cursor/skills/github-management-skill",
            ".claude/skills/github-management-skill",
        ):
            lp = self.fake_home / rel_link
            self.assertTrue(os.path.lexists(lp))
            self.assertTrue(stat.S_ISLNK(os.lstat(lp).st_mode))
            self.assertEqual(Path(os.path.realpath(lp)), Path(os.path.realpath(target)))

        # Verify offline independence after deleting source repo
        shutil.rmtree(repo)
        verified = verify_installed_directory(target)
        self.assertEqual(verified["version"], "0.1.0")

    def test_ins_003_reinstall_without_upgrade_fails_closed(self) -> None:
        repo = _prepare_fixture_repo(self.tmp_path, release_status="released")
        first = self._run_shell(repo / "install.sh")
        self.assertEqual(first.returncode, 0, msg=first.stderr)

        second = self._run_shell(repo / "install.sh")
        self.assertNotEqual(second.returncode, 0)
        self.assertIn("already exists", second.stderr)

    def test_ins_004_upgrade_replaces_atomically_and_rolls_back_on_failure(self) -> None:
        repo_v1 = _prepare_fixture_repo(self.tmp_path / "v1", release_status="released", version="0.1.0")
        install_skill(repo_v1, home_dir=self.fake_home)

        target = self.fake_home / ".dwstar" / "skills" / "github-management-skill"
        self.assertIn("v0.1.0", (target / "SKILL.md").read_text(encoding="utf-8"))

        # Simulated failure during upgrade rolls back to intact v0.1.0
        repo_v2 = _prepare_fixture_repo(self.tmp_path / "v2", release_status="released", version="0.2.0")

        def _boom(_staged: Path) -> None:
            raise RuntimeError("simulated mid-install failure")

        with self.assertRaises(InstallError):
            install_skill(
                repo_v2,
                home_dir=self.fake_home,
                upgrade=True,
                _fail_after_staging_hook=_boom,
            )

        # Previous installation must remain completely intact and verified
        meta_after_fail = verify_installed_directory(target)
        self.assertEqual(meta_after_fail["version"], "0.1.0")

        # Real upgrade succeeds atomically
        install_skill(repo_v2, home_dir=self.fake_home, upgrade=True)
        meta_v2 = verify_installed_directory(target)
        self.assertEqual(meta_v2["version"], "0.2.0")
        self.assertIn("v0.2.0", (target / "SKILL.md").read_text(encoding="utf-8"))

    def test_ins_005_non_owned_harness_paths_protected_on_install_and_uninstall(self) -> None:
        repo = _prepare_fixture_repo(self.tmp_path, release_status="released")

        # Case A: User owns a real directory at Cursor harness path
        cursor_dir = self.fake_home / ".cursor" / "skills" / "github-management-skill"
        cursor_dir.mkdir(parents=True)
        user_file = cursor_dir / "my-custom-skill.md"
        user_file.write_text("user precious data\n", encoding="utf-8")

        # Install must fail closed without touching user directory
        proc_inst = self._run_shell(repo / "install.sh")
        self.assertNotEqual(proc_inst.returncode, 0)
        self.assertIn("non-owned harness path", proc_inst.stderr)
        self.assertTrue(user_file.is_file())
        self.assertEqual(user_file.read_text(encoding="utf-8"), "user precious data\n")

        # Uninstall must also refuse to delete the user-owned directory
        proc_uninst = self._run_shell(repo / "uninstall.sh")
        self.assertNotEqual(proc_uninst.returncode, 0)
        self.assertIn("Refused to remove non-owned harness path", proc_uninst.stderr)
        self.assertTrue(user_file.is_file())

        # Case B: Symlink pointing to another unrelated target is also protected
        shutil.rmtree(cursor_dir)
        other_target = self.tmp_path / "other-skill"
        other_target.mkdir()
        os.symlink(other_target, cursor_dir)

        proc_inst2 = self._run_shell(repo / "install.sh")
        self.assertNotEqual(proc_inst2.returncode, 0)
        self.assertTrue(stat.S_ISLNK(os.lstat(cursor_dir).st_mode))
        self.assertEqual(Path(os.readlink(cursor_dir)), other_target)

        proc_uninst2 = self._run_shell(repo / "uninstall.sh")
        self.assertNotEqual(proc_uninst2.returncode, 0)
        self.assertTrue(stat.S_ISLNK(os.lstat(cursor_dir).st_mode))

    def test_ins_006_uninstall_cleans_owned_files_and_preserves_parent_dirs(self) -> None:
        repo = _prepare_fixture_repo(self.tmp_path, release_status="released")
        # Create an unrelated sibling skill to prove parent directories and siblings remain untouched
        sibling = self.fake_home / ".cursor" / "skills" / "other-skill"
        sibling.mkdir(parents=True)
        (sibling / "SKILL.md").write_text("# Other\n", encoding="utf-8")

        proc_inst = self._run_shell(repo / "install.sh")
        self.assertEqual(proc_inst.returncode, 0, msg=proc_inst.stderr)

        proc_uninst = self._run_shell(repo / "uninstall.sh")
        self.assertEqual(proc_uninst.returncode, 0, msg=proc_uninst.stderr)

        target = self.fake_home / ".dwstar" / "skills" / "github-management-skill"
        self.assertFalse(os.path.lexists(target))
        for rel_link in (
            ".agents/skills/github-management-skill",
            ".cursor/skills/github-management-skill",
            ".claude/skills/github-management-skill",
        ):
            self.assertFalse(os.path.lexists(self.fake_home / rel_link))

        # Shared parent directories and unrelated sibling skill remain intact
        self.assertTrue((self.fake_home / ".dwstar" / "skills").is_dir())
        self.assertTrue((self.fake_home / ".cursor" / "skills").is_dir())
        self.assertTrue((sibling / "SKILL.md").is_file())

    def test_uninstall_refuses_unverified_target_directory(self) -> None:
        repo = _prepare_fixture_repo(self.tmp_path, release_status="released")
        target = self.fake_home / ".dwstar" / "skills" / "github-management-skill"
        target.mkdir(parents=True)
        (target / "unrelated.txt").write_text("keep me\n", encoding="utf-8")

        with self.assertRaises(InstallError):
            uninstall_skill(repo, home_dir=self.fake_home)
        self.assertTrue((target / "unrelated.txt").is_file())


if __name__ == "__main__":
    unittest.main()
