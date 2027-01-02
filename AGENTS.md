# Development Instructions

## 1. Repository Structure

This repository is both the Source Repository and the development home of one installable Skill. Keep the Skill payload separate from repository-level development material.

```text
github-management-skill/
├── skill/                         # Installable Skill package
│   ├── SKILL.md
│   ├── scripts/
│   ├── policies/
│   └── templates/
├── tests/                          # Development/test-only material
├── docs/                           # Development and project documentation
├── README.md                       # Repository overview and user guide
├── AGENTS.md                       # Coding-agent instructions
├── skill-manifest.yaml             # Package contents and version manifest
├── install.sh
└── uninstall.sh
```

This Source Repository has no `LICENSE` file. The default policy is all-rights-reserved unless a license is later selected explicitly.

### `skill/` — installable Skill package

Contains only files needed by the installed Skill at execution time.

- `skill/SKILL.md` is the Skill entrypoint.
- `skill/scripts/` contains supported operational scripts.
- `skill/policies/` contains policies loaded during execution.
- `skill/templates/` contains templates used to create or configure target repositories.
- Do not put experiments, test fixtures, developer notes, or release tooling here.
- The installed Skill must work without access to the Source Repository.

### `tests/` — development-only tests

Contains automated tests, fixtures, and manual test specifications. Nothing under `tests/` is installed as part of the Skill package.

### `docs/` — repository/development documentation

Contains design decisions, architecture notes, packaging/versioning documentation, and implementation notes. These are not Runtime dependencies and are not installed.

### Repository root — project governance

Contains README, AGENTS, Manifest, and installer/uninstaller. These describe, validate, or distribute the Skill; they are not part of the installed Skill payload.

## 2. Skill Dependency Placement Rule

**When adding a new runtime dependency, ensure it is located inside an approved skill directory. If a new skill directory or standalone file is required, update skill-manifest.yaml and the corresponding tests.**

Apply this rule:

1. First check whether the dependency belongs in an already approved directory:
   - scripts → `skill/scripts/`
   - policies → `skill/policies/`
   - templates → `skill/templates/`
2. If it fits, add it there. The directory allowlist automatically includes it, subject to validation.
3. If it genuinely needs a new Skill directory, add it to `package.include_directories`, `validation.required_directories` where appropriate, and the approved Skill roots. Add tests for inclusion and validation.
4. If it is a standalone Skill file, add its exact path to `package.include_files` and `validation.required_files` when mandatory. Add tests.
5. Update `skill/SKILL.md` or the relevant Skill consumer so the dependency is referenced.
6. Verify the installed package contains the dependency and works without the Source Repository.

Do not add new root-level Skill payload files merely for convenience. Prefer the approved directories.

## 3. Approved Skill Directory Governance

Approved Skill directories are automatic inclusion zones, not dumping grounds.

- Only complete, supported Skill files may be placed there.
- Put experiments and proof-of-concepts under `docs/` or dedicated development-only locations, never under `skill/`.
- Do not add arbitrary file types. Unknown types must fail validation until an explicit policy is defined.
- Excluded housekeeping files may be omitted.
- Sensitive or suspicious files must cause validation/installation to fail; never silently hide them through an exclusion rule.
- Symbolic links in the package are rejected.

## 4. Manifest Is the Single Source of Truth

- The installer must derive the package file set from `skill-manifest.yaml`.
- Do not maintain a second hard-coded list of package files in `install.sh`.
- Paths are normalized POSIX paths relative to the Source Repository root.
- Reject absolute paths, `..` traversal, paths escaping the Source Repository, and symlinks.
- Exclusion patterns are for known non-package housekeeping files only.
- Rejection patterns represent unsafe content and must stop packaging.
- Validate required files, directories, dependency references, and file types before copying.
- Preserve relative paths in the installed package.

## 5. Versioning and Release Discipline

`skill.version` in `skill-manifest.yaml` identifies the **installable Skill package version**, not the current state or commit count of the Source Repository.

- Ordinary development edits do not automatically change `skill.version`.
- Update the version when publishing a new Skill package release.
- Use SemVer:
  - PATCH: backward-compatible fixes.
  - MINOR: backward-compatible capabilities or additions.
  - MAJOR: breaking behavior, interfaces, or required configuration.
- `manifest_schema_version` identifies the Manifest format. Change it only when that format changes.
- A source commit may contain unreleased work while the Manifest continues to identify the latest released package version.
- Do not install a draft or incomplete package as though it were a published release.

A release must pass tests and Manifest validation, confirm all dependencies are included, inspect the exact package payload, update `skill.version`, set `release_status: "released"`, and verify the installed package version matches the Manifest.

## 6. Safety and Git Boundaries

- The user creates the GitHub remote and clones the repository manually.
- The Skill does not create GitHub repositories, clone, push, change remote visibility, or manage GitHub accounts/tokens.
- The Skill may install local hooks that scan on commit or push, but it still never executes `git push`.
- Remote verification is read-only (`git remote`, `git ls-remote`).
- Never execute `git push`, including from helper scripts or tests against a real remote.
- Never run destructive Git commands such as `git reset --hard`, `git clean`, `git rebase`, or force-push.
- Preserve user changes.
- Security checks cover working-tree and staged content; history checks follow repository policy.
- After explicit confirmation, local `pre-commit` and `pre-push` hooks may be installed into the target repository `.git/hooks/` directory. Do not commit those hooks.
- Staged and pre-push Gitleaks gates fail closed. History and probe scans report findings without blocking commit by themselves.
- Gitleaks is a user-installed host tool. The Skill may detect that it is missing and report install steps, but it must not install Gitleaks automatically.
- A security approval becomes invalid if staged content changes.
- Commit requires explicit user confirmation after reviewing exact staged changes.
- Do not print detected secret values.

## 7. Engineering Requirements

- Keep scripts small, deterministic, and auditable.
- Quote shell variables; use safe path handling; fail closed on validation errors.
- Do not follow symlinks when collecting package files.
- Add tests with every behavior change.
- Test installers against temporary fixture repositories, never the user's live Harness or SSH configuration.
- Tests must prove that adding a file under an approved Skill directory requires no Manifest edit, while adding a new Skill directory or standalone file requires a Manifest and test update.
- Tests must prove that root-level files, `tests/`, and `docs/` are not installed.
- Tests must prove that no execution path invokes `git push`.
- Do not claim tests passed unless they were actually run.

## 8. Definition of Done

A change is complete only when the correct directory contains each new or modified file, the Manifest remains the sole installer source of truth, package dependencies are complete, security validation passes, relevant tests pass, documentation is accurate, and no automatic push or destructive Git behavior has been introduced.
