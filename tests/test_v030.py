"""0.3.0: MCP by URL (lumina/remote.py). No real tunnel: `tailscale` is a small script that behaves like it."""

import hashlib
import json
import os
import sys
import time

import httpx
import pytest
from starlette.testclient import TestClient

from lumina import audit, config, mcp_server, remote
from lumina.server import create_app

READS = {"search_knowledge", "list_sources", "get_document", "query_meetings", "get_meeting"}
HEADERS = {"Accept": "application/json, text/event-stream"}
FAKE = """#!{python}
import json, os, signal, sys, time
state = {state!r}
if sys.argv[1] == "serve":
    print(open(state).read() if os.path.exists(state) else "{{}}")
    sys.exit()
port = sys.argv[-1].rsplit(":", 1)[1]
def bye(*_):
    os.path.exists(state) and os.remove(state)
    os._exit(0)
signal.signal(signal.SIGTERM, bye)
handlers = {{"/": {{"Proxy": "http://127.0.0.1:" + port}}}}
json.dump({{"TCP": {{"443": {{"HTTPS": True}}}}, "Web": {{"pc.tail1.ts.net:443": {{"Handlers": handlers}}}}}}, open(state, "w"))
print("Available on the internet:\\n\\nhttps://pc.tail1.ts.net/\\n|-- proxy http://127.0.0.1:" + port, flush=True)
while True: time.sleep(1)
"""


def serving(port):
    return {"Foreground": {"x": {"TCP": {"443": {"HTTPS": True}},
                                 "Web": {"pc.tail1.ts.net:443": {"Handlers": {"/": {"Proxy": f"http://127.0.0.1:{port}"}}}}}}}


def until(check, seconds=8):
    end = time.time() + seconds
    while time.time() < end:
        if check():
            return True
        time.sleep(0.05)
    return False


def rpc(method, id=1, **params):
    return {"jsonrpc": "2.0", "id": id, "method": method, "params": params}


HELLO = rpc("initialize", protocolVersion="2025-06-18", capabilities={}, clientInfo={"name": "t", "version": "1"})


@pytest.fixture(autouse=True)
def apart(tmp_path, monkeypatch):
    """Nothing here touches the user's config, claim file or programs."""
    import socket

    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    monkeypatch.setattr(remote, "CONFIG", tmp_path / "remote.json")
    monkeypatch.setattr(remote, "FAMILY_CLAIM", tmp_path / "family" / "funnel.json")
    monkeypatch.setattr(remote, "PORT", port)
    monkeypatch.setattr(remote, "BIN", tmp_path)
    monkeypatch.setattr(remote, "tool_path", lambda mode: None)
    monkeypatch.setattr(remote.Remote, "INTERVAL", 60)  # the tests look when they want to


@pytest.fixture
def tailscale(tmp_path, monkeypatch):
    if os.name == "nt":
        pytest.skip("the fake program is a Unix script")
    exe, state = tmp_path / "tailscale", tmp_path / "serve.json"
    exe.write_text(FAKE.format(python=sys.executable, state=str(state)))
    exe.chmod(0o755)
    monkeypatch.setattr(remote, "tool_path", lambda mode: str(exe) if mode == "tailscale" else None)
    return state


@pytest.fixture
def access():
    r = remote.Remote()
    yield r
    r.shutdown()


# --- the server behind the URL ---

def test_only_the_token_opens_the_url():
    token = remote.update()["token"]
    with TestClient(remote.mcp_app(True)) as c:
        def post(path, **headers):
            return c.post(path, json=HELLO, headers={**HEADERS, **headers})

        ok = post(f"/{token}/mcp")
        assert ok.status_code == 200 and ok.json()["result"]["serverInfo"]["name"] == "lumina"
        assert "mcp-session-id" not in ok.headers  # nothing to keep between requests
        assert post(f"/{token}/mcp/").status_code == 200  # some connectors add the slash
        assert post("/mcp", Authorization=f"Bearer {token}").status_code == 200
        for path in ("/mcp", "/", "/wrong/mcp", f"/{token}", f"/{token}/api/status", f"/{token}/mcp/x", f"/{token}/mcpx",
                     "//mcp"):
            assert post(path).status_code == 404, path
        assert post("/mcp", Authorization="Bearer wrong").status_code == 404
        r = c.get(f"/{token}/mcp", headers=HEADERS)
        assert r.status_code == 405 and r.headers["allow"] == "POST"  # an open event stream would hang quick tunnels

        new = remote.update(token="another-secret")["token"]
        assert post(f"/{token}/mcp").status_code == 404 and post(f"/{new}/mcp").status_code == 200


