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

# Target filename -> template path relative to installed Skill root
TYPE_TEMPLATE_MAP: dict[str, list[tuple[str, str]]] = {
    "skill": [
        (".gitignore", "templates/common/gitignore.tmpl"),
        ("README.md", "templates/common/README.md.tmpl"),
        ("AGENTS.md", "templates/skill/AGENTS.md.tmpl"),
        ("SKILL.md", "templates/skill/SKILL.md.tmpl"),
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

    proposals: list[dict[str, Any]] = []
    created_files: list[str] = []
    skipped_existing: list[str] = []

    for target_rel, template_rel in TYPE_TEMPLATE_MAP[norm_type]:
        dest = toplevel / target_rel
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
            # Exclusive creation guarantees an existing file can never be overwritten
            with open(dest, "x", encoding="utf-8") as fh:
                fh.write(rendered)
            os.chmod(dest, 0o644)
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

    # Informational reminder if LICENSE is missing (never auto-selects a legal license)
    advisories: list[str] = []
    if not os.path.lexists(toplevel / "LICENSE"):
        advisories.append(
            "No LICENSE file found; ask the user which license to add if one is desired."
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
        )
    except StandardsError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1

    print(json.dumps(result, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
