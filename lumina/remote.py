"""MCP by URL: Lumina's MCP server for AIs that cannot start a command on this computer (Claude.ai, ChatGPT, Manus...).

Off by default. When the user turns it on in Settings → Agents, two things run while Lumina is open:

- a second server on ``127.0.0.1:47790`` that answers MCP requests and nothing else (no API, no UI), without SSE:
  Cloudflare's quick tunnels do not carry event streams;
- a tunnel that publishes that port: Tailscale Funnel (fixed URL), ngrok (fixed URL), Cloudflare quick (a new URL each
  time) or a named Cloudflare tunnel (the user's own domain).

Security: the URL carries a secret token (``https://.../<token>/mcp``); without it everything is a 404. The token is
not the one of the local ``/mcp`` endpoint, and making a new one cuts the old URL at once. Read-only by default: the
tools that write are not even listed. The config is ``remote.json`` in the data folder (0600) and tunnel secrets reach
the tunnel through its environment, never the command line.

The design, the claim file and the ports are the same in brain (``remote.py``), OpenBlocks, Spaces and AI WorkStudio
(``remote.rs``): change them together.
"""

from __future__ import annotations

import asyncio
import collections
import contextlib
import hashlib
import hmac
import io
import json
import logging
import os
import platform
import re
import secrets
import shutil
import socket
import subprocess
import tarfile
import threading
import time
from pathlib import Path
from typing import Any

import httpx

from . import audit
from .config import BIN, DATA

log = logging.getLogger("lumina.remote")

ME = "lumina"
CONFIG = DATA / "remote.json"
PORT = int(os.environ.get("LUMINA_REMOTE_PORT") or 47790)
MCP_PATH = "/mcp"
MODES = ("tailscale", "ngrok", "quick", "named")
DEFAULTS: dict[str, Any] = {
    "enabled": False, "token": "", "read_only": True, "keep_awake": True, "mode": "tailscale",
    "hostname": "", "tunnel_token": "",  # a named Cloudflare tunnel
    "ngrok_token": "", "ngrok_domain": "",
}

CF_RELEASES = "https://github.com/cloudflare/cloudflared/releases"
CF_API = "https://api.github.com/repos/cloudflare/cloudflared/releases/latest"
QUICK_URL = re.compile(r"https://[a-z0-9-]+\.trycloudflare\.com")
TS_URL = re.compile(r"https://[a-z0-9-]+(?:\.[a-z0-9-]+)*\.ts\.net\b")
TS_ACTION = re.compile(r"https://login\.tailscale\.com/[^\s\"'<>]+")
NGROK_URL = re.compile(r"\burl=(https://[^\s\"]+)")
HOSTNAME = re.compile(r"^(?=.{1,253}$)([a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,63}$")
CONN_INDEX = re.compile(r"connIndex=(\d+)")
CONN_UP = "Registered tunnel connection"
CONN_DOWN = ("Connection terminated", "Unregistered tunnel connection", "Serve tunnel error", "Retrying connection",
             "Register tunnel error", "Lost connection", "failed to serve tunnel connection")
GONE = ("tunnel not found", "unauthorized: tunnel")  # Cloudflare dropped it: only opening another one helps
# Failures that opening the tunnel again does not fix: it stays closed until the user does something.
FATAL = {
    "tailscale": ("access denied", "needslogin", "logged out", "not logged in", "failed to connect to local tailscale",
                  "is tailscale running", "tailscaled not running"),
    "ngrok": ("err_ngrok_", "authentication failed"),
    "named": ("provided tunnel token is not valid", "invalid tunnel secret"),
}


class RemoteError(RuntimeError):
    """`code` is what the UI translates; `detail` goes after a colon (`funnel_kept:brain`)."""

    def __init__(self, code: str, detail: str = ""):
        super().__init__(f"{code}:{detail}" if detail else code)
        self.code, self.detail = code, detail


# ---------- config ----------

_config_lock = threading.RLock()


def load() -> dict[str, Any]:
    try:
        data = json.loads(CONFIG.read_text("utf-8"))
    except (OSError, ValueError):
        data = {}
    if not isinstance(data, dict):
        data = {}
    return {**DEFAULTS, **{k: v for k, v in data.items() if k in DEFAULTS and type(v) is type(DEFAULTS[k])}}


