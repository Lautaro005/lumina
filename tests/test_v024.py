"""0.2.4: hardening (token check, cross-site requests, typed settings, SSRF, uploads, headers, security log), the
changelog in the update dialog, and the version check behind the automatic release tag."""

import json
import socket
import subprocess
import sys
from pathlib import Path

import httpx
import pytest
from fastapi.testclient import TestClient

from lumina import audit, integrations, updater, webpage
from lumina.config import LOGS, settings
from lumina.server import create_app

PORT = 8799
ROOT = Path(__file__).resolve().parent.parent


def client():
    return TestClient(create_app(PORT), base_url=f"http://127.0.0.1:{PORT}")


INIT = {"jsonrpc": "2.0", "id": 1, "method": "initialize",
        "params": {"protocolVersion": "2025-06-18", "capabilities": {}, "clientInfo": {"name": "t", "version": "1"}}}
ACCEPT = {"accept": "application/json, text/event-stream"}


def test_mcp_token_wrong_empty_or_prefix_is_refused():
    token = settings.get("mcp_token")
    with client() as c:
        for bad in ("", "x", token[:-1], token + "x", f"bearer{token}"):
            r = c.post("/mcp", json=INIT, headers={"authorization": f"Bearer {bad}", **ACCEPT})
            assert r.status_code == 401, bad
        assert c.post("/mcp/?token=", json=INIT, headers=ACCEPT).status_code == 401
        assert c.post("/mcp", json=INIT, headers={"authorization": f"Bearer {token}", **ACCEPT}).status_code == 200
        assert c.post(f"/mcp/?token={token}", json=INIT, headers=ACCEPT).status_code == 200


def test_cross_site_requests_without_origin_are_refused():
    with client() as c:
        # an <img>/<script> tag on another site: no Origin, Sec-Fetch-Site cross-site
        assert c.get("/api/agents", headers={"sec-fetch-site": "cross-site"}).status_code == 403
        # the desktop app (its own origin, cross-site for the browser engine) and programs (no header) still work
        assert c.get("/api/status", headers={"sec-fetch-site": "cross-site", "origin": "tauri://localhost"}).status_code == 200
        assert c.get("/api/status").status_code == 200
        assert c.get("/api/status", headers={"sec-fetch-site": "same-origin"}).status_code == 200


def test_security_headers():
    with client() as c:
        api = c.get("/api/status")
        assert api.headers["cache-control"] == "no-store"
        assert "camera=()" in api.headers["permissions-policy"]
        assert api.headers["cross-origin-resource-policy"] == "same-origin"
        page = c.get("/")
        csp = page.headers.get("content-security-policy", "")
        for part in ("object-src 'none'", "base-uri 'none'", "form-action 'self'", "default-src 'self'"):
            assert part in csp


def test_settings_keep_their_types_and_the_token_is_never_set():
    with client() as c:
        before = settings.get("mcp_token")
        for bad in ({"auto_enhance": "yes"}, {"temperature": "hot"}, {"watched_folders": "x"},
                    {"stt_language": ["es"]}, {"summary_custom": "x" * 20001}, {"enhance_interval": True}):
            assert c.put("/api/settings", json=bad).status_code == 422, bad
        # a bad value refuses the whole change
        theme = settings.get("theme")
        new = "dark" if theme != "dark" else "light"
        assert c.put("/api/settings", json={"theme": new, "partials": "no"}).status_code == 422
        assert settings.get("theme") == theme
        ok = c.put("/api/settings", json={"temperature": 1, "mic_device": "USB", "mcp_token": "mine"})
        assert ok.status_code == 200
        assert settings.get("mcp_token") == before
        assert c.put("/api/settings", json={"mic_device": None}).status_code == 200


def _resolve_to(monkeypatch, ip: str):
    monkeypatch.setattr(socket, "getaddrinfo", lambda host, *a, **k: [(socket.AF_INET, 0, 0, "", (ip, 0))])


@pytest.mark.parametrize("ip", ["10.0.0.5", "192.168.1.1", "172.20.0.1", "100.100.1.1", "127.0.0.1", "169.254.169.254",
                                "0.0.0.0", "240.0.0.1"])
def test_web_sources_refuse_private_and_reserved_addresses(monkeypatch, ip):
    _resolve_to(monkeypatch, ip)
    with pytest.raises(webpage.PageError):
        webpage._check_host("example.org")


def test_web_sources_refuse_local_names_and_mapped_v6(monkeypatch):
    for host in ("printer.local", "db.internal", "localhost"):
        with pytest.raises(webpage.PageError):
            webpage._check_host(host)
    monkeypatch.setattr(socket, "getaddrinfo", lambda *a, **k: [(socket.AF_INET6, 0, 0, "", ("::ffff:10.0.0.1", 0, 0, 0))])
    with pytest.raises(webpage.PageError):
        webpage._check_host("example.org")
    monkeypatch.setattr(socket, "getaddrinfo", lambda *a, **k: [(socket.AF_INET6, 0, 0, "", ("fd00::1", 0, 0, 0))])
    with pytest.raises(webpage.PageError):
        webpage._check_host("example.org")


