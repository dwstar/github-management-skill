"""Atomic installer, upgrader, uninstaller, and offline verifier for github-management-skill.

All package contents and harness targets are derived solely from skill-manifest.yaml.
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import stat
import sys
import tempfile
from pathlib import Path
from typing import Any

# Ensure sibling modules in tools/ are importable regardless of current working directory.
_TOOLS_DIR = Path(__file__).resolve().parent
if str(_TOOLS_DIR) not in sys.path:
    sys.path.insert(0, str(_TOOLS_DIR))

from manifest_parser import ManifestParseError, load_manifest_file
from package_builder import (
    PackageValidationError,
    build_package_to_directory,
    collect_and_validate_package,
    validate_manifest_schema,
    verify_installed_directory,
)


class InstallError(RuntimeError):
    """Raised when installation, upgrade, or uninstallation fails closed."""


def expand_home_path(raw_path: str, home_dir: Path) -> Path:
    """Expand leading '~' strictly against the provided home_dir."""
    if raw_path == "~":
        return home_dir
    if raw_path.startswith("~/"):
        return home_dir / raw_path[2:]
    return Path(raw_path)


def _canonical(path: Path) -> Path:
    return Path(os.path.realpath(path))


def _is_owned_harness_symlink(link_path: Path, expected_target: Path) -> bool:
    """Return True iff link_path is a symlink pointing to expected_target."""
    if not os.path.lexists(link_path):
        return False
    st = os.lstat(link_path)
    if not stat.S_ISLNK(st.st_mode):
        return False
    raw_target = Path(os.readlink(link_path))
    resolved_target = (
        raw_target if raw_target.is_absolute() else (link_path.parent / raw_target)
    )
    return _canonical(resolved_target) == _canonical(expected_target)


def _enabled_harness_targets(manifest: dict[str, Any], home_dir: Path) -> dict[str, Path]:
    targets: dict[str, Path] = {}
    for name, cfg in manifest["harnesses"].items():
        if cfg["enabled"]:
            targets[name] = expand_home_path(cfg["target"], home_dir)
    return targets


def _verify_existing_target_ownership(
    target_dir: Path,
    expected_skill_name: str,
    metadata_filename: str,
) -> dict[str, Any]:
    """Verify target_dir is a real directory owned by expected_skill_name."""
    if stat.S_ISLNK(os.lstat(target_dir).st_mode):
        raise InstallError(
            f"Refusing to modify symlink at target directory: {target_dir}"
        )
    if not target_dir.is_dir():
        raise InstallError(
            f"Refusing to modify non-directory at target path: {target_dir}"
        )
    try:
        meta = verify_installed_directory(
            target_dir, expected_manifest=None, metadata_filename=metadata_filename
        )
    except PackageValidationError as exc:
        raise InstallError(
            f"Existing target directory {target_dir} is not a verified Skill installation: {exc}"
        ) from exc
    if meta.get("skill_name") != expected_skill_name:
        raise InstallError(
            f"Existing installation at {target_dir} belongs to {meta.get('skill_name')!r}, "
            f"not {expected_skill_name!r}"
        )
    return meta


def install_skill(
    repo_root: Path,
    manifest_path: Path | None = None,
    home_dir: Path | None = None,
    allow_draft: bool = False,
    upgrade: bool = False,
    dry_run: bool = False,
    _fail_after_staging_hook: Any = None,
) -> dict[str, Any]:
    """Validate, stage, atomically install, link harnesses, and post-verify the Skill."""
    resolved_home = (
        Path(home_dir)
        if home_dir is not None
        else Path(os.environ.get("HOME", str(Path.home())))
    )

    try:
        plan = collect_and_validate_package(repo_root, manifest_path=manifest_path)
    except PackageValidationError as exc:
        raise InstallError(f"Package validation failed: {exc}") from exc

    manifest = plan.manifest
    skill_name = manifest["skill"]["name"]
    version = manifest["skill"]["version"]
    release_status = manifest["skill"]["release_status"]
    inst = manifest["installation"]
    metadata_filename = plan.metadata_filename

    if release_status != "released" and inst["reject_draft_by_default"] and not allow_draft:
        raise InstallError(
            f"Refusing to install package with release_status={release_status!r}. "
            "Pass --allow-draft explicitly for development/test installation."
        )

    target_dir = expand_home_path(manifest["package"]["target_directory"], resolved_home)
    harness_targets = _enabled_harness_targets(manifest, resolved_home)

    target_exists = os.path.lexists(target_dir)
    if target_exists:
        if not upgrade and not inst["overwrite_existing"]:
            raise InstallError(
                f"Target directory already exists: {target_dir} "
                "(overwrite_existing is false; pass --upgrade to replace a verified installation)"
            )
        _verify_existing_target_ownership(target_dir, skill_name, metadata_filename)

    # Pre-check all harness link targets before touching disk
    for h_name, link_path in harness_targets.items():
        if os.path.lexists(link_path) and not _is_owned_harness_symlink(link_path, target_dir):
            raise InstallError(
                f"Refusing to overwrite non-owned harness path for {h_name!r}: {link_path}"
            )

    summary = {
        "action": "upgrade" if (target_exists and upgrade) else "install",
        "dry_run": dry_run,
        "skill_name": skill_name,
        "version": version,
        "release_status": release_status,
        "target_directory": str(target_dir),
        "files": [pf.package_rel_path for pf in plan.files],
        "metadata_file": metadata_filename,
        "harnesses": {k: str(v) for k, v in harness_targets.items()},
    }
    if dry_run:
        return summary

    target_dir.parent.mkdir(parents=True, exist_ok=True)
    staging_parent = Path(
        tempfile.mkdtemp(prefix=f".{skill_name}-stage-", dir=target_dir.parent)
    )
    staged_payload = staging_parent / "payload"
    backup_dir: Path | None = None
    created_links: list[Path] = []
    moved_into_place = False

    try:
        build_package_to_directory(plan, staged_payload)
        verify_installed_directory(
            staged_payload,
            expected_manifest=manifest,
            metadata_filename=metadata_filename,
        )

        if _fail_after_staging_hook is not None:
            _fail_after_staging_hook(staged_payload)

        if target_exists:
            backup_dir = Path(
                tempfile.mkdtemp(prefix=f".{skill_name}-backup-", dir=target_dir.parent)
            )
            backup_slot = backup_dir / "previous"
            os.rename(target_dir, backup_slot)
            os.rename(staged_payload, target_dir)
            moved_into_place = True
        else:
            os.rename(staged_payload, target_dir)
            moved_into_place = True

        for h_name, link_path in harness_targets.items():
            link_path.parent.mkdir(parents=True, exist_ok=True)
            if os.path.lexists(link_path):
                # Already verified as an owned symlink above; refresh cleanly
                os.unlink(link_path)
            os.symlink(str(target_dir), str(link_path))
            created_links.append(link_path)

        # Post-install verification
        verify_installed_directory(
            target_dir,
            expected_manifest=manifest,
            metadata_filename=metadata_filename,
        )
        for h_name, link_path in harness_targets.items():
            if not _is_owned_harness_symlink(link_path, target_dir):
                raise InstallError(
                    f"Post-install verification failed for harness link {h_name!r}: {link_path}"
                )

    except Exception as exc:
        # Roll back atomically on any failure
        for lp in created_links:
            if _is_owned_harness_symlink(lp, target_dir):
                try:
                    os.unlink(lp)
                except OSError:
                    pass
        if moved_into_place and os.path.lexists(target_dir):
            shutil.rmtree(target_dir, ignore_errors=True)
        if backup_dir is not None:
            backup_slot = backup_dir / "previous"
            if backup_slot.exists() and not os.path.lexists(target_dir):
                os.rename(backup_slot, target_dir)
        raise InstallError(f"Installation failed and was rolled back: {exc}") from exc
    finally:
        if staging_parent.exists():
            shutil.rmtree(staging_parent, ignore_errors=True)
        if backup_dir is not None and backup_dir.exists():
            shutil.rmtree(backup_dir, ignore_errors=True)

    return summary


def uninstall_skill(
    repo_root: Path,
    manifest_path: Path | None = None,
    home_dir: Path | None = None,
    dry_run: bool = False,
) -> dict[str, Any]:
    """Safely remove only verified Skill installation files and owned harness symlinks."""
    resolved_home = (
        Path(home_dir)
        if home_dir is not None
        else Path(os.environ.get("HOME", str(Path.home())))
    )
    m_path = manifest_path if manifest_path is not None else (repo_root / "skill-manifest.yaml")
    try:
        manifest = validate_manifest_schema(load_manifest_file(m_path))
    except (ManifestParseError, PackageValidationError) as exc:
        raise InstallError(f"Manifest validation failed: {exc}") from exc

    skill_name = manifest["skill"]["name"]
    metadata_filename = manifest["installation"]["generated_metadata_file"]
    target_dir = expand_home_path(manifest["package"]["target_directory"], resolved_home)
    harness_targets = _enabled_harness_targets(manifest, resolved_home)

    # Safety check: never delete home_dir or filesystem root
    if _canonical(target_dir) in (_canonical(resolved_home), Path("/")):
        raise InstallError(f"Refusing to remove unsafe target directory: {target_dir}")

    target_exists = os.path.lexists(target_dir)
    if target_exists:
        _verify_existing_target_ownership(target_dir, skill_name, metadata_filename)

    owned_links: list[Path] = []
    refused_paths: list[str] = []

    for h_name, link_path in harness_targets.items():
        if not os.path.lexists(link_path):
            continue
        if _is_owned_harness_symlink(link_path, target_dir):
            owned_links.append(link_path)
        else:
            refused_paths.append(str(link_path))

    result = {
        "action": "uninstall",
        "dry_run": dry_run,
        "skill_name": skill_name,
        "target_directory": str(target_dir),
        "target_removed": bool(target_exists),
        "removed_harnesses": [str(p) for p in owned_links],
        "refused_harnesses": refused_paths,
    }

    if dry_run:
        return result

    for link_path in owned_links:
        os.unlink(link_path)

    if target_exists:
        shutil.rmtree(target_dir)

    if refused_paths:
        raise InstallError(
            "Refused to remove non-owned harness path(s): " + ", ".join(refused_paths)
        )

    return result


def verify_source(repo_root: Path, manifest_path: Path | None = None) -> dict[str, Any]:
    try:
        plan = collect_and_validate_package(repo_root, manifest_path=manifest_path)
    except PackageValidationError as exc:
        raise InstallError(f"Source validation failed: {exc}") from exc
    return {
        "status": "ok",
        "skill_name": plan.manifest["skill"]["name"],
        "version": plan.manifest["skill"]["version"],
        "release_status": plan.manifest["skill"]["release_status"],
        "files": [pf.package_rel_path for pf in plan.files],
        "excluded_files": list(plan.excluded_files),
    }


def verify_installed(
    installed_dir: Path,
    manifest_path: Path | None = None,
) -> dict[str, Any]:
    expected_manifest = None
    metadata_filename = ".skill-package-meta.json"
    if manifest_path is not None:
        try:
            expected_manifest = validate_manifest_schema(load_manifest_file(manifest_path))
            metadata_filename = expected_manifest["installation"]["generated_metadata_file"]
        except (ManifestParseError, PackageValidationError) as exc:
            raise InstallError(f"Manifest validation failed: {exc}") from exc
    try:
        meta = verify_installed_directory(
            installed_dir,
            expected_manifest=expected_manifest,
            metadata_filename=metadata_filename,
        )
    except PackageValidationError as exc:
        raise InstallError(f"Installed package verification failed: {exc}") from exc
    return {"status": "ok", "metadata": meta}


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Install, uninstall, or verify github-management-skill from skill-manifest.yaml."
    )
    sub = parser.add_subparsers(dest="command", required=True)

    p_inst = sub.add_parser("install", help="Build and install the Skill package")
    p_inst.add_argument("--repo-root", type=Path, default=_TOOLS_DIR.parent)
    p_inst.add_argument("--manifest", type=Path, default=None)
    p_inst.add_argument("--home", type=Path, default=None)
    p_inst.add_argument("--allow-draft", action="store_true")
    p_inst.add_argument("--upgrade", action="store_true")
    p_inst.add_argument("--dry-run", action="store_true")
    p_inst.add_argument("--json", action="store_true", dest="as_json")

    p_uninst = sub.add_parser("uninstall", help="Safely uninstall the Skill package")
    p_uninst.add_argument("--repo-root", type=Path, default=_TOOLS_DIR.parent)
    p_uninst.add_argument("--manifest", type=Path, default=None)
    p_uninst.add_argument("--home", type=Path, default=None)
    p_uninst.add_argument("--dry-run", action="store_true")
    p_uninst.add_argument("--json", action="store_true", dest="as_json")

    p_vsrc = sub.add_parser("verify-source", help="Validate manifest and source package payload")
    p_vsrc.add_argument("--repo-root", type=Path, default=_TOOLS_DIR.parent)
    p_vsrc.add_argument("--manifest", type=Path, default=None)
    p_vsrc.add_argument("--json", action="store_true", dest="as_json")

    p_vinst = sub.add_parser("verify-installed", help="Verify an installed Skill directory offline")
    p_vinst.add_argument("installed_dir", type=Path)
    p_vinst.add_argument("--manifest", type=Path, default=None)
    p_vinst.add_argument("--json", action="store_true", dest="as_json")

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = _build_parser()
    args = parser.parse_args(argv)

    try:
        if args.command == "install":
            out = install_skill(
                repo_root=args.repo_root,
                manifest_path=args.manifest,
                home_dir=args.home,
                allow_draft=args.allow_draft,
                upgrade=args.upgrade,
                dry_run=args.dry_run,
            )
        elif args.command == "uninstall":
            out = uninstall_skill(
                repo_root=args.repo_root,
                manifest_path=args.manifest,
                home_dir=args.home,
                dry_run=args.dry_run,
            )
        elif args.command == "verify-source":
            out = verify_source(repo_root=args.repo_root, manifest_path=args.manifest)
        elif args.command == "verify-installed":
            out = verify_installed(
                installed_dir=args.installed_dir, manifest_path=args.manifest
            )
        else:
            parser.error(f"Unknown command: {args.command}")
            return 2
    except InstallError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1

    if args.as_json:
        print(json.dumps(out, indent=2, sort_keys=False))
    else:
        print(json.dumps(out, indent=2, sort_keys=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
