"""Tells the owner's phone when Lulu's server crashed.

systemd runs `python -m lulu.crashalert` after every stop of lulu.service (ExecStopPost). Clean stops
(restarts for updates) are ignored. A crash is only recorded there: the vault, which holds the ntfy
topic, can't be opened once the service has stopped. When the server restarts, back_up() sends one
message saying it crashed and is back. In a crash loop that's at most one message per 10 minutes, with
a count. If it can't start at all, the app's offline banner shows it.
"""
from __future__ import annotations

import json
import os
import time

from .config import DATA

STATE = DATA / "crash.json"       # crashes not yet reported
SENT = DATA / "crash-sent.json"   # when the last report went out
QUIET = 600


def _load(f) -> dict:
    try:
        return json.loads(f.read_text())
    except (OSError, ValueError):
        return {}


def on_stop() -> None:
    result = os.environ.get("SERVICE_RESULT", "success")
    if result == "success":
        return
    s = _load(STATE)
    s["count"] = s.get("count", 0) + 1
    s.setdefault("since", time.time())
    s["how"] = f"{result}, {os.environ.get('EXIT_CODE', '?')} {os.environ.get('EXIT_STATUS', '')}".strip()
    STATE.write_text(json.dumps(s))


def back_up() -> None:
    """Called once the server is running: report recorded crashes (rate-limited), then forget them."""
    s = _load(STATE)
    if not s:
        return
    now = time.time()
    if now - _load(SENT).get("at", 0) < QUIET:
        return                       # keep counting; the next report includes these
    n, since = s["count"], time.strftime("%H:%M", time.localtime(s["since"]))
    text = (f"Lulu's server crashed at {since} ({s['how']}) and restarted by itself. It's back up."
            if n == 1 else f"Lulu's server crashed {n} times since {since} (last: {s['how']}). It's back up now.")
    try:
        from . import vault
        vault.notify(text, title="Lulu server", priority="high")
    except Exception as e:
        print(f"[crashalert] couldn't notify: {e}")
        return
    SENT.write_text(json.dumps({"at": now}))
    STATE.unlink(missing_ok=True)


if __name__ == "__main__":
    on_stop()
# Cups_Y1106
