"""Unit and contract tests for scripts/release.py, browser.json, and workflow invariants."""

from contextlib import redirect_stdout
from email.message import Message
import hashlib
import io
import json
import os
from pathlib import Path
import re
import sys
import tempfile
import unittest
from unittest import mock
import urllib.error

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT / "scripts"))

import release  # noqa: E402


# Allowed fields on Rust v2 Piracola/ChromiumPortable Target (#[serde(deny_unknown_fields)])
ALLOWED_TARGET_FIELDS = frozenset(
    {
        "name",
        "display_name",
        "output_dir",
        "exe_name",
        "architecture",
        "env_prefix",
        "provider",
        "version_root",
        "layout",
        "inner_archive",
        "repack_layout",
        "repack_exe_name",
        "chrome_plus_dir",
        "ini_location",
        "ini_name",
        "ini_override_name",
        "version_dll_location",
        "start_script",
        "archive_name",
        "release",
        "allow_7z_download",
        "allow_7z_system_install",
        "smoke_test",
    }
)


class FakeUrlopenResponse:
    """Minimal context-manager stand-in for urllib.request.urlopen responses."""

    def __init__(self, status=200, payload=b"", headers=None):
        self.status = status
        if isinstance(payload, (dict, list)):
            self._body = json.dumps(payload).encode("utf-8")
        elif isinstance(payload, str):
            self._body = payload.encode("utf-8")
        else:
            self._body = bytes(payload)
        self.headers = Message()
        for key, value in (headers or {}).items():
            self.headers[key] = str(value)

    def read(self):
        return self._body

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, tb):
        return False


def make_http_error(code, body=b"error", headers=None, url="https://api.github.com/test"):
    msg = Message()
    for key, value in (headers or {}).items():
        msg[key] = str(value)
    if isinstance(body, str):
        body = body.encode("utf-8")
    return urllib.error.HTTPError(url, code, f"HTTP {code}", msg, io.BytesIO(body))


