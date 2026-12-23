"""HTTP API + WebSocket + the web UI, served on 127.0.0.1 only."""

from __future__ import annotations

import asyncio
import contextlib
import hmac
import json
import logging
import os
import platform
import re
import shutil
import subprocess
import threading
import time
from pathlib import Path
from typing import Any

from fastapi import FastAPI, File, Form, HTTPException, Request, UploadFile, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse, JSONResponse, PlainTextResponse, Response, StreamingResponse
from pydantic import BaseModel

from . import __version__, audit, chat, chat_tools, export, integrations, llm, memory, tts
from .audio import list_inputs, request_permission
from .audio import permissions as audio_permissions
from .catalog import CATALOG, EU25, installed, languages_for, stt_choice
from .config import DATA, UI_DIR, UPLOADS, settings, system_info
from .db import db, new_id
from .downloads import downloads
from .embed import NotReady, embedder
from .enhance import SUMMARY_PRESETS
from .hub import hub
from .kb import kb
from .mcp_server import server as mcp
from .remote import RemoteError, remote, selftest
from .session import (
    begin_transcription,
    finish_meeting,
    run_enhance,
    save_to_brain,
    save_to_openblocks,
    sessions,
    transcribe_meeting_audio,
)
from .stt import engine
from .updater import updater

log = logging.getLogger("lumina.server")


class MeetingIn(BaseModel):
    title: str = ""
    tags: list[str] = []


class SourceIn(BaseModel):
    path: str
    watch: bool = True
    tags: list[str] = []


class NoteIn(BaseModel):
    title: str
    text: str
    tags: list[str] = []



def _watch_parent() -> None:
    """Started by the desktop app: if the app disappears (crash, force quit) this server goes with it,
    so no stray Python is left running."""
    if os.environ.get("LUMINA_APP") != "1":
        return
    parent = os.getppid()
    if parent <= 1:
        return

    def loop() -> None:
        import signal

        while True:
            time.sleep(3)
            if os.getppid() != parent:
                log.info("the desktop app is gone; closing")
                os.kill(os.getpid(), signal.SIGTERM if hasattr(signal, "SIGTERM") else signal.SIGINT)
                return

    threading.Thread(target=loop, daemon=True, name="parent-watch").start()


def running_models() -> dict[str, Any]:
    """What is loaded in memory right now (the UI offers a Stop button for each)."""
    return {
        "llm": llm.builtin.running(), "llm_model": llm.builtin.model_id if llm.builtin.running() else "",
        "stt": bool(engine.model_id), "stt_model": engine.model_id,
        "embeddings": embedder.loaded,
    }


