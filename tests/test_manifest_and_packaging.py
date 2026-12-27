"""Automated tests for MAN-001 through MAN-025 (Manifest parsing, validation, and packaging)."""

from __future__ import annotations

import json
import os
import re
import shutil
import stat
import sys
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
TOOLS_DIR = REPO_ROOT / "tools"
if str(TOOLS_DIR) not in sys.path:
    sys.path.insert(0, str(TOOLS_DIR))

from manifest_parser import ManifestParseError, load_manifest_file, parse_manifest_text
from package_builder import (
    PackageValidationError,
    build_package_to_directory,
    collect_and_validate_package,
    verify_installed_directory,
)


def _create_fixture_repo(base_dir: Path, release_status: str = "draft") -> Path:
    """Create a clean temporary fixture repository mirroring the real contract."""
    repo = base_dir / "fixture-repo"
    (repo / "skill" / "scripts").mkdir(parents=True)
    (repo / "skill" / "policies").mkdir(parents=True)
    (repo / "skill" / "templates").mkdir(parents=True)
    (repo / "tests").mkdir(parents=True)
    (repo / "docs").mkdir(parents=True)
    (repo / "tools").mkdir(parents=True)

    # Copy real manifest and normalize version/release_status for deterministic fixtures
    manifest_text = (REPO_ROOT / "skill-manifest.yaml").read_text(encoding="utf-8")
    manifest_text = re.sub(
        r'release_status:\s*"[^"]+"',
        f'release_status: "{release_status}"',
        manifest_text,
        count=1,
    )
    (repo / "skill-manifest.yaml").write_text(manifest_text, encoding="utf-8")

    # Minimal valid SKILL.md entrypoint
    (repo / "skill" / "SKILL.md").write_text(
        "---\nname: github-management-skill\ndescription: Fixture\n---\n\n# Fixture Skill\n",
        encoding="utf-8",
    )
    os.chmod(repo / "skill" / "SKILL.md", 0o644)

    # Non-packaged repository files
    (repo / "README.md").write_text("# Fixture Repo\n", encoding="utf-8")
    (repo / "AGENTS.md").write_text("# Agents\n", encoding="utf-8")
    (repo / "install.sh").write_text("#!/usr/bin/env bash\n", encoding="utf-8")
    (repo / "tests" / "note.txt").write_text("test only\n", encoding="utf-8")
    (repo / "docs" / "design.md").write_text("doc only\n", encoding="utf-8")
    (repo / "tools" / "helper.py").write_text("# tool only\n", encoding="utf-8")

    return repo


