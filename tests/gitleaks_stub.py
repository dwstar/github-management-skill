"""Deterministic Gitleaks stub for isolated Skill tests."""

from __future__ import annotations

import os
from pathlib import Path

STUB_SOURCE = '''#!/usr/bin/env python3
import json
import os
import sys
from pathlib import Path

def _report_path(argv):
    if "--report-path" in argv:
        idx = argv.index("--report-path")
        if idx + 1 < len(argv):
            return Path(argv[idx + 1])
    return None

def main():
    report_path = _report_path(sys.argv[1:])
    leak = os.environ.get("GITLEAKS_STUB_LEAK") == "1"
    findings = []
    if leak:
        findings.append({
            "RuleID": "stub-generic-secret",
            "Description": "Stub secret finding",
            "File": "leak.txt",
            "StartLine": 1,
            "Commit": "",
            "Fingerprint": "stub-fingerprint",
            "Secret": "SHOULD_NEVER_BE_PRINTED_BY_SKILL",
            "Match": "SHOULD_NEVER_BE_PRINTED_BY_SKILL",
        })
    if report_path is not None:
        report_path.write_text(json.dumps(findings), encoding="utf-8")
    return 1 if leak else 0

if __name__ == "__main__":
    raise SystemExit(main())
'''


def install_gitleaks_stub(bin_dir: Path) -> Path:
    bin_dir.mkdir(parents=True, exist_ok=True)
    stub = bin_dir / "gitleaks"
    stub.write_text(STUB_SOURCE, encoding="utf-8")
    os.chmod(stub, 0o755)
    return stub


def with_gitleaks_stub(env: dict[str, str], stub: Path) -> dict[str, str]:
    updated = dict(env)
    updated["GMS_GITLEAKS_BIN"] = str(stub)
    updated["PATH"] = f"{stub.parent}:{updated.get('PATH', '')}"
    return updated