def test_read_only_lists_and_runs_only_what_reads():
    path = f"/{remote.update()['token']}/mcp"

    def names(read_only):
        with TestClient(remote.mcp_app(read_only)) as c:
            tools = {x["name"] for x in c.post(path, json=rpc("tools/list"), headers=HEADERS).json()["result"]["tools"]}
            reply = c.post(path, json=rpc("tools/call", name="add_note", arguments={"title": "", "text": ""}), headers=HEADERS)
            return tools, reply.text

    tools, reply = names(True)
    assert tools == READS and "Unknown tool" in reply
    assert names(False)[0] == {f.__name__ for f, _, _ in mcp_server._TOOLS} > READS


def test_a_tool_that_does_not_say_it_reads_is_not_in_the_read_only_server(monkeypatch):
    monkeypatch.setattr(mcp_server, "_TOOLS", list(mcp_server._TOOLS))

    @mcp_server._tool("new")
    def brand_new() -> str:
        return ""

    server = mcp_server.build(read_only=True)
    assert "brand_new" not in {t.name for t in server._tool_manager.list_tools()}


# --- config ---

def test_the_config_is_private_and_starts_off_and_read_only():
    cfg = remote.update()
    assert cfg["enabled"] is False and cfg["read_only"] is True and len(cfg["token"]) >= 32
    if os.name != "nt":
        assert remote.CONFIG.stat().st_mode & 0o777 == 0o600
    remote.CONFIG.write_text('{"read_only": "no", "enabled": 1, "token": "x"}')
    cfg = remote.load()  # a damaged file never opens more than it should
    assert cfg["read_only"] is True and cfg["enabled"] is False and cfg["token"] == "x"
    remote.CONFIG.write_text("[1]")
    assert remote.load() == remote.DEFAULTS


def test_values_from_settings_are_checked(access):
    secret = "not-a-real-" + "x" * 24  # built here so the secret scanner does not take it for a key
    changes = remote.clean({"ngrok_token": f"ngrok config add-authtoken {secret}", "ngrok_domain": "https://Me.ngrok-free.app/",
                            "tunnel_token": "", "token": "mine", "x": 1})
    assert changes == {"ngrok_token": secret, "ngrok_domain": "me.ngrok-free.app"}
    for bad in ({"mode": "ftp"}, {"hostname": "a b"}, {"hostname": "x.com/--flag"}, {"read_only": "false"},
                {"ngrok_token": "short"}, {"tunnel_token": "$(rm)" * 9}):
        with pytest.raises(remote.RemoteError):
            remote.clean(bad)
    remote.update(**changes)
    shown = access.public()
    assert shown["has_ngrok_token"] and secret not in json.dumps(shown)


def test_secrets_go_in_the_environment_not_in_the_command():
    cfg = {**remote.DEFAULTS, "ngrok_token": "SECRET1", "tunnel_token": "SECRET2", "hostname": "a.com", "ngrok_domain": "b.com"}
    for mode in remote.MODES:
        cmd, env = remote.tunnel_command({**cfg, "mode": mode}, "exe")
        assert "SECRET" not in " ".join(cmd)
        assert env == {"ngrok": {"NGROK_AUTHTOKEN": "SECRET1"}, "named": {"TUNNEL_TOKEN": "SECRET2"}}.get(mode, {})
    assert remote.tunnel_command({**cfg, "mode": "tailscale"}, "exe")[0][1:3] == ["funnel", "--https=443"]


def test_the_url_is_read_from_what_each_tunnel_prints():
    assert remote.url_in("https://pc.tail1.ts.net/", "tailscale") == "https://pc.tail1.ts.net"
    assert remote.url_in("|  https://big-cat.trycloudflare.com  |", "quick") == "https://big-cat.trycloudflare.com"
    assert remote.url_in("POST https://api.trycloudflare.com/tunnel", "quick") is None
    assert remote.url_in('msg="started tunnel" obj=tunnels url=https://me.ngrok-free.app', "ngrok") == "https://me.ngrok-free.app"
    assert remote.url_in("url=https://example.com", "ngrok") is None
    t = remote.Tunnel()
    t.mode = "tailscale"
    t.on_line("To enable, visit: https://login.tailscale.com/f/funnel?node=abc")
    assert t.action_url == "https://login.tailscale.com/f/funnel?node=abc" and not t.url
    t.on_line("https://pc.tail1.ts.net/")
    assert t.url and not t.action_url
    t.on_line("Access denied: serve config denied")
    assert t.fatal