def update(**changes: Any) -> dict[str, Any]:
    with _config_lock:
        cfg = {**load(), **changes}
        if not cfg["token"]:
            cfg["token"] = secrets.token_urlsafe(24)
        tmp = CONFIG.with_suffix(".tmp")
        fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            json.dump(cfg, fh, indent=2)
        os.replace(tmp, CONFIG)
        return cfg


def _host(value: Any, code: str) -> str:
    host = re.sub(r"^https?://", "", str(value or "").strip().lower()).strip("/")
    if host and not HOSTNAME.match(host):
        raise RemoteError(code)
    return host


def _secret(value: Any, code: str, extra: str = "") -> str:
    # both services show a whole command ("ngrok config add-authtoken <token>"): the last word is the token
    words = str(value or "").split()
    if words and not re.fullmatch(rf"[A-Za-z0-9_\-{extra}]{{20,}}", words[-1]):
        raise RemoteError(code)
    return words[-1] if words else ""


def clean(body: dict[str, Any]) -> dict[str, Any]:
    """The changes in a request from Settings, checked. A secret that comes empty keeps the saved one."""
    out: dict[str, Any] = {}
    for key in ("read_only", "keep_awake", "enabled"):
        if key in body:
            if not isinstance(body[key], bool):
                raise RemoteError("bad_value")
            out[key] = body[key]
    if "mode" in body:
        if body["mode"] not in MODES:
            raise RemoteError("bad_mode")
        out["mode"] = body["mode"]
    for key in ("hostname", "ngrok_domain"):
        if key in body:
            out[key] = _host(body[key], "bad_domain")
    if ngrok := _secret(body.get("ngrok_token"), "bad_token_value"):
        out["ngrok_token"] = ngrok
    if tunnel := _secret(body.get("tunnel_token"), "bad_token_value", "=+/."):
        out["tunnel_token"] = tunnel
    return out


# ---------- programs that open the tunnel ----------
# Tailscale and ngrok are the user's own installs. cloudflared can be downloaded, checked against Cloudflare's SHA256.

def _exe(name: str) -> str:
    return f"{name}.exe" if os.name == "nt" else name


def _find(name: str, *extra: Path) -> str | None:
    if found := shutil.which(name):
        return found
    # apps opened from the Dock get a bare PATH
    for p in (*extra, Path("/opt/homebrew/bin") / name, Path("/usr/local/bin") / name):
        if p.is_file():
            return str(p)
    return None


def tool_path(mode: str) -> str | None:
    if mode == "tailscale":
        return _find("tailscale", Path("/Applications/Tailscale.app/Contents/MacOS/Tailscale"),
                     Path(os.environ.get("ProgramFiles", r"C:\Program Files")) / "Tailscale" / "tailscale.exe")
    shared = Path.home() / ".brain" / "data" / "bin"  # the one brain downloaded
    if mode == "ngrok":
        return _find("ngrok", shared / _exe("ngrok"))
    return _find("cloudflared", BIN / _exe("cloudflared"), shared / _exe("cloudflared"))


def missing(cfg: dict[str, Any]) -> str:
    """What the chosen service still needs, as a code for the UI ("" when it can start)."""
    mode = cfg["mode"]
    if not tool_path(mode):
        return {"tailscale": "no_tailscale", "ngrok": "no_ngrok"}.get(mode, "no_cloudflared")
    if mode == "ngrok" and not cfg["ngrok_token"]:
        return "no_ngrok_token"
    if mode == "named" and not (cfg["tunnel_token"] and cfg["hostname"]):
        return "named_incomplete"
    return ""


def tunnel_command(cfg: dict[str, Any], exe: str) -> tuple[list[str], dict[str, str]]:
    """The command and the environment it needs. Secrets only in the environment."""
    target = f"http://127.0.0.1:{PORT}"
    if cfg["mode"] == "tailscale":  # in the foreground: the Funnel lives as long as the process
        return [exe, "funnel", "--https=443", target], {}
    if cfg["mode"] == "ngrok":
        cmd = [exe, "http", target, "--log", "stdout", "--log-format", "logfmt"]
        if cfg["ngrok_domain"]:
            cmd += ["--url", f"https://{cfg['ngrok_domain']}"]
        return cmd, {"NGROK_AUTHTOKEN": cfg["ngrok_token"]}
    if cfg["mode"] == "named":
        return [exe, "tunnel", "--no-autoupdate", "run"], {"TUNNEL_TOKEN": cfg["tunnel_token"]}
    return [exe, "tunnel", "--no-autoupdate", "--url", target], {}


