# ruff: noqa: E501  (the example texts read better on one line)
"""Open Lumina with made-up meetings, sources and chats, away from your real data.

    uv run python scripts/demo.py            # http://127.0.0.1:8799
    uv run python scripts/demo.py --reset    # start again from the example data
    uv run python scripts/demo.py --lang es  # interface in Spanish
    uv run python scripts/demo.py --setup    # show the first-run walkthrough

Everything lives in ~/.lumina-demo (or --data). The folder of the installed app, ~/.lumina, is never read or written.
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

BUDGET = {
    "title": "Weekly review",
    "tags": ["team", "pricing"],
    "cues": "Q3 budget, cut?\npricing page → when\nannual plan?\nsupport hires",
    "enhanced": [
        ("Q3 budget, cut?", "- Julián proposes cutting marketing by **10%** to fund two support hires.\n- Marta wants to see the impact on leads before Friday."),
        ("pricing page → when", "- The new pricing page goes live on **November 5**.\n- Owner: Marta Gómez. The Team plan stays at USD 29 per seat."),
        ("annual plan?", "- Open question: offer a discounted annual plan? Nobody decided; it comes back next week."),
        ("support hires", "- Two people, both part time at first. Ana writes the job post."),
    ],
    "auto": [("Churn", "- Ana reports that most cancellations come in the first month, before the second invoice.")],
    "summary": {
        "overview": "The team agreed to publish the new pricing page on November 5 and to look at a 10% cut in marketing to pay for two support hires. The annual plan stays open.",
        "decisions": ["The pricing page goes live on November 5", "The Team plan stays at USD 29 per seat"],
        "action_items": ["Marta: impact of the cut on leads, before Friday", "Ana: job post for support"],
        "open_questions": ["Do we offer an annual plan with a discount?"],
        "topics": ["Budget", "Pricing", "Support"],
    },
    "segments": [
        ("others", "Let's start with the budget. I think we can cut marketing by ten percent and hire two people for support."),
        ("you", "What happens to leads if we do that?"),
        ("others", "Marta, can you look at the impact before Friday?"),
        ("others", "Yes. And the new pricing page is ready, it can go live on November fifth."),
        ("you", "Does the Team plan change?"),
        ("others", "No, it stays at twenty-nine dollars per seat."),
        ("others", "Do we need an annual plan with a discount?"),
        ("you", "Let's leave that one open and talk about it next week."),
    ],
    "assists": [("Who owns the pricing page?", "Marta Gómez owns it; it goes live on November 5 [1].", [{"title": "pricing-plan.md", "kind": "file"}])],
}
CLASS = {
    "title": "Constitutional law, unit 4: judicial review",
    "tags": ["class"],
    "cues": "marbury v madison\ndiffuse vs concentrated\nwho can ask",
    "enhanced": [
        ("marbury v madison", "- 1803. The Court says a law against the Constitution is not law, and that judges decide it."),
        ("diffuse vs concentrated", "- **Diffuse:** any judge can set the law aside in a case.\n- **Concentrated:** a single court decides, with effect for everyone."),
        ("who can ask", "- Someone with a concrete case. No abstract questions."),
    ],
    "auto": [],
    "summary": {
        "overview": "Where judicial review comes from and how the diffuse and concentrated systems differ in who decides and for whom.",
        "decisions": [], "action_items": ["Read chapter 7 before Thursday"], "open_questions": [],
        "topics": ["Judicial review", "Marbury v. Madison", "Standing"],
    },
    "segments": [("others", "Today we look at where judicial review comes from."), ("others", "Start with Marbury versus Madison, eighteen oh three.")],
    "assists": [],
}
SHORT = [
    ("Call with the printer about the box samples", ["suppliers"], "Samples arrive on the 14th. The matte finish costs 4% more and takes three extra days.", 1260, 6),
    ("Interview: support, second round", ["hiring"], "Strong on written answers, less experience with refunds. Next step: a paid trial day.", 2710, 9),
    ("Roadmap, first pass", ["team"], "Three themes for the quarter: onboarding, invoices and search. No dates yet.", 3340, 13),
]
NOTES = [
    ("Pricing plan", ["pricing"], "Team plan: USD 29 per seat. Launch on November 5. Owner: Marta Gómez."),
    ("Support handbook", ["support"], "Answer within one working day. Refunds under USD 100 need no approval."),
]


def seed() -> None:
    from lumina.config import settings
    from lumina.db import DB, new_id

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

    for title, tags, overview, seconds, days in reversed(SHORT):
        meeting(title, tags, now - days * DAY, seconds, summary={"overview": overview})
    meeting(started=now - 2 * DAY, duration=3125, **CLASS)
    first = meeting(started=now - 3 * 3600, duration=2561, **BUDGET)

    for title, tags, text in NOTES:
        db.x("INSERT INTO sources(id, kind, title, tags, added, status, text, chunks) VALUES(?,?,?,?,?,?,?,1)",
             (new_id(), "note", title, json.dumps(tags), now - DAY, "ready", text))
    chat = db.create_chat("What did we decide about pricing?")
    db.add_message(chat["id"], "user", "What did we decide about pricing?")
    db.add_message(chat["id"], "assistant",
                   "The new pricing page goes live on **November 5** and Marta Gómez owns it [1]. The Team plan stays at USD 29 per seat [2].\n\n"
                   "The annual plan with a discount is still open: nobody decided it [1].",
                   [{"n": 1, "title": "Weekly review", "kind": "meetings", "meeting_id": first}, {"n": 2, "title": "Pricing plan", "kind": "notes"}])
    settings.update({"first_run_done": True})


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--port", type=int, default=8799)
    p.add_argument("--data", type=Path, default=Path.home() / ".lumina-demo")
    p.add_argument("--lang", choices=["auto", "en", "es"], default="auto")
    p.add_argument("--reset", action="store_true", help="delete the demo data and create it again")
    p.add_argument("--setup", action="store_true", help="show the first-run walkthrough")
    a = p.parse_args()

    data = a.data.expanduser().resolve()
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
        seed()
    from lumina.config import settings

    settings.update({"ui_language": a.lang, "first_run_done": not a.setup, "update_check": False})
    from lumina.cli import main as lumina

    print(f"\n  Lumina demo: http://127.0.0.1:{a.port}\n  Data: {data}\n  Ctrl+C to stop\n", flush=True)
    lumina(["serve", "--port", str(a.port)])


if __name__ == "__main__":
    main()
