"""Codes a site emails or texts to the owner ("confirm your identity"): which site asks, for which job, and the place to
type the code (the app's Codes page). Their phone is told at once; Lulu keeps the site's page open and waits.

A code is used once and never kept: not in the chat, its history, a file or a model. Lulu never reads their mail for one."""
from __future__ import annotations

import re
import threading
import time

from . import aside

WAIT = 600          # seconds for a code: most sites' codes last ten minutes
AGAIN = 180         # after one was missed in the same list: they are away, and the next jobs shouldn't stand still
_lock = threading.Lock()
_all: dict[str, dict] = {}          # question id -> what the page shows; the last few finished ones stay a while


def length(ask: dict) -> int:
    """How many characters the site wants, when it shows a box for each; 0 = not known."""
    n = len([f for f in ask.get("fields") or [] if f.get("required")])
    return n if n > 1 else 0


def opened(qid: str, ask: dict, wait: float | None) -> None:
    about = ask.get("about") or {}
    site, company, job = about.get("site") or "", about.get("company") or ask.get("question", "").split(":")[0], about.get("job") or ""
    with _lock:
        again = any(c["site"] == site and c["job"] == job and c["state"] == "used" and time.time() - c["at"] < 1200 for c in _all.values())
        _all[qid] = {"id": qid, "site": site, "company": company, "job": job, "length": length(ask), "at": time.time(),
                     "until": time.time() + wait if wait else None, "state": "waiting", "again": again}
        for old in list(_all)[:-12]:
            if _all[old]["state"] != "waiting":
                del _all[old]
    where = f"{company} ({site})" if site and company else company or site or "A job site"
    said = (f"{where} didn't take the last code and wants a new one" if again else f"{where} sent you a code") + (f" for {job}" if job else "") + ". Tap to type it in."
    if wait:
        said += f" I wait {round(wait / 60)} minutes."

    def tell():
        try:
            from . import vault
            vault.notify(said, "Lulu needs a code", "high", url="/#codes")
        except Exception:                                        # no phone: the page still shows it
            pass
    threading.Thread(target=tell, daemon=True).start()


def closed(qid: str, state: str) -> None:
    """state: used | missed | stopped"""
    with _lock:
        if qid in _all and _all[qid]["state"] == "waiting":
            _all[qid].update(state=state, ended=time.time())


def listing() -> dict:
    with _lock:
        rows = [dict(c) for c in _all.values()]
    return {"waiting": [c for c in rows if c["state"] == "waiting"],
            "recent": [c for c in reversed(rows) if c["state"] != "waiting" and time.time() - c.get("ended", 0) < 6 * 3600][:6]}


def clean(code: str) -> str:
    """"123 456" and "123-456" are 123456; "" when it can't be a code."""
    c = re.sub(r"[\s-]+", "", str(code))
    return c if re.fullmatch(r"[A-Za-z0-9]{3,12}", c) else ""


def fits(ask: dict, code: str) -> dict:
    return aside.code_answers(ask, clean(code)) if clean(code) else {}
# Cups_Y1106
