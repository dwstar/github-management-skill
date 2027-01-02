#!/usr/bin/env bash
set -euo pipefail

# Thin uninstaller entrypoint.
# Ownership checks and harness link targets derive solely from skill-manifest.yaml.

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

if ! command -v python3 >/dev/null 2>&1; then
  echo "ERROR: python3 is required to uninstall this Skill safely." >&2
  exit 1
fi

exec env PYTHONDONTWRITEBYTECODE=1 python3 "${SCRIPT_DIR}/tools/harness_manager.py" uninstall --repo-root "${SCRIPT_DIR}" "$@"
