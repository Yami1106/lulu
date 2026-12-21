"""Tells the owner's phone when Lulu's server crashes, and again when it's back.

systemd runs `python -m lulu.crashalert` after every stop of lulu.service (ExecStopPost). Clean stops
(restarts for updates) are ignored. Crash loops send at most one alert per 10 minutes, with a count.
The server calls back_up() at start, which sends "back up" if the last run crashed.
"""
from __future__ import annotations

import json
import os
import time

from .config import DATA

STATE = DATA / "crash.json"
QUIET = 600


def _load() -> dict:
    try:
        return json.loads(STATE.read_text())
    except (OSError, ValueError):
        return {}


def _notify(text: str, priority: str) -> None:
    try:
        from . import vault
        vault.notify(text, title="Lulu server", priority=priority)
    except Exception as e:          # no network or vault: the app's offline banner still shows it
        print(f"[crashalert] couldn't notify: {e}")


def on_stop() -> None:
    result = os.environ.get("SERVICE_RESULT", "success")
    if result == "success":
        return
    how = f"{result}, {os.environ.get('EXIT_CODE', '?')} {os.environ.get('EXIT_STATUS', '')}".strip()
    s = _load()
    now = time.time()
    s["count"] = s.get("count", 0) + 1
    s.setdefault("since", now)
    if now - s.get("alerted", 0) > QUIET:
        n = s["count"]
        _notify(f"Lulu's server crashed ({how}). It restarts by itself in 5 s."
                + (f" {n} crashes since {time.strftime('%H:%M', time.localtime(s['since']))}." if n > 1 else ""),
                "high")
        s["alerted"] = now
    STATE.write_text(json.dumps(s))


def back_up() -> None:
    """Called when the server has started: report recovery once, then forget the crash."""
    s = _load()
    if not s:
        return
    STATE.unlink(missing_ok=True)
    if s.get("alerted"):
        _notify("Lulu is back up.", "default")


if __name__ == "__main__":
    on_stop()
# Cups_Y1106
