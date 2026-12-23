"""Paths and user settings.

Everything Lumina stores lives in one data folder (default ``~/.lumina/data``, or ``LUMINA_DATA``):
settings.json, the SQLite database, the Chroma index, downloaded models and logs.
"""

from __future__ import annotations

import json
import os
import platform
import secrets
import threading
from pathlib import Path
from typing import Any

from . import __version__

VERSION = __version__


def data_dir() -> Path:
    env = os.environ.get("LUMINA_DATA")
    base = Path(env).expanduser() if env else Path.home() / ".lumina" / "data"
    base.mkdir(parents=True, exist_ok=True)
    return base


DATA = data_dir()
MODELS = DATA / "models"
BIN = DATA / "bin"
LOGS = DATA / "logs"
CHROMA = DATA / "chroma"
UPLOADS = DATA / "uploads"
for _d in (MODELS, BIN, LOGS, CHROMA, UPLOADS):
    _d.mkdir(parents=True, exist_ok=True)

DB_PATH = DATA / "lumina.db"
SETTINGS_PATH = DATA / "settings.json"
UI_DIR = Path(__file__).parent / "ui"

DEFAULT_PORT = 47770
BUILTIN_LLM_PORT = 47781

DEFAULTS: dict[str, Any] = {
    "first_run_done": False,
    "ui_language": "auto",  # auto | en | es
    "theme": "system",  # system | light | dark
    # generation
    "llm_provider": "builtin",  # builtin | ollama | lmstudio | llamacpp | openai
    "builtin_model": "gemma-4-e2b",  # gemma-4-e2b | gemma-4-e4b | gemma-4-12b
    "ollama_url": "http://127.0.0.1:11434",
    "ollama_model": "",
    "lmstudio_url": "http://127.0.0.1:1234",
    "lmstudio_model": "",
    "llamacpp_url": "http://127.0.0.1:9931",  # the Llama app (llama.app); a plain llama-server is tried on 8080 too
    "llamacpp_model": "",
    "llamacpp_key": "",
    "openai_url": "",
    "openai_model": "",
    "openai_key": "",
    "temperature": 0.3,
    # transcription
    "stt_engine": "auto",  # auto | parakeet | canary | whisper | embeddinggemma
    "whisper_size": "small",  # tiny | base | small | medium | large-v3-turbo
    "stt_language": "auto",  # auto or an ISO 639-1 code
    "mic_device": None,
    "system_audio": True,
    "partials": True,
    # meeting helpers
    "auto_enhance": True,
    "enhance_interval": 45,
    "live_assistance": True,
    "summary_style": "standard",  # standard | brief | class | minutes | actions | custom (Settings → Summary)
    "summary_custom": "",  # the custom layout; blank means standard
    "chat_attach_save": False,  # files attached in Ask Lumina are also kept in Sources
    "assist_web": True,  # live assistance searches the web when your sources do not answer
    "notes_view": "rows",  # rows (Cornell: each line with its note) | columns (side by side) | tabs
    "update_check": True,  # look for a newer version in the background and offer it in the app
    "memory_saver": True,  # unload models nobody is using, so Lumina stays small
    "notch_live": platform.system() == "Darwin",  # desktop app: the live transcript in the notch while recording
    # knowledge
    "embedding_dim": 768,
    "watched_folders": [],
    # chat
    "web_search": False,
    "brain_chat": True,        # Ask Lumina also searches brain's vault when brain is open
    "brain_autosave": False,   # save every finished meeting in brain's vault
    "brain_transcript": False, # include the transcript in the note saved in brain
    "openblocks_chat": True,   # Ask Lumina also searches the OpenBlocks vault
    "openblocks_autosave": False,    # save every finished meeting as a page in OpenBlocks
    "openblocks_transcript": False,  # include the transcript in the page saved in OpenBlocks
    "openblocks_vault": "",    # a vault folder for `openblocks mcp --vault` (empty: the one OpenBlocks opened last)
    "opencue_agent": "",       # the OpenCue agent last used for "Send to an agent"
    "search_provider": "duckduckgo",  # duckduckgo | searxng
    "searxng_url": "http://127.0.0.1:8888",
    # speech
    "tts_engine": "system",  # system | kokoro
    "tts_voice": "",
    # mcp
    "mcp_token": "",
}


SECRET_KEYS = ("openai_key", "llamacpp_key")  # shown to the UI masked


MAX_SETTING_CHARS = 20_000  # the longest text setting (a custom summary layout) is far below this


def valid_value(key: str, value: Any) -> bool:
    """A setting keeps the type of its default: booleans stay booleans, numbers numbers, text text, lists lists."""
    default = DEFAULTS.get(key)
    if default is None:  # mic_device: a device index, a name, or none
        return value is None or isinstance(value, int | str) and not isinstance(value, bool)
    if isinstance(default, bool):
        return isinstance(value, bool)
    if isinstance(default, int | float):
        return isinstance(value, int | float) and not isinstance(value, bool)
    if isinstance(default, str):
        return isinstance(value, str) and len(value) <= MAX_SETTING_CHARS
    if isinstance(default, list):
        return isinstance(value, list) and len(value) <= 500
    return True


class Settings:
    """Thread-safe JSON settings with defaults."""

    def __init__(self, path: Path = SETTINGS_PATH):
        self.path = path
        self._lock = threading.Lock()
        self._data: dict[str, Any] = {}
        self.load()

    def load(self) -> None:
        data: dict[str, Any] = {}
        if self.path.exists():
            try:
                data = json.loads(self.path.read_text("utf-8"))
            except (OSError, json.JSONDecodeError):
                data = {}
        merged = {**DEFAULTS, **{k: v for k, v in data.items() if k in DEFAULTS}}
        if not merged.get("mcp_token"):
            merged["mcp_token"] = secrets.token_urlsafe(24)
        self._data = merged
        self._save()

    def _save(self) -> None:
        tmp = self.path.with_suffix(".tmp")
        tmp.write_text(json.dumps(self._data, indent=2, ensure_ascii=False), "utf-8")
        try:
            os.chmod(tmp, 0o600)
        except OSError:
            pass
        tmp.replace(self.path)

    def get(self, key: str, default: Any = None) -> Any:
        with self._lock:
            return self._data.get(key, DEFAULTS.get(key, default))

    def all(self) -> dict[str, Any]:
        with self._lock:
            return dict(self._data)

    def public(self) -> dict[str, Any]:
        """Settings safe to send to the UI (API keys masked)."""
        d = self.all()
        for key in SECRET_KEYS:
            if d.get(key):
                d[key] = "••••" + d[key][-4:]
        return d

    def update(self, changes: dict[str, Any]) -> dict[str, Any]:
        """Known keys only (the MCP token is never set from outside) and each value of the same kind as its
        default; anything else raises ValueError before a single key is written."""
        if not isinstance(changes, dict):
            raise ValueError("settings must be an object")
        for k, v in changes.items():
            if k in DEFAULTS and k != "mcp_token" and not valid_value(k, v):
                raise ValueError(f"invalid value for {k}")
        with self._lock:
            for k, v in changes.items():
                if k not in DEFAULTS or k == "mcp_token":
                    continue
                if k in SECRET_KEYS and isinstance(v, str) and v.startswith("••••"):
                    continue
                self._data[k] = v
            self._save()
            return dict(self._data)


settings = Settings()


def system_info() -> dict[str, Any]:
    return {
        "app": os.environ.get("LUMINA_APP") == "1",
        "os": platform.system(),
        "arch": platform.machine(),
        "python": platform.python_version(),
        "version": VERSION,
        "data": str(DATA),
    }
