# Skill Packaging and Versioning

## Repository layout

- `skill/`: installable Skill package payload (`package.source_root`).
- `tools/`: development-time packaging, validation, and installation helpers (never installed).
- `tests/`: development-only tests and fixtures (never installed).
- `docs/`: design decisions, architecture, packaging, and development notes (never installed).
- Repository root: `README.md`, `AGENTS.md`, `skill-manifest.yaml`, `install.sh`, `uninstall.sh`, and `.gitignore` (never installed). This Source Repository has no `LICENSE` file; the default policy is all-rights-reserved.

Only files selected by `skill-manifest.yaml` from `package.source_root` (`skill`) enter the installed package, plus the single builder-generated metadata file declared by `installation.generated_metadata_file`.

## Installed paths and path mapping

`package.source_root` (`skill`) maps to the installed Skill root (`~/.dwstar/skills/github-management-skill`). With `strip_source_root: true` and `preserve_relative_paths: true`, the builder strips the `skill/` prefix while preserving the internal directory hierarchy:

- `skill/SKILL.md` -> `<installed_root>/SKILL.md`
- `skill/scripts/verify_repo.sh` -> `<installed_root>/scripts/verify_repo.sh`
- `skill/policies/rules.json` -> `<installed_root>/policies/rules.json`
- `skill/templates/common/gitignore.tmpl` -> `<installed_root>/templates/common/gitignore.tmpl`

All harness links (Codex, Cursor, Claude) are symlinks pointing to `<installed_root>`. Package payload symlinks are strictly forbidden (`reject_symlinks: true`); only the outer harness links are permitted symlinks.

Path safety validation must check both:

1. Component-wise `lstat` traversal inside `source_root` so no packaged directory or file is a symlink.
2. Canonicalized path containment (canonicalizing both `source_root` and candidate paths) so OS-level ancestor symlinks (such as `/tmp` -> `/private/tmp` on macOS) do not produce false positives while any real escape fails closed.

## Installed package metadata

When building/installing a package, the builder writes `installation.generated_metadata_file` (`.skill-package-meta.json`) into `<installed_root>`. This is the sole generated file permitted alongside Manifest entries under `include_only_manifest_entries: true`.

Expected JSON fields:

```json
{
  "manifest_schema_version": "1.0",
  "skill_name": "github-management-skill",
  "version": "0.1.0",
  "release_status": "draft",
  "entrypoint": "SKILL.md",
  "files": {
    "SKILL.md": "<sha256>"
  }
}
```

The metadata file serves two purposes: verifying version consistency against `skill-manifest.yaml` (`MAN-024`), and verifying directory ownership before `uninstall.sh` removes `<installed_root>`.

## Inclusion, exclusion, rejection, and file-type model

Approved Skill directories (`validation.approved_skill_roots`) are directory-level allowlists. `package.include_directories` must be a subset of `validation.approved_skill_roots`. Adding a supported file under an approved directory requires no Manifest edit; adding a new Skill directory or standalone file requires updating `skill-manifest.yaml` and tests.

Evaluation order for every candidate path under `source_root` (normalized to POSIX paths without trailing slashes):

1. **Path & symlink safety**: reject absolute paths, `..` traversal, paths escaping `source_root`, and any symlink.
2. **Rejection rules (`package.reject`)**: evaluated **before** exclusion rules (`reject_precedence_over_exclude: true`). Any match immediately fails validation; unsafe content is never silently hidden by an exclusion rule (for example, `skill/scripts/.env.tmp` fails validation rather than being excluded as `*.tmp`).
3. **Exclusion rules (`package.exclude`)**: omit benign housekeeping files only.
4. **File type allowlist (`package.allowed_file_extensions`)**: files under each approved directory must match `by_directory[<dir>]`; standalone `include_files` must match `default`. Extensionless files and unlisted extensions fail validation (`reject_unknown_file_types: true`). Templates use `.tmpl` extensions so dotfile targets (such as `.gitignore`) do not require hidden files inside `skill/templates/`.
5. **Permissions (`validation.verify_file_permissions`)**: reject group-writable or world-writable files (`mode & 0022 != 0`); files under `executable_script_directories` (`skill/scripts`) must have the owner execute bit set (`mode & 0100 != 0`).
6. **Relative dependency references (`validation.verify_relative_dependencies`)**: relative paths referencing `dependency_reference_prefixes` (`scripts/`, `policies/`, `templates/`) inside packaged Skill files must resolve to files present in the packaged file set.

## Installer and uninstaller contract

- **Zero external runtime dependencies**: packaging, validation, and installation helpers use Python 3 standard library only, invoked through thin `install.sh` and `uninstall.sh` wrappers. `skill-manifest.yaml` uses a strict YAML subset parsed fail-closed.
- **Draft gate**: normal installation rejects `release_status: "draft"` (`reject_draft_by_default: true`). Development/test installation requires an explicit `--allow-draft` flag.
- **Atomic staging**: build and validate into a temporary staging directory before placing into `target_directory` so partial installs never leave a broken Skill directory.
- **Overwrite and upgrade**: when `target_directory` already exists, default mode fails closed (`overwrite_existing: false`). Explicit `--upgrade` replaces an existing verified installation atomically and rolls back on failure.
- **Harness ownership checks**: never overwrite a user-owned regular directory/file or a symlink pointing elsewhere; `uninstall.sh` only removes harness symlinks whose resolved target matches `target_directory` and only removes `target_directory` when `.skill-package-meta.json` confirms ownership.
- **Test isolation**: installer and uninstaller honor overridden `HOME` / explicit target home options so automated tests never touch the user's real Harness or SSH configuration.

## Version model

- `manifest_schema_version`: version of the Manifest format. Change only when the Manifest schema format changes after publication.
- `skill.version`: version of the installable Skill package (SemVer).
- Source Repository commits: development history, which may contain unreleased changes.

Do not bump `skill.version` for every development commit. Bump it only when publishing a tested Skill package release, setting `release_status: "released"` as part of the release checklist.
