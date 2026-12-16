"""Static validation and upstream probing helpers for this Scoop bucket.

Usage:
    python scoop_manifest.py validate [PATH ...] [--strict] [--json]
    python scoop_manifest.py probe github OWNER/REPO [--tag TAG] [--json]
    python scoop_manifest.py probe url URL [URL ...] [--json]

The tool uses only the Python standard library. It never executes downloaded
artifacts; `probe url` downloads to a temporary directory, hashes the file and
inspects archive contents where possible.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile
import urllib.error
import urllib.parse
import urllib.request
import zipfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Iterable, Iterator

SKILL_DIR = Path(__file__).resolve().parent.parent
SCHEMA_PATH = SKILL_DIR / "assets" / "schema.json"
USER_AGENT = "scoop-bucket-skill/1.0 (+https://github.com/ScoopInstaller/Scoop)"

TOP_LEVEL_FIELD_ORDER = [
    "##",
    "$schema",
    "version",
    "description",
    "homepage",
    "license",
    "notes",
    "depends",
    "suggest",
    "architecture",
    "url",
    "hash",
    "extract_dir",
    "extract_to",
    "pre_install",
    "installer",
    "innosetup",
    "post_install",
    "env_add_path",
    "env_set",
    "bin",
    "shortcuts",
    "psmodule",
    "persist",
    "pre_uninstall",
    "uninstaller",
    "post_uninstall",
    "checkver",
    "autoupdate",
]

SINGLE_STRING_FIELDS = {
    "url",
    "hash",
    "bin",
    "extract_dir",
    "extract_to",
    "env_add_path",
    "depends",
    "notes",
    "pre_install",
    "post_install",
    "pre_uninstall",
    "post_uninstall",
    "persist",
}

SCRIPT_FIELDS = {"pre_install", "post_install", "pre_uninstall", "post_uninstall"}
MAX_PRINTED_ENTRIES = 25


class DuplicateKeyError(ValueError):
    """Raised when a JSON object declares the same key more than once."""


@dataclass(frozen=True)
class Finding:
    severity: str
    code: str
    message: str

    def to_dict(self) -> dict[str, str]:
        return {"severity": self.severity, "code": self.code, "message": self.message}


@dataclass
class ValidationResult:
    path: Path
    errors: list[Finding] = field(default_factory=list)
    warnings: list[Finding] = field(default_factory=list)

    def error(self, code: str, message: str) -> None:
        self.errors.append(Finding("error", code, message))

    def warn(self, code: str, message: str) -> None:
        self.warnings.append(Finding("warning", code, message))

    @property
    def findings(self) -> list[Finding]:
        return self.errors + self.warnings

    def to_dict(self, root: Path | None = None) -> dict[str, Any]:
        display_path = str(self.path)
        if root is not None:
            try:
                display_path = self.path.relative_to(root).as_posix()
            except ValueError:
                pass
        return {
            "path": display_path,
            "errors": [f.to_dict() for f in self.errors],
            "warnings": [f.to_dict() for f in self.warnings],
        }


class ProbeError(RuntimeError):
    """Raised when an upstream probe cannot complete."""


def find_repo_root(start: Path | None = None) -> Path:
    """Find the enclosing git repository, falling back to this skill's repo."""

    current = (start or Path.cwd()).resolve()
    for candidate in (current, *current.parents):
        if (candidate / ".git").exists():
            return candidate
    return Path(__file__).resolve().parents[4]


def _json_equal(left: Any, right: Any) -> bool:
    if isinstance(left, bool) or isinstance(right, bool):
        return type(left) is type(right) and left == right
    if isinstance(left, (int, float)) and isinstance(right, (int, float)):
        return left == right
    if isinstance(left, list) and isinstance(right, list):
        return len(left) == len(right) and all(_json_equal(a, b) for a, b in zip(left, right))
    if isinstance(left, dict) and isinstance(right, dict):
        return left.keys() == right.keys() and all(_json_equal(left[k], right[k]) for k in left)
    return type(left) is type(right) and left == right


def _is_type(value: Any, expected: str) -> bool:
    if expected == "object":
        return isinstance(value, dict)
    if expected == "array":
        return isinstance(value, list)
    if expected == "string":
        return isinstance(value, str)
    if expected == "boolean":
        return isinstance(value, bool)
    if expected == "null":
        return value is None
    if expected == "integer":
        return isinstance(value, int) and not isinstance(value, bool)
    if expected == "number":
        return isinstance(value, (int, float)) and not isinstance(value, bool)
    return True


def _valid_uri(value: str) -> bool:
    if any(ch.isspace() for ch in value):
        return False
    parsed = urllib.parse.urlsplit(value)
    if not re.match(r"^[A-Za-z][A-Za-z0-9+.-]*$", parsed.scheme):
        return False
    if parsed.scheme.lower() in {"http", "https", "ftp"} and not parsed.netloc:
        return False
    return True