def url_in(line: str, mode: str) -> str | None:
    """The public address, if this line of the tunnel's output has it."""
    if mode == "tailscale":
        m = TS_URL.search(line)
        return m.group(0) if m else None
    if mode == "ngrok":
        m = NGROK_URL.search(line)
        return m.group(1).rstrip("/") if m and ("started tunnel" in line or "obj=tunnels" in line) else None
    if mode == "quick":
        m = QUICK_URL.search(line)
        return m.group(0) if m and "//api." not in m.group(0) else None
    return None


def is_fatal(line: str, mode: str) -> bool:
    low = line.lower()
    return any(w in low for w in FATAL.get(mode, ()))


def _asset() -> str:
    arm = platform.machine().lower() in ("arm64", "aarch64")
    system = platform.system()
    if system == "Darwin":
        return f"cloudflared-darwin-{'arm64' if arm else 'amd64'}.tgz"
    if system == "Windows":
        return "cloudflared-windows-amd64.exe"  # Windows on ARM runs it too
    if system == "Linux":
        return f"cloudflared-linux-{'arm64' if arm else 'amd64'}"
    raise RemoteError("unsupported_os")


def install_cloudflared() -> str:
    """Download cloudflared from Cloudflare's GitHub release into the data folder. Without a published SHA256 that
    matches, nothing is installed."""
    asset = _asset()
    try:
        with httpx.Client(follow_redirects=True, timeout=300) as c:
            m = None
            for url in (CF_API, f"{CF_RELEASES}/latest"):  # the API allows few requests per hour; the page has the same notes
                notes = c.get(url)
                if notes.status_code == 200 and (
                        m := re.search(re.escape(asset) + r":\s*([0-9a-f]{64})", notes.text)):
                    break
            if not m:
                raise RemoteError("no_checksum")
            r = c.get(f"{CF_RELEASES}/latest/download/{asset}")
            r.raise_for_status()
    except (httpx.HTTPError, ValueError) as e:
        raise RemoteError("download") from e
    data, sums = r.content, {hashlib.sha256(r.content).hexdigest()}
    if asset.endswith(".tgz"):
        try:
            with tarfile.open(fileobj=io.BytesIO(data)) as tf:
                member = next(x for x in tf.getmembers() if x.isfile() and Path(x.name).name == "cloudflared")
                data = tf.extractfile(member).read()  # type: ignore[union-attr]
        except (tarfile.TarError, StopIteration) as e:
            raise RemoteError("checksum") from e
        # for macOS Cloudflare publishes, under the name of the .tgz, the SHA256 of the program inside it
        sums.add(hashlib.sha256(data).hexdigest())
    if m.group(1) not in sums:
        raise RemoteError("checksum")
    dest = BIN / _exe("cloudflared")
    part = dest.with_name(dest.name + ".part")
    try:
        part.write_bytes(data)
        part.chmod(0o755)
        os.replace(part, dest)
    finally:
        part.unlink(missing_ok=True)
    audit.event("remote.install", tool="cloudflared", sha256=m.group(1))
    return str(dest)


# ---------- one Tailscale URL for the whole family ----------
# Everyone publishes on Funnel's port 443 (so the URL has no port) and Tailscale gives one per computer. The app that
# takes it writes ~/.workstudio-family/funnel.json; the others see a claim newer than theirs and turn their access by
# URL off. Taking it from another app is always the user's choice (`takeover`).

FAMILY_CLAIM = Path.home() / ".workstudio-family" / "funnel.json"
TAKEOVER_WAIT = 20.0  # seconds the other app has to let go


def app_of_port(port: int) -> str | None:
    if port == PORT:
        return ME
    if 8771 <= port <= 8801:
        return "workstudio"
    return {8770: "brain", 47790: ME, 47890: "openblocks", 47991: "spaces"}.get(port)


