# Base Security Policy

This policy applies to all repositories regardless of Repository Type or Visibility. If any rule here conflicts with a stricter safety boundary in `SKILL.md`, the stricter requirement prevails.

## Machine-Readable Rule Source

Deterministic security checks are driven by `policies/rules.json` relative to the installed Skill root and enforced by `scripts/security_audit.py` and `scripts/safe_commit.py`.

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
