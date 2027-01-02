# GitHub Repository Management Skill
## Requirements Specification v2.0

**Product Goal: One-command Repository Bootstrap**

---

# 1. Product Vision

The GitHub Management Skill provides a reusable, secure, and tool-independent way to create and manage Git repositories according to D W Star standards.

Its primary objective is to deliver a **One-command Repository Bootstrap** experience.

A user should be able to execute one command in a local project directory and obtain:

1. A correctly initialized local Git repository.
2. A GitHub repository created under the intended GitHub account.
3. Correct repository visibility and configuration.
4. Security controls applied according to the defined D W Star security policy.
5. Local security tools and checks configured.
6. GitHub-side security settings configured wherever supported.
7. A completed verification of the actual configuration.
8. A security report showing what is enforced, what is only locally checked, what is unavailable, and what remains unresolved.

The final outcome must be a repository that is demonstrably configured according to D W Star standards, rather than merely a repository that has been created successfully.

## 1.1 Core Command

The primary user experience should be:

```bash
github-management-skill init
```

This command coordinates repository lifecycle management and security management.

The user should not need to manually configure every GitHub setting, install each security tool, or remember which security checks are required.

Where an important decision is required, the command should request explicit user confirmation rather than silently making an irreversible or security-sensitive decision.

## 1.2 Definition of Done

A repository bootstrap is complete only when:

- The local repository is initialized.
- The remote GitHub repository exists.
- Repository visibility is correct.
- Required local security controls are installed and verified.
- Supported GitHub security settings are configured.
- The actual configuration has been read back and verified.
- All mandatory checks have passed.
- A security report has been generated.

A successful GitHub API response or successful `git init` alone must never be reported as a successful bootstrap.

---

# 2. Core Design Principles

## 2.1 Security Policy Is Independent of GitHub Plan

D W Star defines one consistent security policy.

The GitHub subscription plan determines which enforcement mechanisms are available, not which security standards should be applied.

For example:

- A Free Public repository may support server-side branch protection.
- A Free Private repository may not support the same server-side protection features.
- A repository on a higher subscription plan may support additional enforcement mechanisms.

The Skill must adapt to available capabilities without silently lowering the intended security standard.

## 2.2 Policy Definition and Policy Enforcement Must Be Separate

The architecture must separate:

**Policy Definition**

Describes the security requirements independently of GitHub APIs.

**Capability Detection**

Determines which security features are actually available.

**Policy Enforcement**

Selects and applies appropriate enforcement mechanisms.

**Verification**

Reads back the actual configuration and compares it against the desired policy.

This separation is essential for future support of different Git hosting platforms.

## 2.3 Local Controls and Server-side Controls Are Different

The Skill must clearly distinguish between:

- Local controls: Git hooks, secret scanning, dependency checks, local verification scripts.
- GitHub controls: Rulesets, branch protection, repository settings, GitHub security features.

Local controls improve developer workflow but cannot provide the same enforcement guarantees as server-side protection.

A local Git hook must never be described as an absolute security boundary.

## 2.4 Fail Closed

When a mandatory security check fails, cannot run, or produces an unknown result, the workflow must stop.

The Skill must not silently skip a required check and report success.

## 2.5 Idempotency

Running the same command multiple times must not:

- Create duplicate GitHub repositories.
- Create duplicate rulesets.
- Duplicate Git hooks.
- Overwrite unrelated configuration.
- Weaken existing security settings.
- Introduce unnecessary changes.

Existing configurations must be inspected before modification.

## 2.6 Tool and Harness Independence

The Skill must work across different AI coding environments and automation harnesses, including:

- Codex
- Cursor
- Claude Code
- Other compatible agentic development environments

The core security policy and implementation must not depend on a specific AI vendor.

---

# 3. Scope

The project consists of two independent functional areas.

## 3.1 Repository Lifecycle Management

Responsible for:

- Create repository
- Initialize local repository
- Configure repository
- Connect remote
- Publish repository
- Verify repository

