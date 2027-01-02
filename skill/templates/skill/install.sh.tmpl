#!/usr/bin/env bash
set -euo pipefail

# Thin installer entrypoint.
# All package files, validation rules, and harness links are derived solely
# from skill-manifest.yaml via tools/harness_manager.py.

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

if ! command -v python3 >/dev/null 2>&1; then
  echo "ERROR: python3 is required to validate and install this Skill." >&2
  exit 1
fi

exec env PYTHONDONTWRITEBYTECODE=1 python3 "${SCRIPT_DIR}/tools/harness_manager.py" install --repo-root "${SCRIPT_DIR}" "$@"
