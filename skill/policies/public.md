# Public Repository Security Policy

Applies when the user selects `Public` visibility. This policy builds on `policies/base.md` with stricter blocking and full history coverage.

## Visibility Disclaimer

The Skill does not use the GitHub API or GitHub CLI and cannot independently verify remote visibility. The selected `Public` visibility is treated as user-provided policy input.

## Requirements

- **History Scope**: Perform a full relevant Git history audit (`git rev-list --all`) across all reachable commits, including root commits.
- **Blocking Classifications**: Block commits on any `confirmed secret`, `detected issue`, or `suspected issue`.
- **Remediation Before Commit**: Any secret discovered in working-tree files, staged content, or historical commits must be resolved by the user before committing or manually pushing.
- **Zero Credential Leakage**: Remove tracked sensitive files and rotate exposed credentials rather than merely adding them to `.gitignore`.
