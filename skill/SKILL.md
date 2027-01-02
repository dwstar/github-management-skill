---
name: github-management-skill
description: Standardize and secure existing local Git repositories cloned from GitHub. Use when verifying local repos and read-only SSH remotes, applying repository standards by type, running Gitleaks and local hook gates, auditing files and Git history for sensitive data, and creating a user-confirmed commit. Does not create GitHub repositories, use GitHub API/CLI, or push changes.
---

# GitHub Management Skill

## 1. Purpose

Standardize and security-check an existing local Git repository across repository types:

- Skill
- Agent
- Project
- Library

The default license is none. Unless the user explicitly selects otherwise, the repository remains all-rights-reserved and no `LICENSE` file is created.

Responsibilities are strictly limited to local repository verification, standards configuration, security auditing, and user-approved commits. GitHub account management, remote creation, cloning, and pushing remain under the user's control.

## 2. Operating Principles

Follow these principles at all times:

1. Local First: Perform repository management locally.
2. User-Owned Identity: Never manage or modify GitHub accounts, tokens, or SSH credentials.
3. Existing Remote: Operate only on an existing repository that the user has already cloned.
4. Centralized Policies: Apply policies maintained by this Skill.
5. Repository Independence: Do not copy this Skill's management scripts or policies into target repositories unless explicitly requested. Local Git hooks may be installed into `.git/hooks/` only after explicit confirmation.
6. Security Before Commit: Complete security checks before creating any commit.
7. Human Approval: Obtain explicit user confirmation before committing or installing local hooks.
8. No Automatic Push: Never execute `git push`.
9. Non-destructive Operations: Never silently overwrite or delete existing user content.

## 3. Scope and Boundaries

### Supported Operations

- Verify the local Git repository, branch, working tree, and existing commits.
- Inspect Git remote configuration and verify connectivity using read-only Git operations.
- Identify Repository Type, user-provided Visibility, and License as separate inputs.
- Propose and apply repository standards using Skill-maintained templates where appropriate.
- Keep the default license at none / all-rights-reserved unless the user explicitly selects another allowed license.
- Run advisory Gitleaks probe checks, history baseline scans, staged Gitleaks gates, and local hook installation.
- Audit working-tree files, staged changes, tracked sensitive files, and relevant Git history.
- Present a full review summary and create a Git commit after explicit user approval.

### Unsupported Operations

The Skill must never:

- Use the GitHub API or GitHub CLI (`gh`) to manage remotes or accounts.
- Create GitHub repositories or clone repositories automatically.
- Run `git init` automatically for a non-Git directory.
- Manage GitHub accounts, switch CLI accounts, or handle GitHub authentication tokens.
- Create or modify SSH keys or `~/.ssh/config`.
- Change GitHub repository visibility or repository settings.
- Install Gitleaks or other host tools automatically.
- Execute `git push`.
- Rewrite Git history or execute destructive Git operations (such as `git reset --hard`, `git clean`, `git rebase`, or force-push).

## 4. Required Inputs

Before modifying a repository, establish:

| Input | Description |
|---|---|
| Repository Path | Local path of the cloned repository |
| Repository Type | `Skill`, `Agent`, `Project`, or `Library` |
| Visibility | `Public` or `Private` (user-provided policy input) |
| License | `none`, `MIT`, `Apache-2.0`, or `proprietary`. Default is `none` |
| Remote | Expected GitHub SSH remote URL |
| Commit Intent | Whether the user wants to create a commit |

Do not assume that the current working directory is the target repository. If the target path is ambiguous, ask the user.

## 5. Workflow

