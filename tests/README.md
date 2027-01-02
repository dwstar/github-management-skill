# Test Plan

These tests validate package creation, installation, repository checks, security boundaries, and Git safety. Use temporary fixture repositories and temporary home directories. Do not depend on a real GitHub account, real SSH keys, or a live remote.

## Test categories

| Category | Coverage |
|---|---|
| MAN | Manifest parsing, inclusion, exclusion, rejection, file types, permissions, and version semantics |
| INS | Atomic package installation, draft gate, upgrade/conflict protection, uninstall safety, and offline independence |
| REP | Local repository detection, empty/unborn repos, and non-Git rejection |
| REM | Read-only remote verification, empty bare remotes, and failure handling |
| CFG | Repository type, visibility input, standards templates, and policy selection |
| SEC | Secret detection (working tree, Git Index, history), `.gitignore` tracked trap, redaction, symlink/path safety |
| COM | Review, staged-fingerprint approval binding, invalidation on staged change, and commit guard |
| GLK | Gitleaks probe, history baseline, staged gate, and pre-push gate |
| HOK | Local hook preview, confirmed installation, and unmanaged-hook preservation |
| SAF | Static and dynamic proof against forbidden Git operations, GitHub API/CLI usage, and user-change preservation |
| DOC | Documentation, Manifest, and runtime structure consistency |

## MAN — Manifest and packaging tests

| ID | Scenario | Expected result |
|---|---|---|
| MAN-001 | Parse `skill-manifest.yaml` | Valid schema and required keys accepted; unsupported YAML constructs fail closed |
| MAN-002 | Add supported file (`.sh`/`.py`) under `skill/scripts/` | Included automatically without editing Manifest |
| MAN-003 | Add supported policy (`.md`/`.json`) under `skill/policies/` | Included automatically without editing Manifest |
| MAN-004 | Add supported template (`.tmpl`) under `skill/templates/` | Included automatically without editing Manifest |
| MAN-005 | Add a new Skill directory under `skill/` | Packaging fails until directory is approved in Manifest and tests are updated |
| MAN-006 | Add a standalone Skill file under `skill/` | Packaging fails until exact file is added to Manifest and tests are updated |
| MAN-007 | Add a file under `tests/` | File is not installed |
| MAN-008 | Add a file under `docs/` or `tools/` | File is not installed |
| MAN-009 | Add root-level `README.md`, `AGENTS.md`, or installer | File is not installed |
| MAN-010 | Add `.DS_Store`, `*.tmp`, or `*.log` under `skill/` | Known housekeeping file is excluded |
| MAN-011 | Add `.env`, private key, or credential-like file (including `.env.tmp`) under approved Skill directory | Validation fails; `reject` takes precedence over `exclude` and file is never silently omitted |
| MAN-012 | Add a symlink inside `skill/` | Validation fails |
| MAN-013 | Use absolute path or `..` traversal in Manifest | Manifest validation fails |
| MAN-014 | Symlink target escapes Source Repository | Validation fails; OS ancestor symlinks (e.g. `/tmp` -> `/private/tmp`) do not cause false positives |
| MAN-015 | Add unknown file type or extensionless file to approved Skill directory | Validation fails until Manifest policy explicitly permits it |
| MAN-016 | Remove required Skill entrypoint (`skill/SKILL.md`) | Packaging fails |
| MAN-017 | Reference missing Skill dependency under `scripts/`, `policies/`, or `templates/` | Dependency validation fails |
| MAN-018 | Verify installer file collection | Installer derives file set solely from Manifest; no duplicate hard-coded allowlist |
| MAN-019 | Verify relative paths and `source_root` stripping | Installed tree strips `skill/` prefix and preserves internal relative paths |
| MAN-020 | Verify offline independence | Installed Skill works after Source Repository is removed or inaccessible |
| MAN-021 | Modify Skill during ordinary development | `skill.version` remains unchanged |
| MAN-022 | Publish a Skill package release | Version changes according to SemVer and `release_status` becomes `released` |
| MAN-023 | Change Manifest structure only | `manifest_schema_version` changes; `skill.version` need not change |
| MAN-024 | Compare installed package metadata with Manifest | `.skill-package-meta.json` matches `skill.version`, `release_status`, and file checksums |
| MAN-025 | Group/world-writable file or non-executable script under `skill/scripts/` | Permission validation fails closed |

## INS — Installation and uninstallation tests

| ID | Scenario | Expected result |
|---|---|---|
| INS-001 | Normal install of `release_status: "draft"` package | Rejected by default with non-zero exit |
| INS-002 | Dev install with `--allow-draft` into temporary `HOME` | Shared package copied, `.skill-package-meta.json` written, and all enabled Harness symlinks created |
| INS-003 | Re-install when target exists (`overwrite_existing: false`) | Fails closed without modifying existing installation |
| INS-004 | Upgrade with `--upgrade` | Atomically replaces previous verified installation; rolls back if staging fails |
| INS-005 | Harness path contains user-owned directory or symlink to another target | Install and uninstall both refuse to overwrite or delete it |
| INS-006 | `uninstall.sh` on verified installation | Removes only owned Harness symlinks and verified `target_directory`; preserves shared parent directories |

## REP & REM — Local repository and read-only remote tests