class SchemaValidator:
    """Small JSON Schema draft-07 validator covering the keywords in Scoop's schema."""

    def __init__(self, schema: dict[str, Any]):
        self.schema = schema

    def _resolve_ref(self, ref: str) -> Any:
        if not ref.startswith("#/"):
            raise ValueError(f"unsupported schema reference: {ref}")
        node: Any = self.schema
        for raw_part in ref[2:].split("/"):
            part = raw_part.replace("~1", "/").replace("~0", "~")
            node = node[part]
        return node

    def validate(self, instance: Any) -> list[str]:
        return list(self.iter_errors(instance, self.schema, "$"))

    def iter_errors(self, instance: Any, schema: Any, path: str) -> Iterator[str]:
        if schema is True or schema == {}:
            return
        if schema is False:
            yield f"{path}: no value is allowed here"
            return
        if not isinstance(schema, dict):
            return

        if "$ref" in schema:
            yield from self.iter_errors(instance, self._resolve_ref(schema["$ref"]), path)
            return

        if "type" in schema:
            allowed = schema["type"] if isinstance(schema["type"], list) else [schema["type"]]
            if not any(_is_type(instance, item) for item in allowed):
                expected = " or ".join(allowed)
                yield f"{path}: expected {expected}, got {type(instance).__name__}"
                return

        if "const" in schema and not _json_equal(instance, schema["const"]):
            yield f"{path}: must equal {schema['const']!r}"

        if "enum" in schema and not any(_json_equal(instance, item) for item in schema["enum"]):
            allowed_values = ", ".join(repr(item) for item in schema["enum"])
            yield f"{path}: must be one of [{allowed_values}]"

        if isinstance(instance, str):
            if "pattern" in schema and re.search(schema["pattern"], instance) is None:
                yield f"{path}: does not match pattern {schema['pattern']!r}"
            if "format" in schema and schema["format"] == "uri" and not _valid_uri(instance):
                yield f"{path}: is not a valid URI"
            if "minLength" in schema and len(instance) < schema["minLength"]:
                yield f"{path}: is shorter than {schema['minLength']} characters"
            if "maxLength" in schema and len(instance) > schema["maxLength"]:
                yield f"{path}: is longer than {schema['maxLength']} characters"

        if isinstance(instance, (int, float)) and not isinstance(instance, bool):
            if "minimum" in schema and instance < schema["minimum"]:
                yield f"{path}: must be >= {schema['minimum']}"
            if "maximum" in schema and instance > schema["maximum"]:
                yield f"{path}: must be <= {schema['maximum']}"

        if isinstance(instance, list):
            if "minItems" in schema and len(instance) < schema["minItems"]:
                yield f"{path}: must contain at least {schema['minItems']} item(s)"
            if "maxItems" in schema and len(instance) > schema["maxItems"]:
                yield f"{path}: must contain at most {schema['maxItems']} item(s)"
            if schema.get("uniqueItems"):
                seen: list[Any] = []
                for item in instance:
                    if any(_json_equal(item, other) for other in seen):
                        yield f"{path}: items must be unique"
                        break
                    seen.append(item)
            items_schema = schema.get("items")
            if isinstance(items_schema, dict):
                for index, item in enumerate(instance):
                    yield from self.iter_errors(item, items_schema, f"{path}[{index}]")

        if isinstance(instance, dict):
            properties = schema.get("properties", {})
            patterns = schema.get("patternProperties", {})

            for required_key in schema.get("required", []):
                if required_key not in instance:
                    yield f"{path}: missing required property '{required_key}'"

            for key, value in instance.items():
                if re.match(r"^[A-Za-z_][A-Za-z0-9_]*$", key):
                    child_path = f"{path}.{key}"
                else:
                    child_path = f"{path}[{json.dumps(key)}]"
                matched = False
                if key in properties:
                    matched = True
                    yield from self.iter_errors(value, properties[key], child_path)
                for pattern, sub_schema in patterns.items():
                    if re.search(pattern, key):
                        matched = True
                        yield from self.iter_errors(value, sub_schema, child_path)
                if not matched:
                    additional = schema.get("additionalProperties", True)
                    if additional is False:
                        yield f"{path}: additional property '{key}' is not allowed"
                    elif isinstance(additional, dict):
                        yield from self.iter_errors(value, additional, child_path)

        if "allOf" in schema:
            for sub_schema in schema["allOf"]:
                yield from self.iter_errors(instance, sub_schema, path)

        if "anyOf" in schema:
            branch_errors = [list(self.iter_errors(instance, sub, path)) for sub in schema["anyOf"]]
            if not any(not errors for errors in branch_errors):
                closest = min(branch_errors, key=len)
                detail = f" ({closest[0]})" if closest else ""
                yield f"{path}: value does not match any allowed form{detail}"

        if "oneOf" in schema:
            branch_errors = [list(self.iter_errors(instance, sub, path)) for sub in schema["oneOf"]]
            matches = [errors for errors in branch_errors if not errors]
            if len(matches) == 0:
                closest = min(branch_errors, key=len)
                detail = f" ({closest[0]})" if closest else ""
                yield f"{path}: value does not match any allowed form{detail}"
            elif len(matches) > 1:
                yield f"{path}: value matches more than one allowed form"

        if "not" in schema:
            if not list(self.iter_errors(instance, schema["not"], path)):
                yield f"{path}: matches a disallowed schema"

        if "if" in schema:
            if_valid = not list(self.iter_errors(instance, schema["if"], path))
            if if_valid and "then" in schema:
                yield from self.iter_errors(instance, schema["then"], path)
            elif not if_valid and "else" in schema:
                yield from self.iter_errors(instance, schema["else"], path)


