"""Automated tests for CFG-001..CFG-005, DOC-001, and full offline end-to-end workflow."""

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
from manifest_parser import load_manifest_file
from package_builder import collect_and_validate_package

TESTS_DIR = Path(__file__).resolve().parent
if str(TESTS_DIR) not in sys.path:
    sys.path.insert(0, str(TESTS_DIR))

from gitleaks_stub import install_gitleaks_stub, with_gitleaks_stub

APPLY_STANDARDS = REPO_ROOT / "skill" / "scripts" / "apply_standards.py"


_GITLEAKS_STUB: Path | None = None


def _git_env() -> dict[str, str]:
    env = os.environ.copy()
    env["GIT_AUTHOR_NAME"] = "Test User"
    env["GIT_AUTHOR_EMAIL"] = "test@example.com"
    env["GIT_COMMITTER_NAME"] = "Test User"
    env["GIT_COMMITTER_EMAIL"] = "test@example.com"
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


class TestStandardsAndDocumentation(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory(prefix="gms-cfg-doc-test-")
        self.tmp_path = Path(self._tmp.name)
        global _GITLEAKS_STUB
        _GITLEAKS_STUB = install_gitleaks_stub(self.tmp_path / "stub-bin")

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def _init_cloned_repo(self, dir_name: str) -> Path:
        bare = self.tmp_path / f"{dir_name}-remote.git"
        bare.mkdir()
        _git(bare, "init", "--bare")
        work = self.tmp_path / dir_name
        subprocess.run(
            ["git", "clone", str(bare), str(work)],
            env=_git_env(),
            capture_output=True,
            text=True,
            check=True,
        )
        return work

    def _run_standards(
        self,
        repo: Path,
        repo_type: str,
        visibility: str,
        *,
        apply: bool = False,
        license_value: str | None = None,
        confirm_license: bool | None = None,
        script_path: Path = APPLY_STANDARDS,
    ) -> subprocess.CompletedProcess[str]:
        cmd = [
            sys.executable,
            str(script_path),
            "--repo",
            str(repo),
            "--type",
            repo_type,
            "--visibility",
            visibility,
            "--json",
        ]
        if license_value is not None:
            cmd.extend(["--license", license_value])
        if apply:
            cmd.append("--apply")
            should_confirm = (
                confirm_license
                if confirm_license is not None
                else visibility.lower() == "public"
            )
            if should_confirm:
                cmd.append("--confirm-license")
        elif confirm_license:
            cmd.append("--confirm-license")
        return subprocess.run(cmd, env=_git_env(), capture_output=True, text=True, check=False)

    def test_cfg_001_type_selection_never_inferred_from_directory_name(self) -> None:
        # Deliberately misleading directory names: e.g. 'my-library' configured as Skill
        cases = [
            ("my-library", "Skill", True, "Skill Repository"),
            ("my-skill", "Agent", False, "Agent Repository"),
            ("demo-agent", "Project", False, "Project Repository"),
            ("sample-project", "Library", False, "Library Repository"),
        ]
        for dir_name, repo_type, expects_skill_md, agents_marker in cases:
            repo = self._init_cloned_repo(dir_name)

            # Default mode is read-only preview: must create zero files
            prev = self._run_standards(repo, repo_type, "Public", apply=False)
            self.assertEqual(prev.returncode, 0, msg=prev.stderr)
            prev_data = json.loads(prev.stdout)
            self.assertEqual(prev_data["status"], "preview")
            self.assertEqual(prev_data["repository_type"], repo_type)
            self.assertFalse((repo / "README.md").exists())
            self.assertFalse((repo / "AGENTS.md").exists())
            self.assertFalse((repo / "SKILL.md").exists())
            self.assertFalse((repo / "skill").exists())
            self.assertFalse((repo / "docs").exists())
            self.assertFalse((repo / "tests").exists())
            self.assertFalse((repo / "install.sh").exists())
            self.assertFalse((repo / "uninstall.sh").exists())
            self.assertFalse((repo / "tools").exists())

            # Apply mode creates expected standard files only
            app = self._run_standards(repo, repo_type, "Public", apply=True)
            self.assertEqual(app.returncode, 0, msg=app.stderr)
            app_data = json.loads(app.stdout)
            self.assertEqual(app_data["status"], "applied")
            self.assertTrue((repo / ".gitignore").is_file())
            self.assertTrue((repo / "README.md").is_file())
            self.assertTrue((repo / "AGENTS.md").is_file())
            self.assertFalse((repo / "LICENSE").exists())
            self.assertEqual(app_data["license"], "none")
            self.assertEqual(app_data["license_policy"], "all-rights-reserved")
            self.assertEqual(app_data["license_file_action"], "do_not_create")
            self.assertFalse((repo / "SKILL.md").exists())
            self.assertEqual((repo / "skill" / "SKILL.md").is_file(), expects_skill_md)
            self.assertEqual((repo / "docs" / "README.md").is_file(), expects_skill_md)
            self.assertEqual((repo / "tests" / "README.md").is_file(), expects_skill_md)
            self.assertEqual((repo / "install.sh").is_file(), expects_skill_md)
            self.assertEqual((repo / "uninstall.sh").is_file(), expects_skill_md)
            self.assertEqual((repo / "skill-manifest.yaml").is_file(), expects_skill_md)
            self.assertEqual((repo / "tools" / "harness_manager.py").is_file(), expects_skill_md)
            self.assertIn(agents_marker, (repo / "AGENTS.md").read_text(encoding="utf-8"))
            if expects_skill_md:
                self.assertIn("skill/SKILL.md", app_data["created_files"])
                self.assertIn("docs/README.md", app_data["created_files"])
                self.assertIn("tests/README.md", app_data["created_files"])
                self.assertIn("install.sh", app_data["created_files"])
                self.assertIn("uninstall.sh", app_data["created_files"])
                self.assertTrue((repo / "install.sh").stat().st_mode & 0o111)
                self.assertTrue((repo / "uninstall.sh").stat().st_mode & 0o111)
                self.assertIn("Source Repository", (repo / "AGENTS.md").read_text(encoding="utf-8"))
                self.assertTrue((repo / "skill" / "scripts").is_dir())
                self.assertTrue((repo / "skill" / "policies").is_dir())
                self.assertTrue((repo / "skill" / "templates").is_dir())
            else:
                self.assertFalse((repo / "skill" / "scripts").exists())
                self.assertFalse((repo / "skill" / "policies").exists())

            # Never copies Skill's own management scripts or policies into target repo
            self.assertFalse((repo / "policies").exists())
            self.assertFalse((repo / "scripts").exists())
            self.assertFalse((repo / "skill" / "scripts" / "gitleaks_scan.py").exists())
            self.assertFalse((repo / "skill" / "policies" / "rules.json").exists())

    def test_cfg_002_existing_files_and_user_modifications_never_overwritten(self) -> None:
        repo = self._init_cloned_repo("preserve-existing")
        readme = repo / "README.md"
        readme.write_text("# Custom User README\nDo not touch.\n", encoding="utf-8")
        custom_note = repo / "notes.txt"
        custom_note.write_text("Unrelated user work\n", encoding="utf-8")

        readme_hash = hashlib.sha256(readme.read_bytes()).hexdigest()
        note_hash = hashlib.sha256(custom_note.read_bytes()).hexdigest()

        proc = self._run_standards(repo, "Project", "Private", apply=True)
        self.assertEqual(proc.returncode, 0, msg=proc.stderr)
        data = json.loads(proc.stdout)

        self.assertIn("README.md", data["skipped_existing"])
        self.assertIn(".gitignore", data["created_files"])
        self.assertIn("AGENTS.md", data["created_files"])
        self.assertEqual(hashlib.sha256(readme.read_bytes()).hexdigest(), readme_hash)
        self.assertEqual(hashlib.sha256(custom_note.read_bytes()).hexdigest(), note_hash)

    def test_cfg_004_skill_source_layout_preserves_root_skill_md(self) -> None:
        repo = self._init_cloned_repo("legacy-skill-root")
        root_skill = repo / "SKILL.md"
        root_skill.write_text("# Legacy root SKILL.md\nDo not move.\n", encoding="utf-8")
        root_hash = hashlib.sha256(root_skill.read_bytes()).hexdigest()

        proc = self._run_standards(repo, "Skill", "Public", apply=True)
        self.assertEqual(proc.returncode, 0, msg=proc.stderr)
        data = json.loads(proc.stdout)

        self.assertTrue((repo / "skill" / "SKILL.md").is_file())
        self.assertTrue((repo / "docs" / "README.md").is_file())
        self.assertTrue((repo / "tests" / "README.md").is_file())
        self.assertEqual(hashlib.sha256(root_skill.read_bytes()).hexdigest(), root_hash)
        self.assertTrue(
            any("skill/SKILL.md" in item for item in data["advisories"]),
            msg=data["advisories"],
        )

    def test_cfg_003_visibility_policy_selection_and_unverified_disclosure(self) -> None:
        repo = self._init_cloned_repo("vis-check")

        pub = json.loads(self._run_standards(repo, "Library", "Public").stdout)
        self.assertEqual(pub["visibility"], "Public")
        self.assertEqual(pub["visibility_source"], "user-provided")
        self.assertFalse(pub["visibility_verified"])
        self.assertEqual(
            pub["applicable_policies"],
            ["policies/base.md", "policies/public.md", "policies/rules.json"],
        )

        priv = json.loads(self._run_standards(repo, "Library", "Private").stdout)
        self.assertEqual(priv["visibility"], "Private")
        self.assertEqual(priv["visibility_source"], "user-provided")
        self.assertFalse(priv["visibility_verified"])
        self.assertEqual(
            priv["applicable_policies"],
            ["policies/base.md", "policies/private.md", "policies/rules.json"],
        )

    def test_cfg_005_default_license_is_none_and_public_requires_confirmation(self) -> None:
        repo = self._init_cloned_repo("license-default")

        preview = json.loads(self._run_standards(repo, "Project", "Public").stdout)
        self.assertEqual(preview["license"], "none")
        self.assertEqual(preview["license_source"], "default")
        self.assertEqual(preview["license_policy"], "all-rights-reserved")
        self.assertFalse(preview["license_file_present"])
        self.assertEqual(preview["license_file_action"], "do_not_create")
        self.assertTrue(preview["license_confirmation_required"])
        self.assertEqual(
            preview["allowed_licenses"],
            ["none", "MIT", "Apache-2.0", "proprietary"],
        )
        self.assertTrue(
            any("all-rights-reserved" in item for item in preview["advisories"]),
            msg=preview["advisories"],
        )
        self.assertTrue(
            any("Public visibility" in item for item in preview["advisories"]),
            msg=preview["advisories"],
        )
        self.assertFalse((repo / "LICENSE").exists())

        blocked = self._run_standards(
            repo, "Project", "Public", apply=True, confirm_license=False
        )
        self.assertNotEqual(blocked.returncode, 0)
        self.assertIn("confirm", blocked.stderr.lower())
        self.assertFalse((repo / "README.md").exists())
        self.assertFalse((repo / "LICENSE").exists())

        applied = self._run_standards(
            repo, "Project", "Public", apply=True, license_value="none", confirm_license=True
        )
        self.assertEqual(applied.returncode, 0, msg=applied.stderr)
        applied_data = json.loads(applied.stdout)
        self.assertEqual(applied_data["license"], "none")
        self.assertEqual(applied_data["license_source"], "user-provided")
        self.assertTrue(applied_data["license_confirmed"])
        self.assertFalse((repo / "LICENSE").exists())
        self.assertNotIn("LICENSE", applied_data["created_files"])

        selected = json.loads(
            self._run_standards(
                repo, "Project", "Private", license_value="Apache-2.0"
            ).stdout
        )
        self.assertEqual(selected["license"], "Apache-2.0")
        self.assertEqual(selected["license_policy"], "Apache-2.0")
        self.assertFalse((repo / "LICENSE").exists())
        self.assertTrue(
            any("does not generate legal license text" in item for item in selected["advisories"]),
            msg=selected["advisories"],
        )

        existing = repo / "LICENSE"
        existing.write_text("Existing license text\n", encoding="utf-8")
        preserved = json.loads(
            self._run_standards(repo, "Project", "Private", apply=True).stdout
        )
        self.assertTrue(preserved["license_file_present"])
        self.assertEqual(preserved["license_file_action"], "preserve_existing")
        self.assertEqual(existing.read_text(encoding="utf-8"), "Existing license text\n")

    def test_cfg_006_generated_skill_install_and_uninstall_preview(self) -> None:
        repo = self._init_cloned_repo("generated-skill")
        proc = self._run_standards(repo, "Skill", "Private", apply=True)
        self.assertEqual(proc.returncode, 0, msg=proc.stderr)

        self.assertTrue((repo / "install.sh").is_file())
        self.assertTrue((repo / "uninstall.sh").is_file())
        self.assertTrue((repo / "skill-manifest.yaml").is_file())
        self.assertTrue((repo / "tools" / "harness_manager.py").is_file())
        self.assertTrue((repo / "tools" / "package_builder.py").is_file())
        self.assertTrue((repo / "tools" / "manifest_parser.py").is_file())
        self.assertTrue((repo / "install.sh").stat().st_mode & 0o111)
        self.assertTrue((repo / "uninstall.sh").stat().st_mode & 0o111)

        manifest_text = (repo / "skill-manifest.yaml").read_text(encoding="utf-8")
        self.assertIn('name: generated-skill', manifest_text)
        self.assertIn('release_status: "draft"', manifest_text)
        self.assertNotIn("{{REPO_NAME}}", manifest_text)

        fake_home = self.tmp_path / "generated-skill-home"
        fake_home.mkdir()
        preview = subprocess.run(
            [
                str(repo / "install.sh"),
                "--dry-run",
                "--allow-draft",
                "--home",
                str(fake_home),
                "--json",
            ],
            env=_git_env(),
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(preview.returncode, 0, msg=preview.stderr)
        preview_data = json.loads(preview.stdout)
        self.assertEqual(preview_data["skill_name"], "generated-skill")
        self.assertEqual(preview_data["release_status"], "draft")
        self.assertIn("SKILL.md", preview_data["files"])
        self.assertFalse((fake_home / ".dwstar" / "skills" / "generated-skill").exists())

        blocked = subprocess.run(
            [str(repo / "install.sh"), "--home", str(fake_home)],
            env=_git_env(),
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertNotEqual(blocked.returncode, 0)
        self.assertIn("draft", (blocked.stderr + blocked.stdout).lower())

    def test_doc_001_cross_file_consistency_and_links(self) -> None:
        manifest = load_manifest_file(REPO_ROOT / "skill-manifest.yaml")
        readme = (REPO_ROOT / "README.md").read_text(encoding="utf-8")
        agents = (REPO_ROOT / "AGENTS.md").read_text(encoding="utf-8")
        skill_md = (REPO_ROOT / "skill" / "SKILL.md").read_text(encoding="utf-8")
        packaging_doc = (REPO_ROOT / "docs" / "versioning-and-packaging.md").read_text(encoding="utf-8")

        # Shared install directory matches across manifest, README, and packaging doc
        target_dir = manifest["package"]["target_directory"]
        self.assertIn(target_dir, readme)
        self.assertIn(target_dir, packaging_doc)

        # Harness target paths in manifest match README
        for h_cfg in manifest["harnesses"].values():
            self.assertIn(h_cfg["target"], readme)

        # All four Repository Types present across README and SKILL.md
        for rtype in ("Skill", "Agent", "Project", "Library"):
            self.assertIn(rtype, readme)
            self.assertIn(rtype, skill_md)

        # All relative markdown links in README.md resolve to existing files
        for match in re.finditer(r"\[[^\]]+\]\(([^)]+)\)", readme):
            link = match.group(1)
            if link.startswith(("http://", "https://", "#")):
                continue
            self.assertTrue(
                (REPO_ROOT / link).exists(),
                msg=f"Broken relative link in README.md: {link}",
            )

        # Full package validation confirms every relative dependency referenced in SKILL.md exists
        plan = collect_and_validate_package(REPO_ROOT)
        pkg_files = {pf.package_rel_path for pf in plan.files}
        for expected in (
            "SKILL.md",
            "policies/rules.json",
            "policies/base.md",
            "policies/public.md",
            "policies/private.md",
            "scripts/verify_repo.sh",
            "scripts/verify_remote.sh",
            "scripts/apply_standards.py",
            "scripts/security_audit.py",
            "scripts/safe_commit.py",
            "scripts/gitleaks_scan.py",
            "scripts/install_hooks.py",
            "templates/common/gitignore.tmpl",
            "templates/gitleaks/gitleaks.toml.tmpl",
            "templates/githooks/pre-commit.tmpl",
            "templates/githooks/pre-push.tmpl",
            "templates/common/README.md.tmpl",
            "templates/skill/README.md.tmpl",
            "templates/skill/SKILL.md.tmpl",
            "templates/skill/AGENTS.md.tmpl",
            "templates/skill/docs-README.md.tmpl",
            "templates/skill/tests-README.md.tmpl",
            "templates/skill/skill-manifest.yaml.tmpl",
            "templates/skill/install.sh.tmpl",
            "templates/skill/uninstall.sh.tmpl",
            "templates/skill/gitkeep.tmpl",
            "templates/skill/tools/harness_manager.py.tmpl",
            "templates/skill/tools/package_builder.py.tmpl",
            "templates/skill/tools/manifest_parser.py.tmpl",
            "templates/agent/AGENTS.md.tmpl",
            "templates/project/AGENTS.md.tmpl",
            "templates/library/AGENTS.md.tmpl",
        ):
            self.assertIn(expected, pkg_files)

        # Governance rule check
        self.assertIn("skill-manifest.yaml", agents)

        # This Source Repository follows the default no-license policy
        self.assertFalse((REPO_ROOT / "LICENSE").exists())
        self.assertIn("all-rights-reserved", readme)
        self.assertNotIn("└── LICENSE", readme)
        self.assertNotIn("└── LICENSE", agents)
        self.assertNotIn("and `LICENSE`", packaging_doc)

    def test_end_to_end_installed_offline_full_workflow(self) -> None:
        """Install full Skill, delete copied Source Repo, and run Steps 1->2->5->6->8 offline."""
        src_copy = self.tmp_path / "src-copy"
        shutil.copytree(REPO_ROOT, src_copy, ignore=shutil.ignore_patterns(".git", "__pycache__"))
        fake_home = self.tmp_path / "fake-home"
        fake_home.mkdir()
        install_skill(src_copy, home_dir=fake_home)
        shutil.rmtree(src_copy)

        installed = fake_home / ".dwstar" / "skills" / "github-management-skill"
        target_repo = self._init_cloned_repo("brand-new-empty-project")
        approvals = self.tmp_path / "e2e-approvals"

        # Step 1: Verify empty cloned repo
        p1 = subprocess.run(
            [str(installed / "scripts" / "verify_repo.sh"), "--repo", str(target_repo)],
            capture_output=True, text=True, check=False,
        )
        self.assertEqual(p1.returncode, 0, msg=p1.stderr)
        self.assertFalse(json.loads(p1.stdout)["has_commits"])

        # Step 2: Verify empty bare remote
        p2 = subprocess.run(
            [str(installed / "scripts" / "verify_remote.sh"), "--repo", str(target_repo)],
            capture_output=True, text=True, check=False,
        )
        self.assertEqual(p2.returncode, 0, msg=p2.stderr)
        self.assertTrue(json.loads(p2.stdout)["is_empty_remote"])

        # Step 5: Apply standards for Skill type
        p5 = self._run_standards(
            target_repo, "Skill", "Public", apply=True,
            script_path=installed / "scripts" / "apply_standards.py",
        )
        self.assertEqual(p5.returncode, 0, msg=p5.stderr)
        self.assertTrue((target_repo / "skill" / "SKILL.md").is_file())
        self.assertFalse((target_repo / "SKILL.md").exists())
        self.assertFalse((target_repo / "LICENSE").exists())
        self.assertTrue((target_repo / "docs" / "README.md").is_file())
        self.assertTrue((target_repo / "tests" / "README.md").is_file())
        self.assertTrue((target_repo / "install.sh").is_file())
        self.assertTrue((target_repo / "uninstall.sh").is_file())
        self.assertTrue((target_repo / "skill-manifest.yaml").is_file())

        # Stage generated standard files
        _git(
            target_repo,
            "add",
            ".gitignore",
            "README.md",
            "AGENTS.md",
            "skill/SKILL.md",
            "skill/scripts/.gitkeep",
            "skill/policies/.gitkeep",
            "skill/templates/.gitkeep",
            "docs/README.md",
            "tests/README.md",
            "skill-manifest.yaml",
            "install.sh",
            "uninstall.sh",
            "tools/harness_manager.py",
            "tools/package_builder.py",
            "tools/manifest_parser.py",
        )

        # Step 6: Security audit + approval token
        p6 = subprocess.run(
            [
                sys.executable,
                str(installed / "scripts" / "security_audit.py"),
                "--repo", str(target_repo),
                "--visibility", "Public",
                "--approval-dir", str(approvals),
                "--write-approval",
                "--json",
            ],
            env=_git_env(), capture_output=True, text=True, check=False,
        )
        self.assertEqual(p6.returncode, 0, msg=p6.stderr)
        token_file = Path(json.loads(p6.stdout)["approval_file"])

        # Step 8: Safe commit with explicit confirmation
        p8 = subprocess.run(
            [
                sys.executable,
                str(installed / "scripts" / "safe_commit.py"),
                "--repo", str(target_repo),
                "--approval-file", str(token_file),
                "--message", "Initial repository standards setup",
                "--confirm-commit",
                "--json",
            ],
            env=_git_env(), capture_output=True, text=True, check=False,
        )
        self.assertEqual(p8.returncode, 0, msg=p8.stderr)
        self.assertEqual(json.loads(p8.stdout)["status"], "committed")


if __name__ == "__main__":
    unittest.main()