## 3.2 Repository Security Management

Responsible for:

- Load security policy
- Inspect capabilities
- Select enforcement mechanisms
- Apply security configuration
- Protect sensitive operations
- Verify security configuration
- Generate security reports

Repository Lifecycle Management coordinates the Security Management modules.

Security Management must also be independently usable against existing repositories.

---

# 4. One-command Repository Bootstrap

## 4.1 Expected User Experience

The user executes:

```bash
github-management-skill init
```

The Skill should guide the user through the bootstrap process.

The command should determine:

- Current local directory.
- Whether a Git repository already exists.
- Whether a GitHub remote already exists.
- Target GitHub account.
- Repository name.
- Repository description.
- Public or private visibility.
- Default branch.
- Applicable D W Star security policy.

The Skill should reuse existing valid configuration wherever possible.

It must not overwrite an existing repository or remote without explicit confirmation.

## 4.2 Bootstrap Workflow

The bootstrap workflow consists of the following stages.

### Stage 1: Environment Inspection

Inspect:

- Current working directory.
- Existing Git repository.
- Existing branches.
- Existing remotes.
- Existing commits.
- Existing `.gitignore`.
- Existing Git configuration.
- Existing security configuration.
- Available local tools.

The Skill must identify whether it is creating a new repository or adopting an existing local project.

### Stage 2: User Configuration

Collect or resolve the required configuration:

```yaml
repository:
  name: example-project
  description: Example project
  visibility: private
  default_branch: master

github:
  account: dwstar
  remote_protocol: ssh

security:
  policy: dwstar-default
```

The actual configuration must support multiple GitHub accounts.

The Skill must not assume that the GitHub account used for authentication is always the intended owner.

Before creating a remote repository, display the resolved account, repository name, and visibility for confirmation.

### Stage 3: Local Repository Initialization

Initialize the local Git repository if necessary.

For new repositories:

- Use `master` as the default branch.
- Configure appropriate Git settings.
- Create or validate `.gitignore`.
- Install required local security controls.
- Configure the remote-independent project structure.

For existing repositories:

- Inspect the actual default branch.
- Preserve existing branches and history.
- Never assume the default branch is `master`.
- Do not reset or rewrite existing history.

### Stage 4: Create GitHub Repository

Create the remote GitHub repository using an authenticated GitHub integration.

The implementation may use GitHub CLI or GitHub REST APIs.

Authentication must:

- Support multiple GitHub accounts.
- Use the intended account explicitly.
- Avoid storing credentials in repository files.
- Avoid exposing tokens in logs.
- Never commit authentication credentials.
- Fail clearly when authentication is unavailable or insufficient.

For new repositories, create an empty remote repository.

Do not automatically initialize the remote with a README, license, or `.gitignore` when the local project already contains its own files.

This avoids unnecessary history conflicts.

### Stage 5: Configure Repository Visibility and Settings

Apply the requested visibility.

Configure supported repository-level settings, including:

- Default branch settings.
- Repository security features.
- Vulnerability alerts where available.
- Secret scanning features where available.
- Other applicable GitHub security settings.

The Skill must verify the actual settings after applying them.

### Stage 6: Apply Local Security Controls

Configure the required local security tools and checks.

At minimum, the design must support:

- Secret scanning.
- Git hooks.
- Pre-commit checks.
- Security configuration integrity checks.
- Dependency security checks where applicable.

### Stage 7: Bootstrap Initial Commit

The initial repository setup requires special handling because an empty GitHub repository has no default branch to protect.

The Skill must not assume that branch protection can always be applied before the first branch exists.

The bootstrap procedure must:

1. Prepare the initial local commit.
2. Run all mandatory security checks.
3. Run secret scanning against the files and commit content.
4. Validate dependency and security configuration.
5. Verify that security scripts and policy files have not been tampered with.
6. Confirm the target GitHub repository.
7. Create the initial default branch using a controlled bootstrap operation.
8. Immediately apply supported GitHub-side branch protection.
9. Read back and verify the resulting configuration.