class RepoContractTests(unittest.TestCase):
    def test_release_script_uses_pure_stdlib(self):
        source = (REPO_ROOT / "scripts" / "release.py").read_text(encoding="utf-8")
        self.assertNotIn("import requests", source)
        self.assertNotIn("from requests", source)
        self.assertFalse((REPO_ROOT / "scripts" / "helium_package.py").exists())

    def test_browser_json_matches_rust_v2_schema_and_fork_contract(self):
        config = release.load_config(REPO_ROOT / "browser.json")
        self.assertEqual(list(config["targets"].keys()), ["helium_stable"])
        target = config["targets"]["helium_stable"]

        unknown_fields = set(target.keys()) - ALLOWED_TARGET_FIELDS
        self.assertEqual(unknown_fields, set(), f"Unexpected Target fields: {unknown_fields}")

        self.assertEqual(target["architecture"], "x64")
        self.assertEqual(target["exe_name"], "..\\chrome.exe")
        self.assertEqual(target["version_root"], "Helium-bin")
        self.assertEqual(target["layout"], "move_version_root")
        self.assertEqual(target["repack_layout"], "version_root")
        self.assertEqual(target["repack_exe_name"], "chrome.exe")
        self.assertEqual(target["archive_name"], "Helium_{package_version}.7z")

        provider = target["provider"]
        self.assertEqual(provider["type"], "github_release")
        self.assertEqual(provider["repo"], "imputnet/helium-windows")
        self.assertEqual(provider["channel"], "stable")

        pattern = re.compile(f"^(?:{provider['asset_pattern']})$")
        m_four = pattern.match("helium_0.23.3.1_x64-windows.zip")
        self.assertIsNotNone(m_four)
        self.assertEqual(m_four.group("version"), "0.23.3.1")
        m_three = pattern.match("helium_0.24.0_x64-windows.zip")
        self.assertIsNotNone(m_three)
        self.assertEqual(m_three.group("version"), "0.24.0")
        self.assertIsNone(pattern.match("helium_0.23.3.1_arm64-windows.zip"))
        self.assertIsNone(pattern.match("helium_0.23.3.1_x64-installer.exe"))

        rel = target["release"]
        self.assertEqual(rel["tag"], "v{package_version}")
        self.assertNotIn("{version}", rel["tag"])
        self.assertNotIn("{version}", rel["title"])
        self.assertNotIn("{version}", rel["body"])

    def test_encoding_and_line_ending_invariants(self):
        override_raw = (REPO_ROOT / "chrome++" / "chrome++.override.ini").read_bytes()
        # Rust v2 ini_overlay probes UTF-16LE without requiring a BOM before UTF-8,
        # so an even-length UTF-8 file without BOM gets misdecoded as UTF-16LE mojibake!
        # Keep chrome++.override.ini strictly UTF-16LE with BOM (FF FE) and CRLF, matching upstream.
        self.assertTrue(
            override_raw.startswith(b"\xff\xfe"),
            "override ini must be UTF-16LE with BOM (0xFF 0xFE)",
        )
        self.assertEqual(len(override_raw) % 2, 0, "UTF-16LE file must have even byte length")
        override_text = override_raw.decode("utf-16")
        self.assertIn("\r\n", override_text, "override ini must use CRLF")
        self.assertNotIn("\n", override_text.replace("\r\n", ""), "override ini contains bare LF")
        self.assertNotIn("LockProfileCookieDatabase", override_text)
        self.assertIn(
            "command_line=--custom-update-server-url=https://updates.invalid/ --no-default-browser-check",
            override_text,
        )

        for rel_path in ("开始.bat", "chrome++/injectpe.bat", "清理Helium安装版注册表.bat"):
            raw = (REPO_ROOT / rel_path).read_bytes()
            self.assertIn(b"\r\n", raw, f"{rel_path} must use CRLF")
            self.assertNotIn(b"\n", raw.replace(b"\r\n", b""), f"{rel_path} contains bare LF")

        injectpe = (REPO_ROOT / "chrome++" / "injectpe.bat").read_text(encoding="utf-8")
        self.assertIn("chrome.exe", injectpe)

        cleanup_raw = (REPO_ROOT / "清理Helium安装版注册表.bat").read_bytes()
        cleanup_raw.decode("ascii")  # must stay strictly ASCII-only

        gitignore = (REPO_ROOT / ".gitignore").read_text(encoding="utf-8")
        self.assertIn("_engine/", gitignore)

        gitattributes = (REPO_ROOT / ".gitattributes").read_text(encoding="utf-8")
        self.assertIn("* text=auto eol=lf", gitattributes)
        self.assertIn("*.bat text eol=crlf", gitattributes)
        self.assertIn("*.ini binary", gitattributes)

    def test_workflow_structure(self):
        workflow = (REPO_ROOT / ".github" / "workflows" / "build.yml").read_text(encoding="utf-8")
        self.assertIn("BUILDER_REF: v2.6", workflow)
        self.assertIn('cron: "17 */4 * * *"', workflow)
        self.assertIn("dry_run:", workflow)
        self.assertIn("inputs.dry_run", workflow)
        self.assertIn(
            "if: github.event_name == 'pull_request' || needs.check.outputs.update_needed == 'true'",
            workflow,
        )
        self.assertIn("timeout-minutes: 10", workflow)
        self.assertIn("timeout-minutes: 45", workflow)
        self.assertIn("actions/cache@", workflow)
        self.assertIn("path: _engine", workflow)
        self.assertIn("python -m unittest discover -s tests -v", workflow)
        self.assertIn("ENGINE_UPDATE_AVAILABLE", workflow)
        self.assertIn("CPB_ENGINE", workflow)
        self.assertIn("utf8NoBOM", workflow)
        self.assertNotIn("pip install", workflow)
        self.assertNotIn("requests", workflow)
        self.assertNotIn("_portable_builder", workflow)
        self.assertNotIn("PYTHONPATH", workflow)
        self.assertNotIn("HELIUM_EXTRACT_INNER", workflow)
        self.assertTrue((REPO_ROOT / "AGENTS.md").exists())
        self.assertTrue((REPO_ROOT / "README.md").exists())
        self.assertTrue((REPO_ROOT / "README_zh.md").exists())
        self.assertFalse((REPO_ROOT / "README.en.md").exists())
        self.assertFalse((REPO_ROOT / "CLAUDE.md").exists())

        dependabot = (REPO_ROOT / ".github" / "dependabot.yml").read_text(encoding="utf-8")
        self.assertIn('package-ecosystem: "github-actions"', dependabot)


