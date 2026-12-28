# Private Repository Security Policy

Applies when the user selects `Private` visibility. This policy builds on `policies/base.md`.

## Visibility Disclaimer

The Skill does not use the GitHub API or GitHub CLI and cannot independently verify remote visibility. The selected `Private` visibility is treated as user-provided policy input.

## Requirements

- **History Scope**: Audit current working-tree files, exact staged Index blobs, tracked sensitive files, and recent relevant Git history (up to `recent_commit_limit` commits defined in `policies/rules.json`). History findings are reported and baselined; they do not by themselves block a new commit.
- **Blocking Classifications**: Always block commits on current working-tree or staged `confirmed secret` and `detected issue`. Also block when the staged Gitleaks gate fails.
- **Suspected Findings**: Report all `suspected issue` and `configuration warning` items clearly during Step 7 review so the user can inspect and confirm before committing.
- **Defense in Depth**: Private repositories may later be shared or made public; do not commit real credentials even in private repositories.
