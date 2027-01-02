"""Strict, zero-dependency parser for the restricted YAML subset used by skill-manifest.yaml.

Supported constructs:
- Comments starting with '#' (outside quoted strings) and blank lines
- Nested mappings with consistent space indentation
- Block sequences of scalar items ('- value')
- Double-quoted strings, single-quoted strings, simple unquoted strings, and booleans (true/false)

Unsupported or ambiguous YAML features (tabs, anchors/aliases, merge keys,
flow collections, multiline scalars, duplicate keys, null/empty scalars) fail closed.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any


class ManifestParseError(ValueError):
    """Raised when a manifest file violates the supported YAML subset."""


@dataclass(frozen=True)
class _Line:
    number: int
    indent: int
    content: str


def _strip_comment(raw: str, line_no: int) -> str:
    in_single = False
    in_double = False
    escaped = False
    out: list[str] = []

    for ch in raw:
        if escaped:
            out.append(ch)
            escaped = False
            continue
        if in_double and ch == "\\":
            out.append(ch)
            escaped = True
            continue
        if ch == "'" and not in_double:
            in_single = not in_single
            out.append(ch)
            continue
        if ch == '"' and not in_single:
            in_double = not in_double
            out.append(ch)
            continue
        if ch == "#" and not in_single and not in_double:
            break
        out.append(ch)

    if in_single or in_double or escaped:
        raise ManifestParseError(f"Line {line_no}: unterminated quoted string")

    return "".join(out).rstrip()


def _parse_scalar(raw: str, line_no: int) -> Any:
    value = raw.strip()
    if not value:
        raise ManifestParseError(f"Line {line_no}: empty scalar value is not allowed")

    if value.startswith(("&", "*", "!", "|", ">", "{", "[", "}", "]")):
        raise ManifestParseError(
            f"Line {line_no}: unsupported YAML construct in value: {value!r}"
        )

    if value.startswith('"'):
        if len(value) < 2 or not value.endswith('"'):
            raise ManifestParseError(f"Line {line_no}: malformed double-quoted string")
        inner = value[1:-1]
        chars: list[str] = []
        i = 0
        while i < len(inner):
            ch = inner[i]
            if ch == "\\":
                if i + 1 >= len(inner):
                    raise ManifestParseError(f"Line {line_no}: dangling escape sequence")
                nxt = inner[i + 1]
                escape_map = {'"': '"', "\\": "\\", "n": "\n", "t": "\t", "/": "/"}
                if nxt not in escape_map:
                    raise ManifestParseError(
                        f"Line {line_no}: unsupported escape sequence '\\{nxt}'"
                    )
                chars.append(escape_map[nxt])
                i += 2
            elif ch == '"':
                raise ManifestParseError(
                    f"Line {line_no}: unescaped quote inside double-quoted string"
                )
            else:
                chars.append(ch)
                i += 1
        return "".join(chars)

    if value.startswith("'"):
        if len(value) < 2 or not value.endswith("'"):
            raise ManifestParseError(f"Line {line_no}: malformed single-quoted string")
        inner = value[1:-1]
        if "'" in inner.replace("''", ""):
            raise ManifestParseError(
                f"Line {line_no}: unescaped quote inside single-quoted string"
            )
        return inner.replace("''", "'")

    if value == "true":
        return True
    if value == "false":
        return False
    if value in ("null", "Null", "NULL", "~"):
        raise ManifestParseError(f"Line {line_no}: null values are not supported")

    if any(tok in value for tok in (": ", " :", "\t")):
        raise ManifestParseError(
            f"Line {line_no}: ambiguous unquoted scalar; quote the value explicitly"
        )

    return value


def _split_key_value(content: str, line_no: int) -> tuple[str, str]:
    in_single = False
    in_double = False
    escaped = False
    colon_idx = -1

    for idx, ch in enumerate(content):
        if escaped:
            escaped = False
            continue
        if in_double and ch == "\\":
            escaped = True
            continue
        if ch == "'" and not in_double:
            in_single = not in_single
            continue
        if ch == '"' and not in_single:
            in_double = not in_double
            continue
        if ch == ":" and not in_single and not in_double:
            if idx + 1 == len(content) or content[idx + 1] == " ":
                colon_idx = idx
                break

    if colon_idx == -1:
        raise ManifestParseError(f"Line {line_no}: expected 'key: value' mapping entry")

    raw_key = content[:colon_idx].strip()
    if not raw_key:
        raise ManifestParseError(f"Line {line_no}: empty mapping key")
    if raw_key == "<<":
        raise ManifestParseError(f"Line {line_no}: YAML merge keys ('<<') are not supported")
    if raw_key.startswith(('"', "'")):
        key = _parse_scalar(raw_key, line_no)
        if not isinstance(key, str) or not key:
            raise ManifestParseError(f"Line {line_no}: mapping key must be a non-empty string")
    else:
        if any(ch in raw_key for ch in (" ", "\t", "&", "*", "{", "}", "[", "]")):
            raise ManifestParseError(f"Line {line_no}: invalid mapping key {raw_key!r}")
        key = raw_key

    raw_val = content[colon_idx + 1 :].strip()
    return key, raw_val


def _tokenize(text: str) -> list[_Line]:
    lines: list[_Line] = []
    for idx, raw_line in enumerate(text.splitlines(), start=1):
        if "\t" in raw_line:
            raise ManifestParseError(f"Line {idx}: tab characters are not allowed")
        stripped_comment = _strip_comment(raw_line, idx)
        if not stripped_comment.strip():
            continue
        indent = len(stripped_comment) - len(stripped_comment.lstrip(" "))
        content = stripped_comment[indent:]
        if content in ("---", "..."):
            raise ManifestParseError(
                f"Line {idx}: multi-document YAML markers are not supported"
            )
        lines.append(_Line(number=idx, indent=indent, content=content))
    return lines


def _parse_block(lines: list[_Line], start: int, expected_indent: int) -> tuple[Any, int]:
    if start >= len(lines):
        raise ManifestParseError("Unexpected end of manifest")

    first = lines[start]
    if first.indent != expected_indent:
        raise ManifestParseError(
            f"Line {first.number}: unexpected indentation {first.indent} (expected {expected_indent})"
        )

    if first.content.startswith("- ") or first.content == "-":
        items: list[Any] = []
        idx = start
        while idx < len(lines) and lines[idx].indent == expected_indent:
            line = lines[idx]
            if not (line.content.startswith("- ") or line.content == "-"):
                raise ManifestParseError(
                    f"Line {line.number}: cannot mix sequence and mapping at same indentation"
                )
            item_raw = line.content[1:].strip()
            if not item_raw:
                raise ManifestParseError(
                    f"Line {line.number}: nested block items inside sequences are not supported"
                )
            items.append(_parse_scalar(item_raw, line.number))
            idx += 1
        if idx < len(lines) and lines[idx].indent > expected_indent:
            raise ManifestParseError(
                f"Line {lines[idx].number}: unexpected indentation after sequence item"
            )
        return items, idx

    mapping: dict[str, Any] = {}
    idx = start
    while idx < len(lines) and lines[idx].indent == expected_indent:
        line = lines[idx]
        if line.content.startswith("- ") or line.content == "-":
            raise ManifestParseError(
                f"Line {line.number}: unexpected sequence item inside mapping"
            )
        key, raw_val = _split_key_value(line.content, line.number)
        if key in mapping:
            raise ManifestParseError(f"Line {line.number}: duplicate key {key!r}")

        if raw_val:
            mapping[key] = _parse_scalar(raw_val, line.number)
            idx += 1
        else:
            if idx + 1 >= len(lines) or lines[idx + 1].indent <= expected_indent:
                raise ManifestParseError(
                    f"Line {line.number}: key {key!r} has no value or nested block"
                )
            child_indent = lines[idx + 1].indent
            child_val, idx = _parse_block(lines, idx + 1, child_indent)
            mapping[key] = child_val

    if idx < len(lines) and lines[idx].indent > expected_indent:
        raise ManifestParseError(
            f"Line {lines[idx].number}: unexpected indentation {lines[idx].indent}"
        )

    return mapping, idx


def parse_manifest_text(text: str) -> dict[str, Any]:
    """Parse manifest YAML text into a nested dictionary."""
    lines = _tokenize(text)
    if not lines:
        raise ManifestParseError("Manifest file is empty")
    if lines[0].indent != 0:
        raise ManifestParseError(f"Line {lines[0].number}: top-level entries must not be indented")
    result, next_idx = _parse_block(lines, 0, 0)
    if next_idx != len(lines):
        raise ManifestParseError(
            f"Line {lines[next_idx].number}: trailing content could not be parsed"
        )
    if not isinstance(result, dict):
        raise ManifestParseError("Top-level manifest structure must be a mapping")
    return result


def load_manifest_file(path: Path) -> dict[str, Any]:
    """Load and parse a manifest file from disk without following symlinks."""
    if not path.exists():
        raise ManifestParseError(f"Manifest file not found: {path}")
    if path.is_symlink():
        raise ManifestParseError(f"Manifest file must not be a symlink: {path}")
    if not path.is_file():
        raise ManifestParseError(f"Manifest path is not a regular file: {path}")
    try:
        text = path.read_text(encoding="utf-8")
    except OSError as exc:
        raise ManifestParseError(f"Failed to read manifest {path}: {exc}") from exc
    return parse_manifest_text(text)