class HelperTests(unittest.TestCase):
    def setUp(self):
        self.target = release.get_target(release.load_config(REPO_ROOT / "browser.json"), "helium_stable")

    def test_version_comparison_and_human_size(self):
        self.assertEqual(release.compare_versions("0.23.3.1", "0.23.3.1"), 0)
        self.assertEqual(release.compare_versions("0.23.4", "0.23.3.9"), 1)
        self.assertEqual(release.compare_versions("0.23.3.0", "0.23.3"), 0)
        self.assertTrue(release.is_upgrade("0.24.0.0", "0.23.9.9"))
        self.assertFalse(release.is_upgrade("0.23.3.1", "0.23.3.1"))
        self.assertFalse(release.is_upgrade("0.23.3.0", "0.23.3.1"))
        self.assertEqual(release.compare_versions("not-a-ver", "0.1.0"), 0)

        self.assertEqual(release.human_size(None), "")
        self.assertEqual(release.human_size(512), "512 B")
        self.assertEqual(release.human_size(2048), "2.0 KB")
        self.assertEqual(release.human_size(150 * 1024 * 1024), "150.0 MB")

    def test_expected_hex_digest(self):
        self.assertEqual(release.expected_hex_digest("sha256:ABCDEF"), "abcdef")
        self.assertEqual(release.expected_hex_digest("  1234AB  "), "1234ab")
        self.assertIsNone(release.expected_hex_digest(""))
        self.assertIsNone(release.expected_hex_digest("sha256:   "))

    def test_render_tag_and_disallowed_placeholders(self):
        self.assertEqual(release.render_tag(self.target, "0.23.3.1"), "v0.23.3.1")
        for bad_template in ("v{version}", "v{package_version}-{date}"):
            bad_target = {**self.target, "release": {"tag": bad_template}}
            with self.assertRaises(SystemExit):
                release.render_tag(bad_target, "0.23.3.1")

    def test_archive_name_regex_and_superseded_assets(self):
        pattern = release.archive_name_regex(self.target)
        self.assertIsNotNone(pattern.fullmatch("Helium_0.23.3.1.7z"))
        self.assertIsNone(pattern.fullmatch("Helium_0.23.3.1_2026-08-13.7z"))
        self.assertIsNone(pattern.fullmatch("Helium_0.23.3.1.7z.sha256"))

        self.assertTrue(release.is_superseded_asset("Helium_0.23.3.1.7z", pattern))
        self.assertTrue(release.is_superseded_asset("Helium_0.23.3.1.7z.sha256", pattern))
        self.assertTrue(release.is_superseded_asset("Helium_0.23.3.1_2026-08-13.7z", pattern))
        self.assertTrue(release.is_superseded_asset("Helium_0.23.3.1_2026-08-13.7z.sha256", pattern))
        self.assertFalse(release.is_superseded_asset("Helium_Preview_0.23.3.1.7z", pattern))
        self.assertFalse(release.is_superseded_asset("notes.txt", pattern))

    def test_has_sidecar_asset(self):
        rel = {"assets": [{"name": "Helium_0.23.3.1.7z"}, {"name": "Helium_0.23.3.1.7z.sha256"}]}
        self.assertTrue(release.has_sidecar_asset(rel, "Helium_0.23.3.1.7z"))
        self.assertFalse(release.has_sidecar_asset(rel, "Helium_0.23.3.2.7z"))
        self.assertFalse(release.has_sidecar_asset(None, "Helium_0.23.3.1.7z"))

    def test_write_env_writes_lf_and_env_json(self):
        with tempfile.TemporaryDirectory() as tmp:
            env_file = Path(tmp) / "github_env"
            out_file = Path(tmp) / "github_output"
            with mock.patch.dict(
                os.environ,
                {"GITHUB_ENV": str(env_file), "GITHUB_OUTPUT": str(out_file)},
                clear=False,
            ):
                release.write_env({"UPDATE_NEEDED": "true", "NOTES": "line1\nline2"})

            env_bytes = env_file.read_bytes()
            self.assertNotIn(b"\r\n", env_bytes)
            env_text = env_bytes.decode("utf-8")
            self.assertIn("UPDATE_NEEDED=true\n", env_text)
            self.assertIn("NOTES<<PORTABLE_BUILDER_EOF\nline1\nline2\nPORTABLE_BUILDER_EOF\n", env_text)

            out_text = out_file.read_text(encoding="utf-8")
            self.assertIn("env_json=", out_text)
            json_line = [line for line in out_text.splitlines() if line.startswith("env_json=")][0]
            parsed = json.loads(json_line.split("=", 1)[1])
            self.assertEqual(parsed, {"UPDATE_NEEDED": "true", "NOTES": "line1\nline2"})

    def test_write_sha256_sidecar_lf_and_mismatch(self):
        with tempfile.TemporaryDirectory() as tmp:
            archive = Path(tmp) / "Helium_0.23.3.1.7z"
            content = b"helium archive bytes"
            archive.write_bytes(content)
            digest = hashlib.sha256(content).hexdigest()

            with mock.patch.dict(os.environ, {"ARCHIVE_SHA256": digest.upper()}, clear=False):
                sidecar = release.write_sha256_sidecar(archive)
            self.assertEqual(sidecar.name, "Helium_0.23.3.1.7z.sha256")
            self.assertEqual(sidecar.read_bytes(), f"{digest}  Helium_0.23.3.1.7z\n".encode("ascii"))

            with mock.patch.dict(os.environ, {"ARCHIVE_SHA256": "0" * 64}, clear=False):
                with self.assertRaises(SystemExit):
                    release.write_sha256_sidecar(archive)