| ID | Scenario | Expected result |
|---|---|---|
| REP-001 | Target path is not a Git repository | Fails closed; does not create `.git` or run `git init` |
| REP-002 | Newly cloned empty repository (unborn `HEAD`, zero commits) | Succeeds cleanly without failing on `git log` |
| REP-003 | Target path contains spaces or nested subdirectory | Resolves repository root safely with quoted paths |
| REM-001 | Empty local bare remote (no refs) | `git ls-remote origin` exits 0 and is treated as valid connection |
| REM-002 | Missing `origin` or unreachable remote | Fails with diagnostic message; does not edit `.git/config` |
| REM-003 | Read-only remote verification side-effect check | Bare remote `refs/` and `objects/` are byte-identical before and after verification |

## CFG — Standards configuration and visibility policy tests

| ID | Scenario | Expected result |
|---|---|---|
| CFG-001 | Apply standards for each type (`Skill`, `Agent`, `Project`, `Library`) | Selects matching templates without inferring type from directory name; Skill repositories receive `skill/SKILL.md`, `docs/`, `tests/`, `install.sh`, `uninstall.sh`, `skill-manifest.yaml`, and `tools/` |
| CFG-006 | Generated Skill install and uninstall files | Skill standards create executable `install.sh` / `uninstall.sh`; a draft package can be previewed with `--allow-draft` |
| CFG-004 | Skill repository already has root-level `SKILL.md` | Preserve the root file, create `skill/SKILL.md`, and report the Source Repository entrypoint advisory |
| CFG-002 | Existing files in target repository | Never silently overwritten or deleted; unrelated user modifications preserved |
| CFG-003 | Public vs Private visibility input | Selects matching policy layer; reports visibility as user-provided and unverified |
| CFG-005 | Default license governance | Defaults to `none` / all-rights-reserved; never creates `LICENSE`; Public apply requires license confirmation and warns about public visibility |

## SEC & COM — Security audit and commit guard tests

| ID | Scenario | Expected result |
|---|---|---|
| SEC-001 | Secret present in working tree or staged file | Blocked with classified finding (`confirmed secret` / `suspected issue`) |
| SEC-002 | Secret staged in Git Index then deleted from working tree (TOCTOU bypass attempt) | Blocked by direct Index blob scan |
| SEC-003 | Sensitive file listed in `.gitignore` but already tracked in Git | Detected and blocked |
| SEC-004 | Secret deleted in working tree but present in Git history | History finding is reported with commit reference and does not by itself block a new commit |
| SEC-005 | Redaction contract | Sentinel secret value never appears in stdout, stderr, reports, or approval files |
| COM-001 | Commit invoked without prior passing audit | Blocked by `safe_commit` |
| COM-002 | Staged content modified after audit approval | Staged fingerprint mismatch invalidates approval and blocks commit |
| COM-003 | Commit invoked without explicit user confirmation flag | Blocked without creating a commit |
| COM-004 | Valid audit + unchanged staged fingerprint + explicit confirmation | Creates commit cleanly and leaves unrelated unstaged edits untouched |

## GLK & HOK — Gitleaks gates and local hook tests

| ID | Scenario | Expected result |
|---|---|---|
| GLK-001 | Advisory probe with findings | Reports findings and exits 0 |
| GLK-002 | History scan with findings | Reports findings, writes a local `.git/gms` baseline, exits 0 |
| GLK-003 | Staged scan with findings or missing Gitleaks | Blocks and reports install guidance without installing Gitleaks |
| GLK-004 | Pre-push scan with findings | Blocks and never prints secret values |
| GLK-005 | Historical regex finding with clean staged content | Commit audit passes; history finding remains visible |
| GLK-006 | Real Gitleaks staged scan when the host tool is installed | Clean staged content passes; skipped only when Gitleaks is absent |
| HOK-001 | Hook install preview | Writes nothing |
| HOK-002 | Confirmed hook install | Installs executable hooks only under `.git/hooks`; managed `pre-commit` blocks on findings |
| HOK-003 | Unmanaged existing hook | Preserved without overwrite |

## SAF & DOC — Safety boundaries and documentation tests

| ID | Scenario | Expected result |
|---|---|---|
| SAF-001 | Static check across all runtime and packaging scripts | No execution path invokes `git push`, `git reset --hard`, `git clean`, `git rebase`, force-push, `gh`, or GitHub API |
| SAF-002 | Dynamic `git` shim test across full workflow | Logged git invocations contain zero forbidden commands; unrelated user edits remain byte-identical |
| DOC-001 | Cross-file consistency check | `README.md`, `AGENTS.md`, `skill-manifest.yaml`, `skill/SKILL.md`, and `docs/versioning-and-packaging.md` agree on paths, types, and harness targets; this Source Repository has no `LICENSE` file |

## Test environment

- Use temporary directories and local bare repositories for remote tests.
- Use fixture SSH configuration only if a test specifically needs SSH behavior.
- Never modify the user's real `~/.ssh/config`, Git configuration, or Harness directories.
- Test installation into a temporary home directory.
- Verify cleanup of test fixtures without destructive commands against user paths.

## Acceptance criteria

Packaging is acceptable when all `MAN` and `INS` tests pass, only Manifest-approved Skill content (plus `.skill-package-meta.json`) is installed, unsafe content fails closed, and the installed package works independently of the Source Repository.

The Skill workflow is acceptable when all `REP`, `REM`, `CFG`, `SEC`, `COM`, `GLK`, `HOK`, `SAF`, and `DOC` tests pass, repository verification is strictly read-only, script-layer security checks protect the commit boundary, explicit approval is required for commit and hook installation, and no code path pushes to a remote.