The initial push is permitted only as a controlled bootstrap operation after all mandatory checks have passed.

This is not permission to bypass security checks.

The bootstrap operation must be narrowly scoped to creating the initial branch of a newly created, empty repository.

It must not be reused to bypass normal pull-request requirements or publish subsequent changes directly to the default branch.

If mandatory checks fail or cannot run, bootstrap must stop.

If the user has explicitly configured a stricter policy that prohibits any direct initial default-branch creation, the Skill must stop and explain the limitation rather than silently override that policy.

### Stage 8: Final Verification

Perform a complete verification of:

- Local Git configuration.
- Remote repository configuration.
- Repository visibility.
- Default branch.
- GitHub security settings.
- Local security tools.
- Security policy integrity.
- Secret scanning results.
- Dependency checks.
- Branch protection.
- Security invariants.

### Stage 9: Generate Security Report

Generate a machine-readable report and a human-readable summary.

The report must reflect actual observed results, not intended configuration.

The bootstrap command must not report full success unless every mandatory requirement is verified.

---

# 5. Repository Security Policy

## 5.1 Default Branch Policy

The default branch must be protected according to the D W Star policy.

For new repositories:

```yaml
default_branch: master
```

For existing repositories, discover the actual GitHub default branch.

Never assume an existing repository uses `master`.

## 5.2 Pull Request Requirements

The default branch should require pull requests for normal development changes.

Default configuration:

```yaml
pull_request:
  required: true
  required_approvals: 0
  require_conversation_resolution: true
```

The initial approval requirement is zero to support individual developers.

The policy requires the pull-request workflow, not necessarily approval from another person.

## 5.3 Force Push and Deletion

For the default branch:

```yaml
allow_force_pushes: false
allow_deletions: false
```

Force pushes and deletion must be disabled wherever the selected enforcement mechanism supports these requirements.

Other working branches may allow force pushes and deletion unless a stricter repository policy applies.

## 5.4 Administrator Bypass

Where supported, administrator bypass should be disabled.

The Skill must inspect the actual configuration.

It must not assume that an empty `bypass_actors` array automatically proves that administrator bypass is disabled.

## 5.5 Preserve Existing Stronger Policies

The Skill must never weaken an existing security configuration.

For example:

- Existing required approvals greater than zero must be preserved.
- Existing required status checks must be preserved.
- Existing stricter rulesets must be preserved.
- Existing restrictions on force pushes must not be relaxed.
- Existing restrictions on branch deletion must not be relaxed.

The default policy is a minimum standard, not permission to downgrade a stricter configuration.

---

# 6. Policy Configuration

The policy must be defined independently of implementation details.

Example:

```yaml
policy:
  name: dwstar-default
  version: 1.0

repository:
  default_branch:
    target: default_branch
    require_pull_request: true
    required_approvals: 0
    require_conversation_resolution: true
    allow_force_pushes: false
    allow_deletions: false
    allow_admin_bypass: false

local_security:
  secret_scanning: required
  pre_commit_checks: required
  security_integrity_check: required

github_security:
  branch_protection: required
  vulnerability_alerts: recommended
  secret_scanning: recommended

verification:
  mandatory_checks_fail_closed: true
  preserve_stricter_existing_settings: true
```

The policy loader must validate the schema before applying it.

GitHub-specific implementation details must not be embedded in the policy definition.

---

# 7. GitHub Capability Detection

## 7.1 Purpose

The Capability Inspector determines which security features can actually be configured for the target repository.

It must not simply inspect a plan name and assume all associated capabilities.

It must distinguish:

- Subscription plan restrictions.
- Authentication limitations.
- API permission limitations.
- Unsupported features.
- API errors.
- Unknown capabilities.

## 7.2 Capability Detection Results

Each capability should have a clear status:

- `SUPPORTED`
- `UNSUPPORTED`
- `PERMISSION_DENIED`
- `UNKNOWN`
- `ERROR`