def load_schema_validator() -> SchemaValidator:
    schema = json.loads(SCHEMA_PATH.read_text(encoding="utf-8"))
    return SchemaValidator(schema)


def _no_duplicate_pairs(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise DuplicateKeyError(f"duplicate JSON key: {key!r}")
        result[key] = value
    return result


def _check_text_format(raw: bytes, text: str, result: ValidationResult) -> None:
    if raw.startswith(b"\xef\xbb\xbf"):
        result.error("FMT002", "file starts with a UTF-8 BOM; save it as UTF-8 without BOM")

    if raw and not raw.endswith(b"\n"):
        result.error("FMT003", "file does not end with a newline")

    without_crlf = raw.replace(b"\r\n", b"")
    if b"\n" in without_crlf or b"\r" in without_crlf:
        result.error("FMT001", "file must use CRLF line endings throughout")

    trailing_lines: list[int] = []
    tab_lines: list[int] = []
    for line_number, line in enumerate(text.splitlines(), start=1):
        if line != line.rstrip(" \t"):
            trailing_lines.append(line_number)
        leading = re.match(r"^[ \t]+", line)
        if leading and "\t" in leading.group(0):
            tab_lines.append(line_number)

    if trailing_lines:
        shown = ", ".join(str(num) for num in trailing_lines[:5])
        suffix = "..." if len(trailing_lines) > 5 else ""
        result.error("FMT004", f"lines contain trailing whitespace: {shown}{suffix}")
    if tab_lines:
        shown = ", ".join(str(num) for num in tab_lines[:5])
        suffix = "..." if len(tab_lines) > 5 else ""
        result.error("FMT006", f"leading indentation contains tabs: {shown}{suffix}")


def _check_canonical_format(text: str, obj: Any, result: ValidationResult) -> None:
    canonical = json.dumps(obj, indent=4, ensure_ascii=False) + "\n"
    normalized = text.replace("\r\n", "\n")
    if normalized != canonical:
        result.warn(
            "FMT005",
            "JSON is not in canonical 4-space pretty format; align indentation, spacing and key layout "
            "(for example with bin/formatjson.ps1 on Windows)",
        )


def _check_field_order(obj: dict[str, Any], result: ValidationResult) -> None:
    present = [key for key in obj if key in TOP_LEVEL_FIELD_ORDER]
    expected = sorted(present, key=TOP_LEVEL_FIELD_ORDER.index)
    if present != expected:
        result.warn(
            "STYLE001",
            "top-level fields are not in the recommended order; expected: " + ", ".join(expected),
        )


def _check_single_element_arrays(container: dict[str, Any], context: str, result: ValidationResult) -> None:
    for key in sorted(SINGLE_STRING_FIELDS.intersection(container)):
        value = container[key]
        if isinstance(value, list) and len(value) == 1 and isinstance(value[0], str):
            result.warn(
                "STYLE002",
                f"{context}.{key} is a one-element array; write the string directly "
                "(unless an array structure is required, such as a single bin alias)",
            )


def _check_script_arrays(container: dict[str, Any], context: str, result: ValidationResult) -> None:
    for key in ("script", "args"):
        value = container.get(key)
        if isinstance(value, list) and len(value) == 1 and isinstance(value[0], str):
            result.warn("STYLE002", f"{context}.{key} is a one-element array; write the string directly")


def _as_string_list(value: Any) -> list[str]:
    if isinstance(value, str):
        return [value]
    if isinstance(value, list):
        return [item for item in value if isinstance(item, str)]
    return []


def _check_hashes(obj: dict[str, Any], result: ValidationResult) -> None:
    if obj.get("version") == "nightly":
        return

    top_url = obj.get("url")
    top_hash = obj.get("hash")

    if top_url is not None:
        url_count = len(_as_string_list(top_url))
        if top_hash is None:
            result.warn("HASH001", "manifest has url but no hash")
        elif isinstance(top_hash, (str, list)):
            hash_count = len(_as_string_list(top_hash))
            if hash_count != url_count:
                result.error(
                    "HASH002",
                    f"top-level url has {url_count} entr{'y' if url_count == 1 else 'ies'} "
                    f"but hash has {hash_count}",
                )

    architecture = obj.get("architecture")
    if not isinstance(architecture, dict):
        return

    for arch_name in ("64bit", "32bit", "arm64"):
        arch = architecture.get(arch_name)
        if not isinstance(arch, dict) or "url" not in arch:
            continue
        url_count = len(_as_string_list(arch["url"]))
        if "hash" in arch:
            hash_count = len(_as_string_list(arch["hash"]))
            if hash_count != url_count:
                result.error(
                    "HASH002",
                    f"architecture.{arch_name}.url has {url_count} entr{'y' if url_count == 1 else 'ies'} "
                    f"but its hash has {hash_count}",
                )
        elif isinstance(top_hash, (str, list)):
            hash_count = len(_as_string_list(top_hash))
            if hash_count != url_count:
                result.error(
                    "HASH002",
                    f"architecture.{arch_name} falls back to the top-level hash with {hash_count} "
                    f"entr{'y' if hash_count == 1 else 'ies'} for {url_count} URL(s)",
                )
        else:
            result.warn("HASH001", f"architecture.{arch_name}.url has no hash")


def _check_autoupdate(obj: dict[str, Any], result: ValidationResult) -> None:
    if obj.get("version") == "nightly":
        return
    missing = [key for key in ("checkver", "autoupdate") if key not in obj]
    if missing:
        result.warn(
            "AUTO001",
            f"missing {', '.join(missing)}; add automatic update support when upstream exposes a "
            "reliable version source (document the exception in '##' if it does not)",
        )


def lint_manifest(path: Path, schema_validator: SchemaValidator | None = None) -> ValidationResult:
    """Validate one manifest against the schema, repo format and policy rules."""

    result = ValidationResult(path=path)
    raw = path.read_bytes()
    try:
        text = raw.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        result.error("JSON001", f"file is not valid UTF-8: {exc}")
        return result

    _check_text_format(raw, text, result)

    try:
        obj = json.loads(text, object_pairs_hook=_no_duplicate_pairs)
    except DuplicateKeyError as exc:
        result.error("JSON002", str(exc))
        return result
    except json.JSONDecodeError as exc:
        result.error("JSON001", f"invalid JSON at line {exc.lineno}, column {exc.colno}: {exc.msg}")
        return result

    if not isinstance(obj, dict):
        result.error("SCHEMA001", "$: manifest root must be a JSON object")
        return result

    _check_canonical_format(text, obj, result)

    validator = schema_validator or load_schema_validator()
    for message in validator.validate(obj):
        result.error("SCHEMA001", message)

    _check_field_order(obj, result)

    description = obj.get("description")
    if not isinstance(description, str) or not description.strip():
        result.error("META001", "missing or empty description (required by this bucket and modern CI)")

    if "_comment" in obj:
        result.warn("STYLE003", "'_comment' is deprecated; use '##' for manifest comments")

    _check_hashes(obj, result)
    _check_autoupdate(obj, result)

    _check_single_element_arrays(obj, "$", result)
    for arch_name in ("64bit", "32bit", "arm64"):
        architecture = obj.get("architecture")
        if isinstance(architecture, dict) and isinstance(architecture.get(arch_name), dict):
            _check_single_element_arrays(
                architecture[arch_name], f"$.architecture.{arch_name}", result
            )
    installer = obj.get("installer")
    if isinstance(installer, dict):
        _check_script_arrays(installer, "$.installer", result)
    uninstaller = obj.get("uninstaller")
    if isinstance(uninstaller, dict):
        _check_script_arrays(uninstaller, "$.uninstaller", result)

    autoupdate = obj.get("autoupdate")
    if isinstance(autoupdate, dict):
        _check_single_element_arrays(autoupdate, "$.autoupdate", result)
        auto_arch = autoupdate.get("architecture")
        if isinstance(auto_arch, dict):
            for arch_name in ("64bit", "32bit", "arm64"):
                if isinstance(auto_arch.get(arch_name), dict):
                    _check_single_element_arrays(
                        auto_arch[arch_name], f"$.autoupdate.architecture.{arch_name}", result
                    )

    return result


def resolve_manifest_paths(raw_paths: Iterable[str]) -> tuple[list[Path], Path]:
    root = find_repo_root()
    paths: list[Path] = []
    for raw_path in raw_paths:
        candidate = Path(raw_path)
        if not candidate.is_absolute():
            candidate = (Path.cwd() / candidate).resolve()
        if candidate.is_dir():
            paths.extend(sorted(candidate.rglob("*.json")))
        elif candidate.is_file():
            paths.append(candidate)
        else:
            raise FileNotFoundError(f"path does not exist: {raw_path}")

    if not raw_paths:
        default_dir = root / "bucket"
        if not default_dir.is_dir():
            raise FileNotFoundError(f"default bucket directory does not exist: {default_dir}")
        paths = sorted(default_dir.rglob("*.json"))

    # Keep order stable and remove duplicates.
    unique: list[Path] = []
    seen: set[Path] = set()
    for path in paths:
        resolved = path.resolve()
        if resolved not in seen:
            seen.add(resolved)
            unique.append(resolved)
    return unique, root


def run_validate(paths: list[str], strict: bool, as_json: bool) -> int:
    try:
        manifest_paths, root = resolve_manifest_paths(paths)
    except FileNotFoundError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2

    validator = load_schema_validator()
    results = [lint_manifest(path, validator) for path in manifest_paths]
    error_count = sum(len(result.errors) for result in results)
    warning_count = sum(len(result.warnings) for result in results)

    if as_json:
        payload = {
            "files": [result.to_dict(root) for result in results],
            "summary": {
                "files": len(results),
                "errors": error_count,
                "warnings": warning_count,
                "strict": strict,
            },
        }
        print(json.dumps(payload, indent=2, ensure_ascii=False))
    else:
        for result in results:
            rel = result.path.relative_to(root).as_posix() if result.path.is_relative_to(root) else str(result.path)
            if not result.findings:
                print(f"OK    {rel}")
                continue
            print(rel)
            for finding in result.errors:
                print(f"  ERROR {finding.code:<8} {finding.message}")
            for finding in result.warnings:
                print(f"  WARN  {finding.code:<8} {finding.message}")
        print(
            f"\nSummary: {len(results)} file(s), {error_count} error(s), "
            f"{warning_count} warning(s)"
            + (" [strict]" if strict else "")
        )

    if error_count > 0 or (strict and warning_count > 0):
        return 1
    return 0


# ---------------------------------------------------------------------------
# GitHub release probing
# ---------------------------------------------------------------------------


def _http_request(url: str, headers: dict[str, str] | None = None, timeout: int = 60):
    request_headers = {"User-Agent": USER_AGENT}
    if headers:
        request_headers.update(headers)
    request = urllib.request.Request(url, headers=request_headers)
    return urllib.request.urlopen(request, timeout=timeout)


def _github_get_json(url: str, token: str | None = None) -> Any:
    headers = {
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
    }
    if token:
        headers["Authorization"] = f"Bearer {token}"
    try:
        with _http_request(url, headers=headers, timeout=30) as response:
            return json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        detail = ""
        try:
            body = exc.read().decode("utf-8", errors="replace")
            parsed = json.loads(body)
            detail = parsed.get("message", "")
        except Exception:
            detail = ""
        hint = ""
        if exc.code == 403 and "rate limit" in detail.lower():
            hint = " (set GITHUB_TOKEN to raise the GitHub API rate limit)"
        suffix = f": {detail}" if detail else ""
        raise ProbeError(f"GitHub API returned HTTP {exc.code}{suffix}{hint}") from exc
    except urllib.error.URLError as exc:
        raise ProbeError(f"could not reach GitHub API: {exc.reason}") from exc


def normalize_github_repo(value: str) -> str:
    text = value.strip()
    if re.match(r"^https?://", text, flags=re.IGNORECASE):
        parsed = urllib.parse.urlsplit(text)
        if parsed.netloc.lower() not in {"github.com", "www.github.com"}:
            raise ProbeError("expected a github.com repository URL or OWNER/REPO")
        parts = [part for part in parsed.path.split("/") if part]
        if len(parts) < 2:
            raise ProbeError("could not read OWNER/REPO from the GitHub URL")
        text = f"{parts[0]}/{parts[1]}"
    text = text.strip().strip("/")
    if text.endswith(".git"):
        text = text[:-4]
    if not re.match(r"^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+$", text):
        raise ProbeError(f"invalid repository name {value!r}; expected OWNER/REPO")
    return text


def probe_github(repo_input: str, tag: str | None, include_prerelease: bool) -> dict[str, Any]:
    repo = normalize_github_repo(repo_input)
    token = os.environ.get("GITHUB_TOKEN") or None
    base = f"https://api.github.com/repos/{repo}"

    metadata: dict[str, Any] = {}
    metadata_error = None
    try:
        metadata = _github_get_json(base, token)
    except ProbeError as exc:
        metadata_error = str(exc)

    if tag:
        release = _github_get_json(f"{base}/releases/tags/{urllib.parse.quote(tag, safe='')}", token)
    else:
        releases = _github_get_json(f"{base}/releases?per_page=30", token)
        if not isinstance(releases, list):
            raise ProbeError("GitHub API returned an unexpected releases payload")
        candidates = [item for item in releases if isinstance(item, dict) and not item.get("draft")]
        if not include_prerelease:
            candidates = [item for item in candidates if not item.get("prerelease")]
        if not candidates:
            raise ProbeError(f"no matching release found for {repo}; try --include-prerelease or --tag")
        release = candidates[0]

    tag_name = str(release.get("tag_name") or "")
    suggested_version = re.sub(r"^[vV](?=\d)", "", tag_name)
    assets = []
    for asset in release.get("assets") or []:
        if not isinstance(asset, dict):
            continue
        digest = asset.get("digest")
        assets.append(
            {
                "name": asset.get("name"),
                "size": asset.get("size"),
                "content_type": asset.get("content_type"),
                "sha256": digest[7:] if isinstance(digest, str) and digest.startswith("sha256:") else None,
                "digest": digest,
                "url": asset.get("browser_download_url"),
                "download_count": asset.get("download_count"),
            }
        )

    license_info = metadata.get("license") if isinstance(metadata.get("license"), dict) else {}
    result = {
        "repo": repo,
        "homepage": metadata.get("homepage") or f"https://github.com/{repo}",
        "archived": metadata.get("archived"),
        "default_branch": metadata.get("default_branch"),
        "license": license_info.get("spdx_id") or license_info.get("name"),
        "license_name": license_info.get("name"),
        "metadata_error": metadata_error,
        "release": {
            "tag": tag_name,
            "suggested_version": suggested_version,
            "name": release.get("name"),
            "prerelease": bool(release.get("prerelease")),
            "draft": bool(release.get("draft")),
            "published_at": release.get("published_at"),
            "html_url": release.get("html_url"),
            "body": release.get("body") or "",
        },
        "assets": assets,
    }
    return result


def print_github_result(data: dict[str, Any]) -> None:
    print(f"Repository: {data['repo']}")
    print(f"Homepage:   {data['homepage']}")
    print(f"License:    {data['license'] or 'unknown'}")
    if data.get("archived"):
        print("Warning:    repository is archived")
    if data.get("metadata_error"):
        print(f"Note:       repository metadata unavailable: {data['metadata_error']}")
    release = data["release"]
    print(f"Tag:        {release['tag']}")
    print(f"Version:    {release['suggested_version'] or '(tag does not start with a version)'}")
    print(
        f"Release:    prerelease={release['prerelease']} draft={release['draft']} "
        f"published={release['published_at'] or 'unknown'}"
    )
    print(f"URL:        {release['html_url'] or ''}")
    print("Assets:")
    if not data["assets"]:
        print("  (no release assets; source archives may still be available)")
    for asset in data["assets"]:
        size = asset.get("size")
        size_text = f"{size} bytes" if isinstance(size, int) else "size unknown"
        digest = asset.get("sha256") or "no sha256 digest from API"
        print(f"  - {asset.get('name')} ({size_text})")
        print(f"    sha256: {digest}")
        print(f"    url:    {asset.get('url')}")
    body = release.get("body", "").strip()
    if body:
        print("\nRelease notes (verify checksums and asset names yourself):")
        preview = body if len(body) <= 1500 else body[:1500].rstrip() + "\n..."
        print(preview)


# ---------------------------------------------------------------------------
# Artifact probing
# ---------------------------------------------------------------------------


def _parse_url_and_filename(url: str, headers: Any = None) -> tuple[str, str]:
    parsed = urllib.parse.urlsplit(url)
    fragment = parsed.fragment or ""
    remote = urllib.parse.urlunsplit((parsed.scheme, parsed.netloc, parsed.path, parsed.query, ""))
    filename = ""
    if fragment.startswith("/") and len(fragment) > 1:
        filename = urllib.parse.unquote(fragment[1:].rsplit("/", 1)[-1])
    if not filename and headers is not None:
        disposition = headers.get("Content-Disposition", "")
        match = re.search(r"filename\*?=(?:UTF-8''|\")?([^\";]+)", disposition, flags=re.IGNORECASE)
        if match:
            filename = urllib.parse.unquote(match.group(1).strip())
    if not filename:
        filename = urllib.parse.unquote(parsed.path.rsplit("/", 1)[-1]) or "download.bin"
    return remote, filename


def _normalize_archive_name(name: str) -> str:
    normalized = name.replace("\\", "/").strip()
    while normalized.startswith("./"):
        normalized = normalized[2:]
    return normalized.lstrip("/")


def analyze_archive_entries(raw_entries: Iterable[str]) -> dict[str, Any]:
    names: list[str] = []
    for raw_name in raw_entries:
        name = _normalize_archive_name(raw_name)
        if not name or name in {".", ".."}:
            continue
        names.append(name)

    top_segments = {name.split("/", 1)[0] for name in names if name}
    single_root = None
    if len(top_segments) == 1 and names and all("/" in name for name in names):
        single_root = next(iter(top_segments))

    top_level: list[str] = []
    seen_top: set[str] = set()
    for name in names:
        if "/" in name:
            entry = name.split("/", 1)[0] + "/"
        else:
            entry = name
        if entry not in seen_top:
            seen_top.add(entry)
            top_level.append(entry)
    top_level.sort()

    root_files = sorted({name for name in names if "/" not in name})
    executables = sorted(
        {
            name
            for name in names
            if re.search(r"\.(exe|cmd|bat|com|ps1|msi)$", name, flags=re.IGNORECASE)
        }
    )

    return {
        "entry_count": len(names),
        "top_level": top_level,
        "single_root_dir": single_root,
        "suggested_extract_dir": single_root,
        "root_files": root_files,
        "executables": executables,
        "entries_preview": names[:50],
    }


def _find_7z() -> str | None:
    for candidate in ("7z", "7zz", "7za"):
        found = shutil.which(candidate)
        if found:
            return found
    return None


def _inspect_7z(path: Path) -> tuple[str | None, list[str], str | None]:
    seven = _find_7z()
    if not seven:
        return None, [], "7z was not found on PATH; only the file hash was computed"
    try:
        completed = subprocess.run(
            [seven, "l", "-slt", str(path)],
            capture_output=True,
            text=True,
            errors="replace",
            timeout=120,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        return None, [], f"7z inspection failed: {exc}"
    if completed.returncode != 0:
        message = (completed.stderr or completed.stdout).strip().splitlines()
        detail = message[0] if message else f"exit code {completed.returncode}"
        return None, [], f"7z could not list the file: {detail}"

    entries: list[str] = []
    blocks = re.split(r"\r?\n\r?\n+", completed.stdout)
    skipped_header = False
    for block in blocks:
        props: dict[str, str] = {}
        for line in block.splitlines():
            if " = " in line:
                key, value = line.split(" = ", 1)
                props[key.strip()] = value.strip()
        if "Path" not in props:
            if not skipped_header and props:
                skipped_header = True
            continue
        if not skipped_header and "Folder" not in props and "Attributes" not in props:
            skipped_header = True
            continue
        if "Path" in props and "Attributes" not in props and "Folder" not in props:
            continue
        name = props["Path"]
        if props.get("Folder") == "+":
            name = name.rstrip("/\\") + "/"
        entries.append(name)

    if not entries:
        return None, [], "7z returned no entries (not an archive or unsupported format)"
    return "7z-listing", entries, None


def inspect_archive(path: Path, filename: str = "") -> dict[str, Any]:
    """Inspect an archive without extracting or executing it."""

    try:
        if zipfile.is_zipfile(path):
            with zipfile.ZipFile(path) as archive:
                info = analyze_archive_entries(archive.namelist())
            info.update({"format": "zip", "note": None})
            return info
    except (OSError, zipfile.BadZipFile):
        pass

    try:
        if tarfile.is_tarfile(path):
            with tarfile.open(path) as archive:
                info = analyze_archive_entries(archive.getnames())
            info.update({"format": "tar", "note": None})
            return info
    except (OSError, tarfile.TarError):
        pass

    archive_format, entries, note = _inspect_7z(path)
    if entries:
        info = analyze_archive_entries(entries)
        info.update({"format": archive_format or "7z-listing", "note": note})
        return info

    extension = Path(filename).suffix.lower() or "(no extension)"
    return {
        "format": None,
        "note": note or f"content inspection is unavailable for {extension}; hash only",
        "entry_count": 0,
        "top_level": [],
        "single_root_dir": None,
        "suggested_extract_dir": None,
        "root_files": [],
        "executables": [],
        "entries_preview": [],
    }


def probe_url(url: str, inspect: bool = True, timeout: int = 120) -> dict[str, Any]:
    parsed = urllib.parse.urlsplit(url)
    if parsed.scheme.lower() not in {"http", "https", "ftp"}:
        raise ProbeError(f"unsupported URL scheme in {url!r}; use http, https or ftp")
    remote, filename = _parse_url_and_filename(url)

    try:
        with tempfile.TemporaryDirectory(prefix="scoop-probe-") as temp_dir:
            temp_path = Path(temp_dir) / "artifact"
            request = urllib.request.Request(remote, headers={"User-Agent": USER_AGENT, "Accept": "*/*"})
            hasher = hashlib.sha256()
            size = 0
            with urllib.request.urlopen(request, timeout=timeout) as response:
                _, header_filename = _parse_url_and_filename(url, response.headers)
                if not (urllib.parse.urlsplit(url).fragment or "").startswith("/"):
                    filename = header_filename or filename
                digest_header = response.headers.get("Digest")
                with temp_path.open("wb") as handle:
                    while True:
                        chunk = response.read(1024 * 1024)
                        if not chunk:
                            break
                        handle.write(chunk)
                        hasher.update(chunk)
                        size += len(chunk)

            result: dict[str, Any] = {
                "url": url,
                "download_url": remote,
                "filename": filename,
                "size": size,
                "sha256": hasher.hexdigest(),
                "digest_header": digest_header,
            }
            if inspect:
                result["inspection"] = inspect_archive(temp_path, filename)
            return result
    except urllib.error.HTTPError as exc:
        raise ProbeError(f"download failed for {url}: HTTP {exc.code} {exc.reason}") from exc
    except urllib.error.URLError as exc:
        raise ProbeError(f"download failed for {url}: {exc.reason}") from exc
    except (TimeoutError, OSError) as exc:
        raise ProbeError(f"download failed for {url}: {exc}") from exc


def probe_urls(urls: list[str], inspect: bool) -> list[dict[str, Any]]:
    results: list[dict[str, Any]] = []
    for url in urls:
        try:
            results.append(probe_url(url, inspect=inspect))
        except ProbeError as exc:
            results.append({"url": url, "error": str(exc)})
    return results


def print_url_result(result: dict[str, Any]) -> None:
    if result.get("error"):
        print(f"URL: {result['url']}")
        print(f"  ERROR: {result['error']}")
        return
    print(f"URL:      {result['url']}")
    print(f"File:     {result['filename']} ({result['size']} bytes)")
    print(f"SHA256:   {result['sha256']}")
    if result.get("digest_header"):
        print(f"Digest:   {result['digest_header']}")
    inspection = result.get("inspection")
    if not inspection:
        return
    if inspection.get("format"):
        print(f"Format:   {inspection['format']} ({inspection['entry_count']} entries)")
    if inspection.get("suggested_extract_dir"):
        print(f"Extract:  single root directory -> \"extract_dir\": \"{inspection['suggested_extract_dir']}\"")
    else:
        print("Extract:  no single root directory detected")
    top_level = inspection.get("top_level") or []
    if top_level:
        print("Top level:")
        for entry in top_level[:MAX_PRINTED_ENTRIES]:
            print(f"  {entry}")
        if len(top_level) > MAX_PRINTED_ENTRIES:
            print(f"  ... ({len(top_level) - MAX_PRINTED_ENTRIES} more)")
    executables = inspection.get("executables") or []
    if executables:
        print("Executables/scripts:")
        for entry in executables[:MAX_PRINTED_ENTRIES]:
            print(f"  {entry}")
        if len(executables) > MAX_PRINTED_ENTRIES:
            print(f"  ... ({len(executables) - MAX_PRINTED_ENTRIES} more)")
    elif inspection.get("note"):
        print(f"Note:     {inspection['note']}")


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Validate Scoop manifests and probe upstream release metadata."
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    validate_parser = subparsers.add_parser("validate", help="validate manifest files or directories")
    validate_parser.add_argument(
        "paths",
        nargs="*",
        help="files or directories to validate; defaults to <repo>/bucket",
    )
    validate_parser.add_argument("--strict", action="store_true", help="treat warnings as failures")
    validate_parser.add_argument("--json", action="store_true", help="print machine-readable JSON")

    probe_parser = subparsers.add_parser("probe", help="inspect upstream release or artifact metadata")
    probe_subparsers = probe_parser.add_subparsers(dest="probe_command", required=True)

    github_parser = probe_subparsers.add_parser("github", help="show GitHub repository and release assets")
    github_parser.add_argument("repo", help="OWNER/REPO or https://github.com/OWNER/REPO")
    github_parser.add_argument("--tag", help="inspect a specific release tag instead of the latest")
    github_parser.add_argument(
        "--include-prerelease", action="store_true", help="allow prereleases when selecting latest"
    )
    github_parser.add_argument("--json", action="store_true", help="print machine-readable JSON")

    url_parser = probe_subparsers.add_parser("url", help="download, hash and inspect artifact(s)")
    url_parser.add_argument("urls", nargs="+", help="artifact URL(s), including optional #/filename fragments")
    url_parser.add_argument("--no-inspect", action="store_true", help="only download and compute SHA-256")
    url_parser.add_argument("--json", action="store_true", help="print machine-readable JSON")

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.command == "validate":
        return run_validate(args.paths, strict=args.strict, as_json=args.json)

    if args.command == "probe" and args.probe_command == "github":
        try:
            data = probe_github(args.repo, args.tag, args.include_prerelease)
        except ProbeError as exc:
            print(f"error: {exc}", file=sys.stderr)
            return 1
        if args.json:
            print(json.dumps(data, indent=2, ensure_ascii=False))
        else:
            print_github_result(data)
        return 0

    if args.command == "probe" and args.probe_command == "url":
        results = probe_urls(args.urls, inspect=not args.no_inspect)
        if args.json:
            print(json.dumps(results, indent=2, ensure_ascii=False))
        else:
            for index, result in enumerate(results):
                if index:
                    print()
                print_url_result(result)
        return 1 if any(result.get("error") for result in results) else 0

    parser.print_help()
    return 2


if __name__ == "__main__":
    sys.exit(main())