class TestManifestAndPackaging(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory(prefix="gms-man-test-")
        self.tmp_path = Path(self._tmp.name)

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def test_man_001_parse_real_manifest_and_reject_unsupported_yaml(self) -> None:
        # Real repository manifest parses and validates cleanly
        plan = collect_and_validate_package(REPO_ROOT)
        self.assertEqual(plan.manifest["skill"]["name"], "github-management-skill")
        self.assertEqual(plan.manifest["manifest_schema_version"], "1.0")
        self.assertIn("SKILL.md", [f.package_rel_path for f in plan.files])

        # Fail closed on unsupported YAML constructs
        for bad_yaml in [
            "a:\n\tb: 1\n",  # tab indent
            "a: &anchor val\n",  # anchor
            "a: [1, 2]\n",  # flow sequence
            "a: {k: v}\n",  # flow mapping
            "a: |\n  multiline\n",  # multiline block
            "a: 1\na: 2\n",  # duplicate key
            "<<: base\n",  # merge key
            "a: null\n",  # null value
        ]:
            with self.assertRaises(ManifestParseError):
                parse_manifest_text(bad_yaml)

    def test_man_002_add_supported_script_without_manifest_edit(self) -> None:
        repo = _create_fixture_repo(self.tmp_path)
        script = repo / "skill" / "scripts" / "check.sh"
        script.write_text("#!/usr/bin/env bash\necho ok\n", encoding="utf-8")
        os.chmod(script, 0o755)

        plan = collect_and_validate_package(repo)
        self.assertIn("scripts/check.sh", [f.package_rel_path for f in plan.files])

    def test_man_003_add_supported_policy_without_manifest_edit(self) -> None:
        repo = _create_fixture_repo(self.tmp_path)
        policy_md = repo / "skill" / "policies" / "base.md"
        policy_json = repo / "skill" / "policies" / "rules.json"
        policy_md.write_text("# Base Policy\n", encoding="utf-8")
        policy_json.write_text('{"rules": []}\n', encoding="utf-8")
        os.chmod(policy_md, 0o644)
        os.chmod(policy_json, 0o644)

        plan = collect_and_validate_package(repo)
        pkg_paths = [f.package_rel_path for f in plan.files]
        self.assertIn("policies/base.md", pkg_paths)
        self.assertIn("policies/rules.json", pkg_paths)

    def test_man_004_add_supported_template_without_manifest_edit(self) -> None:
        repo = _create_fixture_repo(self.tmp_path)
        tmpl = repo / "skill" / "templates" / "common" / "gitignore.tmpl"
        tmpl.parent.mkdir(parents=True)
        tmpl.write_text(".DS_Store\n", encoding="utf-8")
        os.chmod(tmpl, 0o644)

        plan = collect_and_validate_package(repo)
        self.assertIn("templates/common/gitignore.tmpl", [f.package_rel_path for f in plan.files])

    def test_man_005_unapproved_skill_directory_fails_until_manifest_updated(self) -> None:
        repo = _create_fixture_repo(self.tmp_path)
        extra_dir = repo / "skill" / "extra"
        extra_dir.mkdir()
        extra_file = extra_dir / "helper.md"
        extra_file.write_text("# Extra\n", encoding="utf-8")
        os.chmod(extra_file, 0o644)

        with self.assertRaises(PackageValidationError):
            collect_and_validate_package(repo)

        # Updating manifest to approve the new directory makes packaging succeed
        m_path = repo / "skill-manifest.yaml"
        text = m_path.read_text(encoding="utf-8")
        text = text.replace(
            '    - "skill/templates"\n',
            '    - "skill/templates"\n    - "skill/extra"\n',
        )
        text = text.replace(
            '      skill/templates:\n        - ".tmpl"\n',
            '      skill/templates:\n        - ".tmpl"\n      skill/extra:\n        - ".md"\n',
        )
        m_path.write_text(text, encoding="utf-8")

        plan = collect_and_validate_package(repo)
        self.assertIn("extra/helper.md", [f.package_rel_path for f in plan.files])

    def test_man_006_unapproved_standalone_skill_file_fails_until_manifest_updated(self) -> None:
        repo = _create_fixture_repo(self.tmp_path)
        standalone = repo / "skill" / "NOTES.md"
        standalone.write_text("# Standalone\n", encoding="utf-8")
        os.chmod(standalone, 0o644)

        with self.assertRaises(PackageValidationError):
            collect_and_validate_package(repo)

        m_path = repo / "skill-manifest.yaml"
        text = m_path.read_text(encoding="utf-8")
        text = text.replace(
            '  include_files:\n    - "skill/SKILL.md"\n',
            '  include_files:\n    - "skill/SKILL.md"\n    - "skill/NOTES.md"\n',
        )
        m_path.write_text(text, encoding="utf-8")

        plan = collect_and_validate_package(repo)
        self.assertIn("NOTES.md", [f.package_rel_path for f in plan.files])

    def test_man_007_008_009_non_skill_directories_and_root_files_not_installed(self) -> None:
        repo = _create_fixture_repo(self.tmp_path)
        plan = collect_and_validate_package(repo)
        dest = self.tmp_path / "built-pkg"
        build_package_to_directory(plan, dest)

        installed_rels = {
            p.relative_to(dest).as_posix() for p in dest.rglob("*") if p.is_file()
        }
        self.assertEqual(installed_rels, {"SKILL.md", ".skill-package-meta.json"})
        for forbidden in ("README.md", "AGENTS.md", "install.sh", "tests", "docs", "tools"):
            self.assertFalse((dest / forbidden).exists())

    def test_man_010_housekeeping_files_excluded(self) -> None:
        repo = _create_fixture_repo(self.tmp_path)
        (repo / "skill" / ".DS_Store").write_bytes(b"junk")
        (repo / "skill" / "scripts" / "scratch.tmp").write_text("tmp", encoding="utf-8")
        (repo / "skill" / "policies" / "debug.log").write_text("log", encoding="utf-8")
        pycache = repo / "skill" / "scripts" / "__pycache__"
        pycache.mkdir()
        (pycache / "mod.cpython-312.pyc").write_bytes(b"pyc")

        plan = collect_and_validate_package(repo)
        pkg_paths = [f.package_rel_path for f in plan.files]
        self.assertEqual(pkg_paths, ["SKILL.md"])
        self.assertIn("skill/.DS_Store", plan.excluded_files)
        self.assertIn("skill/scripts/scratch.tmp", plan.excluded_files)
        self.assertIn("skill/policies/debug.log", plan.excluded_files)
        self.assertIn("skill/scripts/__pycache__", plan.excluded_files)

    def test_man_011_sensitive_files_rejected_even_when_matching_exclude(self) -> None:
        for rel in (
            "skill/scripts/.env",
            "skill/scripts/.env.local",
            "skill/scripts/.env.tmp",  # overlaps exclude *.tmp; reject MUST win!
            "skill/policies/prod.key",
            "skill/templates/id_ed25519",
            "skill/scripts/__pycache__/leak.pem",  # hidden inside excluded dir; MUST still reject!
        ):
            sub_tmp = self.tmp_path / f"case-{rel.replace('/', '_')}"
            repo = _create_fixture_repo(sub_tmp)
            target = repo / rel
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text("SENTINEL_UNSAFE_FILE\n", encoding="utf-8")
            with self.assertRaises(PackageValidationError, msg=f"Expected rejection for {rel}"):
                collect_and_validate_package(repo)

    def test_man_012_014_symlinks_and_escape_rejected_without_macos_tmp_false_positive(self) -> None:
        # Internal symlink inside skill/
        repo1 = _create_fixture_repo(self.tmp_path / "sym-internal")
        os.symlink(repo1 / "skill" / "SKILL.md", repo1 / "skill" / "policies" / "link.md")
        with self.assertRaises(PackageValidationError):
            collect_and_validate_package(repo1)

        # Escaping symlink pointing outside source repository
        repo2 = _create_fixture_repo(self.tmp_path / "sym-escape")
        outside = self.tmp_path / "outside.md"
        outside.write_text("outside", encoding="utf-8")
        os.symlink(outside, repo2 / "skill" / "policies" / "escape.md")
        with self.assertRaises(PackageValidationError):
            collect_and_validate_package(repo2)

        # Ancestor symlink (like /tmp -> /private/tmp on macOS) must NOT cause false positive
        real_parent = self.tmp_path / "real_parent"
        repo3 = _create_fixture_repo(real_parent)
        alias_parent = self.tmp_path / "alias_parent"
        os.symlink(real_parent, alias_parent)
        plan = collect_and_validate_package(alias_parent / "fixture-repo")
        self.assertEqual([f.package_rel_path for f in plan.files], ["SKILL.md"])

    def test_man_013_manifest_absolute_path_and_parent_traversal_rejected(self) -> None:
        for bad_entry in ('"/etc/passwd"', '"skill/../README.md"'):
            repo = _create_fixture_repo(self.tmp_path / f"bad-{abs(hash(bad_entry))}")
            m_path = repo / "skill-manifest.yaml"
            text = m_path.read_text(encoding="utf-8").replace(
                '    - "skill/SKILL.md"\n',
                f'    - "skill/SKILL.md"\n    - {bad_entry}\n',
                1,
            )
            m_path.write_text(text, encoding="utf-8")
            with self.assertRaises(PackageValidationError):
                collect_and_validate_package(repo)

    def test_man_015_unknown_or_extensionless_file_type_rejected(self) -> None:
        for rel in (
            "skill/scripts/notes.txt",
            "skill/policies/binary.bin",
            "skill/templates/.gitignore",  # extensionless dotfile
            "skill/templates/LICENSE",  # extensionless
        ):
            repo = _create_fixture_repo(self.tmp_path / f"ext-{rel.replace('/', '_')}")
            p = repo / rel
            p.write_text("content\n", encoding="utf-8")
            os.chmod(p, 0o644)
            with self.assertRaises(PackageValidationError, msg=f"Expected rejection for {rel}"):
                collect_and_validate_package(repo)

    def test_man_016_missing_required_entrypoint_fails(self) -> None:
        repo = _create_fixture_repo(self.tmp_path)
        (repo / "skill" / "SKILL.md").unlink()
        with self.assertRaises(PackageValidationError):
            collect_and_validate_package(repo)

    def test_man_017_missing_relative_skill_dependency_fails(self) -> None:
        repo = _create_fixture_repo(self.tmp_path)
        (repo / "skill" / "SKILL.md").write_text(
            "# Skill\n\nLoad `policies/base.md` before running `scripts/verify_repo.sh`.\n",
            encoding="utf-8",
        )
        with self.assertRaises(PackageValidationError):
            collect_and_validate_package(repo)

        # Adding both referenced dependencies satisfies MAN-017
        p_base = repo / "skill" / "policies" / "base.md"
        p_base.write_text("# Base\n", encoding="utf-8")
        os.chmod(p_base, 0o644)
        s_verify = repo / "skill" / "scripts" / "verify_repo.sh"
        s_verify.write_text("#!/usr/bin/env bash\nexit 0\n", encoding="utf-8")
        os.chmod(s_verify, 0o755)

        plan = collect_and_validate_package(repo)
        self.assertIn("policies/base.md", [f.package_rel_path for f in plan.files])
        self.assertIn("scripts/verify_repo.sh", [f.package_rel_path for f in plan.files])

    def test_man_018_installer_has_no_duplicate_hardcoded_payload_list(self) -> None:
        install_text = (REPO_ROOT / "install.sh").read_text(encoding="utf-8")
        self.assertNotIn("SKILL.md", install_text)
        self.assertNotIn("skill/scripts", install_text)
        self.assertNotIn("skill/policies", install_text)
        self.assertNotIn("skill/templates", install_text)
        self.assertIn("harness_manager.py", install_text)

    def test_man_019_020_relative_paths_and_offline_independence(self) -> None:
        repo = _create_fixture_repo(self.tmp_path)
        script = repo / "skill" / "scripts" / "hello.sh"
        script.write_text("#!/usr/bin/env bash\necho ok\n", encoding="utf-8")
        os.chmod(script, 0o755)
        tmpl = repo / "skill" / "templates" / "nested" / "readme.tmpl"
        tmpl.parent.mkdir(parents=True)
        tmpl.write_text("# Template\n", encoding="utf-8")
        os.chmod(tmpl, 0o644)

        plan = collect_and_validate_package(repo)
        dest = self.tmp_path / "installed-offline"
        build_package_to_directory(plan, dest)

        # Strip skill/ prefix while preserving internal relative hierarchy
        self.assertTrue((dest / "SKILL.md").is_file())
        self.assertTrue((dest / "scripts" / "hello.sh").is_file())
        self.assertTrue((dest / "templates" / "nested" / "readme.tmpl").is_file())
        self.assertFalse((dest / "skill").exists())

        # Completely delete the Source Repository and verify offline independence
        shutil.rmtree(repo)
        self.assertFalse(repo.exists())
        meta = verify_installed_directory(dest)
        self.assertEqual(meta["version"], "0.1.0")
        self.assertIn("scripts/hello.sh", meta["files"])
        self.assertIn("templates/nested/readme.tmpl", meta["files"])

    def test_man_021_022_023_024_version_and_metadata_semantics(self) -> None:
        repo = _create_fixture_repo(self.tmp_path, release_status="draft")
        m_before = load_manifest_file(repo / "skill-manifest.yaml")
        self.assertEqual(m_before["skill"]["version"], "0.1.0")
        self.assertEqual(m_before["skill"]["release_status"], "draft")

        # MAN-021: Ordinary development addition does not require changing skill.version
        p = repo / "skill" / "policies" / "dev.md"
        p.write_text("# Dev edit\n", encoding="utf-8")
        os.chmod(p, 0o644)
        plan1 = collect_and_validate_package(repo)
        self.assertEqual(plan1.manifest["skill"]["version"], "0.1.0")

        # MAN-022 & MAN-024: Release update bumps SemVer, sets released, matches metadata
        m_path = repo / "skill-manifest.yaml"
        m_text = m_path.read_text(encoding="utf-8")
        m_text = m_text.replace('version: "0.1.0"', 'version: "0.2.0"')
        m_text = m_text.replace('release_status: "draft"', 'release_status: "released"')
        m_path.write_text(m_text, encoding="utf-8")

        plan2 = collect_and_validate_package(repo)
        dest = self.tmp_path / "pkg-v020"
        meta = build_package_to_directory(plan2, dest)
        verified = verify_installed_directory(dest, expected_manifest=plan2.manifest)
        self.assertEqual(verified["version"], "0.2.0")
        self.assertEqual(verified["release_status"], "released")
        self.assertEqual(meta, verified)

        # MAN-023: Changing manifest_schema_version does not require changing skill.version
        m_text2 = m_path.read_text(encoding="utf-8").replace(
            'manifest_schema_version: "1.0"', 'manifest_schema_version: "1.1"'
        )
        m_path.write_text(m_text2, encoding="utf-8")
        plan3 = collect_and_validate_package(repo)
        self.assertEqual(plan3.manifest["manifest_schema_version"], "1.1")
        self.assertEqual(plan3.manifest["skill"]["version"], "0.2.0")

        # Tampering with metadata version fails MAN-024 check
        meta_file = dest / ".skill-package-meta.json"
        tampered = json.loads(meta_file.read_text(encoding="utf-8"))
        tampered["version"] = "9.9.9"
        meta_file.write_text(json.dumps(tampered), encoding="utf-8")
        with self.assertRaises(PackageValidationError):
            verify_installed_directory(dest, expected_manifest=plan2.manifest)

    def test_man_025_permission_validation(self) -> None:
        # Non-executable script under skill/scripts/ fails
        repo1 = _create_fixture_repo(self.tmp_path / "perm-noexec")
        s = repo1 / "skill" / "scripts" / "run.sh"
        s.write_text("#!/usr/bin/env bash\nexit 0\n", encoding="utf-8")
        os.chmod(s, 0o644)
        with self.assertRaises(PackageValidationError):
            collect_and_validate_package(repo1)

        # Group/world-writable file fails
        repo2 = _create_fixture_repo(self.tmp_path / "perm-worldwrite")
        p = repo2 / "skill" / "policies" / "loose.md"
        p.write_text("# Loose\n", encoding="utf-8")
        os.chmod(p, 0o666)
        with self.assertRaises(PackageValidationError):
            collect_and_validate_package(repo2)


if __name__ == "__main__":
    unittest.main()
