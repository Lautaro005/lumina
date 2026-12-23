"""Open Lumina with made-up meetings, sources and chats, away from your real data.

    uv run python scripts/demo.py            # http://127.0.0.1:8799
    uv run python scripts/demo.py --reset    # start again from the example data
    uv run python scripts/demo.py --lang es  # interface and examples in Spanish
    uv run python scripts/demo.py --setup    # show the first-run walkthrough

Everything lives in ~/.lumina-demo (~/.lumina-demo-es with --lang es, or --data).
The folder of the installed app, ~/.lumina, is never read or written.
The other apps of the family are the real ones: "Save to brain" or "Save to OpenBlocks" write to them.
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
MARK = ".lumina-demo"  # --reset only deletes a folder this script made
DAY = 86400


def seed(lang: str) -> None:
    from demo_data import EN, ES

    from lumina.config import settings
    from lumina.db import DB, new_id

    demo = ES if lang == "es" else EN
    db, now = DB(), time.time()

    def meeting(title, tags, started, duration, cues="", enhanced=(), auto=(), summary=None, segments=(), assists=()):
        m = db.create_meeting(title, tags=list(tags))
        blocks = [{"cue": c, "text": x} for c, x in enhanced] + [{"cue": c, "text": x, "auto": True} for c, x in auto]
        db.update("meetings", m["id"], {
            "created": started, "started": started, "ended": started + duration, "duration": duration, "status": "done",
            "cues": cues, "enhanced": blocks, "summary": summary or {}, "indexed": started + duration,
        })
        for i, (who, text) in enumerate(segments):
            db.add_segment(m["id"], who, i * 14.0, i * 14.0 + 12, text)
        for q, a, sources in assists:
            db.x("INSERT INTO assists(id, meeting_id, created, question, answer, sources, seen) VALUES(?,?,?,?,?,?,1)",
                 (new_id(), m["id"], started, q, a, json.dumps(sources)))
        return m["id"]

    for title, tags, overview, seconds, days in reversed(demo["short"]):
        meeting(title, tags, now - days * DAY, seconds, summary={"overview": overview})
    meeting(started=now - 2 * DAY, duration=3125, **demo["class"])
    first = meeting(started=now - 3 * 3600, duration=2561, **demo["budget"])

    for title, tags, text in demo["notes"]:
        db.x("INSERT INTO sources(id, kind, title, tags, added, status, text, chunks) VALUES(?,?,?,?,?,?,?,1)",
             (new_id(), "note", title, json.dumps(tags), now - DAY, "ready", text))
    question, answer = demo["chat"]
    chat = db.create_chat(question)
    db.add_message(chat["id"], "user", question)
    db.add_message(chat["id"], "assistant", answer,
                   [{"n": 1, "title": demo["budget"]["title"], "kind": "meetings", "meeting_id": first},
                    {"n": 2, "title": demo["notes"][0][0], "kind": "notes"}])
    settings.update({"first_run_done": True})


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--port", type=int, default=8799)
    p.add_argument("--data", type=Path, help="where the demo keeps its data")
    p.add_argument("--lang", choices=["auto", "en", "es"], default="auto")
    p.add_argument("--reset", action="store_true", help="delete the demo data and create it again")
    p.add_argument("--setup", action="store_true", help="show the first-run walkthrough")
    a = p.parse_args()

    default = Path.home() / (".lumina-demo-es" if a.lang == "es" else ".lumina-demo")
    data = (a.data or default).expanduser().resolve()
    if data.exists() and any(data.iterdir()) and not (data / MARK).exists():
        sys.exit(f"{data} already has files that this script did not make. Choose another folder with --data.")
    if a.reset and data.exists():
        shutil.rmtree(data)
    fresh = not (data / MARK).exists()
    data.mkdir(parents=True, exist_ok=True)
    (data / MARK).touch()

    os.environ["LUMINA_DATA"] = str(data)  # before any lumina import: the paths are read once
    sys.path.insert(0, str(ROOT))
    if fresh:
        seed(a.lang)
    from lumina.config import settings

    settings.update({"ui_language": a.lang, "first_run_done": not a.setup, "update_check": False})
    from lumina.cli import main as lumina

    print(f"\n  Lumina demo: http://127.0.0.1:{a.port}\n  Data: {data}\n  Ctrl+C to stop\n", flush=True)
    lumina(["serve", "--port", str(a.port)])


if __name__ == "__main__":
    main()
