"""Lulu's browser on demand: the globe button in the app opens it in any chat, any time.

While an application runs, the globe shows that application's browser instead (a click there takes over from
Lulu). Otherwise this one opens: the same browser profile her applications use, so a site
the owner signs in to here (a Workday account, say) stays signed in for her next application.
Only the owner drives it, from the app; Lulu does nothing in it. It closes when the owner closes
it, after 20 minutes nobody looks at it, or when an application needs the profile.
"""
from __future__ import annotations

import os
import threading
import time
from contextlib import nullcontext

from . import display, takeover
from .config import BROWSER_PROFILE, PLAYWRIGHT_CHANNEL

ID = "free"
IDLE = 20 * 60
_lock = threading.Lock()
_thread: threading.Thread | None = None
_stop = threading.Event()
_error = ""


def running() -> bool:
    return bool(_thread and _thread.is_alive())


def open_(url: str = "") -> str:
    """Start it (if it isn't already); returns "" or why it couldn't."""
    global _thread, _error
    with _lock:
        if running():
            return ""
        _stop.clear()
        _error = ""
        ready = threading.Event()
        _thread = threading.Thread(target=_run, args=(url, ready), daemon=True, name="lulu-free-browser")
        _thread.start()
    ready.wait(40)
    return _error


def close(wait: float = 15) -> None:
    _stop.set()
    t = _thread
    if t and t is not threading.current_thread():
        t.join(wait)


def _run(url: str, ready: threading.Event) -> None:
    global _error
    from playwright.sync_api import sync_playwright
    from .apply import has_screen
    try:
        with display.screen() if not has_screen() else nullcontext() as shown, sync_playwright() as p:
            ctx = p.chromium.launch_persistent_context(
                str(BROWSER_PROFILE), channel=PLAYWRIGHT_CHANNEL if has_screen() else None, headless=not (shown or has_screen()),
                viewport={"width": 1280, "height": 900}, device_scale_factor=1.5,
                **({"env": {**os.environ, "DISPLAY": shown}} if shown else {}))
            try:
                page = ctx.pages[0] if ctx.pages else ctx.new_page()
                t = takeover.Takeover(ID, lambda: ctx.pages[-1] if ctx.pages else page, free=True)
                t.hands = True
                with t:
                    if url:
                        try:
                            page.goto(url, wait_until="commit", timeout=20000)
                        except Exception:
                            pass
                    t.seen = time.time()
                    ready.set()
                    while not _stop.is_set() and time.time() - t.seen < IDLE:
                        t.tick()
            finally:
                ctx.close()
    except Exception as e:
        _error = f"Lulu's browser couldn't open ({type(e).__name__}: {str(e)[:160]})"
    finally:
        ready.set()

# Cups_Y1106
