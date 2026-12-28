#!/usr/bin/env python3
"""Preview or install local Git hooks into .git/hooks without committing them.

Never overwrites an unmanaged existing hook, never writes hooks into the working
tree, and never publishes commits to a remote.
"""

from __future__ import annotations

import argparse
import json
import os
import stat
import subprocess
import sys
from pathlib import Path
from typing import Any

SKILL_ROOT = Path(__file__).resolve().parent.parent
HOOK_MARKER = "github-management-skill managed hook"
HOOK_TEMPLATES = {
    "pre-commit": "templates/githooks/pre-commit.tmpl",
    "pre-push": "templates/githooks/pre-push.tmpl",
}
CONFIG_TEMPLATE = "templates/gitleaks/gitleaks.toml.tmpl"


class HookInstallError(RuntimeError):
    """Raised when local hook installation cannot proceed safely."""


def resolve_repo_root(repo_path: Path) -> Path:
    if not repo_path.exists() or not repo_path.is_dir():
        raise HookInstallError(f"Repository path does not exist or is not a directory: {repo_path}")
    proc = subprocess.run(
        ["git", "-C", str(repo_path), "rev-parse", "--show-toplevel"],
        capture_output=True,
        text=True,
        check=False,
    )
    if proc.returncode != 0:
        raise HookInstallError(f"Not a Git repository: {repo_path}")
    return Path(os.path.realpath(proc.stdout.strip()))


def _render(template_rel: str, replacements: dict[str, str]) -> str:
    template_abs = SKILL_ROOT / template_rel
    if not template_abs.is_file():
        raise HookInstallError(f"Required Skill template missing: {template_rel}")
    text = template_abs.read_text(encoding="utf-8")
    for placeholder, value in replacements.items():
        if any(ch in value for ch in ("'", "\n", "\r")):
            raise HookInstallError(f"Unsafe replacement value for {placeholder}")
        text = text.replace(placeholder, value)
    return text


def _hook_state(hook_path: Path) -> str:
    if not os.path.lexists(hook_path):
        return "missing"
    if stat.S_ISLNK(os.lstat(hook_path).st_mode) or not hook_path.is_file():
        return "conflict"
    try:
        text = hook_path.read_text(encoding="utf-8")
    except OSError:
        return "conflict"
    if HOOK_MARKER in text:
        return "managed"
    return "conflict"


def install_hooks(repo_path: Path, *, apply: bool = False, confirm_install: bool = False) -> dict[str, Any]:
    if apply and not confirm_install:
        raise HookInstallError(
            "Explicit user confirmation is required before installing local hooks (pass --confirm-install)."
        )

    repo_root = resolve_repo_root(repo_path)
    replacements = {"{{SKILL_ROOT}}": str(SKILL_ROOT)}
    proposals: list[dict[str, Any]] = []
    installed: list[str] = []
    skipped: list[str] = []

    hooks_dir = repo_root / ".git" / "hooks"
    gms_dir = repo_root / ".git" / "gms"
    config_text = _render(CONFIG_TEMPLATE, replacements)

    for hook_name, template_rel in HOOK_TEMPLATES.items():
        dest = hooks_dir / hook_name
        state = _hook_state(dest)
        rendered = _render(template_rel, replacements)
        if state == "conflict":
            skipped.append(hook_name)
            proposals.append(
                {
                    "hook": hook_name,
                    "target": str(dest),
                    "action": "skip_existing",
                    "reason": "An unmanaged hook already exists and was preserved.",
                }
            )
            continue

        action = "would_install" if not apply else ("updated" if state == "managed" else "installed")
        if apply:
            hooks_dir.mkdir(parents=True, exist_ok=True)
            dest.write_text(rendered, encoding="utf-8")
            os.chmod(dest, 0o755)
            installed.append(hook_name)
        proposals.append(
            {
                "hook": hook_name,
                "target": str(dest),
                "template": template_rel,
                "action": action,
            }
        )

    config_dest = gms_dir / "gitleaks.toml"
    config_action = "would_write" if not apply else "written"
    if apply:
        gms_dir.mkdir(parents=True, exist_ok=True)
        os.chmod(gms_dir, 0o700)
        config_dest.write_text(config_text, encoding="utf-8")
        os.chmod(config_dest, 0o600)

    return {
        "status": "applied" if apply else "preview",
        "repository_root": str(repo_root),
        "skill_root": str(SKILL_ROOT),
        "hooks_directory": str(hooks_dir),
        "working_tree_hooks_committed": False,
        "config_path": str(config_dest),
        "config_action": config_action,
        "installed_hooks": installed,
        "skipped_hooks": skipped,
        "proposals": proposals,
        "disclaimer": (
            "Hooks are installed only into the local .git/hooks directory and are not committed. "
            "Local hooks can be bypassed and are not an absolute security boundary."
        ),
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Preview or install local Skill-managed Git hooks.")
    parser.add_argument("--repo", type=Path, required=True, help="Target local Git repository path")
    parser.add_argument("--apply", action="store_true", help="Install hooks after preview")
    parser.add_argument(
        "--confirm-install",
        action="store_true",
        help="Explicit human confirmation to install local hooks",
    )
    parser.add_argument("--json", action="store_true", dest="as_json")
    args = parser.parse_args(argv)

    try:
        result = install_hooks(args.repo, apply=args.apply, confirm_install=args.confirm_install)
    except HookInstallError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1

    print(json.dumps(result, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