def test_a_tunnel_that_lost_cloudflare_is_noticed():
    t = remote.Tunnel()
    t.mode = "named"
    t.on_line("Registered tunnel connection connIndex=0", "mcp.me.com")
    t.on_line("Registered tunnel connection connIndex=1", "mcp.me.com")
    assert t.url == "https://mcp.me.com" and t.down_since is None
    t.on_line("Connection terminated connIndex=0")
    assert t.down_since is None
    t.on_line("Lost connection with the edge connIndex=1")
    assert t.down_since
    t.on_line("Registered tunnel connection connIndex=1", "mcp.me.com")
    assert t.down_since is None and not t.gone
    t.on_line("Unauthorized: Tunnel not found")
    assert t.gone


# --- one Tailscale URL for the family ---

def test_who_has_the_tailscale_url():
    who = remote.funnel_holder
    assert who({}) is None and who({"TCP": {"10000": {"HTTPS": True}}}) is None
    ports = {8770: "brain", 8771: "workstudio", 47890: "openblocks", 47991: "spaces", remote.PORT: "lumina"}
    assert {p: who(serving(p)) for p in ports} == ports
    assert who(serving(5000)) == "other" and who(serving(5000), {"owner": "spaces", "at": 1}) == "spaces"


def test_only_a_newer_claim_of_another_app_counts():
    by = remote.displaced_by
    assert by({"owner": "workstudio", "at": 20}, 10) == "workstudio"
    for claim, mine in (({"owner": "workstudio", "at": 5}, 10), ({"owner": "lumina", "at": 20}, 10),
                        ({"owner": "brain", "at": 20}, 0), (None, 10), ({"owner": "brain", "at": "x"}, 10),
                        ({"owner": 3, "at": 20}, 10)):
        assert by(claim, mine) is None


def test_the_claim_of_another_app_is_never_deleted():
    at = remote.write_claim()
    assert json.loads(remote.FAMILY_CLAIM.read_text()) == {"owner": "lumina", "at": at}
    remote.release_claim()
    assert not remote.FAMILY_CLAIM.exists()
    remote.FAMILY_CLAIM.write_text('{"owner": "workstudio", "at": 1}')
    remote.release_claim()
    assert remote.FAMILY_CLAIM.exists()


def test_on_answers_and_off_leaves_nothing(access, tailscale):
    access.configure({"enabled": True})
    assert until(lambda: access.public()["url"])
    state = access.public()
    assert state["url"] == f"https://pc.tail1.ts.net/{remote.load()['token']}/mcp" and state["listening"]
    assert remote.read_claim()["owner"] == "lumina"
    local = f"http://127.0.0.1:{remote.PORT}/{remote.load()['token']}/mcp"
    assert remote.selftest(local) == {"ok": True, "code": "", "tools": len(READS), "detail": ""}
    access.configure({"read_only": False})  # takes effect at once, with the same URL
    assert remote.selftest(local)["tools"] == len(mcp_server._TOOLS)
    access.regenerate()
    assert remote.selftest(local)["code"] == "bad_token"
    assert remote.load()["token"] not in json.dumps(access.public()["logs"])

    access.configure({"enabled": False})
    assert not access.tunnel.running and not access.listener.running
    assert not remote.FAMILY_CLAIM.exists() and not tailscale.exists()
    with pytest.raises(httpx.ConnectError):
        httpx.post(local, json=HELLO)


def test_opening_it_in_workstudio_turns_lumina_off(access, tailscale):
    access.configure({"enabled": True})
    assert until(lambda: access.public()["url"]) and access.tick() == ""
    remote.FAMILY_CLAIM.write_text(json.dumps({"owner": "workstudio", "at": access.claimed_at + 1}))
    assert access.tick() == "displaced"
    state = access.public()
    assert not state["enabled"] and not state["url"] and state["displaced_by"] == "workstudio"
    assert not access.tunnel.running and not access.listener.running and not tailscale.exists()
    assert remote.read_claim()["owner"] == "workstudio"  # its claim stays


