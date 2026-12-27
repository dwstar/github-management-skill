#!/usr/bin/env bash
set -euo pipefail

# Read-only Git remote connectivity verification (Step 2).
# Never modifies remote configuration or writes to the remote.

REPO_PATH=""
REMOTE_NAME="origin"

while [[ $# -gt 0 ]]; do
  case "$1" in
    --repo)
      if [[ $# -lt 2 ]]; then
        echo "ERROR: --repo requires a path argument." >&2
        exit 1
      fi
      REPO_PATH="$2"
      shift 2
      ;;
    --remote)
      if [[ $# -lt 2 ]]; then
        echo "ERROR: --remote requires a remote name." >&2
        exit 1
      fi
      REMOTE_NAME="$2"
      shift 2
      ;;
    --help|-h)
      echo "Usage: verify_remote.sh --repo <path> [--remote origin]" >&2
      exit 0
      ;;
    *)
      if [[ -z "${REPO_PATH}" ]]; then
        REPO_PATH="$1"
        shift
      else
        echo "ERROR: unexpected argument: $1" >&2
        exit 1
      fi
      ;;
  esac
done

if [[ -z "${REPO_PATH}" ]]; then
  echo "ERROR: repository path is required." >&2
  exit 1
fi

if ! git -C "${REPO_PATH}" rev-parse --is-inside-work-tree >/dev/null 2>&1; then
  echo "ERROR: directory is not a Git repository: ${REPO_PATH}" >&2
  exit 1
fi

TOPLEVEL="$(git -C "${REPO_PATH}" rev-parse --show-toplevel)"

if ! REMOTE_URL="$(git -C "${TOPLEVEL}" remote get-url -- "${REMOTE_NAME}" 2>/dev/null)"; then
  echo "ERROR: remote '${REMOTE_NAME}' is not configured in ${TOPLEVEL}. Configure it manually; this Skill never modifies remotes." >&2
  exit 1
fi

LS_REMOTE_ERR_FILE="$(mktemp)"
trap 'rm -f "${LS_REMOTE_ERR_FILE}"' EXIT

if ! LS_REMOTE_OUT="$(GIT_TERMINAL_PROMPT=0 git -C "${TOPLEVEL}" ls-remote -- "${REMOTE_NAME}" 2>"${LS_REMOTE_ERR_FILE}")"; then
  ERR_DETAIL="$(cat "${LS_REMOTE_ERR_FILE}")"
  echo "ERROR: read-only connectivity check failed for remote '${REMOTE_NAME}' (${REMOTE_URL}): ${ERR_DETAIL}" >&2
  exit 1
fi

REF_COUNT=0
IS_EMPTY="true"
if [[ -n "${LS_REMOTE_OUT}" ]]; then
  REF_COUNT="$(printf '%s\n' "${LS_REMOTE_OUT}" | wc -l | tr -d ' ')"
  IS_EMPTY="false"
fi

env \
  PYTHONDONTWRITEBYTECODE=1 \
  GMS_TOPLEVEL="${TOPLEVEL}" \
  GMS_REMOTE_NAME="${REMOTE_NAME}" \
  GMS_REMOTE_URL="${REMOTE_URL}" \
  GMS_REF_COUNT="${REF_COUNT}" \
  GMS_IS_EMPTY="${IS_EMPTY}" \
  python3 - <<'PY'
import json
import os

payload = {
    "status": "ok",
    "repository_root": os.environ["GMS_TOPLEVEL"],
    "remote_name": os.environ["GMS_REMOTE_NAME"],
    "remote_url": os.environ["GMS_REMOTE_URL"],
    "accessible": True,
    "is_empty_remote": os.environ["GMS_IS_EMPTY"] == "true",
    "ref_count": int(os.environ["GMS_REF_COUNT"]),
}
print(json.dumps(payload, indent=2))
PY