Resolve all script, policy, and template paths below relative to the installed Skill directory (not the user's current working directory).

### Step 1: Verify Local Repository

Run `scripts/verify_repo.sh --repo <target_repo>` to inspect the repository path, Git status, current branch, configured remotes, working tree, staged/unstaged changes, and existing commits using read-only Git commands:

```bash
git rev-parse --show-toplevel
git status --short --branch
git branch --show-current
git remote -v
git rev-parse --verify --quiet HEAD >/dev/null && git log -1 --oneline
```

An unborn `HEAD` (a freshly cloned empty repository with zero commits) is valid and must not be treated as a failure. If the directory is not a Git repository, stop and ask the user to clone the remote repository first. Do not run `git init`.

### Step 2: Verify Remote Connection

Run `scripts/verify_remote.sh --repo <target_repo> [--remote origin]` to inspect the configured remote URL and verify read-only connectivity:

```bash
git remote get-url origin
git ls-remote origin
```

Confirm that the remote URL is configured, the SSH host alias and authentication work, and the remote repository is accessible. An empty result from `git ls-remote` can be valid for an empty remote repository.

Do not modify the remote configuration automatically. If the remote is misconfigured or inaccessible, report the issue and wait for the user to fix it.

### Step 2a: Verify Gitleaks Availability

Confirm that Gitleaks is available before relying on staged or pre-push gates:

```bash
command -v gitleaks
gitleaks version
```

If Gitleaks is missing, stop the blocking gates and tell the user to install it. On macOS with Homebrew:

```bash
brew install gitleaks
```

If the binary is outside `PATH`, ask the user to set `GMS_GITLEAKS_BIN` to the absolute path. Never install Gitleaks automatically, and never download a Gitleaks binary into the target repository.

### Step 3: Identify Repository Type

Ask the user to select one of `Skill`, `Agent`, `Project`, or `Library`. Do not infer the repository type from the repository name alone.

### Step 4: Identify Repository Visibility

Ask the user to select `Public` or `Private` to determine which security policies apply.

The Skill does not change remote visibility. If remote visibility cannot be independently verified, explicitly state that the selected visibility is user-provided and unverified. Apply stricter security requirements for `Public` repositories.

### Step 4a: Identify License

Ask the user to select a license. Allowed values are `none`, `MIT`, `Apache-2.0`, and `proprietary`. The default is `none`, which means all-rights-reserved.

Rules:

- Require an explicit license selection. Do not infer a license from repository type, visibility, or an existing public remote.
- Do not create, overwrite, or delete a `LICENSE` file automatically.
- If the user selects `none`, leave the repository without a `LICENSE` file unless one already exists. Preserve an existing `LICENSE` and report it.
- If the user selects `MIT`, `Apache-2.0`, or `proprietary`, do not generate legal license text. Ask the user to add the `LICENSE` file themselves if they want that selection published.
- Public repositories may remain without a license. Warn that public visibility makes the contents viewable, but `none` grants no reuse rights.
- For `Public` visibility, obtain explicit license confirmation before applying standards.

### Step 5: Configure Repository Standards

Preview proposed standard files first with `scripts/apply_standards.py --repo <target_repo> --type <type> --visibility <visibility> --license <license> --json`, then pass `--apply` only after showing the proposed additions. For `Public` visibility, also pass `--confirm-license` after the user confirms the license choice.

Skill-maintained templates:

- Common: `templates/common/gitignore.tmpl`, `templates/common/README.md.tmpl`
- Skill: `templates/skill/README.md.tmpl`, `templates/skill/AGENTS.md.tmpl`, `templates/skill/SKILL.md.tmpl`, `templates/skill/docs-README.md.tmpl`, `templates/skill/tests-README.md.tmpl`, `templates/skill/skill-manifest.yaml.tmpl`, `templates/skill/install.sh.tmpl`, `templates/skill/uninstall.sh.tmpl`, `templates/skill/gitkeep.tmpl`, `templates/skill/tools/harness_manager.py.tmpl`, `templates/skill/tools/package_builder.py.tmpl`, `templates/skill/tools/manifest_parser.py.tmpl`
- Agent: `templates/agent/AGENTS.md.tmpl`
- Project: `templates/project/AGENTS.md.tmpl`
- Library: `templates/library/AGENTS.md.tmpl`

Skill repositories are Source Repositories. Applying Skill standards creates this layout when the files are missing:

```text
<target_repo>/
├── skill/SKILL.md
├── skill/scripts/.gitkeep
├── skill/policies/.gitkeep
├── skill/templates/.gitkeep
├── tools/harness_manager.py
├── tools/package_builder.py
├── tools/manifest_parser.py
├── tests/README.md
├── docs/README.md
├── README.md
├── AGENTS.md
├── skill-manifest.yaml
├── install.sh
├── uninstall.sh
└── .gitignore
```

The installable entrypoint is `skill/SKILL.md`. Do not create a root-level `SKILL.md` for Skill repositories. Do not create a `LICENSE` file as part of repository standards.

Skill standards include the target repository's own install and uninstall files. A newly generated package starts as `draft` at version `0.1.0`. These packaging files belong to the target Skill Source Repository. They are not a copy of this Skill's runtime scripts or policies.

Rules:

- Do not overwrite existing files silently or delete existing files automatically.
- Show proposed changes before applying them.
- Preserve unrelated user modifications.
- Do not copy this Skill's management scripts or policies into the target repository unless explicitly requested.
- If a Skill repository already has a root-level `SKILL.md`, preserve it and report that the Source Repository entrypoint belongs at `skill/SKILL.md`.
- Never treat a missing `LICENSE` as a standards failure. Default remains none / all-rights-reserved.

### Step 5a: Advisory Probe and History Baseline

Before installing hooks, run an advisory probe:

```bash
scripts/gitleaks_scan.py --repo <target_repo> --mode probe --json
```

This mode reports findings only. It must not block the workflow or install hooks. If Gitleaks is missing, report that the scanner is unavailable and ask the user to install it; do not treat probe mode as a successful secret scan.

For first-time adoption of an existing repository, run the history baseline scan:

```bash
scripts/gitleaks_scan.py --repo <target_repo> --mode history --json
```

History findings are reported and written to a local baseline under `.git/gms/`. They do not by themselves block a new commit. Ask the user to rotate any real leaked credentials.

### Step 5b: Install Local Hooks

Preview hook installation first:

```bash
scripts/install_hooks.py --repo <target_repo> --json
```

Show the proposed `.git/hooks/pre-commit` and `.git/hooks/pre-push` files, then install only after explicit user confirmation:

```bash
scripts/install_hooks.py --repo <target_repo> --apply --confirm-install --json
```

Rules:

- Install hooks only into the local `.git/hooks/` directory.
- Do not commit `.git/hooks`.
- Do not overwrite an unmanaged existing hook.
- State clearly that local hooks can be bypassed and are not an absolute security boundary.

### Step 6: Security Check

Run `scripts/security_audit.py --repo <target_repo> --visibility <visibility> --write-approval --json` before committing. This script enforces `policies/rules.json`, runs the staged Gitleaks gate, and inspects:

1. Working-tree files and unstaged changes.
2. Exact staged Git Index blobs (via `git cat-file blob`, preventing worktree/index divergence bypasses).
3. Tracked sensitive files, including files listed in `.gitignore`.
4. Relevant Git commit history (`Public`: full history; `Private`: recent relevant history), reported and baselined rather than used as a commit blocker.
5. Potential API keys, passwords, tokens, and private credentials.
6. Gitleaks staged scan. Missing Gitleaks, scanner failure, or any staged finding blocks approval.

A file listed in `.gitignore` is not automatically safe: it may already be tracked or committed in history.

If a blocking finding is discovered:

- Stop the commit workflow immediately.
- Identify the affected file or commit.
- Never print the full secret value.
- Explain the remediation required and wait for the user to resolve it.
- Do not automatically rewrite Git history.

### Step 7: Review Changes

Present a clear summary before asking for commit approval:

- Repository path, type, selected visibility (explicitly noted as user-provided and unverified), selected license and license policy, and remote URL.
- Added, modified, and deleted files.
- Security audit findings and classification counts.
- Exact staged contents and proposed commit message.

Do not stage unrelated user changes automatically. If the staging area contains unreviewed changes, stop and ask for clarification.

### Step 8: Commit

Proceed only after explicit user confirmation, using `scripts/safe_commit.py --repo <target_repo> --approval-file <token_path> --message <msg> --confirm-commit --json`.

Before creating the commit, `scripts/safe_commit.py` enforces:

- Explicit confirmation (`--confirm-commit`).
- Valid, unexpired approval token belonging to the exact repository.
- Exact SHA-256 staged-Index fingerprint match; any staged change after security approval invalidates the approval and requires a fresh `scripts/security_audit.py` run and confirmation.

After committing, verify and report:

```bash
git status --short --branch
git log -1 --oneline
```

### Step 9: Finish

Summarize the repository verification, security audit, standards configuration, hook installation, commit result, and any remaining user actions. Remind the user that pushing is a manual operation. If managed hooks are installed, `pre-push` is the local publication gate. Never execute `git push`.

## 6. Security Rules

Follow the layered security policies inside the installed Skill directory:

- `policies/base.md`
- `policies/public.md`
- `policies/private.md`
- `policies/rules.json` (`repository_governance.license`)

Gitleaks and hook runtime files:

- `scripts/gitleaks_scan.py`
- `scripts/install_hooks.py`
- `templates/gitleaks/gitleaks.toml.tmpl`
- `templates/githooks/pre-commit.tmpl`
- `templates/githooks/pre-push.tmpl`

If any policy conflicts with a safety requirement in this file, enforce the stricter requirement.

Security checks must clearly distinguish between:

- `detected issue`
- `suspected issue`
- `confirmed secret`
- `configuration warning`

Do not claim that a repository is completely secure merely because automated checks passed.

## 7. Runtime Dependencies and Path Isolation

All Skill runtime dependencies (policies, scripts, and templates) are packaged from the approved directories declared in `skill-manifest.yaml` in the Source Repository and must reside inside the installed Skill directory alongside this entrypoint.

- Resolve supporting files relative to the installed Skill directory, never relative to the user's current working directory.
- Never depend on files that exist only in the Source Repository.
- Always keep the target repository path separate from the installed Skill directory path.

## 8. Final Safety Boundary

| Responsibility | Owner |
|---|---|
| Create GitHub repository | User |
| Clone repository | User |
| Configure SSH | User |
| Manage GitHub accounts | User |
| Verify local repository | Skill |
| Verify remote connectivity (read-only) | Skill |
| Select license | User, default none / all-rights-reserved |
| Apply repository standards | Skill |
| Probe / history baseline | Skill |
| Install local hooks | Skill, with explicit approval |
| Security audit | Skill |
| Review changes | Skill |
| Commit | Skill, with explicit approval |
| Push | User, gated locally by `pre-push` when installed |