def test_lumina_asks_before_taking_the_url(access, tailscale, monkeypatch):
    tailscale.write_text(json.dumps(serving(8771)))
    access.configure({"enabled": True})
    assert access.public()["fatal"] == "funnel_taken:workstudio" and not access.tunnel.running
    assert access.tick() == "" and not remote.FAMILY_CLAIM.exists()

    monkeypatch.setattr(remote, "TAKEOVER_WAIT", 1.5)  # an older WorkStudio that does not know the claim
    with pytest.raises(remote.RemoteError, match="funnel_kept:workstudio"):
        access.configure({"enabled": True, "takeover": True})
    assert not remote.FAMILY_CLAIM.exists() and not access.tunnel.running

    def lets_go(seconds):  # the current one lets go when it sees the claim
        if (remote.read_claim() or {}).get("owner") == "lumina":
            tailscale.unlink(missing_ok=True)

    real = time.sleep
    monkeypatch.setattr(remote.time, "sleep", lambda s: lets_go(s) if s == 1 else real(s))
    access.configure({"enabled": True, "takeover": True})
    monkeypatch.setattr(remote.time, "sleep", real)
    assert until(lambda: access.public()["url"]) and access.public()["fatal"] == ""


def test_a_tunnel_that_fell_is_opened_again(access, tailscale):
    access.configure({"enabled": True})
    assert until(lambda: access.public()["url"])
    access.tunnel.proc.terminate()
    access.tunnel.proc.wait()
    assert access.public()["url"] == ""
    assert access.tick() == "tunnel_started" and until(lambda: access.public()["url"])


def test_closing_lumina_closes_the_tunnel_and_keeps_the_setting(access, tailscale):
    access.configure({"enabled": True})
    assert until(lambda: access.public()["url"])
    access.shutdown()
    assert remote.load()["enabled"] and not tailscale.exists() and not remote.FAMILY_CLAIM.exists()
    access.start_if_enabled()
    assert until(lambda: access.public()["url"])


def test_without_the_program_it_stays_off_and_says_why(access):
    with pytest.raises(remote.RemoteError, match="no_tailscale"):
        access.configure({"enabled": True})
    assert not remote.load()["enabled"] and access.public()["missing"] == "no_tailscale"


def test_a_busy_port_is_told(access, tailscale):
    import socket

    with socket.socket() as s:
        s.bind(("127.0.0.1", remote.PORT))
        s.listen()
        with pytest.raises(remote.RemoteError, match="port_busy"):
            access.configure({"enabled": True})
        assert access.public()["error"].startswith("port_busy") and not access.tunnel.running


# --- API, downloads, log ---

def test_the_api_is_only_for_lumina_itself():
    with TestClient(create_app(47770), base_url="http://127.0.0.1:47770") as c:
        assert c.get("/api/remote").json()["enabled"] is False
        r = c.post("/api/remote", json={"enabled": True})
        assert r.status_code == 400 and r.json()["detail"] == "no_tailscale"
        assert c.post("/api/remote/test").status_code == 409
        for h in ({"origin": "https://evil.example"}, {"sec-fetch-site": "cross-site"}, {"host": "pc.tail1.ts.net"}):
            assert c.get("/api/remote", headers=h).status_code == 403


@pytest.mark.parametrize("good", [True, False])
def test_cloudflared_is_installed_only_if_the_checksum_matches(monkeypatch, tmp_path, good):
    monkeypatch.setattr(remote, "_asset", lambda: "cloudflared-linux-amd64")
    sha = hashlib.sha256(b"program" if good else b"other").hexdigest()

    def answer(request):
        if "api.github.com" in str(request.url):
            return httpx.Response(200, json={"body": f"### SHA256\ncloudflared-linux-amd64: {sha}\n"})
        return httpx.Response(200, content=b"program")

    client = httpx.Client
    monkeypatch.setattr(remote.httpx, "Client", lambda **k: client(transport=httpx.MockTransport(answer), **k))
    if good:
        assert open(remote.install_cloudflared(), "rb").read() == b"program"
    else:
        with pytest.raises(remote.RemoteError, match="checksum"):
            remote.install_cloudflared()
        assert not (tmp_path / remote._exe("cloudflared")).exists()


def test_a_wrong_url_is_logged_without_the_path(monkeypatch):
    remote.update()
    seen = []
    monkeypatch.setattr(audit, "event", lambda *a, **k: seen.append((a, k)))
    with TestClient(remote.mcp_app(True)) as c:
        c.post("/almost-the-token/mcp", json=HELLO, headers=HEADERS)
    assert seen and "almost" not in repr(seen)


def test_the_token_of_the_url_is_not_the_local_one():
    assert remote.update()["token"] != config.settings.get("mcp_token")