The implementation should use read-only inspection wherever possible.

A capability must not be reported as supported merely because an API request was accepted without verifying the resulting configuration.

## 7.3 GitHub Free Considerations

The implementation must account for GitHub Free limitations.

In particular, private repositories may not support the same server-side branch protection capabilities as public repositories.

The Skill must never claim that a private repository has server-side protection when it only has local Git hooks or scripts.

The exact availability of each feature must be verified against current GitHub capabilities.

---

# 8. Enforcement Architecture

## 8.1 Enforcement Selection

The Enforcement Selector chooses the most appropriate implementation based on:

- Desired policy.
- Repository visibility.
- Actual GitHub capabilities.
- Authentication permissions.
- Existing configuration.

## 8.2 GitHub Enforcement Adapters

Support the following adapters:

### Rulesets Adapter

Prefer GitHub Rulesets when available and when their semantics satisfy the policy.

### Branch Protection Adapter

Use branch protection APIs when Rulesets are unavailable or unsuitable.

The two mechanisms must not be assumed to be semantically identical.

The adapter must verify each required policy condition independently.

## 8.3 Local Enforcement Adapter

The local adapter is responsible for:

- Git hooks.
- Pre-commit checks.
- Secret scanning.
- Security verification.
- Local configuration integrity.

Local controls must be reported separately from GitHub-side enforcement.

## 8.4 No Silent Degradation

If the desired policy cannot be fully enforced:

- Report the unsupported requirements.
- Explain why they cannot be enforced.
- Apply other supported controls.
- Mark the overall result as partial or blocked.
- Never claim full compliance.

---

# 9. Security Invariants

These requirements are non-negotiable.

## SI-001: No Automatic Security Downgrade

Automation tools must never automatically:

- Disable default branch protection.
- Delete existing rulesets.
- Weaken branch protection.
- Remove required pull-request rules.
- Enable force pushes on the default branch.
- Enable deletion of the default branch.
- Remove required status checks.
- Relax administrator bypass restrictions.

The normal `init` and `security apply` commands may only apply or strengthen the intended policy.

Exceptional policy changes require a separate, explicit, human-controlled security management procedure.

## SI-002: No Security Bypass Through Direct Push

Automation must not bypass the required security workflow by pushing changes directly to the default branch.

It must not use:

- `git push --force`
- `git push --force-with-lease`
- `git commit --no-verify`
- Hook disabling.
- Security script removal.
- Security configuration tampering.
- API operations intended to bypass required pull-request workflows.

The controlled initial bootstrap operation described in Section 4.2 is the only narrowly scoped exception for establishing the first branch of a new empty repository.

It is allowed only after all mandatory security checks pass.

## SI-003: Mandatory Check Failure Stops Workflow

If a mandatory check:

- Fails.
- Cannot run.
- Produces an unknown result.
- Detects modified security configuration.
- Detects a secret.
- Cannot verify the required policy.

The workflow must stop.

No normal publication to the default branch is allowed.

The Skill must not report success.

## SI-004: AI Agents Cannot Override Security Policy

AI agent instructions cannot override the security invariants.

AI agents must not grant themselves additional permissions or disable required controls.

Security policy changes must require explicit human authorization through a separate procedure.

## SI-005: Protect Security-critical Files

The following files and components must be treated as security-critical:

- Security policy files.
- Security hooks.
- Secret scanning configuration.
- Verification scripts.
- Enforcement adapters.
- Security Guard logic.
- Manifest files defining runtime dependencies.

Changes to these files must trigger explicit security validation.

## SI-006: No Credential Leakage

Authentication tokens, passwords, private keys, and other credentials must never be:

- Written into repository files.
- Included in Git commits.
- Printed in logs.
- Included in security reports.
- Exposed to AI agents unnecessarily.

---

# 10. Security Guard

The Security Guard protects sensitive local operations.

It must check relevant security conditions before allowing operations such as:

- Commit.
- Publish.
- Push.
- Security configuration changes.
- Modification of security-critical files.

It must verify:

- Required hooks exist.
- Hook configuration is intact.
- Security scripts exist.
- Security policy is valid.
- Required scans have passed.
- The target branch is correct.
- No prohibited bypass mechanism is being used.

The Security Guard must be independent of the normal pre-commit hook execution path wherever practical.

This is important because local Git hooks can be bypassed by sufficiently privileged users or tools.

The implementation must not claim that local controls are impossible to bypass.

Where available, GitHub-side protection provides the stronger enforcement boundary.

---

# 11. Secret Scanning

The Skill must support Gitleaks or an equivalent secret scanning tool.

Requirements:

- Scan new and modified files.
- Scan staged changes.
- Scan commit content before publication.
- Detect accidental credential exposure.
- Provide actionable remediation information.
- Avoid printing detected secret values.

The Skill should support scanning the relevant Git history when adopting an existing repository.

A failed mandatory secret scan must block publication.

---

# 12. Dependency Security

The Skill should support dependency security checks where applicable.

Requirements may include:

- Detecting dependency manifests.
- Running available vulnerability checks.
- Identifying known vulnerable dependencies.
- Reporting unavailable scanners.
- Distinguishing warnings from mandatory failures.

The specific scanners should be selected based on the project's technology stack.

The security policy must not assume every repository uses the same programming language or package manager.

---

# 13. Repository Visibility

Visibility must be configured explicitly.

Supported values:

```yaml
visibility:
  - public
  - private
```

The Skill must:

- Confirm the target visibility before remote creation.
- Verify actual visibility after creation.
- Never automatically convert an existing repository from private to public.
- Never automatically convert an existing repository from public to private without explicit authorization.

Visibility and security policy are independent.

A public repository is not automatically secure, and a private repository is not automatically protected.

## 13.1 License Governance

The default license is none. Unless the user explicitly selects otherwise, the repository remains all-rights-reserved and no `LICENSE` file is created.

```yaml
repository_governance:
  license:
    default: none
    default_policy: all-rights-reserved
    require_explicit_selection: true

    allowed:
      - none
      - MIT
      - Apache-2.0
      - proprietary

  public_repository:
    allow_without_license: true
    require_license_confirmation: true
    warn_about_public_visibility: true
```

The Skill must:

- Require an explicit license selection.
- Never auto-create, overwrite, or delete a `LICENSE` file.
- Allow a Public repository to remain without a license.
- Warn that Public visibility makes contents viewable without granting reuse rights when the license is `none`.
- Require license confirmation before applying standards to a Public repository.

---

# 14. GitHub Account and Remote Configuration

The Skill must support multiple GitHub accounts.

The implementation should use the selected GitHub account for repository creation and the appropriate SSH configuration for Git operations.

Example remote:

```bash
git remote add origin git@github-dwstar:dwstar/example-project.git
```

The SSH alias must be configurable.

The Skill must not hard-code a specific personal SSH alias.

The README should document how users configure their own GitHub SSH aliases.

The implementation should avoid building a complex GitHub account-management system.

Existing SSH configuration should be reused where possible.

---

# 15. Repository Lifecycle Commands

The Skill should expose the following commands.

## 15.1 Init

```bash
github-management-skill init
```

Responsibilities:

- Inspect the local project.
- Resolve repository configuration.
- Initialize the local Git repository.
- Configure local security controls.
- Create the GitHub repository.
- Configure visibility and supported security settings.
- Perform controlled initial bootstrap.
- Verify the resulting configuration.
- Generate the security report.

The command must not silently publish unverified code.

## 15.2 Verify

```bash
github-management-skill verify
```

Responsibilities:

- Inspect local configuration.
- Inspect GitHub configuration.
- Verify policy compliance.
- Check security-critical files.
- Validate enforcement status.
- Generate an updated security report.

This command must be read-only with respect to security configuration unless the user explicitly requests a separate apply operation.

