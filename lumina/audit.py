"""Security audit log: one JSON line per security-relevant event, in ``logs/security.log``.

What goes in: requests refused by the host, origin or cross-site checks, MCP requests with a missing or wrong token,
settings that were changed (key names only, never values), data deletions, updates started from the app, and web
pages refused because they point at this computer or the local network. Never tokens, keys, transcripts or file
contents. Each line carries a UTC timestamp, so the log can be read next to other logs.

The file is rotated at 1 MB and 5 old files are kept (about 6 MB in total), so it never grows without limit.
"""

from __future__ import annotations

import json
import logging
import re
import threading
import time
from logging.handlers import RotatingFileHandler
from typing import Any

from .config import LOGS

_log = logging.getLogger("lumina.audit")
_log.propagate = False
_lock = threading.Lock()
_ready = False
_last: dict[str, float] = {}  # event key -> last time written, to keep floods (a page retrying) out of the log
_CTRL = re.compile(r"[\x00-\x1f\x7f]")


def _setup() -> None:
    global _ready
    with _lock:
        if _ready:
            return
        try:
            handler = RotatingFileHandler(LOGS / "security.log", maxBytes=1_000_000, backupCount=5, encoding="utf-8")
            handler.setFormatter(logging.Formatter("%(message)s"))
            _log.addHandler(handler)
            _log.setLevel(logging.INFO)
        except OSError:
            pass
        _ready = True


def _clean(v: Any) -> Any:
    """No control characters (log injection) and no huge values."""
    if isinstance(v, str):
        return _CTRL.sub(" ", v)[:300]
    if isinstance(v, list | tuple):
        return [_clean(x) for x in v][:50]
    if isinstance(v, dict):
        return {str(k)[:60]: _clean(x) for k, x in list(v.items())[:50]}
    return v


def event(action: str, outcome: str = "ok", throttle: float = 0, **fields: Any) -> None:
    """Write one event. ``throttle`` (seconds) skips the same action+fields if it was written that recently."""
    _setup()
    if throttle:
        key = action + json.dumps(fields, sort_keys=True, default=str)
        now = time.time()
        with _lock:
            if now - _last.get(key, 0) < throttle:
                return
            _last[key] = now
            if len(_last) > 500:
                _last.clear()
    record = {"ts": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "action": action, "outcome": outcome,
              **{k: _clean(v) for k, v in fields.items()}}
    try:
        _log.info(json.dumps(record, ensure_ascii=False, default=str))
    except Exception:  # noqa: BLE001 - logging never breaks a request
        pass