def _walk(node: Any, key: str):
    if isinstance(node, dict):
        for k, v in node.items():
            if k == key:
                yield v
            else:
                yield from _walk(v, key)


def funnel_holder(status: dict[str, Any], claim: dict[str, Any] | None = None) -> str | None:
    """Who publishes on port 443, from `tailscale serve status --json`: None (free), an app of the family (by the port
    it points to, or the owner of the claim) or "other"."""
    if not any(str(p) == "443" for tcp in _walk(status, "TCP") if isinstance(tcp, dict) for p in tcp):
        return None
    for web in _walk(status, "Web"):
        for host, conf in (web.items() if isinstance(web, dict) else ()):
            if not str(host).endswith(":443") or not isinstance(conf, dict):
                continue
            for h in (conf.get("Handlers") or {}).values():
                m = re.search(r":(\d+)(?:/|$)", str((h or {}).get("Proxy") or "").split("://")[-1])
                if m and (app := app_of_port(int(m.group(1)))):
                    return app
    return (claim or {}).get("owner") or "other"


def _tailscale_json(*args: str) -> dict[str, Any]:
    exe = tool_path("tailscale")
    if not exe:
        return {}
    try:
        out = subprocess.run([exe, *args, "--json"], capture_output=True, text=True, timeout=5, **_quiet())
        data = json.loads(out.stdout or "{}")
    except (OSError, ValueError, subprocess.SubprocessError):
        return {}
    return data if isinstance(data, dict) else {}


def tailscale_holder() -> str | None:
    return funnel_holder(_tailscale_json("serve", "status"), read_claim())


def read_claim() -> dict[str, Any] | None:
    try:
        c = json.loads(FAMILY_CLAIM.read_text("utf-8"))
    except (OSError, ValueError):
        return None
    return c if isinstance(c, dict) else None


def write_claim() -> int:
    at = int(time.time() * 1000)
    try:
        FAMILY_CLAIM.parent.mkdir(parents=True, exist_ok=True)
        tmp = FAMILY_CLAIM.with_suffix(f".{ME}-tmp")
        tmp.write_text(json.dumps({"owner": ME, "at": at}), "utf-8")
        os.replace(tmp, FAMILY_CLAIM)
    except OSError as e:
        log.warning("could not write the Tailscale URL claim: %s", e)
    return at


def release_claim() -> None:
    if (read_claim() or {}).get("owner") == ME:
        with contextlib.suppress(OSError):
            FAMILY_CLAIM.unlink()


def displaced_by(claim: dict[str, Any] | None, mine: int) -> str | None:
    """The app that took the URL after Lumina did (`mine`: when Lumina took it, 0 if it does not have it)."""
    owner, at = (claim or {}).get("owner"), (claim or {}).get("at")
    if mine and isinstance(owner, str) and owner and owner != ME and isinstance(at, int | float) and at > mine:
        return owner
    return None


# ---------- the MCP server behind the URL ----------

def protect(app: Any) -> Any:
    """Only requests that carry the token go in; everything else is a 404 that says nothing."""
    from starlette.responses import PlainTextResponse

    def allowed(scope: dict[str, Any]) -> bool:
        token = load()["token"].encode()  # read each time: a new token cuts the old URL at once
        if not token:
            return False
        path = str(scope.get("path", "")).rstrip("/")  # some connectors add a slash at the end
        first, _, rest = path.lstrip("/").partition("/")
        if hmac.compare_digest(first.encode(), token) and f"/{rest}" == MCP_PATH:
            return True
        auth = dict(scope.get("headers") or []).get(b"authorization", b"")
        return path == MCP_PATH and auth[:7].lower() == b"bearer " and hmac.compare_digest(auth[7:].strip(), token)

    async def wrapped(scope: dict[str, Any], receive: Any, send: Any) -> None:
        if scope["type"] == "lifespan":
            await app(scope, receive, send)
            return
        if scope["type"] != "http":
            return
        if not allowed(scope):
            audit.event("remote.auth", "denied", throttle=30)  # never the path: it can hold a token with a typo
            await PlainTextResponse("not found", status_code=404)(scope, receive, send)
            return
        if scope["method"] != "POST":  # no event stream to open and no session to close
            await PlainTextResponse("method not allowed", status_code=405, headers={"Allow": "POST"})(scope, receive, send)
            return
        await app({**scope, "path": MCP_PATH, "raw_path": MCP_PATH.encode()}, receive, send)

    return wrapped


