from __future__ import annotations

import hashlib
import json
import subprocess
import sys
import tarfile
import tempfile
import threading
import unittest
import zipfile
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from unittest import mock

SCRIPTS_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SCRIPTS_DIR))

import scoop_manifest as sm  # noqa: E402


def minimal_manifest() -> dict:
    return {
        "version": "1.2.3",
        "description": "Example command line tool",
        "homepage": "https://example.com/tool",
        "license": "MIT",
        "architecture": {
            "64bit": {
                "url": "https://example.com/tool-1.2.3-x64.zip",
                "hash": "a" * 64,
            }
        },
        "extract_dir": "tool-1.2.3",
        "bin": "tool.exe",
        "checkver": "github",
        "autoupdate": {
            "architecture": {
                "64bit": {
                    "url": "https://example.com/tool-$version-x64.zip",
                }
            }
        },
    }


def write_manifest(
    directory: Path,
    manifest: dict,
    *,
    name: str = "tool.json",
    newline: str = "\r\n",
    pretty: bool = True,
) -> Path:
    path = directory / name
    if pretty:
        text = json.dumps(manifest, indent=4, ensure_ascii=False) + "\n"
    else:
        text = json.dumps(manifest, ensure_ascii=False)
    if newline != "\n":
        text = text.replace("\n", newline)
    path.write_bytes(text.encode("utf-8"))
    return path


def codes(findings: list[sm.Finding]) -> list[str]:
    return [finding.code for finding in findings]