def create_app(port: int) -> FastAPI:
    mcp_app = mcp.streamable_http_app(streamable_http_path="/", host="127.0.0.1")

    @contextlib.asynccontextmanager
    async def lifespan(app: FastAPI):
        hub.attach(asyncio.get_running_loop())
        downloads.listeners.append(lambda j: hub.publish({"type": "download", **j}))
        kb.listeners.append(lambda e: hub.publish({"type": "kb", "event": e.get("type", ""),
                                                   **{k: v for k, v in e.items() if k != "type"}}))
        threading.Thread(target=kb.start_watching, daemon=True).start()
        memory.start()
        updater.start_background()
        _watch_parent()
        remote.start_if_enabled()
        threading.Thread(target=kb.counts_warm, daemon=True).start()
        async with mcp.session_manager.run():
            yield
        await asyncio.to_thread(remote.shutdown)
        if sessions.current:
            sessions.current.stop()
        llm.shutdown()

    app = FastAPI(title="Lumina", version=__version__, lifespan=lifespan, docs_url=None, redoc_url=None)
    allowed_hosts = {f"127.0.0.1:{port}", f"localhost:{port}"}
    allowed_origins = {f"http://127.0.0.1:{port}", f"http://localhost:{port}", "tauri://localhost",
                       "http://tauri.localhost", "https://tauri.localhost"}
    if os.environ.get("LUMINA_DEV") == "1":  # the Vite dev server (web/: npm run dev)
        allowed_origins |= {"http://localhost:5178", "http://127.0.0.1:5178"}

    @app.middleware("http")
    async def guard(request: Request, call_next):
        # Only this machine, and only pages served by Lumina itself (blocks DNS rebinding and
        # cross-site requests from websites open in the browser).
        host = request.headers.get("host", "")
        path = request.url.path
        client = request.client.host if request.client else ""
        if host not in allowed_hosts:
            audit.event("request.refused", "denied", throttle=60, reason="host", host=host, path=path, client=client)
            return PlainTextResponse("forbidden host", status_code=403)
        origin = request.headers.get("origin")
        if path.startswith("/mcp"):
            token = str(settings.get("mcp_token") or "")
            auth = request.headers.get("authorization", "")
            given = auth[7:] if auth.lower().startswith("bearer ") else request.query_params.get("token", "")
            # constant-time comparison; an empty token never matches
            if not token or not given or not hmac.compare_digest(given.encode(), token.encode()):
                audit.event("mcp.auth", "denied", throttle=30, path=path, client=client)
                return PlainTextResponse("missing or wrong token", status_code=401)
        elif origin and origin not in allowed_origins:
            audit.event("request.refused", "denied", throttle=60, reason="origin", origin=origin, path=path)
            return PlainTextResponse("forbidden origin", status_code=403)
        elif (request.headers.get("sec-fetch-site") == "cross-site" and origin not in allowed_origins
              and path.startswith("/api")):
            # A request a browser sends from another site without an Origin header (an <img> or <script> tag,
            # a link): the API is never meant to answer those. Programs (brain, WorkStudio, agents) send no
            # Sec-Fetch-Site header and the desktop app sends its own origin, so they are not affected.
            audit.event("request.refused", "denied", throttle=60, reason="cross-site", path=path)
            return PlainTextResponse("forbidden cross-site request", status_code=403)
        resp = await call_next(request)
        resp.headers.setdefault("X-Content-Type-Options", "nosniff")
        resp.headers.setdefault("Referrer-Policy", "no-referrer")
        resp.headers.setdefault("Permissions-Policy", "camera=(), geolocation=(), payment=(), usb=(), microphone=()")
        resp.headers.setdefault("Cross-Origin-Resource-Policy", "same-origin")
        if path.startswith("/api") or path.startswith("/mcp"):
            # transcripts, notes and tokens: never kept in a browser or proxy cache
            resp.headers.setdefault("Cache-Control", "no-store")
        else:
            resp.headers.setdefault(
                "Content-Security-Policy",
                "default-src 'self'; img-src 'self' data: blob:; media-src 'self' blob: data:; "
                "style-src 'self' 'unsafe-inline'; font-src 'self'; connect-src 'self' ws://127.0.0.1:* "
                "ws://localhost:*; object-src 'none'; base-uri 'none'; form-action 'self'; "
                "frame-ancestors 'self' tauri://localhost http://tauri.localhost")
        return resp

    app.mount("/mcp", mcp_app)
    app.add_middleware(_McpSlash)

    # --- status & settings -------------------------------------------------------------------
    @app.get("/api/status")
    def status() -> dict[str, Any]:
        s = settings.all()
        upd = updater.state()
        return {
            "version": __version__,
            "system": system_info(),
            "settings": settings.public(),
            "models": {i.id: installed(i.id) for i in CATALOG.values()},
            "downloads": downloads.status(),
            "llm": llm.detect(),
            "llm_ready": llm.ready()[0],
            "stt_model": stt_choice(s["stt_engine"], s["stt_language"], s["whisper_size"]),
            "stt_loaded": engine.model_id,
            "embeddings_ready": embedder.ready,
            "tts_ready": tts.available(),
            "session": sessions.state(),
            "running": running_models(),
            "kb": kb.counts(),
            "index": kb.progress(),
            "update": {k: upd[k] for k in ("available", "latest", "state")},
            "port": port,
        }

    @app.post("/api/running/{name}/stop")
    def stop_running(name: str) -> dict[str, Any]:
        """Frees the memory of a model Lumina loaded. It loads again by itself the next time it is needed."""
        if name == "llm":
            llm.builtin.stop()
        elif name == "stt":
            if sessions.state():
                raise HTTPException(409, "A meeting is being recorded. End it first.")
            engine.unload()
        elif name == "embeddings":
            embedder.unload()
        else:
            raise HTTPException(404, "unknown model")
        return {"running": running_models()}

    @app.post("/api/running/llm/start")
    def start_llm() -> dict[str, Any]:
        """Loads the built-in notes model now, so the first answer is not slow."""
        if llm.effective_provider() != "builtin":
            raise HTTPException(400, "The built-in model is not the one selected in Settings.")
        try:
            llm.builtin.ensure(settings.get("builtin_model"))
        except llm.LLMError as e:
            raise HTTPException(400, str(e)) from e
        return {"running": running_models()}

    @app.get("/api/update")
    def update_state() -> dict[str, Any]:
        return updater.check()

    @app.post("/api/update/check")
    def update_check() -> dict[str, Any]:
        return updater.check(force=True)

    @app.post("/api/update")
    def update_apply() -> dict[str, Any]:
        if sessions.state():
            raise HTTPException(409, "A meeting is being recorded. End it first.")
        audit.event("update.apply", version=__version__)
        try:
            return updater.apply(port)
        except RuntimeError as e:
            raise HTTPException(400, str(e)) from e

    @app.post("/api/quit")
    async def quit_app(request: Request) -> dict:
        """The desktop app asks the backend it started to close."""
        if request.headers.get("x-lumina") != "1":
            raise HTTPException(403, "missing header")
        import signal

        def bye() -> None:
            time.sleep(0.3)
            os.kill(os.getpid(), signal.SIGTERM if hasattr(signal, "SIGTERM") else signal.SIGINT)

        threading.Thread(target=bye, daemon=True).start()
        return {"ok": True}

    @app.get("/api/settings")
    def get_settings() -> dict[str, Any]:
        return settings.public()

    @app.put("/api/settings")
    async def put_settings(request: Request) -> dict[str, Any]:
        changes = await request.json()
        before = settings.all()
        try:
            settings.update(changes)
        except ValueError as e:
            raise HTTPException(422, str(e)) from e
        audit.event("settings.change", keys=sorted(k for k in changes if k != "mcp_token"))
        if ("builtin_model" in changes and changes["builtin_model"] != before["builtin_model"]) or (
                changes.get("llm_provider") and changes["llm_provider"] != "builtin"):
            threading.Thread(target=llm.builtin.stop, daemon=True).start()
        if "embedding_dim" in changes and changes["embedding_dim"] != before["embedding_dim"]:
            threading.Thread(target=kb.reindex_all, kwargs={"force": True}, daemon=True).start()
        return settings.public()

    @app.get("/api/languages")
    def languages(engine_name: str = "") -> dict[str, Any]:
        e = engine_name or settings.get("stt_engine")
        langs = languages_for(e)
        return {"engine": e, "languages": sorted(langs), "eu25": EU25, "auto": e not in ("canary", "embeddinggemma"),
                "forced": e != "parakeet"}

    # --- models ----------------------------------------------------------------------------------
    @app.get("/api/models")
    def models() -> list[dict[str, Any]]:
        jobs = downloads.status()
        return [{**i.public(), "installed": installed(i.id), "job": jobs.get(i.id)} for i in CATALOG.values()]

    @app.post("/api/models/{item_id}/download")
    def download(item_id: str) -> dict[str, Any]:
        if item_id not in CATALOG:
            raise HTTPException(404, "unknown model")
        return downloads.start(item_id)

    @app.post("/api/models/{item_id}/cancel")
    def cancel(item_id: str) -> dict[str, bool]:
        downloads.cancel(item_id)
        return {"ok": True}

    @app.delete("/api/models/{item_id}")
    def remove_model(item_id: str) -> dict[str, bool]:
        if item_id not in CATALOG:
            raise HTTPException(404, "unknown model")
        if engine.model_id == item_id:
            engine.unload()
        if item_id == "embeddinggemma-2":
            embedder.unload()
        if item_id in ("llama-server", llm.builtin.model_id):
            llm.builtin.stop()
        downloads.remove(item_id)
        return {"ok": True}

    @app.get("/api/llm/models")
    def llm_models(provider: str) -> dict[str, Any]:
        return {"provider": provider, "models": llm.list_models(provider)}

    @app.post("/api/llm/test")
    def llm_test() -> dict[str, Any]:
        t = time.time()
        try:
            text = llm.complete([{"role": "user", "content": "Reply with the single word: ready"}], max_tokens=20)
            return {"ok": True, "text": text, "seconds": round(time.time() - t, 2)}
        except llm.LLMError as e:
            return {"ok": False, "error": str(e)}

    @app.get("/api/permissions")
    def get_permissions() -> dict[str, Any]:
        """macOS privacy permissions for recording, read without asking. Elsewhere nothing is needed."""
        if platform.system() != "Darwin":
            return {"needed": False}
        p = audio_permissions()
        if p is None:
            return {"needed": True, "helper": False}
        return {"needed": True, "helper": True, **p}

    @app.post("/api/permissions/request")
    async def ask_permission(request: Request) -> dict[str, Any]:
        """Show the macOS permission window once (first-run walkthrough or Settings). Recording never asks."""
        body = await request.json()
        kind = "system_audio" if body.get("kind") == "system_audio" else "microphone"
        if platform.system() != "Darwin":
            return {"needed": False}
        p = await asyncio.to_thread(request_permission, kind)
        if p is None:
            return {"needed": True, "helper": False}
        return {"needed": True, "helper": True, **p}

    @app.get("/api/audio/devices")
    def devices() -> dict[str, Any]:
        return {"inputs": list_inputs(), "system_audio": platform.system() in ("Darwin", "Windows", "Linux")}

    # --- meetings --------------------------------------------------------------------------------
    @app.get("/api/meetings")
    def list_meetings(q: str = "", tag: str = "", since: float = 0, until: float = 0) -> list[dict]:
        return db.meetings(q, tag, since, until)

    @app.post("/api/meetings")
    def create_meeting(body: MeetingIn) -> dict:
        return db.create_meeting(body.title, settings.get("stt_language"), body.tags)

    @app.get("/api/meetings/{mid}")
    def get_meeting(mid: str) -> dict:
        m = db.meeting(mid)
        if not m:
            raise HTTPException(404, "meeting not found")
        return {**m, "segments": db.segments(mid), "assists": db.assists(mid)}

    @app.patch("/api/meetings/{mid}")
    async def patch_meeting(mid: str, request: Request) -> dict:
        body = await request.json()
        fields = {k: v for k, v in body.items() if k in ("title", "tags", "cues", "enhanced", "summary")}
        db.update("meetings", mid, fields)
        m = db.meeting(mid)
        if m and m["status"] == "done" and any(k in fields for k in ("title", "cues", "enhanced", "summary")):
            kb.index_meeting(mid)
        return m or {}

    @app.delete("/api/meetings/{mid}")
    def delete_meeting(mid: str) -> dict:
        sessions.stop(mid)
        kb.remove_meeting(mid)
        m = db.meeting(mid)
        if m and m["audio"]:
            Path(m["audio"]).unlink(missing_ok=True)
        db.x("DELETE FROM meetings WHERE id=?", [mid])
        return {"ok": True}

    @app.post("/api/meetings/{mid}/start")
    def start(mid: str) -> dict:
        try:
            return sessions.start(mid)
        except Exception as e:  # noqa: BLE001
            raise HTTPException(409, str(e)) from e

    @app.post("/api/meetings/{mid}/pause")
    async def pause(mid: str, request: Request) -> dict:
        body = await request.json()
        if sessions.current and sessions.current.meeting_id == mid:
            sessions.current.pause(bool(body.get("paused")))
        return {"ok": True}

    @app.post("/api/meetings/{mid}/stop")
    def stop(mid: str) -> dict:
        sessions.stop(mid)
        return {"ok": True}

    @app.post("/api/meetings/{mid}/enhance")
    def enhance_now(mid: str) -> dict:
        s = sessions.current
        if s and s.meeting_id == mid:
            threading.Thread(target=s.enhance_now, daemon=True).start()
        else:
            threading.Thread(target=run_enhance, args=(mid,), daemon=True).start()
        return {"ok": True}

    @app.post("/api/meetings/{mid}/summarize")
    async def summarize(mid: str, request: Request) -> dict:
        """Writes the summary again (and the title if there is none), then indexes the meeting. Optional body:
        {"instructions": "how the user wants it", "preset": "expand|shorten|simplify|formal|actions"}."""
        if not db.meeting(mid):
            raise HTTPException(404, "meeting not found")
        try:
            body = await request.json()
        except ValueError:
            body = {}
        body = body if isinstance(body, dict) else {}
        preset = str(body.get("preset") or "")
        if preset and preset not in SUMMARY_PRESETS:
            raise HTTPException(400, "unknown preset")
        instructions = str(body.get("instructions") or "")[:1200]
        threading.Thread(target=finish_meeting, args=(mid,), kwargs={"instructions": instructions, "preset": preset},
                         daemon=True).start()
        return {"ok": True}

    # --- the family of apps: brain, OpenCue, AI WorkStudio ----------------------------------------------------
    @app.get("/api/integrations")
    def integrations_status() -> dict[str, Any]:
        return integrations.status()

    @app.post("/api/integrations/{app_id}/open")
    def integrations_open(app_id: str) -> dict:
        try:
            integrations.open_app(app_id)
        except integrations.IntegrationError as e:
            raise HTTPException(409, str(e)) from e
        return {"ok": True}

    @app.post("/api/meetings/{mid}/brain")
    def meeting_to_brain(mid: str) -> dict:
        """Saves (or updates) the meeting as a note in brain's vault. Answers when it is written."""
        if not db.meeting(mid):
            raise HTTPException(404, "meeting not found")
        path = save_to_brain(mid)
        if not path:
            raise HTTPException(409, "brain could not save the meeting (see the notice).")
        return {"ok": True, "path": path}

    @app.post("/api/meetings/{mid}/openblocks")
    def meeting_to_openblocks(mid: str) -> dict:
        """Saves (or updates) the meeting as a page in the OpenBlocks vault. Answers when it is written."""
        if not db.meeting(mid):
            raise HTTPException(404, "meeting not found")
        path = save_to_openblocks(mid)
        if not path:
            raise HTTPException(409, "OpenBlocks could not save the meeting (see the notice).")
        return {"ok": True, "path": path}

    @app.post("/api/chats/{cid}/messages/{mid}/openblocks")
    def answer_to_openblocks(cid: str, mid: str) -> dict:
        """Saves one answer of Ask Lumina (with its question and sources) as a page in the OpenBlocks vault."""
        msg = db.one("SELECT * FROM messages WHERE id=? AND chat_id=? AND role='assistant'", [mid, cid])
        if not msg:
            raise HTTPException(404, "answer not found")
        asked = db.one("SELECT content FROM messages WHERE chat_id=? AND role='user' AND created<=? "
                       "ORDER BY created DESC LIMIT 1", [cid, msg["created"]])
        path, content = integrations.openblocks_chat_note((asked or {}).get("content", ""), msg["content"],
                                                          msg.get("sources") or [])
        try:
            integrations.openblocks_write(path, content)
        except integrations.IntegrationError as e:
            raise HTTPException(409, str(e)) from e
        return {"ok": True, "path": path}

    @app.post("/api/meetings/{mid}/opencue")
    async def meeting_to_opencue(mid: str, request: Request) -> dict:
        """Sends the meeting (summary, decisions, action items) to an OpenCue agent. The reply arrives as an
        `opencue` event, since an agent can take minutes."""
        m = db.meeting(mid)
        if not m:
            raise HTTPException(404, "meeting not found")
        body = await request.json()
        agent = str(body.get("agent") or "").strip()
        if not agent:
            raise HTTPException(400, "choose an agent")
        message = integrations.meeting_message(m, str(body.get("message") or "")[:2000])

        def run() -> None:
            hub.publish({"type": "opencue", "meeting_id": mid, "agent": agent, "state": "sending"})
            try:
                reply = integrations.opencue_send(agent, message)
                hub.publish({"type": "opencue", "meeting_id": mid, "agent": agent, "state": "done", "text": reply})
            except integrations.IntegrationError as e:
                hub.publish({"type": "opencue", "meeting_id": mid, "agent": agent, "state": "error", "text": str(e)})

        threading.Thread(target=run, daemon=True, name="opencue-send").start()
        return {"ok": True}

    @app.post("/api/meetings/{mid}/retranscribe")
    def retranscribe(mid: str) -> dict:
        """Transcribes an imported recording again (for example after changing the speech model or language)."""
        m = db.meeting(mid)
        if not m:
            raise HTTPException(404, "meeting not found")
        if not m["audio"] or not Path(m["audio"]).exists():
            raise HTTPException(409, "The recording of this meeting is no longer on disk.")
        if not begin_transcription(mid):  # the notice goes out now, before the model loads
            raise HTTPException(409, "This recording is already being transcribed.")
        threading.Thread(target=transcribe_meeting_audio, args=(mid, True), daemon=True).start()
        return {"ok": True}

    @app.get("/api/meetings/{mid}/audio")
    def meeting_audio(mid: str) -> FileResponse:
        m = db.meeting(mid)
        if not m or not m["audio"] or not Path(m["audio"]).exists():
            raise HTTPException(404, "no recording")
        return FileResponse(m["audio"])

    @app.post("/api/meetings/{mid}/assists/{aid}/seen")
    def assist_seen(mid: str, aid: str) -> dict:
        db.x("UPDATE assists SET seen=1 WHERE id=? AND meeting_id=?", [aid, mid])
        return {"ok": True}

    @app.post("/api/meetings/import")
    async def import_audio(file: UploadFile = File(...)) -> dict:
        name = re.sub(r"[^\w.\- ]", "_", Path(file.filename or "recording").name)[:120]
        dest = UPLOADS / f"{new_id()}_{name}"
        await _save_upload(file, dest, MAX_RECORDING_BYTES, name)
        m = db.create_meeting("", settings.get("stt_language"), ["imported"])
        db.update("meetings", m["id"], {"cues": "", "audio": str(dest)})
        # "Transcribing…" shows as soon as the meeting opens, not when the speech model has loaded
        begin_transcription(m["id"])
        threading.Thread(target=transcribe_meeting_audio, args=(m["id"], True), daemon=True).start()
        return db.meeting(m["id"]) or m

    @app.get("/api/meetings/{mid}/export")
    def export_meeting(mid: str, format: str = "md") -> Response:  # noqa: A002
        m = db.meeting(mid)
        if not m:
            raise HTTPException(404, "meeting not found")
        base = re.sub(r"[^\w\- ]", "", m["title"] or "meeting").strip().replace(" ", "-")[:60] or "meeting"
        kinds = {"md": (export.markdown, "text/markdown"), "txt": (export.transcript, "text/plain"),
                 "json": (export.as_json, "application/json"), "srt": (export.srt, "application/x-subrip")}
        if format not in kinds:
            raise HTTPException(400, "unknown format")
        fn, mime = kinds[format]
        return Response(fn(mid), media_type=f"{mime}; charset=utf-8",
                        headers={"Content-Disposition": f'attachment; filename="{base}.{format}"'})

    @app.get("/api/tags")
    def tags() -> list[str]:
        out: set[str] = set()
        for m in db.q("SELECT tags FROM meetings"):
            out.update(m["tags"] or [])
        for s in db.q("SELECT tags FROM sources"):
            out.update(s["tags"] or [])
        return sorted(out)

    # --- sources ---------------------------------------------------------------------------------
    @app.get("/api/sources")
    def list_sources() -> list[dict]:
        rows = db.q("SELECT id,kind,path,parent,title,ext,tags,added,mtime,size,chunks,status,error,watch FROM sources "
                    "ORDER BY added DESC")
        return rows

    @app.post("/api/sources")
    def add_source(body: SourceIn) -> dict:
        try:
            return kb.add_path(body.path, body.watch, body.tags)
        except FileNotFoundError as e:
            raise HTTPException(404, f"Not found: {e}") from e

    @app.post("/api/sources/upload")
    async def upload(files: list[UploadFile] = File(...)) -> list[dict]:
        out = []
        for f in files:
            name = re.sub(r"[^\w.\- ]", "_", Path(f.filename or "file").name)[:150]
            dest = UPLOADS / f"{new_id()}_{name}"
            await _save_upload(f, dest, MAX_SOURCE_BYTES, name)
            row = kb.add_path(str(dest), False, [])
            db.update("sources", row["id"], {"title": name})
            out.append(db.one("SELECT * FROM sources WHERE id=?", [row["id"]]))
        return out

    @app.post("/api/notes")
    def add_note(body: NoteIn) -> dict:
        return kb.add_note(body.title, body.text, body.tags)

    @app.post("/api/sources/web/preview")
    def web_preview(body: dict) -> dict:
        """Reads a page before it is saved, so the user can choose between its text and a summary."""
        from . import webpage

        try:
            page = webpage.fetch(str(body.get("url") or ""))
        except webpage.PageError as e:
            raise HTTPException(422, str(e)) from e
        return {"url": page["url"], "title": page["title"], "kind": page["kind"], "chars": len(page["text"]),
                "excerpt": page["text"][:400]}

    @app.post("/api/sources/web")
    def web_add(body: dict) -> dict:
        """Saves a web page as a source: its readable text (`mode: content`) or a summary by the notes model."""
        from . import webpage

        mode = body.get("mode") or "content"
        if mode not in ("content", "summary"):
            raise HTTPException(400, "mode is content or summary")
        tags = [str(x) for x in body.get("tags") or []]
        try:
            page = webpage.fetch(str(body.get("url") or ""))
        except webpage.PageError as e:
            raise HTTPException(422, str(e)) from e
        if mode == "content":
            return kb.add_web(page["url"], page["title"], page["text"], tags, mode="content")
        ok, why = llm.ready()
        if not ok:
            raise HTTPException(409, why)
        row = kb.add_web(page["url"], page["title"], "", tags, status="summarizing", mode="summary")

        def write() -> None:
            try:
                kb.add_web(page["url"], page["title"], webpage.summarize(page), tags, mode="summary")
            except (webpage.PageError, llm.LLMError) as e:
                db.update("sources", row["id"], {"status": "error", "error": f"Summary failed: {e}"})
                kb._emit({"type": "source", "id": row["id"], "status": "error"})

        threading.Thread(target=write, daemon=True, name="web-summary").start()
        return row

    @app.get("/api/sources/{sid}")
    def get_source(sid: str) -> dict:
        row = db.one("SELECT * FROM sources WHERE id=?", [sid])
        if not row:
            raise HTTPException(404, "not found")
        return row

    @app.patch("/api/sources/{sid}")
    async def patch_source(sid: str, request: Request) -> dict:
        body = await request.json()
        row = db.one("SELECT * FROM sources WHERE id=?", [sid])
        if not row:
            raise HTTPException(404, "not found")
        fields = {k: v for k, v in body.items() if k in ("tags", "title", "text")}
        db.update("sources", sid, fields)
        if row["kind"] == "folder" and "tags" in fields:
            for child in db.q("SELECT id FROM sources WHERE parent=?", [sid]):
                db.update("sources", child["id"], {"tags": fields["tags"]})
                kb.enqueue(child["id"])
        elif row["kind"] != "folder":
            kb.enqueue(sid)
        return db.one("SELECT * FROM sources WHERE id=?", [sid]) or {}

    @app.delete("/api/sources/{sid}")
    def delete_source(sid: str) -> dict:
        row = db.one("SELECT parent FROM sources WHERE id=?", [sid])
        if row and row["parent"] and db.one("SELECT id FROM sources WHERE id=?", [row["parent"]]):
            kb.exclude(sid)  # a file of a watched folder: taken out, so the next scan does not bring it back
        else:
            kb.remove(sid)
        return {"ok": True}

    @app.post("/api/sources/{sid}/reindex")
    def reindex(sid: str) -> dict:
        """Index again, asked by the user: it goes before background work and always embeds again."""
        row = db.one("SELECT * FROM sources WHERE id=?", [sid])
        if not row:
            raise HTTPException(404, "not found")
        if row["kind"] == "folder":
            def rescan() -> None:
                for c in db.q("SELECT id FROM sources WHERE parent=? AND status!='excluded'", [sid]):
                    kb.enqueue(c["id"], force=True, urgent=True)
                kb._scan_folder(sid, Path(row["path"]))

            threading.Thread(target=rescan, daemon=True).start()
        elif row["status"] == "excluded":
            kb.include(sid)  # a file taken out of its folder comes back
        else:
            kb.enqueue(sid, force=True, urgent=True)
        return {"ok": True, "status": (db.one("SELECT status FROM sources WHERE id=?", [sid]) or {}).get("status", "")}

    @app.post("/api/reindex")
    def reindex_all() -> dict:
        return {"queued": kb.reindex_all(force=True)}

    @app.get("/api/index")
    def index_progress() -> dict:
        return kb.progress()

    # --- delete data -------------------------------------------------------------------------------
    @app.delete("/api/data/{what}")
    def delete_data(what: str) -> dict[str, Any]:
        """Settings → Delete: all chats, all sources, all meetings, or all of them. Settings and downloaded models stay."""
        if what not in ("chats", "sources", "meetings", "all"):
            raise HTTPException(404, "unknown data")
        if what in ("meetings", "all") and sessions.state():
            raise HTTPException(409, "A meeting is being recorded. End it first.")
        out: dict[str, int] = {}
        audit.event("data.delete", what=what)
        if what in ("chats", "all"):
            out["chats"] = len(db.q("SELECT id FROM chats"))
            for a in db.q("SELECT id FROM attachments"):
                chat_tools.remove_attachment(a["id"])  # files kept in Sources stay
            db.x("DELETE FROM chats")
        if what in ("sources", "all"):
            out["sources"] = kb.clear_sources()
        if what in ("meetings", "all"):
            out["meetings"] = kb.clear_meetings()
            kb.clear_old_uploads()
        return {"deleted": out, "kb": kb.counts()}

    # --- the notch (desktop app) -----------------------------------------------------------------------
    @app.get("/api/notch")
    def notch() -> dict[str, Any]:
        """What the desktop app shows in the notch: whether a meeting is being recorded and its latest words."""
        cur = sessions.current
        base: dict[str, Any] = {"enabled": bool(settings.get("notch_live")), "recording": False}
        if not cur or cur.stop_flag.is_set():
            return base
        m = db.meeting(cur.meeting_id) or {}
        return {**base, "recording": True, "paused": cur.paused, "meeting_id": cur.meeting_id,
                "title": m.get("title", ""), "elapsed": round(cur.clock(), 1),
                "lines": list(cur.recent)[-6:], "speaking": dict(cur.speaking)}

    @app.get("/api/search")
    def search(q: str, k: int = 10, scope: str = "all") -> list[dict]:
        cols = ("documents", "meetings", "notes") if scope == "all" else (scope,)
        try:
            return kb.search(q, k=k, collections=cols)
        except NotReady as e:
            raise HTTPException(409, str(e)) from e

    @app.post("/api/open")
    async def open_path(request: Request) -> dict:
        """Reveal a source file in the system file manager."""
        body = await request.json()
        row = db.one("SELECT path FROM sources WHERE id=?", [body.get("id", "")])
        if not row or not row["path"] or not Path(row["path"]).exists():
            raise HTTPException(404, "not found")
        p = row["path"]
        if platform.system() == "Darwin":
            subprocess.Popen(["open", "-R", p])
        elif platform.system() == "Windows":
            subprocess.Popen(["explorer", "/select,", p])
        else:
            subprocess.Popen(["xdg-open", str(Path(p).parent)])
        return {"ok": True}

    @app.post("/api/open-privacy")
    async def open_privacy(request: Request) -> dict:
        """Open the OS privacy pane for the microphone or screen/system audio recording."""
        body = await request.json()
        what = body.get("what", "screen")
        if platform.system() == "Darwin":
            pane = "Privacy_Microphone" if what == "mic" else "Privacy_ScreenCapture"
            subprocess.Popen(["open", f"x-apple.systempreferences:com.apple.preference.security?{pane}"])
        elif platform.system() == "Windows":
            subprocess.Popen(["explorer", "ms-settings:privacy-microphone"])
        return {"ok": True}

    @app.post("/api/pick")
    async def pick(request: Request) -> dict:
        """Native file/folder chooser (the UI runs in a browser or webview without one)."""
        body = await request.json()
        folder = body.get("type") == "folder"
        return {"path": await asyncio.to_thread(_native_pick, folder)}

    # --- chat --------------------------------------------------------------------------------------
    @app.get("/api/chats")
    def chats() -> list[dict]:
        return db.q("SELECT * FROM chats ORDER BY updated DESC")

    @app.post("/api/chats")
    async def new_chat(request: Request) -> dict:
        body = await request.json() if (await request.body()) else {}
        return db.create_chat(body.get("title", ""), body.get("meeting_id"))

    @app.get("/api/chats/{cid}")
    def get_chat(cid: str) -> dict:
        c = db.one("SELECT * FROM chats WHERE id=?", [cid])
        if not c:
            raise HTTPException(404, "chat not found")
        return {**c, "messages": db.q("SELECT * FROM messages WHERE chat_id=? ORDER BY created", [cid]),
                "attachments": [chat_tools.public(a) for a in chat_tools.chat_attachments(cid)]}

    @app.patch("/api/chats/{cid}")
    async def rename_chat(cid: str, request: Request) -> dict:
        body = await request.json()
        title = str(body.get("title", "")).strip()[:120]
        if not title or not db.one("SELECT id FROM chats WHERE id=?", [cid]):
            raise HTTPException(400, "a title is needed")
        db.update("chats", cid, {"title": title})
        return db.one("SELECT * FROM chats WHERE id=?", [cid]) or {}

    @app.delete("/api/chats/{cid}")
    def delete_chat(cid: str) -> dict:
        for a in chat_tools.chat_attachments(cid):
            chat_tools.remove_attachment(a["id"])
        db.x("DELETE FROM chats WHERE id=?", [cid])
        return {"ok": True}

    @app.post("/api/chats/{cid}/attachments")
    async def attach(cid: str, files: list[UploadFile] = File(...), save: str = Form("0")) -> list[dict]:
        """Files for Ask Lumina to read (documents, or audio and video it transcribes); `save` also keeps them in
        Sources."""
        if not db.one("SELECT id FROM chats WHERE id=?", [cid]):
            raise HTTPException(404, "chat not found")
        chat_tools.ATTACH_DIR.mkdir(parents=True, exist_ok=True)
        out = []
        for f in files:
            name = re.sub(r"[^\w.\- ]", "_", Path(f.filename or "file").name)[:150] or "file"
            if not chat_tools.accepts(name):
                raise HTTPException(415, f"Lumina cannot read {name}: use PDF, Word, PowerPoint, Excel, text or audio.")
            dest = chat_tools.ATTACH_DIR / f"{new_id()}_{name}"
            size = 0
            with open(dest, "wb") as fh:
                while chunk := await f.read(1 << 20):
                    size += len(chunk)
                    if size > chat_tools.MAX_ATTACH_BYTES:
                        fh.close()
                        dest.unlink(missing_ok=True)
                        raise HTTPException(413, f"{name} is larger than 200 MB.")
                    fh.write(chunk)
            out.append(chat_tools.public(chat_tools.add_attachment(cid, name, dest, save in ("1", "true", "on"))))
        return out

    @app.delete("/api/chats/{cid}/attachments/{aid}")
    def detach(cid: str, aid: str) -> dict:
        if db.one("SELECT id FROM attachments WHERE id=? AND chat_id=?", [aid, cid]):
            chat_tools.remove_attachment(aid)
        return {"ok": True}

    @app.post("/api/chats/{cid}/attachments/{aid}/keep")
    def keep_attachment(cid: str, aid: str) -> dict:
        att = db.one("SELECT * FROM attachments WHERE id=? AND chat_id=?", [aid, cid])
        if not att:
            raise HTTPException(404, "attachment not found")
        if att["status"] != "ready":
            db.update("attachments", aid, {"save": 1})  # kept as soon as it has been read
        else:
            chat_tools.keep_in_sources(att)
        return chat_tools.public(db.one("SELECT * FROM attachments WHERE id=?", [aid]) or att)

    @app.post("/api/chats/{cid}/messages/{mid}/actions/{index}")
    async def chat_action(cid: str, mid: str, index: int, request: Request) -> dict:
        """A click on an action card: confirm (a deletion), undo, or dismiss."""
        body = await request.json()
        try:
            return chat_tools.apply(cid, mid, index, str(body.get("op", "")))
        except KeyError as e:
            raise HTTPException(404, "action not found") from e
        except ValueError as e:
            raise HTTPException(409, str(e)) from e

    @app.post("/api/chats/{cid}/messages")
    async def send(cid: str, request: Request) -> StreamingResponse:
        body = await request.json()
        text = str(body.get("text", "")).strip()
        if not text:
            raise HTTPException(400, "empty message")
        web = body.get("web")
        use_brain = body.get("brain")
        use_openblocks = body.get("openblocks")

        def gen():
            inner = chat.answer(cid, text, web, bool(body.get("replace_last")), use_brain,
                                [str(x) for x in body.get("attachments") or []], use_openblocks)
            try:
                for ev in inner:
                    yield f"data: {json.dumps(ev, ensure_ascii=False)}\n\n"
            except Exception as e:  # noqa: BLE001
                log.exception("chat failed")
                yield f"data: {json.dumps({'type': 'error', 'text': str(e)})}\n\n"
            finally:
                inner.close()  # the browser closed the stream (Stop): the model stops and the partial answer is kept

        return StreamingResponse(gen(), media_type="text/event-stream",
                                 headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})

    # --- speech out --------------------------------------------------------------------------------
    @app.post("/api/tts")
    async def speak(request: Request) -> Response:
        body = await request.json()
        if not tts.available():
            raise HTTPException(409, "Kokoro is not downloaded")
        wav = await asyncio.to_thread(tts.speak, str(body.get("text", "")), body.get("lang", "en"),
                                      settings.get("tts_voice"))
        return Response(wav, media_type="audio/wav")

    @app.get("/api/tts/voices")
    def voices() -> dict:
        return tts.VOICES

    # --- agents ------------------------------------------------------------------------------------
    @app.get("/api/agents")
    def agents() -> dict:
        import sys

        exe = shutil.which("lumina") or str(Path.home() / ".local" / "bin" / "lumina")
        return {
            "stdio": {"command": exe, "args": ["mcp"]},
            "http": {"url": f"http://127.0.0.1:{port}/mcp", "token": settings.get("mcp_token")},
            "python": sys.executable,
            "data": str(DATA),
        }

    # MCP by URL (remote.py): off until the user turns it on here
    @app.get("/api/remote")
    def remote_state() -> dict[str, Any]:
        return remote.public()

    @app.post("/api/remote")
    def remote_set(body: dict[str, Any]) -> dict[str, Any]:
        try:
            return remote.configure(body)
        except RemoteError as e:
            raise HTTPException(400, str(e)) from e

    @app.post("/api/remote/token")
    def remote_token() -> dict[str, Any]:
        return remote.regenerate()

    @app.post("/api/remote/test")
    def remote_test() -> dict[str, Any]:
        url = remote.public()["url"]
        if not url:
            raise HTTPException(409, "the URL is not ready")
        return selftest(url)

    @app.post("/api/remote/install")
    def remote_install() -> dict[str, Any]:
        return remote.install()

    # --- websocket -----------------------------------------------------------------------------------
    @app.websocket("/api/live")
    async def live(ws: WebSocket):
        origin = ws.headers.get("origin")
        if ws.headers.get("host", "") not in allowed_hosts or (origin and origin not in allowed_origins):
            await ws.close(code=4403)
            return
        await ws.accept()
        q = hub.subscribe()
        try:
            await ws.send_json({"type": "hello", "session": sessions.state(), "downloads": downloads.status()})
            while True:
                ev = await q.get()
                await ws.send_json(ev)
        except (WebSocketDisconnect, RuntimeError):
            pass
        finally:
            hub.unsubscribe(q)

    # --- UI ------------------------------------------------------------------------------------------
    @app.get("/{path:path}", include_in_schema=False)
    def ui(path: str) -> Response:
        if path.startswith("api/"):
            raise HTTPException(404)
        target = (UI_DIR / path).resolve()
        if path and target.is_file() and UI_DIR.resolve() in target.parents:
            headers = {"Cache-Control": "public, max-age=31536000, immutable"} if path.startswith("assets/") else {}
            return FileResponse(target, headers=headers)
        index = UI_DIR / "index.html"
        if index.exists():
            return FileResponse(index, headers={"Cache-Control": "no-cache"})
        return JSONResponse({"error": "UI not built. Run: cd web && npm install && npm run build"}, status_code=500)

    return app