def mcp_app(read_only: bool) -> Any:
    from mcp.server.transport_security import TransportSecuritySettings

    from .mcp_server import build

    # The Host header is the tunnel's domain, so the SDK's own check would refuse it. The token (which a web page
    # cannot know) and listening only on 127.0.0.1 are the protection here.
    return protect(build(read_only=read_only).streamable_http_app(
        streamable_http_path=MCP_PATH, json_response=True, stateless_http=True,
        transport_security=TransportSecuritySettings(enable_dns_rebinding_protection=False)))


class Listener:
    """The second server, in its own thread and event loop."""

    def __init__(self) -> None:
        self._server: Any = None
        self._thread: threading.Thread | None = None

    @property
    def running(self) -> bool:
        return bool(self._thread and self._thread.is_alive() and self._server and self._server.started)

    def start(self, read_only: bool) -> None:
        import uvicorn

        sock = socket.socket()
        if os.name != "nt":  # on Windows this option would let two programs share the port
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        try:
            sock.bind(("127.0.0.1", PORT))
        except OSError as e:
            sock.close()
            raise RemoteError("port_busy", str(PORT)) from e
        # no access log: its lines would carry the token
        server = uvicorn.Server(uvicorn.Config(mcp_app(read_only), log_level="warning", access_log=False,
                                               server_header=False))
        self._server = server
        self._thread = threading.Thread(target=lambda: asyncio.run(server.serve(sockets=[sock])), daemon=True,
                                        name="remote-mcp")
        self._thread.start()
        end = time.time() + 10
        while time.time() < end and self._thread.is_alive():
            if server.started:
                return
            time.sleep(0.02)
        self.stop()
        raise RemoteError("server_failed")

    def stop(self) -> None:
        server, thread, self._server, self._thread = self._server, self._thread, None, None
        if server:
            server.should_exit = True
        if thread:
            thread.join(5)
            if thread.is_alive():  # an answer still being written
                server.force_exit = True
                thread.join(3)


# ---------- the tunnel ----------

def _quiet() -> dict[str, Any]:
    return {"creationflags": subprocess.CREATE_NO_WINDOW} if os.name == "nt" else {}  # type: ignore[attr-defined]


def _end(proc: subprocess.Popen | None) -> None:
    if proc is None or proc.poll() is not None:
        return
    with contextlib.suppress(OSError):
        proc.terminate()  # asked to quit, `tailscale funnel` takes its Funnel down
    try:
        proc.wait(4)
    except subprocess.TimeoutExpired:
        with contextlib.suppress(OSError):
            proc.kill()
        with contextlib.suppress(subprocess.TimeoutExpired):
            proc.wait(2)


