# Public Repository Security Policy

Applies when the user selects `Public` visibility. This policy builds on `policies/base.md` with stricter blocking and full history coverage.

## Visibility Disclaimer

The Skill does not use the GitHub API or GitHub CLI and cannot independently verify remote visibility. The selected `Public` visibility is treated as user-provided policy input.

## Requirements

- **History Scope**: Perform a full relevant Git history audit (`git rev-list --all`) across all reachable commits, including root commits. History findings are reported and baselined; they do not by themselves block a new commit.
- **Blocking Classifications**: Block commits on any current working-tree or staged `confirmed secret`, `detected issue`, or `suspected issue`. Also block when the staged Gitleaks gate fails.
- **Remediation Before Commit**: Any secret discovered in working-tree files or staged content must be resolved by the user before committing. Historical findings must be reported, rotated when real, and tracked in the local baseline before later tightening.
- **Zero Credential Leakage**: Remove tracked sensitive files and rotate exposed credentials rather than merely adding them to `.gitignore`.
- **License Confirmation**: Public repositories may remain without a `LICENSE`. Warn that public visibility does not grant reuse rights when the license is `none`, and require explicit license confirmation before applying standards.
