"""The owner's hands on Lulu's browser, from inside the app (a CAPTCHA, a sign-in, a code).

While Lulu waits, the app shows the page live and sends the owner's own clicks and keys here; the
thread that owns the browser plays them on the page. Lulu adds nothing of her own meanwhile. What is
typed goes straight to the page: it is never put in the chat, a log or a file.
"""
from __future__ import annotations

import base64
import queue
import re
import threading
import time
from urllib.parse import quote

KEYS = {"Enter", "Tab", "Shift+Tab", "Backspace", "Delete", "Escape", "ArrowLeft", "ArrowRight", "ArrowUp", "ArrowDown",
        "Home", "End", "PageUp", "PageDown", "Control+a"}
OPEN: dict[str, "Takeover"] = {}         # application id -> the owner has the browser now

_FOCUS = """() => { let e = document.activeElement; while (e && e.shadowRoot && e.shadowRoot.activeElement) e = e.shadowRoot.activeElement;
  if (!e) return ''; if (e.tagName === 'IFRAME') return 'frame'; if (e.type === 'password') return 'password';
  return e.isContentEditable || e.tagName === 'TEXTAREA' || e.tagName === 'INPUT' && !/^(button|submit|checkbox|radio|file|image|reset|range|color)$/.test(e.type) ? 'text' : ''; }"""


def clean(acts) -> list[dict]:
    """Only the few things a hand can do, with sane values; anything else from the app is dropped."""
    out = []
    for a in acts if isinstance(acts, list) else []:
        t = a.get("t") if isinstance(a, dict) else None
        try:
            if t in ("down", "move", "up", "click"):
                out.append({"t": t, "x": min(1.0, max(0.0, float(a["x"]))), "y": min(1.0, max(0.0, float(a["y"])))})
            elif t == "wheel":
                out.append({"t": t, "dy": min(2000.0, max(-2000.0, float(a["dy"])))})
            elif t == "text" and isinstance(a.get("text"), str) and a["text"]:
                out.append({"t": t, "text": a["text"][:2000]})
            elif t == "key" and a.get("key") in KEYS:
                out.append({"t": t, "key": a["key"]})
            elif t in ("reload", "back", "forward"):
                out.append({"t": t})
            elif t == "show" and isinstance(a.get("id"), str) and len(a["id"]) < 40:
                out.append({"t": t, "id": a["id"], "frame": max(0, int(a.get("frame") or 0))})
        except (KeyError, TypeError, ValueError):
            continue
    return out[:200]