class Tunnel:
    """The tunnel's process and what its output says about it."""

    def __init__(self) -> None:
        self.proc: subprocess.Popen | None = None
        self.mode = ""
        self.logs: collections.deque[str] = collections.deque(maxlen=200)
        self._clear()

    def _clear(self) -> None:
        self.url: str | None = None
        self.action_url: str | None = None  # Tailscale: the page where the user turns Funnel on
        self.fatal = ""
        self.gone = False
        self.conns: set[str] = set()
        self.down_since: float | None = None
        self.started_at = 0.0

    @property
    def running(self) -> bool:
        return self.proc is not None and self.proc.poll() is None

    def start(self, cfg: dict[str, Any]) -> None:
        exe = tool_path(cfg["mode"])
        if not exe:
            raise RemoteError(missing(cfg))
        cmd, env = tunnel_command(cfg, exe)
        self._clear()
        self.mode, self.started_at = cfg["mode"], time.time()
        hostname = cfg["hostname"]
        try:
            proc = subprocess.Popen(cmd, env={**os.environ, **env}, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                                    stderr=subprocess.STDOUT, text=True, encoding="utf-8", errors="replace", **_quiet())
        except OSError as e:
            raise RemoteError("tunnel_failed") from e
        self.proc = proc
        hide = [s for s in (cfg["token"], cfg["ngrok_token"], cfg["tunnel_token"]) if s]

        def read() -> None:
            for line in proc.stdout or ():
                if self.proc is proc:
                    for s in hide:
                        line = line.replace(s, "•••")
                    self.on_line(line.rstrip(), hostname)

        threading.Thread(target=read, daemon=True, name="remote-tunnel").start()

    def on_line(self, line: str, hostname: str = "") -> None:
        if not line:
            return
        self.logs.append(line[:400])
        if url := url_in(line, self.mode):
            self.url, self.action_url = url, None
        elif self.mode == "tailscale" and (m := TS_ACTION.search(line)):
            self.action_url = m.group(0)
        if is_fatal(line, self.mode):
            self.fatal = line[:300]
        if self.mode in ("quick", "named"):
            idx = CONN_INDEX.search(line)
            if CONN_UP in line:
                self.conns.add(idx.group(1) if idx else "0")
                self.down_since = None
                if self.mode == "named":
                    self.url = f"https://{hostname}"
            elif idx and any(w in line for w in CONN_DOWN) and idx.group(1) in self.conns:
                self.conns.discard(idx.group(1))
                if not self.conns:
                    self.down_since = time.time()
            if any(w in line.lower() for w in GONE):
                self.gone = True

    def stop(self) -> None:
        proc, self.proc = self.proc, None
        _end(proc)
        self._clear()


class KeepAwake:
    """Keeps the computer from sleeping by itself while the access is on (the screen can still turn off)."""

    def __init__(self) -> None:
        self.proc: subprocess.Popen | None = None
        self._windows: threading.Event | None = None

    def start(self) -> None:
        if self._windows or self.proc:  # one that ended by itself is not allowed here: it is not tried again
            return
        cmd: list[str] = []
        if platform.system() == "Darwin" and shutil.which("caffeinate"):
            cmd = ["caffeinate", "-i", "-w", str(os.getpid())]
        elif platform.system() == "Linux" and shutil.which("systemd-inhibit"):
            cmd = ["systemd-inhibit", "--what=idle:sleep", "--who=Lumina", "--why=MCP by URL is on", "sleep", "infinity"]
        elif os.name == "nt":  # pragma: no cover
            import ctypes

            done = self._windows = threading.Event()

            def hold() -> None:
                kernel = ctypes.windll.kernel32  # type: ignore[attr-defined]
                kernel.SetThreadExecutionState(0x80000001)  # ES_CONTINUOUS | ES_SYSTEM_REQUIRED
                done.wait()
                kernel.SetThreadExecutionState(0x80000000)

            threading.Thread(target=hold, daemon=True, name="keep-awake").start()
        if cmd:
            with contextlib.suppress(OSError):
                self.proc = subprocess.Popen(cmd, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                                             stderr=subprocess.DEVNULL)

    def stop(self) -> None:
        if self._windows:
            self._windows.set()
        proc, self.proc, self._windows = self.proc, None, None
        _end(proc)


# ---------- all of it together ----------