## 15.3 Publish

```bash
github-management-skill publish
```

Responsibilities:

- Run mandatory security checks.
- Verify policy integrity.
- Check branch and remote configuration.
- Publish eligible changes using the normal development workflow.

Normal publication must not bypass default branch protection.

Changes intended for the default branch must follow the required pull-request workflow.

The command must not use force push or disable security hooks to make publication succeed.

## 15.4 Security Apply

```bash
github-management-skill security apply
```

Responsibilities:

- Load the desired security policy.
- Inspect actual capabilities.
- Select enforcement adapters.
- Apply supported security settings.
- Preserve stricter existing settings.
- Verify the resulting configuration.

This command must never weaken existing security controls.

## 15.5 Security Verify

```bash
github-management-skill security verify
```

Responsibilities:

- Read actual security configuration.
- Compare it with the desired policy.
- Identify missing enforcement.
- Identify configuration drift.
- Produce an updated security status.

---

# 16. Security Status Model

Each security requirement must have an independently verifiable status.

Supported statuses:

| Status | Meaning |
|---|---|
| ENFORCED | Requirement is enforced by an effective control |
| LOCAL_CHECKED | Requirement is checked locally but lacks server-side enforcement |
| BLOCKED | Requirement cannot be enforced under current conditions |
| FAILED | An attempted configuration or verification failed |
| UNKNOWN | Actual status cannot be determined |
| NOT_APPLICABLE | Requirement does not apply to this repository |

The overall repository status must be one of:

| Overall Status | Meaning |
|---|---|
| PASS | All mandatory requirements are verified |
| PARTIAL | Some requirements are only locally checked or unavailable |
| BLOCKED | Mandatory requirements cannot be satisfied |
| FAILED | Configuration or verification failed |
| UNKNOWN | Critical security state cannot be established |

A Free Private repository may legitimately receive a `PARTIAL` result if server-side branch protection is unavailable but local checks are configured.

It must not receive `PASS` merely because local hooks are installed.

---

# 17. Security Report

## 17.1 Report Objective

Every completed bootstrap and verification operation must generate a security report.

The report must be based on observed configuration and actual test results.

It must not simply repeat the intended policy.

## 17.2 Report Formats

Support:

- Human-readable Markdown.
- Machine-readable JSON.

Suggested locations:

```text
.security/
├── reports/
│   ├── latest.md
│   └── latest.json
└── verification/
    └── latest.json
```

The report directory must not contain credentials, private keys, or exposed secret values.

## 17.3 Report Content

The report must include:

### Repository Information

- Repository name.
- GitHub owner/account.
- Repository URL.
- Visibility.
- Default branch.
- Local repository path.
- Verification timestamp.

### Security Configuration

- Desired policy version.
- GitHub capabilities detected.
- GitHub settings applied.
- Local controls installed.
- Secret scanning status.
- Dependency scanning status.
- Branch protection status.
- Rulesets status.
- Security-critical file integrity.

### Verification Results

For each requirement:

- Requirement identifier.
- Expected configuration.
- Actual observed configuration.
- Enforcement mechanism.
- Verification result.
- Evidence or diagnostic information.

### Limitations

Clearly identify:

- GitHub plan limitations.
- API permission limitations.
- Unsupported features.
- Local-only controls.
- Unknown results.
- Required user actions.

### Overall Result

Include:

- Overall status.
- Mandatory checks passed.
- Mandatory checks failed.
- Requirements not enforced.
- Recommended remediation.

## 17.4 Evidence Requirements

The report must distinguish between:

- Configuration successfully applied.
- Configuration successfully read back.
- Configuration behaviour actually tested.

For example, a successful API update does not by itself prove that branch protection is working.

Where behaviour cannot safely be tested, report configuration verification rather than claiming behavioural proof.

The report must include enough evidence to support its conclusions without exposing sensitive information.

---

# 18. Verification and Testing

Testing is a core part of the Skill, not an optional development activity.

