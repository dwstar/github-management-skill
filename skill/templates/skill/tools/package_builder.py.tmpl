"""Manifest validator and deterministic Skill package builder.

Single source of truth: all packaged files, path mappings, exclusion/rejection
policies, file-type allowlists, permission checks, dependency checks, and
generated metadata derive strictly from skill-manifest.yaml.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import stat
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from typing import Any

from manifest_parser import ManifestParseError, load_manifest_file


class PackageValidationError(ValueError):
    """Raised when manifest validation or package collection fails closed."""


_SEMVER_RE = re.compile(
    r"^(0|[1-9]\d*)\.(0|[1-9]\d*)\.(0|[1-9]\d*)"
    r"(?:-[0-9A-Za-z-]+(?:\.[0-9A-Za-z-]+)*)?"
    r"(?:\+[0-9A-Za-z-]+(?:\.[0-9A-Za-z-]+)*)?$"
)
_SCHEMA_VER_RE = re.compile(r"^(0|[1-9]\d*)\.(0|[1-9]\d*)$")
_VALID_RELEASE_STATUSES = {"draft", "released"}


@dataclass(frozen=True)
class PackagedFile:
    source_rel_path: str
    package_rel_path: str
    source_abs_path: Path
    mode: int


@dataclass(frozen=True)
class PackagePlan:
    manifest: dict[str, Any]
    repo_root: Path
    source_root_rel: str
    files: tuple[PackagedFile, ...]
    excluded_files: tuple[str, ...]
    metadata_filename: str


def normalize_repo_rel_path(raw_path: str, field_name: str) -> str:
    """Validate and normalize a repository-relative POSIX path."""
    if not isinstance(raw_path, str) or not raw_path.strip():
        raise PackageValidationError(f"{field_name}: path must be a non-empty string")
    if "\\" in raw_path:
        raise PackageValidationError(
            f"{field_name}: backslashes are not permitted in POSIX path {raw_path!r}"
        )
    if raw_path.startswith("/") or raw_path.startswith("~"):
        raise PackageValidationError(
            f"{field_name}: absolute or home-relative path not allowed: {raw_path!r}"
        )
    if "\x00" in raw_path:
        raise PackageValidationError(f"{field_name}: NUL byte not allowed in path")

    parts = [p for p in raw_path.split("/") if p != ""]
    if not parts:
        raise PackageValidationError(f"{field_name}: path resolves to empty: {raw_path!r}")
    for part in parts:
        if part in (".", ".."):
            raise PackageValidationError(
                f"{field_name}: path traversal component {part!r} not allowed in {raw_path!r}"
            )
    return "/".join(parts)


def match_posix_glob(path: str, pattern: str) -> bool:
    """Deterministic POSIX path glob matcher supporting '**', '*', and '?'."""
    norm_path = path.strip("/")
    norm_pat = pattern.strip("/")

    regex_parts: list[str] = ["^"]
    i = 0
    n = len(norm_pat)
    while i < n:
        if norm_pat.startswith("**/", i):
            regex_parts.append("(?:.*/)?")
            i += 3
        elif norm_pat.startswith("/**", i):
            regex_parts.append("(?:/.*)?")
            i += 3
        elif norm_pat.startswith("**", i):
            regex_parts.append(".*")
            i += 2
        elif norm_pat[i] == "*":
            regex_parts.append("[^/]*")
            i += 1
        elif norm_pat[i] == "?":
            regex_parts.append("[^/]")
            i += 1
        else:
            regex_parts.append(re.escape(norm_pat[i]))
            i += 1
    regex_parts.append("$")
    return re.match("".join(regex_parts), norm_path) is not None


def _require_dict(parent: dict[str, Any], key: str, ctx: str) -> dict[str, Any]:
    val = parent.get(key)
    if not isinstance(val, dict):
        raise PackageValidationError(f"{ctx}.{key}: must be a mapping")
    return val


def _require_str(parent: dict[str, Any], key: str, ctx: str) -> str:
    val = parent.get(key)
    if not isinstance(val, str) or not val.strip():
        raise PackageValidationError(f"{ctx}.{key}: must be a non-empty string")
    return val


def _require_bool(parent: dict[str, Any], key: str, ctx: str) -> bool:
    val = parent.get(key)
    if not isinstance(val, bool):
        raise PackageValidationError(f"{ctx}.{key}: must be a boolean")
    return val


def _require_str_list(parent: dict[str, Any], key: str, ctx: str) -> list[str]:
    val = parent.get(key)
    if not isinstance(val, list) or not all(isinstance(x, str) and x.strip() for x in val):
        raise PackageValidationError(f"{ctx}.{key}: must be a list of non-empty strings")
    return val


def validate_manifest_schema(manifest: dict[str, Any]) -> dict[str, Any]:
    """Validate manifest schema structure and return normalized copy."""
    schema_ver = _require_str(manifest, "manifest_schema_version", "manifest")
    if not _SCHEMA_VER_RE.match(schema_ver):
        raise PackageValidationError(
            f"manifest_schema_version must match MAJOR.MINOR, got {schema_ver!r}"
        )

    skill = _require_dict(manifest, "skill", "manifest")
    skill_name = _require_str(skill, "name", "skill")
    version = _require_str(skill, "version", "skill")
    if not _SEMVER_RE.match(version):
        raise PackageValidationError(f"skill.version must be valid SemVer, got {version!r}")
    release_status = _require_str(skill, "release_status", "skill")
    if release_status not in _VALID_RELEASE_STATUSES:
        raise PackageValidationError(
            f"skill.release_status must be one of {sorted(_VALID_RELEASE_STATUSES)}, got {release_status!r}"
        )
    entrypoint = normalize_repo_rel_path(_require_str(skill, "entrypoint", "skill"), "skill.entrypoint")

    pkg = _require_dict(manifest, "package", "manifest")
    source_root = normalize_repo_rel_path(
        _require_str(pkg, "source_root", "package"), "package.source_root"
    )
    strip_source_root = _require_bool(pkg, "strip_source_root", "package")
    preserve_rel = _require_bool(pkg, "preserve_relative_paths", "package")
    target_directory = _require_str(pkg, "target_directory", "package")
    if ".." in Path(target_directory).parts:
        raise PackageValidationError("package.target_directory must not contain '..'")

    include_dirs = [
        normalize_repo_rel_path(p, "package.include_directories")
        for p in _require_str_list(pkg, "include_directories", "package")
    ]
    include_files = [
        normalize_repo_rel_path(p, "package.include_files", )
        for p in _require_str_list(pkg, "include_files", "package")
    ]
    reject_precedence = _require_bool(pkg, "reject_precedence_over_exclude", "package")
    if not reject_precedence:
        raise PackageValidationError("package.reject_precedence_over_exclude must be true")
    exclude_patterns = _require_str_list(pkg, "exclude", "package")
    reject_patterns = _require_str_list(pkg, "reject", "package")
    for pat in exclude_patterns + reject_patterns:
        if pat.startswith("/") or ".." in pat.split("/") or "\\" in pat:
            raise PackageValidationError(f"Unsafe pattern in manifest: {pat!r}")

    reject_symlinks = _require_bool(pkg, "reject_symlinks", "package")
    reject_outside = _require_bool(pkg, "reject_paths_outside_source", "package")
    reject_unknown_types = _require_bool(pkg, "reject_unknown_file_types", "package")
    fail_on_missing = _require_bool(pkg, "fail_on_missing_files", "package")
    if not (reject_symlinks and reject_outside and reject_unknown_types and fail_on_missing):
        raise PackageValidationError(
            "Security flags reject_symlinks, reject_paths_outside_source, "
            "reject_unknown_file_types, and fail_on_missing_files must all be true"
        )

    allowed_exts = _require_dict(pkg, "allowed_file_extensions", "package")
    default_exts = _require_str_list(allowed_exts, "default", "package.allowed_file_extensions")
    by_dir_raw = _require_dict(allowed_exts, "by_directory", "package.allowed_file_extensions")
    by_dir_exts: dict[str, list[str]] = {}
    for d_key, ext_list in by_dir_raw.items():
        norm_d = normalize_repo_rel_path(d_key, "package.allowed_file_extensions.by_directory")
        if not isinstance(ext_list, list) or not all(
            isinstance(e, str) and e.startswith(".") and len(e) > 1 for e in ext_list
        ):
            raise PackageValidationError(
                f"package.allowed_file_extensions.by_directory.{d_key}: extensions must start with '.'"
            )
        by_dir_exts[norm_d] = list(ext_list)
    for ext in default_exts:
        if not ext.startswith(".") or len(ext) <= 1:
            raise PackageValidationError(
                f"package.allowed_file_extensions.default: invalid extension {ext!r}"
            )

    inst = _require_dict(manifest, "installation", "manifest")
    method = _require_str(inst, "method", "installation")
    if method != "copy":
        raise PackageValidationError(f"installation.method must be 'copy', got {method!r}")
    include_only = _require_bool(inst, "include_only_manifest_entries", "installation")
    metadata_file = _require_str(inst, "generated_metadata_file", "installation")
    if "/" in metadata_file or "\\" in metadata_file or metadata_file in (".", ".."):
        raise PackageValidationError(
            f"installation.generated_metadata_file must be a plain filename, got {metadata_file!r}"
        )
    overwrite_existing = _require_bool(inst, "overwrite_existing", "installation")
    reject_draft = _require_bool(inst, "reject_draft_by_default", "installation")
    validate_entrypoint = _require_bool(inst, "validate_entrypoint", "installation")
    validate_deps = _require_bool(inst, "validate_skill_dependencies", "installation")
    source_is_installed = _require_bool(inst, "source_repository_is_installed_package", "installation")
    if source_is_installed:
        raise PackageValidationError("installation.source_repository_is_installed_package must be false")

    harnesses_raw = _require_dict(manifest, "harnesses", "manifest")
    harnesses: dict[str, dict[str, Any]] = {}
    for h_name, h_cfg in harnesses_raw.items():
        if not isinstance(h_cfg, dict):
            raise PackageValidationError(f"harnesses.{h_name}: must be a mapping")
        enabled = _require_bool(h_cfg, "enabled", f"harnesses.{h_name}")
        link_name = _require_str(h_cfg, "link_name", f"harnesses.{h_name}")
        target = _require_str(h_cfg, "target", f"harnesses.{h_name}")
        if ".." in Path(target).parts:
            raise PackageValidationError(f"harnesses.{h_name}.target must not contain '..'")
        if PurePosixPath(target).name != link_name:
            raise PackageValidationError(
                f"harnesses.{h_name}: target basename {PurePosixPath(target).name!r} "
                f"must match link_name {link_name!r}"
            )
        harnesses[h_name] = {"enabled": enabled, "link_name": link_name, "target": target}

    val = _require_dict(manifest, "validation", "manifest")
    required_files = [
        normalize_repo_rel_path(p, "validation.required_files")
        for p in _require_str_list(val, "required_files", "validation")
    ]
    required_dirs = [
        normalize_repo_rel_path(p, "validation.required_directories")
        for p in _require_str_list(val, "required_directories", "validation")
    ]
    approved_roots = [
        normalize_repo_rel_path(p, "validation.approved_skill_roots")
        for p in _require_str_list(val, "approved_skill_roots", "validation")
    ]
    _require_bool(val, "reject_absolute_paths", "validation")
    _require_bool(val, "reject_parent_traversal", "validation")
    verify_rel_deps = _require_bool(val, "verify_relative_dependencies", "validation")
    dep_prefixes = _require_str_list(val, "dependency_reference_prefixes", "validation")
    verify_perms = _require_bool(val, "verify_file_permissions", "validation")
    forbid_gw = _require_bool(val, "forbid_group_or_world_writable", "validation")
    exec_script_dirs = [
        normalize_repo_rel_path(p, "validation.executable_script_directories")
        for p in _require_str_list(val, "executable_script_directories", "validation")
    ]
    _require_bool(val, "verify_manifest_is_installer_source_of_truth", "validation")

    # Cross-field consistency checks
    src_prefix = f"{source_root}/"
    for p in [entrypoint, *include_files, *include_dirs, *required_files, *required_dirs, *approved_roots]:
        if p != source_root and not p.startswith(src_prefix):
            raise PackageValidationError(
                f"Path {p!r} must reside under package.source_root ({source_root!r})"
            )

    if entrypoint not in include_files:
        raise PackageValidationError(
            f"skill.entrypoint ({entrypoint!r}) must be listed in package.include_files"
        )
    if entrypoint not in required_files:
        raise PackageValidationError(
            f"skill.entrypoint ({entrypoint!r}) must be listed in validation.required_files"
        )

    approved_set = set(approved_roots)
    for d in include_dirs:
        if d not in approved_set:
            raise PackageValidationError(
                f"package.include_directories entry {d!r} is not in validation.approved_skill_roots"
            )
        if d not in by_dir_exts:
            raise PackageValidationError(
                f"Approved directory {d!r} is missing from package.allowed_file_extensions.by_directory"
            )

    return {
        "manifest_schema_version": schema_ver,
        "skill": {
            "name": skill_name,
            "version": version,
            "release_status": release_status,
            "entrypoint": entrypoint,
        },
        "package": {
            "source_root": source_root,
            "strip_source_root": strip_source_root,
            "preserve_relative_paths": preserve_rel,
            "target_directory": target_directory,
            "include_directories": include_dirs,
            "include_files": include_files,
            "reject_precedence_over_exclude": reject_precedence,
            "exclude": exclude_patterns,
            "reject": reject_patterns,
            "reject_symlinks": reject_symlinks,
            "reject_paths_outside_source": reject_outside,
            "reject_unknown_file_types": reject_unknown_types,
            "fail_on_missing_files": fail_on_missing,
            "allowed_file_extensions": {
                "default": default_exts,
                "by_directory": by_dir_exts,
            },
        },
        "installation": {
            "method": method,
            "include_only_manifest_entries": include_only,
            "generated_metadata_file": metadata_file,
            "overwrite_existing": overwrite_existing,
            "reject_draft_by_default": reject_draft,
            "validate_entrypoint": validate_entrypoint,
            "validate_skill_dependencies": validate_deps,
            "source_repository_is_installed_package": source_is_installed,
        },
        "harnesses": harnesses,
        "validation": {
            "required_files": required_files,
            "required_directories": required_dirs,
            "approved_skill_roots": approved_roots,
            "reject_absolute_paths": True,
            "reject_parent_traversal": True,
            "verify_relative_dependencies": verify_rel_deps,
            "dependency_reference_prefixes": dep_prefixes,
            "verify_file_permissions": verify_perms,
            "forbid_group_or_world_writable": forbid_gw,
            "executable_script_directories": exec_script_dirs,
            "verify_manifest_is_installer_source_of_truth": True,
        },
    }


def _check_no_symlink_components(repo_root: Path, rel_path: str) -> Path:
    """Verify no component under repo_root along rel_path is a symlink."""
    cur = repo_root
    for part in rel_path.split("/"):
        cur = cur / part
        if not os.path.lexists(cur):
            return cur
        st = os.lstat(cur)
        if stat.S_ISLNK(st.st_mode):
            raise PackageValidationError(f"Symlink rejected in Skill source tree: {rel_path}")
    return cur


def _assert_contained(base_real: Path, candidate: Path, label: str) -> None:
    """Ensure canonicalized candidate stays strictly within canonicalized base_real."""
    cand_real = Path(os.path.realpath(candidate))
    try:
        cand_real.relative_to(base_real)
    except ValueError as exc:
        raise PackageValidationError(
            f"Path escapes source repository ({label}): {candidate}"
        ) from exc


def _to_package_rel_path(source_rel: str, source_root: str, strip_source_root: bool) -> str:
    if not strip_source_root:
        return source_rel
    prefix = f"{source_root}/"
    if not source_rel.startswith(prefix):
        raise PackageValidationError(
            f"Source file {source_rel!r} is outside source_root {source_root!r}"
        )
    return source_rel[len(prefix) :]


def _matches_any(path: str, patterns: list[str]) -> str | None:
    for pat in patterns:
        if match_posix_glob(path, pat):
            return pat
    return None


def _validate_dependencies(
    packaged_files: list[PackagedFile],
    dep_prefixes: list[str],
) -> None:
    """Check relative Skill dependency references inside packaged text files."""
    packaged_set = {pf.package_rel_path for pf in packaged_files}
    if not dep_prefixes:
        return

    escaped_prefixes = "|".join(re.escape(p) for p in dep_prefixes)
    # Match concrete relative file paths like scripts/verify_repo.sh or policies/rules.json.
    # Ignore directory-only mentions ending with '/' or placeholder templates like templates/<type>/...
    ref_re = re.compile(
        rf"(?<![A-Za-z0-9_./-])((?:{escaped_prefixes})[A-Za-z0-9._/-]+)"
    )

    for pf in packaged_files:
        try:
            content = pf.source_abs_path.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError):
            continue

        for match in ref_re.finditer(content):
            raw_ref = match.group(1).rstrip(".,:;`'\")")
            if not raw_ref or raw_ref.endswith("/"):
                continue
            if any(ch in raw_ref for ch in ("<", ">", "*", "{", "}", "$")):
                continue
            parts = raw_ref.split("/")
            if ".." in parts or "." in parts:
                raise PackageValidationError(
                    f"Unsafe relative dependency reference {raw_ref!r} in {pf.source_rel_path}"
                )
            # Only enforce file-like references (containing a filename with an extension)
            # so prose directory mentions without trailing slash are not false positives.
            if "." not in PurePosixPath(raw_ref).name:
                continue
            if raw_ref not in packaged_set:
                raise PackageValidationError(
                    f"Missing Skill dependency {raw_ref!r} referenced in {pf.source_rel_path}"
                )


def collect_and_validate_package(
    repo_root: Path,
    manifest_path: Path | None = None,
) -> PackagePlan:
    """Validate manifest and collect all approved Skill package files."""
    repo_root = Path(repo_root)
    if not repo_root.exists() or not repo_root.is_dir():
        raise PackageValidationError(f"Source repository directory does not exist: {repo_root}")

    m_path = manifest_path if manifest_path is not None else (repo_root / "skill-manifest.yaml")
    try:
        raw_manifest = load_manifest_file(m_path)
    except ManifestParseError as exc:
        raise PackageValidationError(str(exc)) from exc

    manifest = validate_manifest_schema(raw_manifest)
    pkg = manifest["package"]
    val = manifest["validation"]
    inst = manifest["installation"]

    source_root_rel: str = pkg["source_root"]
    repo_real = Path(os.path.realpath(repo_root))
    source_root_abs = _check_no_symlink_components(repo_root, source_root_rel)
    if not source_root_abs.exists() or not source_root_abs.is_dir():
        raise PackageValidationError(
            f"Required package.source_root directory missing: {source_root_rel}"
        )
    _assert_contained(repo_real, source_root_abs, source_root_rel)
    source_real = Path(os.path.realpath(source_root_abs))

    # Verify required directories exist and are real directories
    for req_dir in val["required_directories"]:
        d_abs = _check_no_symlink_components(repo_root, req_dir)
        if not d_abs.exists() or not d_abs.is_dir():
            raise PackageValidationError(f"Required Skill directory missing: {req_dir}")
        _assert_contained(source_real, d_abs, req_dir)

    # Verify required files exist and are regular files
    for req_file in val["required_files"]:
        f_abs = _check_no_symlink_components(repo_root, req_file)
        if not f_abs.exists() or not f_abs.is_file():
            raise PackageValidationError(f"Required Skill file missing: {req_file}")
        _assert_contained(source_real, f_abs, req_file)

    include_files_set = set(pkg["include_files"])
    include_dirs: list[str] = pkg["include_directories"]
    reject_patterns: list[str] = pkg["reject"]
    exclude_patterns: list[str] = pkg["exclude"]
    default_exts = set(pkg["allowed_file_extensions"]["default"])
    by_dir_exts: dict[str, set[str]] = {
        k: set(v) for k, v in pkg["allowed_file_extensions"]["by_directory"].items()
    }
    exec_script_dirs = set(val["executable_script_directories"])

    packaged: list[PackagedFile] = []
    excluded: list[str] = []

    def _find_owning_approved_dir(rel_path: str) -> str | None:
        matches = [d for d in include_dirs if rel_path.startswith(f"{d}/")]
        if not matches:
            return None
        return max(matches, key=len)

    # Walk the entire source_root tree without following symlinks so unapproved
    # directories/files, symlinks, and rejected files can never hide silently.
    def _walk(cur_dir: Path, cur_rel: str) -> None:
        try:
            entries = sorted(os.scandir(cur_dir), key=lambda e: e.name)
        except OSError as exc:
            raise PackageValidationError(f"Failed to scan {cur_rel}: {exc}") from exc

        for entry in entries:
            entry_rel = f"{cur_rel}/{entry.name}"
            entry_path = Path(entry.path)
            st = os.lstat(entry_path)

            # 1. Symlink & path safety check FIRST
            if stat.S_ISLNK(st.st_mode):
                raise PackageValidationError(
                    f"Symbolic link rejected inside package source_root: {entry_rel}"
                )
            _assert_contained(source_real, entry_path, entry_rel)

            # 2. Reject patterns BEFORE exclude patterns (reject_precedence_over_exclude)
            rej_hit = _matches_any(entry_rel, reject_patterns)
            if rej_hit is not None:
                raise PackageValidationError(
                    f"Rejected unsafe path {entry_rel!r} (matched reject rule {rej_hit!r})"
                )

            if stat.S_ISDIR(st.st_mode):
                # Check if directory itself is an excluded housekeeping directory (e.g. __pycache__)
                if _matches_any(f"{entry_rel}/placeholder", exclude_patterns) is not None and entry.name == "__pycache__":
                    # Still scan inside for symlinks or rejected files before excluding!
                    _scan_excluded_dir_for_unsafe(entry_path, entry_rel)
                    excluded.append(entry_rel)
                    continue

                is_approved_or_parent = (
                    entry_rel in include_dirs
                    or _find_owning_approved_dir(entry_rel) is not None
                    or any(d.startswith(f"{entry_rel}/") for d in include_dirs)
                    or any(f.startswith(f"{entry_rel}/") for f in include_files_set)
                )
                if not is_approved_or_parent:
                    raise PackageValidationError(
                        f"Unapproved directory under {source_root_rel}: {entry_rel!r}. "
                        "Approve it in skill-manifest.yaml and add tests before packaging."
                    )
                _walk(entry_path, entry_rel)
                continue

            if not stat.S_ISREG(st.st_mode):
                raise PackageValidationError(
                    f"Unsupported non-regular file inside package source_root: {entry_rel}"
                )

            # 3. Exclusion rules (only for benign housekeeping files)
            if _matches_any(entry_rel, exclude_patterns) is not None:
                excluded.append(entry_rel)
                continue

            # 4. Membership check (either explicit include_file or inside approved include_dir)
            owning_dir = _find_owning_approved_dir(entry_rel)
            if entry_rel in include_files_set:
                allowed_ext_set = default_exts
            elif owning_dir is not None:
                allowed_ext_set = by_dir_exts[owning_dir]
            else:
                raise PackageValidationError(
                    f"Unapproved standalone file under {source_root_rel}: {entry_rel!r}. "
                    "Place it in an approved directory or declare it in skill-manifest.yaml."
                )

            # 5. File type allowlist check
            suffix = PurePosixPath(entry.name).suffix
            if not suffix or suffix not in allowed_ext_set:
                raise PackageValidationError(
                    f"Unknown or disallowed file type for {entry_rel!r} "
                    f"(extension {suffix!r}, allowed: {sorted(allowed_ext_set)})"
                )

            # 6. File permissions check
            mode = stat.S_IMODE(st.st_mode)
            if val["verify_file_permissions"]:
                if val["forbid_group_or_world_writable"] and (mode & 0o022) != 0:
                    raise PackageValidationError(
                        f"Unsafe file permissions {oct(mode)} on {entry_rel!r}: "
                        "group/world write bits are forbidden"
                    )
                if owning_dir in exec_script_dirs and (mode & 0o100) == 0:
                    raise PackageValidationError(
                        f"Script file {entry_rel!r} under {owning_dir!r} must be owner-executable"
                    )

            pkg_rel = _to_package_rel_path(
                entry_rel, source_root_rel, pkg["strip_source_root"]
            )
            packaged.append(
                PackagedFile(
                    source_rel_path=entry_rel,
                    package_rel_path=pkg_rel,
                    source_abs_path=entry_path,
                    mode=mode,
                )
            )

    def _scan_excluded_dir_for_unsafe(dir_path: Path, dir_rel: str) -> None:
        for child in sorted(os.scandir(dir_path), key=lambda e: e.name):
            child_rel = f"{dir_rel}/{child.name}"
            child_path = Path(child.path)
            st = os.lstat(child_path)
            if stat.S_ISLNK(st.st_mode):
                raise PackageValidationError(
                    f"Symbolic link rejected inside excluded directory: {child_rel}"
                )
            rej_hit = _matches_any(child_rel, reject_patterns)
            if rej_hit is not None:
                raise PackageValidationError(
                    f"Rejected unsafe path {child_rel!r} inside excluded directory "
                    f"(matched reject rule {rej_hit!r})"
                )
            if stat.S_ISDIR(st.st_mode):
                _scan_excluded_dir_for_unsafe(child_path, child_rel)

    _walk(source_root_abs, source_root_rel)

    # Confirm all explicit include_files were actually collected
    collected_sources = {pf.source_rel_path for pf in packaged}
    for req in pkg["include_files"]:
        if req not in collected_sources:
            raise PackageValidationError(f"Declared include_file missing from package: {req}")

    # Confirm relative dependencies
    if val["verify_relative_dependencies"] and inst["validate_skill_dependencies"]:
        _validate_dependencies(packaged, val["dependency_reference_prefixes"])

    packaged.sort(key=lambda pf: pf.package_rel_path)
    return PackagePlan(
        manifest=manifest,
        repo_root=repo_root,
        source_root_rel=source_root_rel,
        files=tuple(packaged),
        excluded_files=tuple(sorted(excluded)),
        metadata_filename=inst["generated_metadata_file"],
    )


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def build_package_to_directory(plan: PackagePlan, dest_dir: Path) -> dict[str, Any]:
    """Copy validated package payload into dest_dir and write deterministic metadata."""
    dest_dir.mkdir(parents=True, exist_ok=False)
    file_hashes: dict[str, str] = {}

    for pf in plan.files:
        target = dest_dir / pf.package_rel_path
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(pf.source_abs_path, target)
        # Preserve safe mode bits without group/world write
        safe_mode = pf.mode & ~0o022
        os.chmod(target, safe_mode)
        file_hashes[pf.package_rel_path] = sha256_file(target)

    entrypoint_pkg_rel = _to_package_rel_path(
        plan.manifest["skill"]["entrypoint"],
        plan.source_root_rel,
        plan.manifest["package"]["strip_source_root"],
    )
    if entrypoint_pkg_rel not in file_hashes:
        raise PackageValidationError(
            f"Packaged entrypoint missing after copy: {entrypoint_pkg_rel}"
        )

    metadata = {
        "manifest_schema_version": plan.manifest["manifest_schema_version"],
        "skill_name": plan.manifest["skill"]["name"],
        "version": plan.manifest["skill"]["version"],
        "release_status": plan.manifest["skill"]["release_status"],
        "entrypoint": entrypoint_pkg_rel,
        "files": dict(sorted(file_hashes.items())),
    }

    meta_path = dest_dir / plan.metadata_filename
    meta_path.write_text(json.dumps(metadata, indent=2, sort_keys=False) + "\n", encoding="utf-8")
    os.chmod(meta_path, 0o644)
    return metadata


def verify_installed_directory(
    installed_dir: Path,
    expected_manifest: dict[str, Any] | None = None,
    metadata_filename: str = ".skill-package-meta.json",
) -> dict[str, Any]:
    """Verify an installed Skill directory offline (and optionally against a manifest)."""
    if not os.path.lexists(installed_dir):
        raise PackageValidationError(f"Installed directory does not exist: {installed_dir}")
    if stat.S_ISLNK(os.lstat(installed_dir).st_mode):
        raise PackageValidationError(f"Installed directory must not be a symlink: {installed_dir}")
    if not installed_dir.is_dir():
        raise PackageValidationError(f"Installed path is not a directory: {installed_dir}")

    meta_path = installed_dir / metadata_filename
    if not os.path.lexists(meta_path) or stat.S_ISLNK(os.lstat(meta_path).st_mode) or not meta_path.is_file():
        raise PackageValidationError(f"Missing or invalid package metadata file: {meta_path}")

    try:
        metadata = json.loads(meta_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise PackageValidationError(f"Corrupt package metadata {meta_path}: {exc}") from exc

    required_keys = {
        "manifest_schema_version",
        "skill_name",
        "version",
        "release_status",
        "entrypoint",
        "files",
    }
    if not isinstance(metadata, dict) or not required_keys.issubset(metadata.keys()):
        raise PackageValidationError("Package metadata is missing required fields")

    files_map = metadata["files"]
    if not isinstance(files_map, dict) or not files_map:
        raise PackageValidationError("Package metadata 'files' map must be non-empty")

    # Walk installed directory: reject symlinks and unexpected files
    actual_files: set[str] = set()
    for root, dirs, files in os.walk(installed_dir, followlinks=False):
        root_path = Path(root)
        for d in dirs:
            d_path = root_path / d
            if stat.S_ISLNK(os.lstat(d_path).st_mode):
                raise PackageValidationError(f"Symlink directory found in installed package: {d_path}")
        for f in files:
            f_path = root_path / f
            if stat.S_ISLNK(os.lstat(f_path).st_mode):
                raise PackageValidationError(f"Symlink file found in installed package: {f_path}")
            rel = f_path.relative_to(installed_dir).as_posix()
            if rel == metadata_filename:
                continue
            actual_files.add(rel)

    expected_files = set(files_map.keys())
    if actual_files != expected_files:
        extra = sorted(actual_files - expected_files)
        missing = sorted(expected_files - actual_files)
        raise PackageValidationError(
            f"Installed files mismatch metadata (extra={extra}, missing={missing})"
        )

    for rel, expected_hash in files_map.items():
        actual_hash = sha256_file(installed_dir / rel)
        if actual_hash != expected_hash:
            raise PackageValidationError(
                f"Checksum mismatch for installed file {rel!r}"
            )

    entrypoint_path = installed_dir / metadata["entrypoint"]
    if not entrypoint_path.is_file():
        raise PackageValidationError(f"Installed entrypoint missing: {entrypoint_path}")

    if expected_manifest is not None:
        if metadata["skill_name"] != expected_manifest["skill"]["name"]:
            raise PackageValidationError("Installed skill_name does not match manifest")
        if metadata["version"] != expected_manifest["skill"]["version"]:
            raise PackageValidationError(
                f"Installed version {metadata['version']!r} does not match "
                f"manifest version {expected_manifest['skill']['version']!r}"
            )
        if metadata["release_status"] != expected_manifest["skill"]["release_status"]:
            raise PackageValidationError("Installed release_status does not match manifest")
        if metadata["manifest_schema_version"] != expected_manifest["manifest_schema_version"]:
            raise PackageValidationError("Installed manifest_schema_version does not match manifest")

    return metadata
