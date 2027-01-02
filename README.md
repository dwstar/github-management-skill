# GitHub Management Skill

A local-first Skill for standardizing and securing an existing Git repository across Codex, Cursor, and Claude. It supports repository types such as Skill, Agent, Project, and Library—treating Repository Type and Visibility as separate user-provided inputs rather than inferring them from the repository name—while keeping GitHub account ownership and remote operations under the user's control.

## Repository structure

```text
github-management-skill/
├── skill/                          # Installable Skill package
│   ├── SKILL.md
│   ├── scripts/
│   ├── policies/
│   └── templates/
├── tools/                          # Development/install-time builder and validator
├── tests/                          # Development/test-only material
├── docs/                           # Development and project documentation
├── README.md
├── AGENTS.md
├── skill-manifest.yaml
├── install.sh
└── uninstall.sh
```

The `skill/` directory is the package payload. `tools/`, `tests/`, `docs/`, and repository-root governance files are not installed.

This repository has no `LICENSE` file. The default policy is all-rights-reserved.

The installed Skill root corresponds to `skill/`: `skill/SKILL.md` is the sole runtime entrypoint and behavior specification, with supporting directories alongside it. See [packaging and versioning](docs/versioning-and-packaging.md) for path mapping and version metadata.

## Workflow overview

When invoked against an existing local clone, the Skill follows a strict local-first sequence (defined in full in `skill/SKILL.md`):

1. Verify the local Git repository and read-only remote connectivity.
2. Ask the user for Repository Type (`Skill`, `Agent`, `Project`, or `Library`), intended Visibility (`Public` or `Private`), and License (`none`, `MIT`, `Apache-2.0`, or `proprietary`). The default license is `none` / all-rights-reserved. Public repositories may remain without a license after confirmation and a visibility warning.
3. Propose and apply repository standards without overwriting or deleting existing content silently. Skill repositories receive a Source Repository layout with `skill/SKILL.md`, `docs/`, `tests/`, `skill-manifest.yaml`, `install.sh`, `uninstall.sh`, and `tools/`. Standards never create a `LICENSE` file.
4. Optionally run an advisory Gitleaks probe, baseline historical findings, and install local `pre-commit` / `pre-push` hooks after explicit confirmation.
5. Run security checks across working-tree files, staged changes, and relevant Git history. Staged Gitleaks findings block commit; history findings are reported and baselined.
6. Present the exact staged diff and audit summary for review, commit only after explicit confirmation, and leave `git push` to the user. When installed, the local `pre-push` hook is the publication gate.

## Prerequisites

The Skill itself does not install host tools. Before using the Gitleaks gates, install [Gitleaks](https://github.com/gitleaks/gitleaks) on the local machine and confirm it is on `PATH`.

macOS with Homebrew:

```bash
brew install gitleaks
gitleaks version
```

Linux or other platforms: install a Gitleaks release from the upstream project, then confirm:

```bash
command -v gitleaks
gitleaks version
```

If Gitleaks is installed outside `PATH`, point the Skill at the binary:

```bash
export GMS_GITLEAKS_BIN="/absolute/path/to/gitleaks"
```

The Skill detects a missing scanner and reports the install steps. It does not run `brew install` or download Gitleaks automatically. Staged and `pre-push` gates fail closed until Gitleaks is available.

## GitHub and Git boundaries

The user manually creates the GitHub repository, configures SSH, and clones the repository. The Skill may verify the local repository and read-only remote connectivity. The user manually pushes changes.

The Skill does not use the GitHub API or GitHub CLI (`gh`). It never creates or clones GitHub repositories, pushes to remotes, changes Public/Private visibility, manages GitHub accounts/tokens/SSH configuration, or performs destructive Git operations.

Remote verification may use `git remote -v`, `git remote get-url origin`, and `git ls-remote origin`. An empty remote with no refs is not by itself a connection failure.

| Responsibility | Owner |
|---|---|
| Create GitHub repository | User |
| Clone repository | User |
| Configure SSH and manage GitHub accounts | User |
| Install Gitleaks on the local machine | User |
| Verify local repository and read-only remote connectivity | Skill |
| Select license | User, default none / all-rights-reserved |
| Apply repository standards (non-destructively) | Skill |
| Install local `.git/hooks` after confirmation | Skill |
| Audit working tree, staged changes, and relevant history | Skill |
| Review proposed changes | Skill |
| Create Git commit | Skill (with explicit approval) |
| Push to remote | User, locally gated by `pre-push` when installed |

## Package inclusion rule

The installer reads `skill-manifest.yaml` as its single source of truth.

- Approved directories (`skill/scripts/`, `skill/policies/`, and `skill/templates/`) are included automatically after validation.
- `skill/SKILL.md` is explicitly listed as the package entrypoint.
- A new file inside an approved directory normally does not require a Manifest edit.
- A new Skill directory or standalone Skill file requires a Manifest update and corresponding tests.
- Experiments and test fixtures belong outside `skill/`.
- Unsafe files, symlinks, path traversal, and unknown file types fail validation.
- Only known housekeeping files are excluded.

See `AGENTS.md` for the maintenance rule and validation requirements.

## Versioning

`skill.version` is the version of the installable Skill package. It does not track every Source Repository edit.

The version changes only when a tested package release is published, following SemVer. `manifest_schema_version` is separate and changes only when the Manifest format changes. Development commits may contain unreleased changes while the package version remains unchanged.

Any package marked `draft` is rejected by `install.sh` by default unless `--allow-draft` is passed explicitly for development or testing.

## Installation model

The package is copied to:

```text
~/.dwstar/skills/github-management-skill/
```

Harness-specific skill directories point to this one shared installation, for example:

- Codex: `~/.agents/skills/github-management-skill`
- Cursor: `~/.cursor/skills/github-management-skill`
- Claude: `~/.claude/skills/github-management-skill`

The Source Repository is the development source, not the installed package. The installed Skill must work if the Source Repository is unavailable.

Common commands:

```bash
./install.sh --dry-run    # Preview validated payload and harness links
./install.sh              # Install released package atomically
./install.sh --upgrade    # Atomically upgrade a verified installation
./uninstall.sh            # Safely remove verified package and owned links
./tests/run_all.sh        # Run full isolated test suite
```

## Current status

Package version `0.1.0` is marked `released` in `skill-manifest.yaml`. The manifest validator, atomic installer/uninstaller, read-only repository and remote verifiers, repository type templates, layered security policies, deterministic security audit engine, Gitleaks gates, local hook installer, and staged-fingerprint commit guard are implemented and covered by automated tests. Runtime Gitleaks is an external host tool; staged and pre-push gates fail closed when it is missing.