class Remote:
    INTERVAL = 5.0
    GRACE = 45  # seconds without a connection to Cloudflare before opening the tunnel again
    NO_URL = 90  # seconds a tunnel has to show its URL

    def __init__(self) -> None:
        self.listener, self.tunnel, self.awake = Listener(), Tunnel(), KeepAwake()
        self._op = threading.RLock()  # one change at a time; `public` never waits for it
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None
        self.active = False
        self.claimed_at = 0
        self.displaced = ""  # the app that took the URL and so turned this access off
        self.taken = ""  # the app that has the URL Lumina wanted
        self.error = ""
        self.installing = False
        self._retry_at = 0.0
        self._fails = 0

    # --- what Settings shows ---
    def public(self) -> dict[str, Any]:
        from .integrations import workstudio_status

        cfg = load()
        if not cfg["token"]:
            cfg = update()
        t = self.tunnel
        base = t.url if t.running else None
        fatal = f"funnel_taken:{self.taken}" if self.taken else t.fatal
        return {
            **{k: cfg[k] for k in ("enabled", "read_only", "keep_awake", "mode", "hostname", "ngrok_domain")},
            "has_tunnel_token": bool(cfg["tunnel_token"]), "has_ngrok_token": bool(cfg["ngrok_token"]), "port": PORT,
            "url": f"{base}/{cfg['token']}{MCP_PATH}" if cfg["enabled"] and base else "",
            "action_url": t.action_url or "", "fatal": fatal, "displaced_by": self.displaced,
            "missing": missing(cfg), "error": self.error, "installing": self.installing,
            "listening": self.listener.running, "running": t.running,
            "tools": {m: bool(tool_path(m)) for m in ("tailscale", "ngrok", "quick")},
            "workstudio": bool(workstudio_status()["installed"]), "logs": list(t.logs)[-40:],
        }

    # --- turning it on and off ---
    def configure(self, body: dict[str, Any]) -> dict[str, Any]:
        changes = clean(body)
        takeover = body.get("takeover") is True
        with self._op:
            before = load()
            cfg = {**before, **changes}
            turning_on = cfg["enabled"] and (not before["enabled"] or takeover or changes.get("enabled") is True)
            if cfg["enabled"] and (code := missing(cfg)):
                # saved, but off: the UI says what it needs
                update(**{**changes, "enabled": False})
                self._halt()
                raise RemoteError(code)
            cfg = update(**changes)
            audit.event("remote.change", keys=sorted(changes), enabled=cfg["enabled"], read_only=cfg["read_only"],
                        mode=cfg["mode"])
            tunnel_keys = ("mode", "hostname", "tunnel_token", "ngrok_token", "ngrok_domain")
            if not cfg["enabled"]:
                self._halt()
            elif turning_on or any(cfg[k] != before[k] for k in tunnel_keys):
                self._begin(takeover)
            else:
                if cfg["read_only"] != before["read_only"]:
                    self._listen(cfg)
                (self.awake.start if cfg["keep_awake"] else self.awake.stop)()
        return self.public()

    def regenerate(self) -> dict[str, Any]:
        update(token=secrets.token_urlsafe(24))
        audit.event("remote.token")
        return self.public()

    def _listen(self, cfg: dict[str, Any]) -> None:
        self.listener.stop()
        self.listener.start(cfg["read_only"])

    def _halt(self) -> None:
        """Everything off. The settings do not change."""
        self.active = False
        self.tunnel.stop()
        self.listener.stop()
        self.awake.stop()
        release_claim()
        self.claimed_at, self.taken, self.error, self._fails = 0, "", "", 0

    def _begin(self, takeover: bool = False) -> None:
        self._halt()
        self.displaced = ""
        self.tunnel.logs.clear()
        cfg = load()
        self.active = True
        self._watch()
        try:
            self._listen(cfg)
            if cfg["keep_awake"]:
                self.awake.start()
            if cfg["mode"] == "tailscale" and not self._claim(takeover):
                return
            self.tunnel.start(cfg)
        except RemoteError as e:
            self.error = str(e)
            raise

    def _claim(self, takeover: bool) -> bool:
        """Takes the Tailscale URL if it is free, or from another app when the user said so."""
        holder = tailscale_holder()
        if holder and holder != ME and takeover and holder != "other":
            write_claim()
            end = time.time() + TAKEOVER_WAIT
            while time.time() < end and holder and holder != ME and not self._stop.is_set():
                time.sleep(1)
                holder = tailscale_holder() if (read_claim() or {}).get("owner") == ME else holder
            if holder and holder != ME:  # an older version that does not know the claim: it is turned off there
                release_claim()
                self.taken = holder
                raise RemoteError("funnel_kept", holder)
        if holder and holder != ME:
            self.taken = holder
            return False
        self.taken = ""
        self.claimed_at = write_claim()
        return True

    # --- while it is on ---
    def _watch(self) -> None:
        if self._thread and self._thread.is_alive():
            return
        self._stop.clear()

        def loop() -> None:
            while not self._stop.wait(self.INTERVAL):
                try:
                    self.tick()
                except Exception:  # noqa: BLE001
                    log.exception("remote access check")

        self._thread = threading.Thread(target=loop, daemon=True, name="remote-watch")
        self._thread.start()

    def tick(self) -> str:
        """One look at everything: let go if another app took the URL, and open again what fell (the computer slept,
        the network dropped). Returns what it did."""
        if not self._op.acquire(blocking=False):
            return ""  # the user is changing something right now
        try:
            if not self.active:
                return ""
            cfg, t, now = load(), self.tunnel, time.time()
            if cfg["mode"] == "tailscale" and (other := displaced_by(read_claim(), self.claimed_at)):
                update(enabled=False)
                self._halt()
                self.displaced = other
                audit.event("remote.displaced", by=other)
                return "displaced"
            if not self.listener.running:
                try:
                    self._listen(cfg)
                    self.error = ""
                except RemoteError as e:
                    self.error = str(e)
                    return "server_failed"
            if t.running:
                if t.url and (cfg["mode"] not in ("quick", "named") or t.conns):
                    self._fails = 0
                stuck = (t.gone or (t.down_since and now - t.down_since > self.GRACE)
                         or (not t.url and not t.action_url and now - t.started_at > self.NO_URL))
                if not stuck:
                    return ""
            elif t.fatal or self.taken:
                return ""  # opening it again would not help; Settings says what to do
            if now < self._retry_at:
                return ""
            self._fails += 1
            self._retry_at = now + min(300, 5 * 2 ** min(self._fails, 6))
            t.stop()
            if cfg["mode"] == "tailscale" and not self._claim(False):
                return "taken"
            try:
                t.start(cfg)
            except RemoteError as e:
                self.error = str(e)
                return "tunnel_failed"
            self.error = ""
            return "tunnel_started"
        finally:
            self._op.release()

    def start_if_enabled(self) -> None:
        """When Lumina opens, in the background: it never delays the app."""
        if not load()["enabled"]:
            return

        def run() -> None:
            with self._op:
                try:
                    self._begin()
                except RemoteError as e:
                    log.warning("remote access: %s", e)

        threading.Thread(target=run, daemon=True, name="remote-start").start()

    def shutdown(self) -> None:
        """Lumina closes: the tunnel closes with it. The setting stays, so it comes back the next time."""
        self._stop.set()
        with self._op:
            self._halt()

    def install(self) -> dict[str, Any]:
        """Download cloudflared in the background."""
        if not self.installing:
            self.installing, self.error = True, ""

            def run() -> None:
                try:
                    install_cloudflared()
                except RemoteError as e:
                    self.error = str(e)
                except OSError as e:
                    log.warning("cloudflared: %s", e)
                    self.error = "download"
                finally:
                    self.installing = False

            threading.Thread(target=run, daemon=True, name="cloudflared").start()
        return self.public()