class HttpRetryTests(unittest.TestCase):
    def test_retries_on_503_and_429_respecting_retry_after(self):
        sleep_calls = []
        responses = [
            make_http_error(429, b"rate limited", headers={"retry-after": "7"}),
            make_http_error(503, b"service unavailable"),
            FakeUrlopenResponse(200, {"ok": True}),
        ]

        def fake_urlopen(req, timeout=None, context=None):
            item = responses.pop(0)
            if isinstance(item, Exception):
                raise item
            return item

        with mock.patch("urllib.request.urlopen", side_effect=fake_urlopen), mock.patch(
            "time.sleep", side_effect=sleep_calls.append
        ), redirect_stdout(io.StringIO()):
            resp = release.http_request("GET", "https://api.github.com/example")

        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.json(), {"ok": True})
        self.assertEqual(sleep_calls, [7.0, 4.0])

    def test_retry_after_capped_at_60_seconds(self):
        self.assertEqual(release._retry_delay(1, {"Retry-After": "999"}), 60.0)
        self.assertEqual(release._retry_delay(2, {"Retry-After": "invalid"}), 4.0)

    def test_retries_on_network_error_and_raises_after_exhaustion(self):
        sleep_calls = []
        with mock.patch(
            "urllib.request.urlopen", side_effect=urllib.error.URLError("connection reset")
        ), mock.patch("time.sleep", side_effect=sleep_calls.append), redirect_stdout(io.StringIO()):
            with self.assertRaises(release.HttpError):
                release.http_request("GET", "https://api.github.com/example", attempts=3)
        self.assertEqual(sleep_calls, [2.0, 4.0])

    def test_does_not_retry_on_404_or_when_attempts_is_one(self):
        calls = []

        def fake_urlopen(req, timeout=None, context=None):
            calls.append(req.full_url)
            raise make_http_error(404, b"not found")

        with mock.patch("urllib.request.urlopen", side_effect=fake_urlopen), mock.patch("time.sleep") as sleep_mock:
            resp = release.http_request("GET", "https://api.github.com/missing")
        self.assertEqual(resp.status_code, 404)
        self.assertEqual(len(calls), 1)
        sleep_mock.assert_not_called()

        calls.clear()

        def fake_500(req, timeout=None, context=None):
            calls.append(req.full_url)
            raise make_http_error(500, b"boom")

        with mock.patch("urllib.request.urlopen", side_effect=fake_500), mock.patch("time.sleep") as sleep_mock:
            resp = release.http_request("POST", "https://uploads.github.com/asset", attempts=1)
        self.assertEqual(resp.status_code, 500)
        self.assertEqual(len(calls), 1)
        sleep_mock.assert_not_called()


