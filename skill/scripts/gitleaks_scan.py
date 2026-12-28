#!/usr/bin/env python3
"""Gitleaks gate for probe, history baseline, staged commit, and pre-push scans.

Never prints detected secret values. History and probe modes degrade to reports.
Staged and push modes fail closed when Gitleaks is missing, cannot run, or finds secrets.
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any

SKILL_ROOT = Path(__file__).resolve().parent.parent
CONFIG_TEMPLATE = SKILL_ROOT / "templates" / "gitleaks" / "gitleaks.toml.tmpl"
ZERO_SHA = "0" * 40
BLOCKING_MODES = {"staged", "push"}
DEGRADE_MODES = {"probe", "history"}


class GitleaksScanError(RuntimeError):
    """Raised when a blocking Gitleaks gate cannot complete safely."""


def resolve_repo_root(repo_path: Path) -> Path:
    if not repo_path.exists() or not repo_path.is_dir():
        raise GitleaksScanError(f"Repository path does not exist or is not a directory: {repo_path}")
    proc = subprocess.run(
        ["git", "-C", str(repo_path), "rev-parse", "--show-toplevel"],
        capture_output=True,
        text=True,
        check=False,
    )
    if proc.returncode != 0:
        raise GitleaksScanError(f"Not a Git repository: {repo_path}")
    return Path(os.path.realpath(proc.stdout.strip()))


def gms_dir(repo_root: Path) -> Path:
    return repo_root / ".git" / "gms"


def find_gitleaks_bin() -> str | None:
    override = os.environ.get("GMS_GITLEAKS_BIN")
    if override:
        path = Path(override)
        if path.is_file() and os.access(path, os.X_OK):
            return str(path)
        return None
    return shutil.which("gitleaks")


def _run_git(repo_root: Path, args: list[str]) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["git", "-C", str(repo_root), *args],
        capture_output=True,
        text=True,
        check=False,
    )


def ensure_local_config(repo_root: Path) -> Path:
    target_dir = gms_dir(repo_root)
    target_dir.mkdir(parents=True, exist_ok=True)
    os.chmod(target_dir, 0o700)
    config_path = target_dir / "gitleaks.toml"
    if not config_path.is_file():
        if not CONFIG_TEMPLATE.is_file():
            raise GitleaksScanError(f"Gitleaks config template missing: {CONFIG_TEMPLATE}")
        config_path.write_text(CONFIG_TEMPLATE.read_text(encoding="utf-8"), encoding="utf-8")
        os.chmod(config_path, 0o600)
    return config_path


def _redact_finding(raw: dict[str, Any]) -> dict[str, Any]:
    return {
        "rule_id": raw.get("RuleID") or raw.get("rule_id") or "gitleaks",
        "description": raw.get("Description") or raw.get("description") or "Gitleaks finding",
        "file": raw.get("File") or raw.get("file") or "",
        "start_line": raw.get("StartLine") or raw.get("start_line"),
        "commit": (raw.get("Commit") or raw.get("commit") or "")[:12] or None,
        "fingerprint": raw.get("Fingerprint") or raw.get("fingerprint"),
    }


def _load_report(report_path: Path) -> list[dict[str, Any]]:
    if not report_path.is_file():
        return []
    text = report_path.read_text(encoding="utf-8").strip()
    if not text:
        return []
    try:
        payload = json.loads(text)
    except json.JSONDecodeError as exc:
        raise GitleaksScanError(f"Failed to parse Gitleaks report: {exc}") from exc
    if payload is None:
        return []
    if not isinstance(payload, list):
        raise GitleaksScanError("Gitleaks report must be a JSON array.")
    findings: list[dict[str, Any]] = []
    for item in payload:
        if isinstance(item, dict):
            findings.append(_redact_finding(item))
    return findings


def _baseline_path(repo_root: Path) -> Path:
    return gms_dir(repo_root) / "gitleaks-baseline.json"


def load_baseline(repo_root: Path) -> set[str]:
    path = _baseline_path(repo_root)
    if not path.is_file():
        return set()
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return set()
    fingerprints = payload.get("fingerprints", []) if isinstance(payload, dict) else []
    return {str(item) for item in fingerprints if item}


def write_baseline(repo_root: Path, findings: list[dict[str, Any]]) -> Path:
    target_dir = gms_dir(repo_root)
    target_dir.mkdir(parents=True, exist_ok=True)
    os.chmod(target_dir, 0o700)
    fingerprints = []
    for finding in findings:
        fingerprint = finding.get("fingerprint")
        if fingerprint:
            fingerprints.append(str(fingerprint))
        else:
            fingerprints.append(
                "|".join(
                    [
                        str(finding.get("rule_id") or ""),
                        str(finding.get("file") or ""),
                        str(finding.get("commit") or ""),
                        str(finding.get("start_line") or ""),
                    ]
                )
            )
    path = _baseline_path(repo_root)
    path.write_text(
        json.dumps({"schema_version": "1.0", "fingerprints": sorted(set(fingerprints))}, indent=2)
        + "\n",
        encoding="utf-8",
    )
    os.chmod(path, 0o600)
    return path


def _gitleaks_commands(mode: str, repo_root: Path, config_path: Path, report_path: Path, log_opts: str | None) -> list[list[str]]:
    binary = find_gitleaks_bin()
    if binary is None:
        return []
    common_tail = [
        "--redact",
        "--no-banner",
        "--report-format",
        "json",
        "--report-path",
        str(report_path),
        "--config",
        str(config_path),
        "--source",
        str(repo_root),
    ]
    if mode == "staged":
        return [
            [binary, "protect", "--staged", *common_tail],
            [binary, "git", "--pre-commit", "--staged", *common_tail],
        ]
    if mode == "probe":
        return [
            [binary, "detect", "--no-git", *common_tail],
            [binary, "dir", *common_tail],
        ]
    detect = [binary, "detect", *common_tail]
    git_cmd = [binary, "git", *common_tail]
    if log_opts:
        detect.extend(["--log-opts", log_opts])
        git_cmd.extend(["--log-opts", log_opts])
    return [detect, git_cmd]


def _run_gitleaks(commands: list[list[str]], report_path: Path) -> tuple[int, str]:
    last_err = "Gitleaks executable not found."
    for cmd in commands:
        if report_path.exists():
            report_path.unlink()
        proc = subprocess.run(cmd, capture_output=True, text=True, check=False)
        combined_err = (proc.stderr or "") + (proc.stdout or "")
        unknown = "unknown command" in combined_err.lower() or "unknown flag" in combined_err.lower()
        if proc.returncode != 0 and unknown:
            last_err = combined_err.strip() or last_err
            continue
        return proc.returncode, combined_err
    return 127, last_err


def _push_log_opts(repo_root: Path, stdin_text: str) -> str | None:
    ranges: list[str] = []
    for raw_line in stdin_text.splitlines():
        parts = raw_line.split()
        if len(parts) != 4:
            continue
        _local_ref, local_sha, _remote_ref, remote_sha = parts
        if local_sha == ZERO_SHA:
            continue
        if remote_sha == ZERO_SHA:
            rev = _run_git(repo_root, ["rev-list", local_sha, "--not", "--remotes"])
            commits = [c for c in rev.stdout.splitlines() if c.strip()]
            if commits:
                ranges.append(local_sha)
        else:
            ranges.append(f"{remote_sha}..{local_sha}")
    if not ranges:
        return None
    return " ".join(ranges)


def run_gitleaks_scan(
    repo_path: Path,
    mode: str,
    *,
    stdin_text: str = "",
    write_history_baseline: bool = True,
) -> dict[str, Any]:
    if mode not in BLOCKING_MODES | DEGRADE_MODES:
        raise GitleaksScanError(f"Unsupported scan mode: {mode}")

    repo_root = resolve_repo_root(repo_path)
    blocking = mode in BLOCKING_MODES
    binary = find_gitleaks_bin()
    result: dict[str, Any] = {
        "mode": mode,
        "repository_root": str(repo_root),
        "gitleaks_available": binary is not None,
        "blocking": blocking,
        "findings": [],
        "finding_count": 0,
        "baseline_path": None,
        "status": "passed",
        "disclaimer": "Local Gitleaks checks are not an absolute security boundary and can be bypassed.",
    }

    if binary is None:
        result["status"] = "blocked" if blocking else "unavailable"
        result["message"] = "Gitleaks is not installed or GMS_GITLEAKS_BIN is invalid."
        result["install_hint"] = (
            "Install Gitleaks on the local machine and ensure it is on PATH. "
            "On macOS with Homebrew: brew install gitleaks. "
            "Then verify with: gitleaks version. "
            "If the binary is outside PATH, set GMS_GITLEAKS_BIN to its absolute path. "
            "This Skill does not install Gitleaks automatically."
        )
        if blocking:
            return result
        return result

    config_path = ensure_local_config(repo_root)
    log_opts = _push_log_opts(repo_root, stdin_text) if mode == "push" else None
    if mode == "push" and log_opts is None:
        result["message"] = "No commits to scan for this push."
        return result

    with tempfile.TemporaryDirectory(prefix="gms-gitleaks-") as tmp:
        report_path = Path(tmp) / "report.json"
        commands = _gitleaks_commands(mode, repo_root, config_path, report_path, log_opts)
        returncode, scanner_output = _run_gitleaks(commands, report_path)
        try:
            findings = _load_report(report_path)
        except GitleaksScanError:
            findings = []
            returncode = returncode or 1

        if returncode not in (0, 1) and not findings:
            result["status"] = "blocked" if blocking else "error"
            result["message"] = "Gitleaks failed to run."
            result["scanner_exit_code"] = returncode
            # Never include scanner output that might echo secret material.
            del scanner_output
            return result

        baseline = load_baseline(repo_root) if mode == "history" else set()
        annotated = []
        for finding in findings:
            item = dict(finding)
            fingerprint = item.get("fingerprint") or "|".join(
                [
                    str(item.get("rule_id") or ""),
                    str(item.get("file") or ""),
                    str(item.get("commit") or ""),
                    str(item.get("start_line") or ""),
                ]
            )
            item["baselined"] = fingerprint in baseline
            annotated.append(item)

        result["findings"] = annotated
        result["finding_count"] = len(annotated)

        if mode == "history" and write_history_baseline:
            baseline_path = write_baseline(repo_root, annotated)
            result["baseline_path"] = str(baseline_path)

        if annotated and blocking:
            result["status"] = "blocked"
            result["message"] = "Gitleaks detected secrets. Remediate before continuing."
        elif annotated:
            result["status"] = "reported"
            result["message"] = "Gitleaks findings were reported without blocking this mode."
        else:
            result["status"] = "passed"
            result["message"] = "Gitleaks scan completed with no findings."
        return result


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Run a Gitleaks scan in a Skill policy mode.")
    parser.add_argument("--repo", type=Path, required=True, help="Target local Git repository path")
    parser.add_argument(
        "--mode",
        choices=["probe", "history", "staged", "push"],
        required=True,
        help="probe/history degrade to reports; staged/push fail closed",
    )
    parser.add_argument("--json", action="store_true", dest="as_json")
    args = parser.parse_args(argv)

    stdin_text = ""
    if args.mode == "push" and not sys.stdin.isatty():
        stdin_text = sys.stdin.read()

    try:
        result = run_gitleaks_scan(args.repo, args.mode, stdin_text=stdin_text)
    except GitleaksScanError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1

    print(json.dumps(result, indent=2))
    if result["status"] == "blocked":
        return 1
    if args.mode in BLOCKING_MODES and result["status"] in {"unavailable", "error"}:
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