def test_a_redirect_to_the_local_network_is_not_followed(monkeypatch):
    """The public page answers a redirect to 192.168.0.1: Lumina refuses before requesting it."""
    asked: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        asked.append(str(request.url))
        if request.url.host == "public.example":
            return httpx.Response(302, headers={"location": "http://router.example/admin"})
        return httpx.Response(200, text="<html><body><p>" + "secret " * 20 + "</p></body></html>",
                              headers={"content-type": "text/html"})

    real_client = httpx.Client
    monkeypatch.setattr(webpage.httpx, "Client", lambda **kw: real_client(transport=httpx.MockTransport(handler), **kw))
    monkeypatch.setattr(socket, "getaddrinfo", lambda host, *a, **k: [
        (socket.AF_INET, 0, 0, "", ("93.184.215.14" if host == "public.example" else "192.168.0.1", 0))])
    webpage._cache.clear()
    with pytest.raises(webpage.PageError):
        webpage.fetch("https://public.example/page")
    assert asked == ["https://public.example/page"]


def test_public_redirects_still_work(monkeypatch):
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/old":
            return httpx.Response(301, headers={"location": "/new"})
        body = "<html><body><article><p>" + "Readable words here. " * 10 + "</p></article></body></html>"
        return httpx.Response(200, text=body, headers={"content-type": "text/html; charset=utf-8"})

    real_client = httpx.Client
    monkeypatch.setattr(webpage.httpx, "Client", lambda **kw: real_client(transport=httpx.MockTransport(handler), **kw))
    _resolve_to(monkeypatch, "93.184.215.14")
    webpage._cache.clear()
    page = webpage.fetch("https://public.example/old")
    assert page["url"] == "https://public.example/new" and "Readable words" in page["text"]


def test_uploads_over_the_limit_are_refused_and_removed(monkeypatch):
    from lumina import server
    from lumina.config import UPLOADS

    monkeypatch.setattr(server, "MAX_SOURCE_BYTES", 1024)
    before = set(UPLOADS.iterdir())
    with client() as c:
        r = c.post("/api/sources/upload", files={"files": ("big.txt", b"x" * 5000, "text/plain")},
                   headers={"origin": f"http://127.0.0.1:{PORT}"})
        assert r.status_code == 413
    assert set(UPLOADS.iterdir()) == before


def test_security_log_has_events_and_no_secrets():
    token = settings.get("mcp_token")
    with client() as c:
        c.post("/mcp", json=INIT, headers={"authorization": "Bearer wrong-token-value", **ACCEPT})
        c.put("/api/settings", json={"openai_key": "sk-test-secret-value", "theme": "light"})
        c.get("/api/status", headers={"host": "evil.example\r\nINJECTED"})
    text = (LOGS / "security.log").read_text("utf-8")
    lines = [json.loads(x) for x in text.splitlines() if x.strip()]
    actions = {x["action"] for x in lines}
    assert {"mcp.auth", "settings.change", "request.refused"} <= actions
    assert all(x["ts"].endswith("Z") for x in lines)
    assert "sk-test-secret-value" not in text and token not in text and "wrong-token-value" not in text
    assert "\r" not in text and all("INJECTED" not in x.get("host", "") or "\n" not in x["host"] for x in lines)
    change = [x for x in lines if x["action"] == "settings.change"][-1]
    assert change["keys"] == ["openai_key", "theme"]


def test_audit_throttle():
    audit._last.clear()
    for _ in range(5):
        audit.event("test.flood", "denied", throttle=60, path="/x")
    text = (LOGS / "security.log").read_text("utf-8")
    assert text.count('"test.flood"') == 1


def test_openblocks_vault_cannot_be_an_option(monkeypatch):
    monkeypatch.setattr(integrations, "openblocks_cli", lambda: "/usr/bin/openblocks")
    settings.update({"openblocks_vault": "--evil"})
    try:
        with pytest.raises(integrations.IntegrationError):
            integrations._ob_server()
    finally:
        settings.update({"openblocks_vault": ""})
    assert integrations._ob_server() == ("/usr/bin/openblocks", ["mcp"])


CHANGELOG = """# Changelog

## [Unreleased]
- nothing

## [0.3.0] - 2026-12-20
### Added
- big thing

## [0.2.5] - 2026-12-10
- small thing

## [0.2.4] - 2026-12-07
- this one
"""


def test_release_notes_cover_only_the_new_versions():
    notes = updater.release_notes(CHANGELOG, "0.2.4", "0.3.0")
    assert "## [0.3.0]" in notes and "## [0.2.5]" in notes
    assert "this one" not in notes and "Unreleased" not in notes
    assert notes.index("0.3.0") < notes.index("0.2.5")
    assert updater.release_notes(CHANGELOG, "0.3.0", "0.3.0") == ""
    long = "## [0.2.5] - x\n" + ("- line\n" * 5000)
    assert len(updater.release_notes(long, "0.2.4", "0.2.5")) <= updater.MAX_NOTES + 5


def test_update_state_carries_notes_only_when_newer(monkeypatch):
    u = updater.Updater()
    u.latest, u.notes = "99.0.0", "## [99.0.0]\n- new"
    assert u.state()["notes"].startswith("## [99.0.0]")
    u.latest = updater.__version__
    assert u.state()["notes"] == ""


def test_every_file_has_the_same_version():
    r = subprocess.run([sys.executable, str(ROOT / "scripts" / "check_version.py")], capture_output=True, text=True)
    assert r.returncode == 0, r.stdout
    printed = subprocess.run([sys.executable, str(ROOT / "scripts" / "check_version.py"), "--print"],
                             capture_output=True, text=True).stdout.strip()
    from lumina import __version__

    assert printed == __version__


def test_tag_workflow_checks_the_version_and_starts_the_release():
    wf = (ROOT / ".github" / "workflows" / "tag.yml").read_text("utf-8")
    assert "scripts/check_version.py" in wf and "gh workflow run release.yml" in wf
    assert "contents: write" in wf and "actions: write" in wf
    assert "workflow_dispatch" in (ROOT / ".github" / "workflows" / "release.yml").read_text("utf-8")