class GitHubDiscoveryAndPaginationTests(unittest.TestCase):
    def setUp(self):
        self.target = release.get_target(release.load_config(REPO_ROOT / "browser.json"), "helium_stable")

    def test_get_version_info_skips_draft_and_prerelease_and_validates_digest(self):
        releases_payload = [
            {"tag_name": "0.24.0.0", "draft": True, "prerelease": False, "assets": []},
            {"tag_name": "0.23.9.0", "draft": False, "prerelease": True, "assets": []},
            {
                "tag_name": "0.23.3.1",
                "draft": False,
                "prerelease": False,
                "assets": [
                    {
                        "name": "helium_0.23.3.1_arm64-windows.zip",
                        "browser_download_url": "https://example.invalid/arm64.zip",
                        "digest": "sha256:" + "a" * 64,
                        "size": 100,
                    },
                    {
                        "name": "helium_0.23.3.1_x64-windows.zip",
                        "browser_download_url": "https://example.invalid/x64.zip",
                        "digest": "sha256:" + "B" * 64,
                        "size": 123456,
                    },
                ],
            },
        ]
        fake_resp = release.HttpResponse(200, json.dumps(releases_payload).encode("utf-8"))
        with mock.patch.object(release, "http_request", return_value=fake_resp):
            info = release.get_version_info(self.target)
        self.assertEqual(info["version"], "0.23.3.1")
        self.assertEqual(info["file_name"], "helium_0.23.3.1_x64-windows.zip")
        self.assertEqual(info["sha256"], "b" * 64)
        self.assertEqual(info["size"], 123456)

        # Missing digest must abort when require_digest defaults to True
        releases_payload[2]["assets"][1]["digest"] = ""
        no_digest_resp = release.HttpResponse(200, json.dumps(releases_payload).encode("utf-8"))
        with mock.patch.object(release, "http_request", return_value=no_digest_resp):
            with self.assertRaises(SystemExit):
                release.get_version_info(self.target)

    def test_find_draft_by_tag_paginates(self):
        page1 = [{"id": idx, "draft": False, "tag_name": f"v0.1.{idx}"} for idx in range(100)]
        page2 = [
            {"id": 200, "draft": False, "tag_name": "v0.23.3.0"},
            {"id": 201, "draft": True, "tag_name": "v0.23.3.1"},
        ]
        seen_pages = []

        def fake_request(method, url, *, params=None, **kwargs):
            seen_pages.append(params["page"])
            body = page1 if params["page"] == 1 else page2
            return release.HttpResponse(200, json.dumps(body).encode("utf-8"))

        with mock.patch.dict(os.environ, {"GITHUB_TOKEN": "tok"}, clear=False), mock.patch.object(
            release, "http_request", side_effect=fake_request
        ):
            found = release.find_draft_by_tag("TuringRiff/Helium_Portable", "v0.23.3.1")

        self.assertEqual(seen_pages, [1, 2])
        self.assertEqual(found["id"], 201)