## 18.1 Repository Creation Tests

Test:

- New local project.
- Existing local Git repository.
- Existing remote.
- Existing commits.
- Existing branches.
- Existing `.gitignore`.
- Existing security configuration.
- Duplicate repository name.
- Invalid GitHub account.
- Authentication failure.
- API permission failure.
- Repository creation failure.

## 18.2 Visibility Tests

Test:

- Create Public repository.
- Create Private repository.
- Verify actual visibility.
- Prevent unintended visibility changes.
- Confirm existing repository visibility is preserved.

## 18.3 Capability Tests

Test:

- GitHub Free Public.
- GitHub Free Private.
- GitHub Pro Private.
- Supported Rulesets.
- Supported Branch Protection.
- Insufficient API permissions.
- Unsupported features.
- Unknown capability.
- API failure.

The tests must distinguish plan restrictions from authentication and permission failures.

## 18.4 Security Invariant Tests

Test:

- Existing stronger policy is preserved.
- Default branch protection cannot be weakened by normal commands.
- Force push to the default branch is rejected by the workflow.
- Direct publication cannot bypass mandatory checks.
- `--no-verify` cannot silently produce a successful security result.
- Security-critical files are integrity-checked.
- AI instructions cannot override security invariants.
- Mandatory check failure stops publication.
- Credentials never appear in reports or logs.

Tests must explicitly acknowledge that local hooks alone cannot prevent every possible bypass by a privileged user.

## 18.5 Bootstrap Tests

Test the complete workflow:

1. Create a new local project.
2. Execute `init`.
3. Confirm the correct GitHub account.
4. Create an empty remote repository.
5. Configure visibility.
6. Install local security controls.
7. Run mandatory scans.
8. Establish the initial branch using the controlled bootstrap procedure.
9. Apply GitHub-side protection.
10. Read back actual settings.
11. Generate the report.
12. Confirm that the report matches the actual repository configuration.

Test failure cases at every stage.

The Skill must not leave the user with a misleading success message if a later stage fails.

## 18.6 Idempotency Tests

Run `init`, `verify`, and `security apply` repeatedly.

Confirm:

- No duplicate repository.
- No duplicate ruleset.
- No duplicate hooks.
- No unnecessary changes.
- No security downgrade.
- Consistent security report.

---

# 19. Repository Structure

The Skill repository should remain modular and lightweight.

Proposed structure:

```text
github-management-skill/
│
├── SKILL.md
├── AGENTS.md
├── README.md
├── skill-manifest.yaml
│
├── config/
│   ├── repository-defaults.yaml
│   │
│   ├── visibility/
│   │   ├── public.yaml
│   │   └── private.yaml
│   │
│   └── security/
│       └── default-policy.yaml
│
├── skill/
│   │
│   ├── init-repository/
│   │
│   ├── create-github-repository/
│   │
│   ├── configure-visibility/
│   │
│   ├── configure-remote/
│   │
│   ├── publish-repository/
│   │
│   ├── security/
│   │   ├── policy-loader/
│   │   ├── capability-inspector/
│   │   ├── enforcement-selector/
│   │   │
│   │   ├── enforcement-adapters/
│   │   │   ├── local/
│   │   │   └── github/
│   │   │
│   │   ├── security-guard/
│   │   └── verification/
│   │
│   └── report-generator/
│
└── tests/
    ├── README.md
    ├── unit/
    ├── integration/
    ├── security/
    └── acceptance/
```

The structure is a logical starting point, not a requirement to create unnecessary directories.

Each module should have a clearly defined responsibility.

Avoid building a large monolithic implementation.

---

# 20. Skill Runtime and Dependency Management

The Skill must follow the D W Star shared Skill infrastructure standards.

The shared Skill Home is:

```text
~/.dwstar/skills
```

This is the installed Skill location, not the Git source repository.

The `skill-manifest.yaml` version represents the installed Skill Runtime version, not every source-code change.