class Takeover:
    def __init__(self, pid: str, page_of, free: bool = False):
        self.pid, self.page_of, self.free = pid, page_of, free   # free: the globe's own browser (lulu/freebrowser.py)          # page_of(): the newest page (a sign-in may open its own)
        self.todo: queue.Queue = queue.Queue(maxsize=2000)
        self.cond = threading.Condition()
        self.frame, self.n, self.focus, self.shot_at = b"", 0, "", 0.0
        self.url = ""                                     # shown in the app's address bar
        self.seen = 0.0                                   # when the app last looked: no pictures nobody watches
        self.hands = False                                # the owner's clicks and keys count only on their turn;
                                                          # otherwise the view is look-only (scroll, Show on page)
        self.cast, self.cast_page, self.cast_ok = None, None, True   # Chromium's own frame stream (see _cast)
        self.cast_at, self.sharp, self.base, self.held, self.quiet = 0.0, True, b"", None, 0.0   # sharp when still
        self.focus_at = 0.0
        self.clicks: list[str] = []                       # labels of buttons the owner pressed (lulu/ways.py learns them)

    def __enter__(self):
        OPEN[self.pid] = self
        return self

    def __exit__(self, *_):
        OPEN.pop(self.pid, None)
        self._uncast()
        with self.cond:
            self.cond.notify_all()

    # -- called by the app's requests
    def push(self, acts) -> None:
        if self.free:                                     # only the owner's own browser goes where they type
            for a in acts if isinstance(acts, list) else []:
                u = a.get("url") if isinstance(a, dict) and a.get("t") == "goto" else None
                if isinstance(u, str) and u.strip():
                    u = u.strip()[:2000]
                    u = u if re.match(r"https?://", u, re.I) else (f"https://{u}" if re.match(r"^[\w-]+(\.[\w-]+)+(/|$)", u) else "https://duckduckgo.com/?q=" + quote(u))
                    try:
                        self.todo.put_nowait({"t": "goto", "url": u})
                    except queue.Full:
                        return
        for a in clean(acts):
            if not self.hands and a["t"] not in ("wheel", "show"):
                continue
            try:
                self.todo.put_nowait(a)
            except queue.Full:
                return

    def wait_frame(self, after: int, timeout: float = 10) -> tuple[bytes, int, str]:
        self.seen = time.time()
        with self.cond:
            self.cond.wait_for(lambda: self.n != after or self.pid not in OPEN, timeout)
            return self.frame, self.n, self.focus

    # -- called again and again by the thread that owns the browser
    def tick(self) -> None:
        page, did = self.page_of(), False
        while not self.todo.empty():
            a = self.todo.get_nowait()
            if a["t"] == "move" and not self.todo.empty() and self.todo.queue[0]["t"] == "move":
                continue                                  # only the newest of several moves
            did = True
            try:
                if a["t"] in ("down", "click") and self.hands:
                    self._note_click(page, a)
                self.play(page, a)
            except Exception:                             # the page went away under the click
                page = self.page_of()
        watched = self.hands or time.time() - self.seen < 15
        try:
            if watched and self.cast_ok and self._cast(page):     # frames arrive by themselves, ~30 a second
                now = time.time()
                if self.held is not None and now >= self.quiet:  # a change that came while the sharp picture was taken
                    d, self.held = self.held, None
                    self._streamed(d)
                if not self.sharp and now - self.cast_at > 0.4:   # still for a moment: one full-resolution picture
                    pic = page.screenshot(type="jpeg", quality=85, scale="device", timeout=4000)
                    self.sharp, self.quiet = True, time.time() + 0.25
                    self._put(pic, self.focus)
                if did or time.time() - self.focus_at > 0.4:
                    self.focus_at, self.url = time.time(), page.url
                    focus = page.evaluate(_FOCUS)
                    if focus != self.focus:
                        self._put(self.frame, focus)
            elif did or time.time() - self.shot_at > 0.5 and watched:
                pic, focus = page.screenshot(type="jpeg", quality=80, scale="device", timeout=4000), page.evaluate(_FOCUS)
                self.url = page.url
                self.shot_at = time.time()
                if pic != self.frame or focus != self.focus:
                    self._put(pic, focus)
            if not watched and self.cast:
                self._uncast()
            page.wait_for_timeout(15 if self.cast else 40)
        except Exception:                                 # mid-navigation
            time.sleep(0.1)

    def _note_click(self, page, a: dict) -> None:
        """The label of the button under the owner's click (a label only: never what they type)."""
        try:
            w, h = page.evaluate("[innerWidth, innerHeight]")
            t = page.evaluate(r"""([x, y]) => { const e = document.elementFromPoint(x, y)?.closest('button,a,[role=button],input[type=submit],input[type=button]');
              return e ? (e.innerText || e.value || e.getAttribute('aria-label') || '').trim().replace(/\s+/g, ' ').slice(0, 80) : '' }""", [a["x"] * w, a["y"] * h])
            if t:
                self.clicks = (self.clicks + [t])[-20:]
        except Exception:
            pass

    def _put(self, pic: bytes, focus: str) -> None:
        with self.cond:
            self.frame, self.focus, self.n = pic, focus, self.n + 1
            self.cond.notify_all()

    def _streamed(self, d: bytes) -> None:
        """A frame from the stream: shown at once while the page moves (the stream is CSS-pixel size,
        so a sharp device-scale picture replaces it once the page holds still)."""
        if self.sharp and d == self.base:
            return
        self.cast_at, self.sharp, self.base = time.time(), False, d
        self._put(d, self.focus)

    def _cast(self, page) -> bool:
        """Stream the page the way DevTools does: Chromium sends a new frame only when the page
        changes, a few KB each, instead of a full screenshot twice a second. Started while someone
        looks, moved along when a sign-in opens its own window, stopped when nobody looks."""
        if self.cast and self.cast_page is page:
            return True
        self._uncast()
        try:
            cdp = page.context.new_cdp_session(page)
            def frame(e, cdp=cdp):
                try:
                    cdp.send("Page.screencastFrameAck", {"sessionId": e["sessionId"]})
                except Exception:
                    pass
                d = base64.b64decode(e["data"])
                if time.time() < self.quiet:                     # stirred up by the sharp picture itself
                    self.held = d
                else:
                    self._streamed(d)
            cdp.on("Page.screencastFrame", frame)
            w, h, dpr = page.evaluate("[innerWidth, innerHeight, devicePixelRatio]")
            cdp.send("Page.startScreencast", {"format": "jpeg", "quality": 75, "maxWidth": int(w * dpr), "maxHeight": int(h * dpr)})
            self.cast, self.cast_page = cdp, page
            return True
        except Exception:                                 # not Chromium, or the page is closing: screenshots
            self.cast_ok = page.is_closed()               # a closed page may just be a sign-in window that went
            return False

    def _uncast(self) -> None:
        if self.cast:
            try:
                self.cast.send("Page.stopScreencast")
                self.cast.detach()
            except Exception:
                pass
        self.cast, self.cast_page = None, None
        self.sharp, self.base, self.held = True, b"", None

    @staticmethod
    def play(page, a: dict) -> None:
        t = a["t"]
        if t in ("down", "move", "up", "click"):
            w, h = page.evaluate("[innerWidth, innerHeight]")
            x, y = a["x"] * w, a["y"] * h
            if t == "click":
                page.mouse.click(x, y)
            else:
                page.mouse.move(x, y)
                if t != "move":
                    getattr(page.mouse, t)()
        elif t == "wheel":
            page.mouse.wheel(0, a["dy"])
        elif t == "text":
            page.keyboard.insert_text(a["text"]) if len(a["text"]) > 1 else page.keyboard.type(a["text"])
        elif t == "key":
            page.keyboard.press(a["key"])
        elif t == "reload":
            page.reload(wait_until="commit", timeout=20000)
        elif t == "back":
            page.go_back(wait_until="commit", timeout=20000)
        elif t == "forward":
            page.go_forward(wait_until="commit", timeout=20000)
        elif t == "goto":
            page.goto(a["url"], wait_until="commit", timeout=20000)
        elif t == "show":                                   # "Show on page": the field a question is about
            fr = page.frames[a["frame"]] if a["frame"] < len(page.frames) else page.main_frame
            fr.evaluate("""id => { document.querySelectorAll('[data-lulu-shown]').forEach(e => { e.style.outline = ''; e.removeAttribute('data-lulu-shown') });
              const e = document.querySelector(`[data-lulu="${id}"],[data-lulu="${id}-0"]`); if (!e) return;
              const box = e.offsetParent ? e : e.parentElement || e; box.scrollIntoView({block: 'center', behavior: 'instant'});
              box.setAttribute('data-lulu-shown', ''); box.style.outline = '3px solid #e0379b'; box.style.outlineOffset = '3px'; }""", a["id"])


# Cups_Y1106
