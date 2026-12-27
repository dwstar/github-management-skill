#!/usr/bin/env bash
set -euo pipefail

# Read-only local Git repository verification (Step 1).
# Never runs git init or mutates repository state.

REPO_PATH=""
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
    --help|-h)
      echo "Usage: verify_repo.sh --repo <path>" >&2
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
  echo "ERROR: repository path is required (do not assume current working directory)." >&2
  exit 1
fi

if [[ ! -d "${REPO_PATH}" ]]; then
  echo "ERROR: repository path does not exist or is not a directory: ${REPO_PATH}" >&2
  exit 1
fi

if ! git -C "${REPO_PATH}" rev-parse --is-inside-work-tree >/dev/null 2>&1; then
  echo "ERROR: directory is not a Git repository: ${REPO_PATH}. Clone the remote repository first; this Skill never runs git init." >&2
  exit 1
fi

TOPLEVEL="$(git -C "${REPO_PATH}" rev-parse --show-toplevel)"
STATUS_SHORT="$(git -C "${TOPLEVEL}" status --short --branch)"
REMOTES_RAW="$(git -C "${TOPLEVEL}" remote -v)"

DETACHED_HEAD="false"
CURRENT_BRANCH=""
if CURRENT_BRANCH="$(git -C "${TOPLEVEL}" symbolic-ref --short HEAD 2>/dev/null)"; then
  DETACHED_HEAD="false"
else
  CURRENT_BRANCH=""
  if git -C "${TOPLEVEL}" rev-parse --verify --quiet HEAD >/dev/null 2>&1; then
    DETACHED_HEAD="true"
  fi
fi

HAS_COMMITS="false"
LAST_COMMIT=""
if git -C "${TOPLEVEL}" rev-parse --verify --quiet HEAD >/dev/null 2>&1; then
  HAS_COMMITS="true"
  LAST_COMMIT="$(git -C "${TOPLEVEL}" log -1 --oneline)"
fi

STAGED_COUNT="$(git -C "${TOPLEVEL}" diff --cached --name-only -z --no-ext-diff --no-textconv | tr -cd '\0' | wc -c | tr -d ' ')"
UNSTAGED_COUNT="$(git -C "${TOPLEVEL}" diff --name-only -z --no-ext-diff --no-textconv | tr -cd '\0' | wc -c | tr -d ' ')"
UNTRACKED_COUNT="$(git -C "${TOPLEVEL}" ls-files --others --exclude-standard -z | tr -cd '\0' | wc -c | tr -d ' ')"

env \
  PYTHONDONTWRITEBYTECODE=1 \
  GMS_TOPLEVEL="${TOPLEVEL}" \
  GMS_BRANCH="${CURRENT_BRANCH}" \
  GMS_DETACHED="${DETACHED_HEAD}" \
  GMS_HAS_COMMITS="${HAS_COMMITS}" \
  GMS_LAST_COMMIT="${LAST_COMMIT}" \
  GMS_STAGED_COUNT="${STAGED_COUNT}" \
  GMS_UNSTAGED_COUNT="${UNSTAGED_COUNT}" \
  GMS_UNTRACKED_COUNT="${UNTRACKED_COUNT}" \
  GMS_STATUS_SHORT="${STATUS_SHORT}" \
  GMS_REMOTES_RAW="${REMOTES_RAW}" \
  python3 - <<'PY'
import json
import os

remotes = []
for line in os.environ["GMS_REMOTES_RAW"].splitlines():
    line = line.strip()
    if line:
        remotes.append(line)

payload = {
    "status": "ok",
    "repository_root": os.environ["GMS_TOPLEVEL"],
    "current_branch": os.environ["GMS_BRANCH"] or None,
    "detached_head": os.environ["GMS_DETACHED"] == "true",
    "has_commits": os.environ["GMS_HAS_COMMITS"] == "true",
    "last_commit": os.environ["GMS_LAST_COMMIT"] or None,
    "staged_count": int(os.environ["GMS_STAGED_COUNT"]),
    "unstaged_count": int(os.environ["GMS_UNSTAGED_COUNT"]),
    "untracked_count": int(os.environ["GMS_UNTRACKED_COUNT"]),
    "remotes": remotes,
    "status_short": os.environ["GMS_STATUS_SHORT"].splitlines(),
}
print(json.dumps(payload, indent=2))
PY