New runtime dependencies must be located inside approved Skill directories.

If a new runtime directory or standalone file is required, update:

- `skill-manifest.yaml`
- Relevant installation logic.
- Relevant tests.
- Relevant documentation.

The Skill must remain installable and usable across supported AI coding harnesses.

---

# 21. Acceptance Criteria

The project is considered ready for release when the following criteria are satisfied.

## AC-001: One-command Bootstrap

A user can create a new D W Star-standard repository by running:

```bash
github-management-skill init
```

## AC-002: GitHub Repository Creation

The command creates the remote repository under the explicitly selected GitHub account.

## AC-003: Correct Visibility

The remote repository has the requested Public or Private visibility.

## AC-004: Local Security

Required local security controls are installed and independently verified.

## AC-005: GitHub Security

All supported GitHub security settings are applied and read back successfully.

## AC-006: No Security Downgrade

Existing stronger security settings are preserved.

## AC-007: Controlled Bootstrap

The initial branch is created only after mandatory checks pass.

The bootstrap operation cannot be reused to bypass normal pull-request requirements.

## AC-008: No Direct Push Bypass

Normal publication cannot bypass required security checks or default branch protection.

## AC-009: Accurate Security Status

The Skill correctly distinguishes `PASS`, `PARTIAL`, `BLOCKED`, `FAILED`, and `UNKNOWN`.

## AC-010: Verifiable Security Report

Every completed bootstrap generates Markdown and JSON reports based on actual observed results.

## AC-011: Idempotency

Repeated execution does not introduce duplicate or unnecessary configuration.

## AC-012: Cross-harness Compatibility

The Skill can be installed and used across supported AI coding environments.

---

# 22. Implementation Phases

Implementation should be incremental.

## Phase 1: Core Repository Lifecycle

Implement:

- Environment inspection.
- Local repository initialization.
- GitHub account resolution.
- GitHub repository creation.
- Visibility configuration.
- Remote configuration.

## Phase 2: Security Policy and Capability Detection

Implement:

- Policy loader.
- Policy schema validation.
- GitHub capability inspector.
- Enforcement selector.
- Security status model.

## Phase 3: Local Security

Implement:

- Secret scanning.
- Git hooks.
- Pre-commit checks.
- Security Guard.
- Configuration integrity checks.

## Phase 4: GitHub Security Enforcement

Implement:

- Rulesets adapter.
- Branch Protection adapter.
- GitHub security settings.
- Read-back verification.

## Phase 5: Controlled Bootstrap and Publication

Implement:

- Initial branch bootstrap.
- Mandatory pre-publication checks.
- Normal pull-request publication workflow.
- Security invariant enforcement.

## Phase 6: Security Report

Implement:

- Markdown report.
- JSON report.
- Evidence collection.
- Overall compliance status.

## Phase 7: Integration and Acceptance Testing

Run complete bootstrap tests across:

- GitHub Free Public.
- GitHub Free Private.
- GitHub Pro Private.

Validate capability detection, security limitations, idempotency, and reporting.

---

# 23. Non-goals

The initial release does not need to:

- Manage every GitHub account setting.
- Replace GitHub's native security platform.
- Guarantee absolute security against a privileged local user.
- Support every Git hosting provider.
- Automatically change existing repository visibility.
- Automatically weaken security policy to make a command succeed.
- Automatically approve or merge pull requests.
- Automatically publish unverified code.
- Build a complex multi-account credential management system.

The focus is a reliable, auditable, and reusable repository bootstrap and security management workflow.

---

# 24. Final Product Principle

The One-command Repository Bootstrap must produce more than a Git repository.

It must produce a repository whose configuration can be inspected, whose security controls can be verified, and whose limitations are clearly reported.

The core rule is:

**Create automatically. Configure consistently. Verify independently. Report honestly.**

A repository is not considered D W Star compliant simply because the automation completed without an error.

It is compliant only when the actual configuration and verification evidence demonstrate that the required security policy has been satisfied.