class ValidationTests(unittest.TestCase):
    def setUp(self) -> None:
        self.validator = sm.load_schema_validator()
        self.temp = tempfile.TemporaryDirectory()
        self.dir = Path(self.temp.name)

    def tearDown(self) -> None:
        self.temp.cleanup()

    def test_valid_manifest_is_clean(self) -> None:
        path = write_manifest(self.dir, minimal_manifest())
        result = sm.lint_manifest(path, self.validator)
        self.assertEqual(result.errors, [])
        self.assertEqual(result.warnings, [])

    def test_schema_rejects_missing_license_and_msi(self) -> None:
        manifest = minimal_manifest()
        del manifest["license"]
        manifest["msi"] = {"code": "00000000-0000-0000-0000-000000000000"}
        path = write_manifest(self.dir, manifest)
        result = sm.lint_manifest(path, self.validator)
        messages = " ".join(f.message for f in result.errors)
        self.assertIn("license", messages)
        self.assertIn("msi", messages)

    def test_schema_rejects_missing_url_and_invalid_hash(self) -> None:
        manifest = minimal_manifest()
        manifest["architecture"]["64bit"]["hash"] = "not-a-hash"
        manifest["architecture"]["64bit"]["url"] = "https://"
        path = write_manifest(self.dir, manifest)
        result = sm.lint_manifest(path, self.validator)
        self.assertTrue(any("pattern" in f.message for f in result.errors))
        self.assertTrue(any("URI" in f.message for f in result.errors))

    def test_duplicate_json_key_is_error(self) -> None:
        path = self.dir / "dup.json"
        path.write_bytes(
            ("{" + '"version": "1.0", "version": "1.0"' + "}\r\n").encode("utf-8")
        )
        result = sm.lint_manifest(path, self.validator)
        self.assertIn("JSON002", codes(result.errors))

    def test_missing_description_is_error(self) -> None:
        manifest = minimal_manifest()
        del manifest["description"]
        path = write_manifest(self.dir, manifest)
        result = sm.lint_manifest(path, self.validator)
        self.assertIn("META001", codes(result.errors))

    def test_missing_hash_and_autoupdate_warnings(self) -> None:
        manifest = minimal_manifest()
        del manifest["architecture"]["64bit"]["hash"]
        del manifest["autoupdate"]
        path = write_manifest(self.dir, manifest)
        result = sm.lint_manifest(path, self.validator)
        self.assertEqual(result.errors, [])
        self.assertIn("HASH001", codes(result.warnings))
        self.assertIn("AUTO001", codes(result.warnings))

    def test_hash_count_mismatch_is_error(self) -> None:
        manifest = minimal_manifest()
        manifest["architecture"]["64bit"]["url"] = [
            "https://example.com/tool-a.zip",
            "https://example.com/tool-b.zip",
        ]
        path = write_manifest(self.dir, manifest)
        result = sm.lint_manifest(path, self.validator)
        self.assertIn("HASH002", codes(result.errors))

    def test_nightly_skips_hash_and_autoupdate_warnings(self) -> None:
        manifest = {
            "version": "nightly",
            "description": "Nightly example",
            "homepage": "https://example.com/nightly",
            "license": "MIT",
            "url": "https://example.com/nightly.zip",
        }
        path = write_manifest(self.dir, manifest)
        result = sm.lint_manifest(path, self.validator)
        self.assertNotIn("HASH001", codes(result.warnings))
        self.assertNotIn("AUTO001", codes(result.warnings))

    def test_style_warnings(self) -> None:
        manifest = minimal_manifest()
        manifest["bin"] = ["tool.exe"]
        # Put autoupdate before checkver and architecture to break field order.
        reordered = {
            "version": manifest["version"],
            "description": manifest["description"],
            "homepage": manifest["homepage"],
            "license": manifest["license"],
            "checkver": manifest["checkver"],
            "autoupdate": manifest["autoupdate"],
            "architecture": manifest["architecture"],
            "extract_dir": manifest["extract_dir"],
            "bin": manifest["bin"],
        }
        path = write_manifest(self.dir, reordered)
        result = sm.lint_manifest(path, self.validator)
        self.assertIn("STYLE001", codes(result.warnings))
        self.assertIn("STYLE002", codes(result.warnings))

    def test_deprecated_comment_warning(self) -> None:
        manifest = minimal_manifest()
        reordered = {
            "##": "note",
            "_comment": "old comment style",
            **manifest,
        }
        path = write_manifest(self.dir, reordered)
        result = sm.lint_manifest(path, self.validator)
        self.assertIn("STYLE003", codes(result.warnings))

    def test_line_ending_bom_and_trailing_whitespace_errors(self) -> None:
        manifest = minimal_manifest()
        path = write_manifest(self.dir, manifest, newline="\n")
        result = sm.lint_manifest(path, self.validator)
        self.assertIn("FMT001", codes(result.errors))

        path = write_manifest(self.dir, manifest)
        raw = path.read_bytes()
        path.write_bytes(
            b"\xef\xbb\xbf"
            + raw.replace(b'"bin": "tool.exe",\r\n', b'"bin": "tool.exe",  \r\n')
        )
        result = sm.lint_manifest(path, self.validator)
        self.assertIn("FMT002", codes(result.errors))
        self.assertIn("FMT004", codes(result.errors))

    def test_missing_final_newline_and_tabs(self) -> None:
        manifest = minimal_manifest()
        path = write_manifest(self.dir, manifest)
        text = path.read_text(encoding="utf-8").replace("\r\n", "\n").rstrip("\n")
        path.write_bytes(text.encode("utf-8"))
        result = sm.lint_manifest(path, self.validator)
        self.assertIn("FMT003", codes(result.errors))

        tabbed = "{\r\n\t\"version\": \"1.0\"\r\n}\r\n"
        path.write_bytes(tabbed.encode("utf-8"))
        result = sm.lint_manifest(path, self.validator)
        self.assertIn("FMT006", codes(result.errors))

    def test_noncanonical_format_warning(self) -> None:
        manifest = minimal_manifest()
        path = write_manifest(self.dir, manifest, pretty=False)
        result = sm.lint_manifest(path, self.validator)
        self.assertIn("FMT005", codes(result.warnings))

    def test_cli_strict_exit_codes(self) -> None:
        path = write_manifest(self.dir, minimal_manifest())
        script = SCRIPTS_DIR / "scoop_manifest.py"
        clean = subprocess.run(
            [sys.executable, str(script), "validate", str(path), "--strict"],
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(clean.returncode, 0, clean.stdout + clean.stderr)

        manifest = minimal_manifest()
        del manifest["autoupdate"]
        path.write_bytes(
            (json.dumps(manifest, indent=4, ensure_ascii=False) + "\n").replace("\n", "\r\n").encode("utf-8")
        )
        warn = subprocess.run(
            [sys.executable, str(script), "validate", str(path), "--strict"],
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(warn.returncode, 1)
        non_strict = subprocess.run(
            [sys.executable, str(script), "validate", str(path)],
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(non_strict.returncode, 0)


class ArchiveTests(unittest.TestCase):
    def test_analyze_entries_single_root(self) -> None:
        info = sm.analyze_archive_entries(
            [
                "tool-1.0/",
                "tool-1.0/tool.exe",
                "tool-1.0/readme.md",
                "tool-1.0/bin/helper.cmd",
            ]
        )
        self.assertEqual(info["single_root_dir"], "tool-1.0")
        self.assertEqual(info["suggested_extract_dir"], "tool-1.0")
        self.assertEqual(info["entry_count"], 4)
        self.assertIn("tool-1.0/tool.exe", info["executables"])
        self.assertIn("tool-1.0/bin/helper.cmd", info["executables"])

    def test_analyze_entries_multiple_roots(self) -> None:
        info = sm.analyze_archive_entries(["tool.exe", "docs/readme.txt", "docs/guide.txt"])
        self.assertIsNone(info["suggested_extract_dir"])
        self.assertEqual(info["root_files"], ["tool.exe"])
        self.assertIn("tool.exe", info["executables"])

    def test_zip_and_tar_inspection(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            directory = Path(temp_dir)
            zip_path = directory / "sample.zip"
            with zipfile.ZipFile(zip_path, "w") as archive:
                archive.writestr("sample/", "")
                archive.writestr("sample/app.exe", b"not-a-real-exe")
                archive.writestr("sample/LICENSE", b"MIT")
            zip_info = sm.inspect_archive(zip_path, "sample.zip")
            self.assertEqual(zip_info["format"], "zip")
            self.assertEqual(zip_info["suggested_extract_dir"], "sample")

            tar_path = directory / "sample.tar.gz"
            file_path = directory / "file.txt"
            file_path.write_text("hello", encoding="utf-8")
            with tarfile.open(tar_path, "w:gz") as archive:
                archive.add(file_path, arcname="pkg/file.txt")
            tar_info = sm.inspect_archive(tar_path, "sample.tar.gz")
            self.assertEqual(tar_info["format"], "tar")
            self.assertEqual(tar_info["suggested_extract_dir"], "pkg")

    def test_url_fragment_filename(self) -> None:
        remote, filename = sm._parse_url_and_filename(
            "https://example.com/download/app.exe#/dl.7z"
        )
        self.assertEqual(remote, "https://example.com/download/app.exe")
        self.assertEqual(filename, "dl.7z")


class ProbeTests(unittest.TestCase):
    def test_normalize_github_repo(self) -> None:
        self.assertEqual(sm.normalize_github_repo("owner/repo"), "owner/repo")
        self.assertEqual(sm.normalize_github_repo("https://github.com/owner/repo.git"), "owner/repo")
        with self.assertRaises(sm.ProbeError):
            sm.normalize_github_repo("https://example.com/owner/repo")
        with self.assertRaises(sm.ProbeError):
            sm.normalize_github_repo("owner")

    def test_probe_github_selects_stable_release_and_digest(self) -> None:
        repo_payload = {
            "homepage": "https://example.com",
            "archived": False,
            "default_branch": "main",
            "license": {"spdx_id": "MIT", "name": "MIT License"},
        }
        releases_payload = [
            {
                "tag_name": "v2.0.0-beta.1",
                "prerelease": True,
                "draft": False,
                "assets": [],
            },
            {
                "tag_name": "v1.9.0",
                "prerelease": False,
                "draft": False,
                "published_at": "2026-01-01T00:00:00Z",
                "html_url": "https://github.com/owner/repo/releases/tag/v1.9.0",
                "body": "notes",
                "assets": [
                    {
                        "name": "tool.exe",
                        "size": 42,
                        "content_type": "application/octet-stream",
                        "digest": "sha256:" + "b" * 64,
                        "browser_download_url": "https://github.com/owner/repo/releases/download/v1.9.0/tool.exe",
                        "download_count": 3,
                    }
                ],
            },
        ]

        def fake_get(url: str, token: str | None = None):
            if url.endswith("/releases?per_page=30"):
                return releases_payload
            return repo_payload

        with mock.patch.object(sm, "_github_get_json", side_effect=fake_get):
            result = sm.probe_github("owner/repo", None, False)

        self.assertEqual(result["release"]["tag"], "v1.9.0")
        self.assertEqual(result["release"]["suggested_version"], "1.9.0")
        self.assertEqual(result["license"], "MIT")
        self.assertEqual(result["assets"][0]["sha256"], "b" * 64)

    def test_probe_url_with_local_http_server(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            directory = Path(temp_dir)
            zip_path = directory / "sample.zip"
            with zipfile.ZipFile(zip_path, "w") as archive:
                archive.writestr("sample/", "")
                archive.writestr("sample/app.exe", b"payload")

            class QuietHandler(SimpleHTTPRequestHandler):
                def log_message(self, format: str, *args) -> None:  # noqa: A002
                    return

            handler = lambda *args, **kwargs: QuietHandler(*args, directory=str(directory), **kwargs)  # noqa: E731
            server = ThreadingHTTPServer(("127.0.0.1", 0), handler)
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()
            try:
                url = f"http://127.0.0.1:{server.server_port}/sample.zip#/dl.zip"
                result = sm.probe_url(url)
            finally:
                server.shutdown()
                server.server_close()
                thread.join(timeout=5)

            expected_hash = hashlib.sha256(zip_path.read_bytes()).hexdigest()
            self.assertEqual(result["sha256"], expected_hash)
            self.assertEqual(result["filename"], "dl.zip")
            self.assertEqual(result["inspection"]["suggested_extract_dir"], "sample")


if __name__ == "__main__":
    unittest.main()
