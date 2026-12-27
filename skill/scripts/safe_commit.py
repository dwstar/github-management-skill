#!/usr/bin/env python3
"""Commit Guard enforcing security approval binding and explicit user confirmation (Step 8).

Never stages unrelated files, never executes destructive Git operations, and never pushes.
"""

from __future__ import annotations

import argparse
import hmac
import json
import os
import stat
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

_SCRIPTS_DIR = Path(__file__).resolve().parent
if str(_SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(_SCRIPTS_DIR))

from security_audit import SecurityAuditError, compute_staged_fingerprint, resolve_repo_root


class CommitGuardError(RuntimeError):
    """Raised when commit preconditions fail closed."""


def _run_git(repo_root: Path, args: list[str]) -> subprocess.CompletedProcess[str]:
    proc = subprocess.run(
        ["git", "-C", str(repo_root), *args],
        capture_output=True,
        text=True,
        check=False,
    )
    if proc.returncode != 0:
        raise CommitGuardError(
            f"git {' '.join(args[:2])} failed: {proc.stderr.strip() or proc.stdout.strip()}"
        )
    return proc


def safe_commit(
    repo_path: Path,
    approval_file: Path | None,
    message: str,
    *,
    confirm_commit: bool,
) -> dict[str, Any]:
    if not confirm_commit:
        raise CommitGuardError(
            "Explicit user confirmation is required before committing (pass --confirm-commit)."
        )

    if not message or not message.strip():
        raise CommitGuardError("Commit message must be non-empty.")

    if approval_file is None:
        raise CommitGuardError(
            "Missing security approval token (--approval-file). Run scripts/security_audit.py first."
        )

    try:
        toplevel = resolve_repo_root(repo_path)
    except SecurityAuditError as exc:
        raise CommitGuardError(str(exc)) from exc

    if not os.path.lexists(approval_file):
        raise CommitGuardError(
            f"Security approval file does not exist: {approval_file}. Run security audit first."
        )
    if stat.S_ISLNK(os.lstat(approval_file).st_mode) or not approval_file.is_file():
        raise CommitGuardError(f"Invalid security approval file: {approval_file}")

    try:
        token = json.loads(approval_file.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise CommitGuardError(f"Failed to parse security approval file: {exc}") from exc

    required_fields = {
        "schema_version",
        "repo_root",
        "visibility",
        "staged_fingerprint",
        "audit_passed",
        "expires_at_epoch",
    }
    if not isinstance(token, dict) or not required_fields.issubset(token.keys()):
        raise CommitGuardError("Security approval token is incomplete or malformed.")

    if token.get("audit_passed") is not True:
        raise CommitGuardError("Security approval token does not certify a passing audit.")

    if os.path.realpath(str(token["repo_root"])) != str(toplevel):
        raise CommitGuardError(
            "Security approval token belongs to a different repository; run a fresh audit."
        )

    if int(time.time()) > int(token["expires_at_epoch"]):
        raise CommitGuardError(
            "Security approval token has expired; run a fresh security audit before committing."
        )

    current_fingerprint, staged_change_count = compute_staged_fingerprint(toplevel)
    if staged_change_count == 0:
        raise CommitGuardError("Staging area is empty; nothing to commit.")

    expected_fp = str(token["staged_fingerprint"])
    if not hmac.compare_digest(current_fingerprint, expected_fp):
        raise CommitGuardError(
            "Staged content changed after security approval. Approval is now invalid; "
            "re-run scripts/security_audit.py and obtain fresh user confirmation."
        )

    # Create commit strictly from the verified staging area (never '-a', never auto-stage)
    _run_git(toplevel, ["commit", "-m", message])

    # Consume one-time approval token so it cannot be replayed
    try:
        approval_file.unlink()
    except OSError:
        pass

    status_out = _run_git(toplevel, ["status", "--short", "--branch"]).stdout.splitlines()
    log_out = _run_git(toplevel, ["log", "-1", "--oneline"]).stdout.strip()

    return {
        "status": "committed",
        "repository_root": str(toplevel),
        "visibility": token["visibility"],
        "visibility_verified": False,
        "staged_fingerprint": current_fingerprint,
        "commit": log_out,
        "git_status": status_out,
        "next_user_action": "Pushing to the remote repository is a manual operation (never executed by this Skill).",
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Safely create a Git commit only after verified security approval and explicit confirmation."
    )
    parser.add_argument("--repo", type=Path, required=True, help="Target local Git repository path")
    parser.add_argument(
        "--approval-file",
        type=Path,
        default=None,
        help="Approval token JSON generated by scripts/security_audit.py --write-approval",
    )
    parser.add_argument("--message", "-m", required=True, help="Commit message")
    parser.add_argument(
        "--confirm-commit",
        action="store_true",
        help="Explicit human confirmation to execute git commit",
    )
    parser.add_argument("--json", action="store_true", dest="as_json")
    args = parser.parse_args(argv)

    try:
        result = safe_commit(
            args.repo,
            args.approval_file,
            args.message,
            confirm_commit=args.confirm_commit,
        )
    except CommitGuardError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1

    print(json.dumps(result, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
