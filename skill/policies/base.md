# Base Security Policy

This policy applies to all repositories regardless of Repository Type or Visibility. If any rule here conflicts with a stricter safety boundary in `SKILL.md`, the stricter requirement prevails.

## Machine-Readable Rule Source

Deterministic security checks are driven by `policies/rules.json` relative to the installed Skill root and enforced by `scripts/security_audit.py` and `scripts/safe_commit.py`. Gitleaks gates are enforced by `scripts/gitleaks_scan.py`.

## Finding Classifications

Every audit finding must be classified into one of four categories:

- `confirmed secret`: High-confidence secret material such as private key headers or provider token patterns. Always blocks commit.
- `detected issue`: Sensitive credential filenames (`.env`, private keys, keystores) or sensitive files tracked by Git despite appearing in `.gitignore`. Always blocks commit.
- `suspected issue`: Heuristic matches such as generic credential assignments that require review. Blocks commit under `Public` visibility; flagged for explicit review under `Private` visibility.
- `configuration warning`: Advisory repository hygiene notices such as a missing `.gitignore`. Does not block commit on its own.

## Core Safeguards

1. **Direct Index Scanning**: Audits must inspect staged blob contents directly from the Git Index (`git cat-file blob`), not just working-tree files, preventing worktree/index divergence bypasses.
2. **`.gitignore` Is Not Safety**: A sensitive file listed in `.gitignore` is still unsafe if it is already tracked or committed in Git history.
3. **Strict Redaction**: Never print detected secret values in stdout, stderr, summaries, or approval tokens.
4. **Staged Fingerprint Binding**: Security approval is bound to the exact SHA-256 fingerprint of the staged Git Index. Any staged change after approval invalidates the approval and requires a fresh audit and confirmation.
5. **No Automatic History Rewrite**: If a secret is found in Git history, stop and instruct the user on remediation; never run destructive Git commands automatically.
6. **No Absolute Security Claims**: Passing automated checks reduces risk but does not guarantee a repository is completely free of sensitive data.
7. **Gitleaks Gate Modes**:
   - `probe`: advisory only, used before the user confirms local hook installation.
   - `history`: first-time or full-history scan reports findings and writes a local baseline under `.git/gms/`; it does not block commit by itself.
   - `staged`: pre-commit / staged-diff scan; missing Gitleaks, scanner failure, or any finding blocks commit.
   - `push`: pre-push publication gate; missing Gitleaks, scanner failure, or any finding blocks the push.
8. **Local Hooks**: After explicit confirmation, the Skill may install managed `pre-commit` and `pre-push` hooks into the target repository's `.git/hooks/` directory. These hooks are local, not committed, and can be bypassed.
9. **Redaction**: Gitleaks reports stored or printed by this Skill must omit secret values.
10. **Default License**: The default license is `none` with policy `all-rights-reserved`. Allowed values are `none`, `MIT`, `Apache-2.0`, and `proprietary`. Require explicit selection. Never auto-create a `LICENSE` file. Public repositories may remain without a license after confirmation and a public-visibility warning.