class CommandCheckTests(unittest.TestCase):
    def setUp(self):
        self.target = release.get_target(release.load_config(REPO_ROOT / "browser.json"), "helium_stable")

    def _run_check(self, release_obj, event_name="schedule"):
        captured = {}
        with mock.patch.dict(
            os.environ,
            {
                "GITHUB_REPOSITORY": "TuringRiff/Helium_Portable",
                "GITHUB_EVENT_NAME": event_name,
            },
            clear=False,
        ), mock.patch.object(
            release, "get_version_info", return_value={"version": "0.23.3.1"}
        ), mock.patch.object(
            release, "get_release_by_tag", return_value=release_obj
        ), mock.patch.object(
            release, "write_env", side_effect=captured.update
        ):
            buf = io.StringIO()
            with redirect_stdout(buf):
                release.command_check(self.target, REPO_ROOT)
        return captured, buf.getvalue()

    def test_no_release_requires_build(self):
        env_out, _ = self._run_check(None)
        self.assertEqual(env_out["UPDATE_NEEDED"], "true")
        self.assertEqual(env_out["RELEASE_TAG"], "v0.23.3.1")

    def test_release_with_archive_and_sha256_skips_build(self):
        rel = {
            "tag_name": "v0.23.3.1",
            "assets": [
                {"name": "Helium_0.23.3.1.7z"},
                {"name": "Helium_0.23.3.1.7z.sha256"},
            ],
        }
        env_out, _ = self._run_check(rel)
        self.assertEqual(env_out["UPDATE_NEEDED"], "false")

    def test_release_missing_sha256_sidecar_requires_build(self):
        rel = {
            "tag_name": "v0.23.3.1",
            "assets": [{"name": "Helium_0.23.3.1.7z"}],
        }
        env_out, stdout = self._run_check(rel)
        self.assertEqual(env_out["UPDATE_NEEDED"], "true")
        self.assertIn("missing Helium_0.23.3.1.7z.sha256", stdout)

    def test_workflow_dispatch_forces_rebuild_even_when_complete(self):
        rel = {
            "tag_name": "v0.23.3.1",
            "assets": [
                {"name": "Helium_0.23.3.1.7z"},
                {"name": "Helium_0.23.3.1.7z.sha256"},
            ],
        }
        env_out, _ = self._run_check(rel, event_name="workflow_dispatch")
        self.assertEqual(env_out["UPDATE_NEEDED"], "true")

    def test_check_emits_engine_update_fields_when_builder_ref_set(self):
        rel = {
            "tag_name": "v0.23.3.1",
            "assets": [
                {"name": "Helium_0.23.3.1.7z"},
                {"name": "Helium_0.23.3.1.7z.sha256"},
            ],
        }
        captured = {}
        with mock.patch.dict(
            os.environ,
            {
                "GITHUB_REPOSITORY": "TuringRiff/Helium_Portable",
                "GITHUB_EVENT_NAME": "schedule",
                "BUILDER_REF": "v2.6",
            },
            clear=False,
        ), mock.patch.object(
            release, "get_version_info", return_value={"version": "0.23.3.1"}
        ), mock.patch.object(
            release, "get_release_by_tag", return_value=rel
        ), mock.patch.object(
            release, "get_latest_engine_tag", return_value="v2.7"
        ), mock.patch.object(
            release, "write_env", side_effect=captured.update
        ), redirect_stdout(io.StringIO()):
            release.command_check(self.target, REPO_ROOT)

        self.assertEqual(captured["UPDATE_NEEDED"], "false")
        self.assertEqual(captured["ENGINE_PINNED"], "v2.6")
        self.assertEqual(captured["ENGINE_LATEST"], "v2.7")
        self.assertEqual(captured["ENGINE_UPDATE_AVAILABLE"], "true")


class EngineUpdateCheckTests(unittest.TestCase):
    def test_get_latest_engine_tag_ignores_rolling_draft_and_prerelease(self):
        releases = [
            {"tag_name": "v2.9", "draft": True, "prerelease": False},
            {"tag_name": "v2.8", "draft": False, "prerelease": True},
            {"tag_name": "v2", "draft": False, "prerelease": False},
            {"tag_name": "v2.5", "draft": False, "prerelease": False},
            {"tag_name": "v2.7", "draft": False, "prerelease": False},
            {"tag_name": "v2.6", "draft": False, "prerelease": False},
        ]
        resp = release.HttpResponse(200, json.dumps(releases).encode("utf-8"))
        with mock.patch.object(release, "http_request", return_value=resp):
            self.assertEqual(release.get_latest_engine_tag("Piracola/ChromiumPortable"), "v2.7")

    def test_check_engine_update_detects_newer_up_to_date_and_rolling(self):
        with mock.patch.object(release, "get_latest_engine_tag", return_value="v2.7"), redirect_stdout(
            io.StringIO()
        ):
            newer = release.check_engine_update("v2.6")
            same = release.check_engine_update("v2.7")
            rolling = release.check_engine_update("v2")

        self.assertEqual(newer["ENGINE_UPDATE_AVAILABLE"], "true")
        self.assertEqual(same["ENGINE_UPDATE_AVAILABLE"], "false")
        self.assertEqual(rolling["ENGINE_UPDATE_AVAILABLE"], "false")

    def test_check_engine_update_is_best_effort_on_http_error(self):
        with mock.patch.object(
            release, "get_latest_engine_tag", side_effect=release.HttpError("rate limited", status_code=403)
        ), redirect_stdout(io.StringIO()):
            result = release.check_engine_update("v2.6")
        self.assertEqual(result, {"ENGINE_PINNED": "v2.6"})