remote = Remote()


def selftest(url: str, timeout: float = 20) -> dict[str, Any]:
    """`initialize` and `tools/list` through the public URL, as an AI in the cloud does it."""
    def result(code: str, detail: Any = "", tools: int = 0) -> dict[str, Any]:
        token = load()["token"]
        return {"ok": not code, "code": code, "tools": tools, "detail": str(detail).replace(token, "•••")[:200]}

    def post(client: httpx.Client, body: dict[str, Any]) -> tuple[str, Any]:
        r = client.post(url, json=body, headers={"Accept": "application/json, text/event-stream"})
        if r.is_redirect:
            return "redirect", r.status_code
        if r.status_code == 404:
            return "bad_token", 404
        if r.status_code in (502, 503, 504, 530):
            return "tunnel_down", r.status_code
        if r.status_code != 200:
            return "http", r.status_code
        try:
            return "", r.json()["result"]
        except (ValueError, KeyError, TypeError):
            return "bad_body", ""

    hello = {"protocolVersion": "2025-06-18", "capabilities": {}, "clientInfo": {"name": "lumina-selftest", "version": "1"}}
    try:
        with httpx.Client(timeout=timeout, follow_redirects=False) as c:
            code, out = post(c, {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": hello})
            if not code:
                code, out = post(c, {"jsonrpc": "2.0", "id": 2, "method": "tools/list"})
            if code:
                return result(code, out)
            return result("", tools=len(out.get("tools") or []))
    except httpx.TimeoutException as e:
        return result("timeout", e)
    except httpx.HTTPError as e:
        low = str(e).lower()
        dns = any(w in low for w in ("name or service", "getaddrinfo", "nodename", "name resolution"))
        return result("dns" if dns else "tls" if "certificate" in low or "ssl" in low else "connect", e)
