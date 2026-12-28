#!/usr/bin/env python3
"""Deterministic Security Guard for local Git repositories (Step 6).

Scans working-tree files, exact Git Index blobs (preventing worktree/index TOCTOU
bypasses), tracked sensitive files (including those listed in .gitignore), and
relevant Git history according to the selected visibility profile.

All rules are loaded from policies/rules.json relative to the installed Skill root.
Detected secret values are never printed in stdout, stderr, or approval tokens.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import subprocess
import sys
import time
from dataclasses import asdict, dataclass
from pathlib import Path, PurePosixPath
from typing import Any

_SCRIPTS_DIR = Path(__file__).resolve().parent
if str(_SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(_SCRIPTS_DIR))

from gitleaks_scan import GitleaksScanError, run_gitleaks_scan

SKILL_ROOT = Path(__file__).resolve().parent.parent
RULES_PATH = SKILL_ROOT / "policies" / "rules.json"
DEFAULT_APPROVAL_TTL_SECONDS = 1800
MAX_TEXT_SCAN_BYTES = 2 * 1024 * 1024


class SecurityAuditError(RuntimeError):
    """Raised when the security audit cannot execute safely."""


@dataclass(frozen=True)
class Finding:
    classification: str
    rule_id: str
    location: str
    path: str
    message: str
    line: int | None = None
    commit: str | None = None
    tracked_despite_gitignore: bool = False


def _match_posix_glob(path: str, pattern: str) -> bool:
    norm_path = path.strip("/")
    norm_pat = pattern.strip("/")
    parts: list[str] = ["^"]
    i = 0
    n = len(norm_pat)
    while i < n:
        if norm_pat.startswith("**/", i):
            parts.append("(?:.*/)?")
            i += 3
        elif norm_pat.startswith("/**", i):
            parts.append("(?:/.*)?")
            i += 3
        elif norm_pat.startswith("**", i):
            parts.append(".*")
            i += 2
        elif norm_pat[i] == "*":
            parts.append("[^/]*")
            i += 1
        elif norm_pat[i] == "?":
            parts.append("[^/]")
            i += 1
        else:
            parts.append(re.escape(norm_pat[i]))
            i += 1
    parts.append("$")
    return re.match("".join(parts), norm_path) is not None


def _run_git(
    repo_root: Path,
    args: list[str],
    *,
    input_bytes: bytes | None = None,
    check: bool = True,
) -> subprocess.CompletedProcess[bytes]:
    proc = subprocess.run(
        ["git", "-C", str(repo_root), *args],
        input=input_bytes,
        capture_output=True,
        check=False,
    )
    if check and proc.returncode != 0:
        err = proc.stderr.decode("utf-8", errors="replace").strip()
        raise SecurityAuditError(f"git {' '.join(args[:3])} failed: {err}")
    return proc


def resolve_repo_root(repo_path: Path) -> Path:
    if not repo_path.exists() or not repo_path.is_dir():
        raise SecurityAuditError(f"Repository path does not exist or is not a directory: {repo_path}")
    check = _run_git(repo_path, ["rev-parse", "--is-inside-work-tree"], check=False)
    if check.returncode != 0 or check.stdout.strip() != b"true":
        raise SecurityAuditError(f"Not a Git repository: {repo_path}")
    top = _run_git(repo_path, ["rev-parse", "--show-toplevel"]).stdout.decode("utf-8").strip()
    return Path(os.path.realpath(top))


def repo_has_head(repo_root: Path) -> bool:
    return _run_git(repo_root, ["rev-parse", "--verify", "--quiet", "HEAD"], check=False).returncode == 0


def compute_staged_fingerprint(repo_root: Path) -> tuple[str, int]:
    """Compute a read-only cryptographic fingerprint of the exact staged Git Index.

    Returns (sha256_hex, staged_change_count).
    """
    toplevel = resolve_repo_root(repo_root)
    head_proc = _run_git(toplevel, ["rev-parse", "--verify", "--quiet", "HEAD"], check=False)
    head_oid = head_proc.stdout.strip() if head_proc.returncode == 0 else b"UNBORN"

    stage_raw = _run_git(toplevel, ["ls-files", "--stage", "-z"]).stdout
    cached_diff = _run_git(
        toplevel,
        ["diff", "--cached", "--raw", "-z", "--no-ext-diff", "--no-textconv"],
    ).stdout
    cached_names_raw = _run_git(
        toplevel,
        ["diff", "--cached", "--name-only", "-z", "--no-ext-diff", "--no-textconv"],
    ).stdout
    staged_changes = [p for p in cached_names_raw.split(b"\x00") if p]

    h = hashlib.sha256()
    h.update(b"HEAD:")
    h.update(head_oid)
    h.update(b"\x00STAGE:")
    h.update(stage_raw)
    h.update(b"\x00DIFF:")
    h.update(cached_diff)
    return h.hexdigest(), len(staged_changes)


def load_rules(rules_path: Path = RULES_PATH) -> dict[str, Any]:
    if not rules_path.is_file():
        raise SecurityAuditError(f"Policy rules file missing: {rules_path}")
    try:
        return json.loads(rules_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise SecurityAuditError(f"Failed to load policy rules {rules_path}: {exc}") from exc


def _is_binary(data: bytes) -> bool:
    return b"\x00" in data[:8192]


def _check_sensitive_filename(
    rel_path: str,
    rules: dict[str, Any],
    *,
    location: str,
    commit: str | None = None,
    tracked_despite_gitignore: bool = False,
) -> list[Finding]:
    basename = PurePosixPath(rel_path).name
    findings: list[Finding] = []
    for rule in rules["sensitive_file_rules"]:
        if basename in rule.get("exclude_basenames", []):
            continue
        if any(_match_posix_glob(rel_path, pat) for pat in rule["patterns"]):
            msg = rule["message"]
            if tracked_despite_gitignore:
                msg = f"{msg} File is listed in .gitignore but is still tracked by Git."
            findings.append(
                Finding(
                    classification=rule["classification"],
                    rule_id=rule["id"],
                    location=location,
                    path=rel_path,
                    message=msg,
                    commit=commit,
                    tracked_despite_gitignore=tracked_despite_gitignore,
                )
            )
    return findings


def _scan_text_bytes(
    data: bytes,
    rel_path: str,
    compiled_rules: list[tuple[dict[str, Any], re.Pattern[str]]],
    placeholders: list[str],
    *,
    location: str,
    commit: str | None = None,
) -> list[Finding]:
    if not data or len(data) > MAX_TEXT_SCAN_BYTES or _is_binary(data):
        return []

    text = data.decode("utf-8", errors="replace")
    findings: list[Finding] = []

    for line_no, line in enumerate(text.splitlines(), start=1):
        line_lower = line.lower()
        for rule, pattern in compiled_rules:
            match = pattern.search(line)
            if not match:
                continue
            # Filter obvious documentation placeholders for heuristic suspected rules
            if rule["classification"] == "suspected issue":
                matched_lower = match.group(0).lower()
                if any(ph in matched_lower or ph in line_lower for ph in placeholders):
                    continue
            # NEVER include match.group(0) or source line text in Finding.message
            findings.append(
                Finding(
                    classification=rule["classification"],
                    rule_id=rule["id"],
                    location=location,
                    path=rel_path,
                    line=line_no,
                    commit=commit,
                    message=rule["message"],
                )
            )
    return findings


def _parse_ls_files_stage(raw: bytes) -> list[tuple[str, str, str]]:
    """Parse 'git ls-files --stage -z' into list of (mode, oid, rel_path)."""
    entries: list[tuple[str, str, str]] = []
    for record in raw.split(b"\x00"):
        if not record:
            continue
        meta_part, sep, path_part = record.partition(b"\t")
        if not sep:
            continue
        meta_tokens = meta_part.decode("utf-8", errors="replace").split()
        if len(meta_tokens) < 2:
            continue
        mode, oid = meta_tokens[0], meta_tokens[1]
        rel_path = path_part.decode("utf-8", errors="replace")
        entries.append((mode, oid, rel_path))
    return entries


def _find_tracked_gitignored_paths(repo_root: Path, tracked_paths: list[str]) -> set[str]:
    if not tracked_paths:
        return set()
    stdin_bytes = b"\x00".join(p.encode("utf-8") for p in tracked_paths) + b"\x00"
    proc = _run_git(
        repo_root,
        ["check-ignore", "--no-index", "-z", "--stdin"],
        input_bytes=stdin_bytes,
        check=False,
    )
    if proc.returncode not in (0, 1):
        return set()
    return {
        p.decode("utf-8", errors="replace")
        for p in proc.stdout.split(b"\x00")
        if p
    }


def _default_approval_dir() -> Path:
    env_override = os.environ.get("GMS_APPROVAL_DIR")
    if env_override:
        return Path(env_override)
    runtime_base = os.environ.get("XDG_RUNTIME_DIR") or "/tmp"
    return Path(runtime_base) / "dwstar-gms-approvals"


def run_security_audit(
    repo_path: Path,
    visibility: str,
    *,
    write_approval: bool = False,
    approval_dir: Path | None = None,
    rules_path: Path = RULES_PATH,
) -> dict[str, Any]:
    vis = visibility.lower().strip()
    if vis not in ("public", "private"):
        raise SecurityAuditError(f"Visibility must be 'public' or 'private', got {visibility!r}")

    toplevel = resolve_repo_root(repo_path)
    rules = load_rules(rules_path)
    profile = rules["visibility_profiles"][vis]
    block_set = set(profile["block_classifications"])
    placeholders = [p.lower() for p in rules.get("placeholder_substrings", [])]
    compiled_content_rules = [
        (rule, re.compile(rule["regex"])) for rule in rules["secret_content_rules"]
    ]

    findings: list[Finding] = []
    seen_keys: set[tuple[Any, ...]] = set()

    def _add(f: Finding) -> None:
        key = (f.classification, f.rule_id, f.location, f.path, f.line, f.commit)
        if key not in seen_keys:
            seen_keys.add(key)
            findings.append(f)

    # 1. Repository configuration advisory check
    if not (toplevel / ".gitignore").is_file():
        _add(
            Finding(
                classification="configuration warning",
                rule_id="CFG_MISSING_GITIGNORE",
                location="repo_config",
                path=".gitignore",
                message="Repository does not contain a root .gitignore file.",
            )
        )

    # 2. Exact Git Index scan (catches staged secrets even if deleted from worktree!)
    stage_raw = _run_git(toplevel, ["ls-files", "--stage", "-z"]).stdout
    staged_entries = _parse_ls_files_stage(stage_raw)
    tracked_paths = [p for _, _, p in staged_entries]
    tracked_ignored = _find_tracked_gitignored_paths(toplevel, tracked_paths)

    for mode, oid, rel_path in staged_entries:
        # Skip gitlinks/submodules (mode 160000)
        if mode == "160000":
            continue
        is_ignored = rel_path in tracked_ignored
        for f in _check_sensitive_filename(
            rel_path,
            rules,
            location="staged_index",
            tracked_despite_gitignore=is_ignored,
        ):
            _add(f)

        blob_proc = _run_git(toplevel, ["cat-file", "blob", oid], check=False)
        if blob_proc.returncode == 0:
            for f in _scan_text_bytes(
                blob_proc.stdout,
                rel_path,
                compiled_content_rules,
                placeholders,
                location="staged_index",
            ):
                _add(f)

    # 3. Working-tree scan (untracked non-ignored files + unstaged modified files)
    untracked_raw = _run_git(
        toplevel, ["ls-files", "--others", "--exclude-standard", "-z"]
    ).stdout
    modified_raw = _run_git(
        toplevel, ["diff", "--name-only", "-z", "--no-ext-diff", "--no-textconv"]
    ).stdout
    worktree_candidates = sorted(
        {
            p.decode("utf-8", errors="replace")
            for p in (untracked_raw.split(b"\x00") + modified_raw.split(b"\x00"))
            if p
        }
    )

    for rel_path in worktree_candidates:
        abs_path = toplevel / rel_path
        if abs_path.is_symlink() or not abs_path.is_file():
            continue
        for f in _check_sensitive_filename(rel_path, rules, location="working_tree"):
            _add(f)
        try:
            data = abs_path.read_bytes()
        except OSError:
            continue
        for f in _scan_text_bytes(
            data,
            rel_path,
            compiled_content_rules,
            placeholders,
            location="working_tree",
        ):
            _add(f)

    # 4. Git history scan (scoped by visibility policy)
    scanned_commits = 0
    if repo_has_head(toplevel):
        if profile["history_scope"] == "full":
            rev_args = ["rev-list", "--all"]
        else:
            limit = int(profile.get("recent_commit_limit", 20))
            rev_args = ["rev-list", "-n", str(limit), "HEAD"]
        commits = [
            c.decode("utf-8").strip()
            for c in _run_git(toplevel, rev_args).stdout.splitlines()
            if c.strip()
        ]
        for commit_sha in commits:
            scanned_commits += 1
            short_sha = commit_sha[:12]
            diff_raw = _run_git(
                toplevel,
                [
                    "diff-tree",
                    "--no-commit-id",
                    "--name-status",
                    "-r",
                    "--root",
                    "-z",
                    "--no-ext-diff",
                    "--no-textconv",
                    commit_sha,
                ],
            ).stdout
            tokens = [t for t in diff_raw.split(b"\x00") if t]
            idx = 0
            while idx < len(tokens):
                status_str = tokens[idx].decode("utf-8", errors="replace")
                idx += 1
                if status_str.startswith(("R", "C")):
                    # Rename/copy has old_path and new_path
                    if idx + 1 >= len(tokens):
                        break
                    rel_path = tokens[idx + 1].decode("utf-8", errors="replace")
                    idx += 2
                else:
                    if idx >= len(tokens):
                        break
                    rel_path = tokens[idx].decode("utf-8", errors="replace")
                    idx += 1

                if status_str == "D":
                    continue

                for f in _check_sensitive_filename(
                    rel_path, rules, location="git_history", commit=short_sha
                ):
                    _add(f)

                blob_proc = _run_git(
                    toplevel, ["cat-file", "blob", f"{commit_sha}:{rel_path}"], check=False
                )
                if blob_proc.returncode == 0:
                    for f in _scan_text_bytes(
                        blob_proc.stdout,
                        rel_path,
                        compiled_content_rules,
                        placeholders,
                        location="git_history",
                        commit=short_sha,
                    ):
                        _add(f)

    gitleaks_staged: dict[str, Any]
    gitleaks_history: dict[str, Any]
    try:
        gitleaks_staged = run_gitleaks_scan(toplevel, "staged")
        gitleaks_history = run_gitleaks_scan(toplevel, "history")
    except GitleaksScanError as exc:
        raise SecurityAuditError(str(exc)) from exc

    blocking_findings = [
        f
        for f in findings
        if f.classification in block_set and f.location != "git_history"
    ]
    gitleaks_blocked = gitleaks_staged.get("status") == "blocked"
    audit_passed = len(blocking_findings) == 0 and not gitleaks_blocked
    staged_fingerprint, staged_change_count = compute_staged_fingerprint(toplevel)

    approval_file_str: str | None = None
    if write_approval and audit_passed:
        if staged_change_count == 0:
            raise SecurityAuditError(
                "Cannot issue commit approval token: staging area has no staged changes."
            )
        target_dir = approval_dir if approval_dir is not None else _default_approval_dir()
        target_dir.mkdir(parents=True, exist_ok=True)
        os.chmod(target_dir, 0o700)

        now = int(time.time())
        repo_id = hashlib.sha256(str(toplevel).encode("utf-8")).hexdigest()[:16]
        token_path = target_dir / f"approval-{repo_id}-{staged_fingerprint[:16]}.json"
        token_payload = {
            "schema_version": "1.0",
            "repo_root": str(toplevel),
            "visibility": vis,
            "visibility_verified": False,
            "policy_version": rules["policy_version"],
            "staged_fingerprint": staged_fingerprint,
            "staged_change_count": staged_change_count,
            "audit_passed": True,
            "created_at_epoch": now,
            "expires_at_epoch": now + DEFAULT_APPROVAL_TTL_SECONDS,
        }
        token_path.write_text(json.dumps(token_payload, indent=2) + "\n", encoding="utf-8")
        os.chmod(token_path, 0o600)
        approval_file_str = str(token_path)

    counts = {
        "confirmed secret": 0,
        "detected issue": 0,
        "suspected issue": 0,
        "configuration warning": 0,
    }
    for f in findings:
        counts[f.classification] = counts.get(f.classification, 0) + 1

    return {
        "status": "passed" if audit_passed else "blocked",
        "audit_passed": audit_passed,
        "repository_root": str(toplevel),
        "visibility": vis,
        "visibility_verified": False,
        "policy_version": rules["policy_version"],
        "history_scope": profile["history_scope"],
        "scanned_commits": scanned_commits,
        "staged_fingerprint": staged_fingerprint,
        "staged_change_count": staged_change_count,
        "approval_file": approval_file_str,
        "counts": counts,
        "blocking_count": len(blocking_findings) + (1 if gitleaks_blocked else 0),
        "findings": [asdict(f) for f in findings],
        "history_findings_block_commit": False,
        "gitleaks": {
            "staged": gitleaks_staged,
            "history": gitleaks_history,
        },
        "disclaimer": (
            "Passing automated security checks does not guarantee a repository is completely secure. "
            "Selected visibility is user-provided and unverified."
        ),
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Run deterministic local security checks over working tree, Git Index, and history."
    )
    parser.add_argument("--repo", type=Path, required=True, help="Target local Git repository path")
    parser.add_argument(
        "--visibility",
        choices=["public", "private", "Public", "Private"],
        required=True,
        help="User-provided visibility policy input",
    )
    parser.add_argument(
        "--write-approval",
        action="store_true",
        help="Write a staged-fingerprint approval token outside the repo if audit passes",
    )
    parser.add_argument(
        "--approval-dir",
        type=Path,
        default=None,
        help="Directory for storing approval token files (must be outside target repo)",
    )
    parser.add_argument("--json", action="store_true", dest="as_json")
    args = parser.parse_args(argv)

    try:
        result = run_security_audit(
            args.repo,
            args.visibility,
            write_approval=args.write_approval,
            approval_dir=args.approval_dir,
        )
    except SecurityAuditError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1

    print(json.dumps(result, indent=2))
    return 0 if result["audit_passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