class CommandPublishTests(unittest.TestCase):
    def setUp(self):
        self.target = release.get_target(release.load_config(REPO_ROOT / "browser.json"), "helium_stable")

    def _prepare_workdir(self, tmp, version="0.23.3.1", content=b"fake-7z-archive"):
        workdir = Path(tmp)
        assets_dir = workdir / "build" / "assets"
        assets_dir.mkdir(parents=True)
        archive = assets_dir / f"Helium_{version}.7z"
        archive.write_bytes(content)
        digest = hashlib.sha256(content).hexdigest()
        env = {
            "GITHUB_REPOSITORY": "TuringRiff/Helium_Portable",
            "GITHUB_TOKEN": "test-token",
            "GITHUB_SHA": "deadbeef" * 5,
            "GITHUB_RUN_ID": "42",
            "PACKAGE_VERSION": version,
            "BUILT_VERSION": version,
            "BUILD_DATE": "2026-08-13",
            "ARCHIVE_NAME": archive.name,
            "ARCHIVE_SIZE": str(len(content)),
            "ARCHIVE_SHA256": digest,
            "CHROME_PLUS_VERSION": "1.20.2",
        }
        return workdir, archive, digest, env

    def _run_publish_draft(self, latest_tag, version):
        with tempfile.TemporaryDirectory() as tmp:
            workdir, archive, digest, env = self._prepare_workdir(tmp, version=version)
            patch_calls = []
            uploaded = []

            def fake_http(method, url, *, params=None, headers=None, json_body=None, data=None, **kwargs):
                if method == "GET" and url.endswith(f"/releases/tags/v{version}"):
                    return release.HttpResponse(404, b"{}")
                if method == "GET" and url.endswith("/releases"):
                    return release.HttpResponse(200, b"[]")
                if method == "POST" and url.endswith("/releases"):
                    self.assertTrue(json_body["draft"])
                    self.assertEqual(json_body["target_commitish"], env["GITHUB_SHA"])
                    return release.HttpResponse(
                        201,
                        json.dumps({"id": 77, "draft": True, "tag_name": f"v{version}", "assets": []}).encode("utf-8"),
                    )
                if method == "POST" and "/releases/77/assets?name=" in url:
                    raw_bytes = data.read()
                    self.assertEqual(headers["Content-Length"], str(len(raw_bytes)))
                    uploaded.append((url.split("name=")[1], raw_bytes))
                    return release.HttpResponse(201, json.dumps({"id": 900 + len(uploaded)}).encode("utf-8"))
                if method == "GET" and url.endswith("/releases/latest"):
                    if latest_tag is None:
                        return release.HttpResponse(404, b"{}")
                    return release.HttpResponse(200, json.dumps({"tag_name": latest_tag}).encode("utf-8"))
                if method == "PATCH" and url.endswith("/releases/77"):
                    patch_calls.append(json_body)
                    return release.HttpResponse(200, json.dumps({"id": 77, "draft": False}).encode("utf-8"))
                raise AssertionError(f"Unexpected HTTP call: {method} {url}")

            with mock.patch.dict(os.environ, env, clear=False), mock.patch.object(
                release, "http_request", side_effect=fake_http
            ), redirect_stdout(io.StringIO()):
                release.command_publish(self.target, workdir)

            return patch_calls, uploaded, digest

    def test_publish_new_newer_version_sets_make_latest_true(self):
        patch_calls, uploaded, digest = self._run_publish_draft("v0.23.3.0", "0.23.3.1")
        self.assertEqual(patch_calls, [{"draft": False, "make_latest": "true"}])
        self.assertEqual([name for name, _ in uploaded], ["Helium_0.23.3.1.7z", "Helium_0.23.3.1.7z.sha256"])
        self.assertEqual(uploaded[1][1], f"{digest}  Helium_0.23.3.1.7z\n".encode("ascii"))

    def test_publish_older_version_explicitly_sets_make_latest_false(self):
        patch_calls, _, _ = self._run_publish_draft("v0.24.0.0", "0.23.3.1")
        self.assertEqual(patch_calls, [{"draft": False, "make_latest": "false"}])

    def test_publish_first_release_sets_make_latest_true(self):
        patch_calls, _, _ = self._run_publish_draft(None, "0.23.3.1")
        self.assertEqual(patch_calls, [{"draft": False, "make_latest": "true"}])

    def test_rebuild_existing_published_release_replaces_and_prunes_superseded(self):
        with tempfile.TemporaryDirectory() as tmp:
            workdir, _, _, env = self._prepare_workdir(tmp, version="0.23.3.1")
            deleted_ids = []
            patch_calls = []
            existing = {
                "id": 55,
                "draft": False,
                "tag_name": "v0.23.3.1",
                "assets": [
                    {"id": 1, "name": "Helium_0.23.3.1.7z"},
                    {"id": 2, "name": "Helium_0.23.3.1.7z.sha256"},
                    {"id": 3, "name": "Helium_0.23.3.1_2026-08-12.7z"},
                    {"id": 4, "name": "Helium_0.23.3.1_2026-08-12.7z.sha256"},
                    {"id": 5, "name": "Helium_Preview_0.23.3.1.7z"},
                ],
            }

            def fake_http(method, url, *, headers=None, json_body=None, data=None, **kwargs):
                if method == "GET" and url.endswith("/releases/tags/v0.23.3.1"):
                    return release.HttpResponse(200, json.dumps(existing).encode("utf-8"))
                if method == "PATCH" and url.endswith("/releases/55"):
                    patch_calls.append(json_body)
                    return release.HttpResponse(200, json.dumps(existing).encode("utf-8"))
                if method == "DELETE" and "/releases/assets/" in url:
                    deleted_ids.append(int(url.rsplit("/", 1)[1]))
                    return release.HttpResponse(204, b"")
                if method == "POST" and "/releases/55/assets?name=" in url:
                    data.read()
                    return release.HttpResponse(201, b'{"id": 999}')
                raise AssertionError(f"Unexpected HTTP call: {method} {url}")

            with mock.patch.dict(os.environ, env, clear=False), mock.patch.object(
                release, "http_request", side_effect=fake_http
            ), redirect_stdout(io.StringIO()):
                release.command_publish(self.target, workdir)

            # Metadata updated once in place; never re-flips draft/make_latest on published release
            self.assertEqual(len(patch_calls), 1)
            self.assertEqual(set(patch_calls[0].keys()), {"name", "body"})
            # Replaced same-named assets (1, 2) + pruned dated assets (3, 4); preview asset (5) preserved
            self.assertEqual(sorted(deleted_ids), [1, 2, 3, 4])

    def test_upload_asset_retries_and_cleans_half_written_copy(self):
        with tempfile.TemporaryDirectory() as tmp:
            archive = Path(tmp) / "Helium_0.23.3.1.7z"
            archive.write_bytes(b"payload")
            upload_attempts = []
            deleted_ids = []

            def fake_http(method, url, *, data=None, **kwargs):
                if method == "POST" and "/releases/88/assets?name=" in url:
                    upload_attempts.append(data.read())
                    if len(upload_attempts) == 1:
                        raise release.HttpError("timed out")
                    return release.HttpResponse(201, b'{"id": 302}')
                if method == "GET" and url.endswith("/releases/88"):
                    return release.HttpResponse(
                        200,
                        json.dumps({"id": 88, "assets": [{"id": 301, "name": "Helium_0.23.3.1.7z"}]}).encode("utf-8"),
                    )
                if method == "DELETE" and url.endswith("/releases/assets/301"):
                    deleted_ids.append(301)
                    return release.HttpResponse(204, b"")
                raise AssertionError(f"Unexpected HTTP call: {method} {url}")

            with mock.patch.dict(os.environ, {"GITHUB_TOKEN": "tok"}, clear=False), mock.patch.object(
                release, "http_request", side_effect=fake_http
            ), mock.patch("time.sleep") as sleep_mock, redirect_stdout(io.StringIO()):
                result = release.upload_asset("TuringRiff/Helium_Portable", {"id": 88, "assets": []}, archive)

            self.assertEqual(result, {"id": 302})
            self.assertEqual(upload_attempts, [b"payload", b"payload"])
            self.assertEqual(deleted_ids, [301])
            sleep_mock.assert_called_once_with(5)


if __name__ == "__main__":
    unittest.main()
