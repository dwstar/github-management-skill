#!/usr/bin/env python3
"""Non-destructive repository standards configurator (Step 5).

Selects templates strictly from the user-provided Repository Type and Visibility.
Never infers repository type from directory names, never overwrites or deletes
existing files, and never copies Skill scripts or policies into the target repo.
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
from pathlib import Path
from typing import Any

SKILL_ROOT = Path(__file__).resolve().parent.parent
RULES_PATH = SKILL_ROOT / "policies" / "rules.json"

TYPE_DISPLAY_NAMES = {
    "skill": "Skill",
    "agent": "Agent",
    "project": "Project",
    "library": "Library",
}

VISIBILITY_DISPLAY_NAMES = {
    "public": "Public",
    "private": "Private",
}

# Target relative path -> template path relative to installed Skill root
TYPE_TEMPLATE_MAP: dict[str, list[tuple[str, str]]] = {
    "skill": [
        (".gitignore", "templates/common/gitignore.tmpl"),
        ("README.md", "templates/skill/README.md.tmpl"),
        ("AGENTS.md", "templates/skill/AGENTS.md.tmpl"),
        ("skill/SKILL.md", "templates/skill/SKILL.md.tmpl"),
        ("skill/scripts/.gitkeep", "templates/skill/gitkeep.tmpl"),
        ("skill/policies/.gitkeep", "templates/skill/gitkeep.tmpl"),
        ("skill/templates/.gitkeep", "templates/skill/gitkeep.tmpl"),
        ("docs/README.md", "templates/skill/docs-README.md.tmpl"),
        ("tests/README.md", "templates/skill/tests-README.md.tmpl"),
        ("skill-manifest.yaml", "templates/skill/skill-manifest.yaml.tmpl"),
        ("install.sh", "templates/skill/install.sh.tmpl"),
        ("uninstall.sh", "templates/skill/uninstall.sh.tmpl"),
        ("tools/harness_manager.py", "templates/skill/tools/harness_manager.py.tmpl"),
        ("tools/package_builder.py", "templates/skill/tools/package_builder.py.tmpl"),
        ("tools/manifest_parser.py", "templates/skill/tools/manifest_parser.py.tmpl"),
    ],
    "agent": [
        (".gitignore", "templates/common/gitignore.tmpl"),
        ("README.md", "templates/common/README.md.tmpl"),
        ("AGENTS.md", "templates/agent/AGENTS.md.tmpl"),
    ],
    "project": [
        (".gitignore", "templates/common/gitignore.tmpl"),
        ("README.md", "templates/common/README.md.tmpl"),
        ("AGENTS.md", "templates/project/AGENTS.md.tmpl"),
    ],
    "library": [
        (".gitignore", "templates/common/gitignore.tmpl"),
        ("README.md", "templates/common/README.md.tmpl"),
        ("AGENTS.md", "templates/library/AGENTS.md.tmpl"),
    ],
}

VISIBILITY_POLICY_MAP: dict[str, list[str]] = {
    "public": ["policies/base.md", "policies/public.md", "policies/rules.json"],
    "private": ["policies/base.md", "policies/private.md", "policies/rules.json"],
}

LICENSE_ALIASES = {
    "none": "none",
    "mit": "MIT",
    "apache-2.0": "Apache-2.0",
    "proprietary": "proprietary",
}


class StandardsError(RuntimeError):
    """Raised when standards inspection or application fails closed."""


def _resolve_repo_root(repo_path: Path) -> Path:
    if not repo_path.exists() or not repo_path.is_dir():
        raise StandardsError(f"Repository path does not exist or is not a directory: {repo_path}")
    check = subprocess.run(
        ["git", "-C", str(repo_path), "rev-parse", "--is-inside-work-tree"],
        capture_output=True,
        text=True,
        check=False,
    )
    if check.returncode != 0 or check.stdout.strip() != "true":
        raise StandardsError(f"Directory is not a Git repository: {repo_path}")
    top = subprocess.run(
        ["git", "-C", str(repo_path), "rev-parse", "--show-toplevel"],
        capture_output=True,
        text=True,
        check=True,
    ).stdout.strip()
    return Path(os.path.realpath(top))


def _normalize_target_rel(target_rel: str) -> str:
    if not target_rel or os.path.isabs(target_rel) or target_rel.startswith(("/", "\\")):
        raise StandardsError(f"Unsafe standards target path: {target_rel!r}")
    parts = Path(target_rel).parts
    if not parts or any(part in ("", ".", "..") for part in parts):
        raise StandardsError(f"Unsafe standards target path: {target_rel!r}")
    return "/".join(parts)


def _assert_under_repo(toplevel: Path, candidate: Path) -> None:
    top_real = Path(os.path.realpath(toplevel))
    candidate_real = Path(os.path.realpath(candidate))
    try:
        candidate_real.relative_to(top_real)
    except ValueError as exc:
        raise StandardsError(f"Standards path escapes repository root: {candidate}") from exc


def _prepare_destination(toplevel: Path, target_rel: str, *, create_parents: bool) -> Path:
    rel = _normalize_target_rel(target_rel)
    dest = toplevel.joinpath(*rel.split("/"))
    current = toplevel
    for part in rel.split("/")[:-1]:
        current = current / part
        if current.is_symlink():
            raise StandardsError(f"Refusing to write through symlink: {current}")
        if current.exists() and not current.is_dir():
            raise StandardsError(f"Standards parent path is not a directory: {current}")
        if create_parents and not current.exists():
            current.mkdir()
            os.chmod(current, 0o755)
        if current.exists():
            if current.is_symlink() or not current.is_dir():
                raise StandardsError(f"Standards parent path is not a safe directory: {current}")
            _assert_under_repo(toplevel, current)
    if dest.is_symlink():
        raise StandardsError(f"Refusing to write standards through symlink: {dest}")
    if dest.parent.exists():
        _assert_under_repo(toplevel, dest.parent)
    return dest


def _load_license_governance() -> dict[str, Any]:
    if not RULES_PATH.is_file():
        raise StandardsError("Required Skill policy file missing: policies/rules.json")
    try:
        rules = json.loads(RULES_PATH.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise StandardsError(f"Failed to load policies/rules.json: {exc}") from exc

    governance = rules.get("repository_governance")
    if not isinstance(governance, dict):
        raise StandardsError("policies/rules.json is missing repository_governance")

    license_cfg = governance.get("license")
    public_cfg = governance.get("public_repository")
    if not isinstance(license_cfg, dict) or not isinstance(public_cfg, dict):
        raise StandardsError("repository_governance license policy is incomplete")

    allowed = license_cfg.get("allowed")
    default = license_cfg.get("default")
    default_policy = license_cfg.get("default_policy")
    if (
        not isinstance(allowed, list)
        or not allowed
        or default not in allowed
        or not isinstance(default_policy, str)
        or not default_policy
    ):
        raise StandardsError("repository_governance license policy is invalid")

    return {
        "default": default,
        "default_policy": default_policy,
        "require_explicit_selection": bool(license_cfg.get("require_explicit_selection")),
        "allowed": list(allowed),
        "allow_without_license": bool(public_cfg.get("allow_without_license")),
        "require_license_confirmation": bool(public_cfg.get("require_license_confirmation")),
        "warn_about_public_visibility": bool(public_cfg.get("warn_about_public_visibility")),
    }


def _normalize_license(license_value: str | None, governance: dict[str, Any]) -> tuple[str, str]:
    if license_value is None or not str(license_value).strip():
        return str(governance["default"]), "default"
    normalized = LICENSE_ALIASES.get(license_value.strip().lower())
    if normalized is None or normalized not in governance["allowed"]:
        allowed = ", ".join(governance["allowed"])
        raise StandardsError(
            f"Unsupported license {license_value!r}; choose one of {allowed}."
        )
    return normalized, "user-provided"


def _license_policy_name(selected: str, governance: dict[str, Any]) -> str:
    if selected == "none":
        return str(governance["default_policy"])
    return selected


def _render_template(template_rel: str, replacements: dict[str, str]) -> str:
    template_abs = SKILL_ROOT / template_rel
    if not template_abs.is_file():
        raise StandardsError(f"Required Skill template missing: {template_rel}")
    text = template_abs.read_text(encoding="utf-8")
    for placeholder, value in replacements.items():
        text = text.replace(placeholder, value)
    return text


def configure_standards(
    repo_path: Path,
    repo_type: str,
    visibility: str,
    *,
    apply: bool = False,
    license_value: str | None = None,
    confirm_license: bool = False,
) -> dict[str, Any]:
    norm_type = repo_type.strip().lower()
    if norm_type not in TYPE_TEMPLATE_MAP:
        raise StandardsError(
            f"Unsupported repository type {repo_type!r}; choose one of Skill, Agent, Project, Library."
        )

    norm_vis = visibility.strip().lower()
    if norm_vis not in VISIBILITY_POLICY_MAP:
        raise StandardsError(
            f"Unsupported visibility {visibility!r}; choose Public or Private."
        )

    toplevel = _resolve_repo_root(repo_path)
    repo_name = toplevel.name
    replacements = {
        "{{REPO_NAME}}": repo_name,
        "{{REPO_TYPE}}": TYPE_DISPLAY_NAMES[norm_type],
        "{{VISIBILITY}}": VISIBILITY_DISPLAY_NAMES[norm_vis],
    }

    applicable_policies = VISIBILITY_POLICY_MAP[norm_vis]
    for policy_rel in applicable_policies:
        if not (SKILL_ROOT / policy_rel).is_file():
            raise StandardsError(f"Required Skill policy file missing: {policy_rel}")

    governance = _load_license_governance()
    selected_license, license_source = _normalize_license(license_value, governance)
    license_policy = _license_policy_name(selected_license, governance)
    license_present = os.path.lexists(toplevel / "LICENSE")
    public_confirmation_required = (
        norm_vis == "public" and governance["require_license_confirmation"]
    )
    if apply and public_confirmation_required and not confirm_license:
        raise StandardsError(
            "Public repository license choice requires explicit confirmation "
            "(--confirm-license). Default license is none with all-rights-reserved."
        )
    if (
        apply
        and norm_vis == "public"
        and selected_license == "none"
        and not governance["allow_without_license"]
    ):
        raise StandardsError("Public repositories require an explicit license under current policy.")

    proposals: list[dict[str, Any]] = []
    created_files: list[str] = []
    skipped_existing: list[str] = []

    for target_rel, template_rel in TYPE_TEMPLATE_MAP[norm_type]:
        dest = _prepare_destination(toplevel, target_rel, create_parents=False)
        if os.path.lexists(dest):
            skipped_existing.append(target_rel)
            proposals.append(
                {
                    "target_file": target_rel,
                    "template": template_rel,
                    "action": "skip_existing",
                    "reason": "File already exists; preserved without modification.",
                }
            )
            continue

        rendered = _render_template(template_rel, replacements)
        if apply:
            dest = _prepare_destination(toplevel, target_rel, create_parents=True)
            # Exclusive creation guarantees an existing file can never be overwritten
            with open(dest, "x", encoding="utf-8") as fh:
                fh.write(rendered)
            os.chmod(dest, 0o755 if dest.suffix == ".sh" else 0o644)
            created_files.append(target_rel)
            action = "created"
        else:
            action = "would_create"

        proposals.append(
            {
                "target_file": target_rel,
                "template": template_rel,
                "action": action,
                "byte_length": len(rendered.encode("utf-8")),
            }
        )

    # Never auto-create or rewrite LICENSE. Default remains none / all-rights-reserved.
    advisories: list[str] = []
    if license_present:
        advisories.append(
            "An existing LICENSE file was found and preserved. The Skill never overwrites "
            "or deletes an existing license."
        )
        if selected_license == "none":
            advisories.append(
                "Selected license is none, but an existing LICENSE file is present. "
                "Confirm whether that file should remain."
            )
    else:
        advisories.append(
            "Default license is none. Default policy is all-rights-reserved. "
            "No LICENSE file will be created unless the user explicitly selects a license "
            "and adds the file."
        )
        if selected_license != "none":
            advisories.append(
                f"Selected license is {selected_license}. The Skill does not generate legal "
                "license text; add the LICENSE file yourself if that selection should be published."
            )
    if norm_vis == "public" and governance["warn_about_public_visibility"]:
        if selected_license == "none":
            advisories.append(
                "Public visibility without a LICENSE means the repository can be viewed, "
                "but no reuse rights are granted. Confirm all-rights-reserved before applying."
            )
        else:
            advisories.append(
                "Public visibility makes repository contents viewable. Confirm the selected "
                f"license ({selected_license}) before applying."
            )
    if public_confirmation_required and not confirm_license:
        advisories.append(
            "Public repository license confirmation is required before --apply."
        )
    if norm_type == "skill" and os.path.lexists(toplevel / "SKILL.md"):
        advisories.append(
            "A root-level SKILL.md exists. Skill Source Repositories keep the installable "
            "entrypoint at skill/SKILL.md; the existing root file was preserved."
        )

    return {
        "status": "applied" if apply else "preview",
        "repository_root": str(toplevel),
        "repository_name": repo_name,
        "repository_type": TYPE_DISPLAY_NAMES[norm_type],
        "repository_type_source": "user-provided",
        "visibility": VISIBILITY_DISPLAY_NAMES[norm_vis],
        "visibility_source": "user-provided",
        "visibility_verified": False,
        "license": selected_license,
        "license_source": license_source,
        "license_policy": license_policy,
        "license_file_present": license_present,
        "license_file_action": "preserve_existing" if license_present else "do_not_create",
        "license_confirmation_required": public_confirmation_required,
        "license_confirmed": bool(confirm_license),
        "allowed_licenses": governance["allowed"],
        "applicable_policies": applicable_policies,
        "created_files": created_files,
        "skipped_existing": skipped_existing,
        "proposals": proposals,
        "advisories": advisories,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Preview or non-destructively apply repository standards templates."
    )
    parser.add_argument("--repo", type=Path, required=True, help="Target local Git repository path")
    parser.add_argument(
        "--type",
        dest="repo_type",
        choices=["Skill", "Agent", "Project", "Library", "skill", "agent", "project", "library"],
        required=True,
        help="User-selected Repository Type (never inferred from repo name)",
    )
    parser.add_argument(
        "--visibility",
        choices=["Public", "Private", "public", "private"],
        required=True,
        help="User-selected intended Visibility (policy input; unverified)",
    )
    parser.add_argument(
        "--license",
        dest="license_value",
        choices=["none", "MIT", "Apache-2.0", "proprietary", "None", "mit", "apache-2.0", "Proprietary"],
        default=None,
        help="Explicit license selection. Omitted means default none / all-rights-reserved.",
    )
    parser.add_argument(
        "--confirm-license",
        action="store_true",
        help="Confirm the license choice. Required for --apply on Public repositories.",
    )
    parser.add_argument(
        "--apply",
        action="store_true",
        help="Create missing standard files only (default is read-only preview)",
    )
    parser.add_argument("--json", action="store_true", dest="as_json")
    args = parser.parse_args(argv)

    try:
        result = configure_standards(
            args.repo,
            args.repo_type,
            args.visibility,
            apply=args.apply,
            license_value=args.license_value,
            confirm_license=args.confirm_license,
        )
    except StandardsError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1

    print(json.dumps(result, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