MAX_SOURCE_BYTES = 500 * 1024 * 1024  # a file dropped into Sources
MAX_RECORDING_BYTES = 4 * 1024 * 1024 * 1024  # an imported recording (hours of video can be large)


async def _save_upload(f: UploadFile, dest: Path, limit: int, name: str) -> None:
    """Copy an uploaded file to disk in 1 MB pieces, stopping (and deleting the part written) past `limit`."""
    size = 0
    try:
        with open(dest, "wb") as fh:
            while chunk := await f.read(1 << 20):
                size += len(chunk)
                if size > limit:
                    raise HTTPException(413, f"{name} is larger than {limit // (1024 * 1024)} MB.")
                fh.write(chunk)
    except BaseException:
        dest.unlink(missing_ok=True)
        raise


class _McpSlash:
    """Agents call /mcp without the trailing slash; serve it the same as /mcp/."""

    def __init__(self, app):  # noqa: ANN001
        self.app = app

    async def __call__(self, scope, receive, send):  # noqa: ANN001
        if scope["type"] == "http" and scope.get("path") == "/mcp":
            scope = dict(scope, path="/mcp/", raw_path=b"/mcp/")
        await self.app(scope, receive, send)


def _native_pick(folder: bool) -> str:
    sysname = platform.system()
    try:
        if sysname == "Darwin":
            what = "folder" if folder else "file"
            r = subprocess.run(["osascript", "-e", f'POSIX path of (choose {what} with prompt "Lumina")'],
                               capture_output=True, text=True, timeout=600)
            return r.stdout.strip()
        if sysname == "Windows":
            if folder:
                ps = ("Add-Type -AssemblyName System.Windows.Forms;$d=New-Object System.Windows.Forms.FolderBrowserDialog;"
                      "if($d.ShowDialog() -eq 'OK'){$d.SelectedPath}")
            else:
                ps = ("Add-Type -AssemblyName System.Windows.Forms;$d=New-Object System.Windows.Forms.OpenFileDialog;"
                      "if($d.ShowDialog() -eq 'OK'){$d.FileName}")
            r = subprocess.run(["powershell", "-NoProfile", "-STA", "-Command", ps], capture_output=True, text=True,
                               timeout=600)
            return r.stdout.strip()
        for cmd in (["zenity", "--file-selection"] + (["--directory"] if folder else []),
                    ["kdialog", "--getexistingdirectory" if folder else "--getopenfilename", str(Path.home())]):
            if shutil.which(cmd[0]):
                r = subprocess.run(cmd, capture_output=True, text=True, timeout=600)
                return r.stdout.strip()
    except (OSError, subprocess.TimeoutExpired):
        return ""
    return ""
