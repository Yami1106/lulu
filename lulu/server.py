"""Lulu's app server: the desktop window and the iPhone app both talk to this.

It listens on 127.0.0.1 only. Devices reach it through `tailscale serve`: HTTPS, and only the
owner's own Tailscale devices can connect (public access via Funnel is off, and auto-update keeps
it off unless data/private.yaml says `access: public`). On top of that, Lulu's own login:
  - the desktop window gets a fresh secret token on every start; it's only handed to requests made
    on this machine directly, never to anything that came through a proxy;
  - a phone must be paired with a 6-digit code shown on the desktop (10 minutes, 5 tries, and at
    most 10 pairing attempts a minute overall), then sends its own device key, revocable any time;
  - request bodies are size-limited, idle connections time out, and connections are capped.

Start it from the Lulu icon, or:  python -m lulu.server
"""
from __future__ import annotations

import base64
import hashlib
import json
import mimetypes
import os
import re
import secrets
import shutil
import subprocess
import sys
import threading
import time
import traceback
import urllib.request
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from . import chats, confidential, models, store, ui, uploads
from .config import DATA, DIGESTS, EDGE

PORT = 8765
WEB = Path(__file__).with_name("webdist")      # built React app (npm run build in /web)


def _app_version() -> str:
    """The name of the app's built script: a window showing another one reloads itself."""
    try:
        m = re.search(r"assets/(index-[\w-]+)\.js", (WEB / "index.html").read_text(encoding="utf-8"))
        return m.group(1) if m else ""
    except OSError:
        return ""


APP = _app_version()                            # fixed at start: the updater builds first, then restarts
LOG = DATA / "lulu_window.log"
DEVICES = DATA / "devices.json"
TOKEN_FILE = DATA / ".runtime_token"   # lets `lulu pair` talk to this server; owner-only file


def _desktop_token() -> str:
    """The desktop page's token. Kept across restarts (auto-update restarts Lulu on every deploy),
    so an open page keeps working; it's still only handed to direct requests from this machine."""
    try:
        t = TOKEN_FILE.read_text(encoding="utf-8").strip()
        if len(t) >= 32:
            return t
    except OSError:
        pass
    return secrets.token_urlsafe(24)


TOKEN = _desktop_token()
LOCAL_HOSTS = (f"127.0.0.1:{PORT}", f"localhost:{PORT}")
TAILSCALE = Path(r"C:\Program Files\Tailscale\tailscale.exe")

mimetypes.add_type("application/manifest+json", ".webmanifest")
mimetypes.add_type("font/woff2", ".woff2")
mimetypes.add_type("text/javascript", ".js")


# ---------------------------------------------------------------- devices / pairing
def _h(key: str) -> str:
    return hashlib.sha256(key.encode()).hexdigest()


def _devices() -> dict:
    return json.loads(DEVICES.read_text(encoding="utf-8")) if DEVICES.exists() else {"devices": []}


def _save_devices(d: dict) -> None:
    DEVICES.write_text(json.dumps(d, indent=2), encoding="utf-8")


def phone_host() -> str | None:
    """This PC's Tailscale HTTPS name, e.g. my-laptop.tail1234.ts.net."""
    exe = shutil.which("tailscale") or (str(TAILSCALE) if TAILSCALE.exists() else None)
    if not exe:
        return None
    try:
        out = subprocess.run([exe, "status", "--json"], capture_output=True, text=True,
                             timeout=5, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        name = json.loads(out.stdout)["Self"]["DNSName"].rstrip(".")
        return name or None
    except Exception:
        return None


class Pairing:
    MAX_PER_MINUTE = 10            # all pairing attempts together, from anywhere

    def __init__(self):
        self.code, self.expires, self.tries = None, 0.0, 0
        self.lock = threading.Lock()
        self.recent: list[float] = []

    def throttled(self) -> bool:
        with self.lock:
            now = time.time()
            self.recent = [t for t in self.recent if now - t < 60]
            if len(self.recent) >= self.MAX_PER_MINUTE:
                return True
            self.recent.append(now)
            return False

    def start(self) -> dict:
        with self.lock:
            self.code = f"{secrets.randbelow(10**6):06d}"
            self.expires, self.tries = time.time() + 600, 0
        host = phone_host()
        return {"code": self.code, "expires": self.expires,
                "url": f"https://{host}/" if host else None, "host": host}

    def redeem(self, code: str, name: str) -> str | None:
        with self.lock:
            if not self.code or time.time() > self.expires:
                return None
            self.tries += 1
            if self.tries > 5:
                self.code = None          # too many guesses: this code is dead
                threading.Thread(target=_alert, daemon=True, args=(
                    "Someone entered 5 wrong Lulu pairing codes. The code was cancelled; "
                    "run 'lulu pair' again if that was you.",)).start()
                return None
            if not secrets.compare_digest(str(code).strip(), self.code):
                return None
            self.code = None              # one use only
        key = secrets.token_urlsafe(32)
        d = _devices()
        d["devices"].append({"id": secrets.token_hex(4), "name": (name or "iPhone")[:40],
                             "hash": _h(key), "paired": store.today(), "last_seen": store.today()})
        _save_devices(d)
        return key


def _alert(text: str) -> None:
    try:
        from . import vault
        vault.notify(text, priority="high")
    except Exception:
        pass


def device_ok(key: str) -> bool:
    if not key:
        return False
    d, hk, hit = _devices(), _h(key), False
    for dev in d["devices"]:
        if secrets.compare_digest(dev["hash"], hk):
            hit = True
            if dev.get("last_seen") != store.today():
                dev["last_seen"] = store.today()
                _save_devices(d)
            break
    return hit


# ---------------------------------------------------------------- conversation session
PREVIEWS: dict[str, bytes] = {}         # application id -> the page as it looks now (JPEG)


class Conversation:
    """One chat and the task running in it. Several can run at the same time."""

    def __init__(self, cond: threading.Condition, cid: str, events: list[dict], messages: list, created: float, on_done):
        from .chat import Lulu
        self.cond, self.on_done = cond, on_done
        self.lulu = Lulu()
        self.lulu.messages, self.lulu.chat_id = messages, cid
        self.chat_id, self.created = cid, created
        self.epoch = secrets.token_hex(4)       # windows notice another conversation by this
        self.events = [{**e, "seq": i} for i, e in enumerate(events)]
        self.busy, self.task = False, None
        self.pending: dict[str, dict] = {}
        self.stop = threading.Event()
        self.queued: list[str] = []             # messages sent while busy, run when the task ends
        self.asides: list[dict] = []            # questions answered meanwhile, added to the history after

    def save(self) -> None:
        """Write this conversation to data/chats/ (see lulu/chats.py). Never fails a turn."""
        try:
            with self.cond:
                events = list(self.events)
            chats.save(self.chat_id, events, list(self.lulu.messages), self.created)
        except Exception:
            with LOG.open("a", encoding="utf-8") as f:
                f.write(traceback.format_exc() + "\n")

    # bridge used by ui.py
    def emit(self, event: dict) -> None:
        with self.cond:
            event["seq"] = len(self.events)
            event["at"] = time.time()
            self.events.append(event)
            self.cond.notify_all()

    def preview(self, update: dict, picture: bytes = b"") -> None:
        """An application being filled (ui.preview). The picture stays in memory, not in the chat."""
        if picture:
            PREVIEWS.pop(update["id"], None)
            PREVIEWS[update["id"]] = picture
            while len(PREVIEWS) > 6:
                PREVIEWS.pop(next(iter(PREVIEWS)), None)
        self.emit({"type": "preview", **update, **({"shot": time.time()} if picture else {})})

    def ask(self, question: dict, tick=None):
        """Blocks until answered. tick: called meanwhile, for work only this thread may do (the browser)."""
        if self.stop.is_set():
            return _declined(question.get("kind"))
        qid = f"q{secrets.token_hex(4)}"      # unique across chats and restarts
        from . import aside, codes
        code = bool(aside.wants_code(question))
        slot = {"done": threading.Event(), "answer": None, "kind": question.get("kind"), "ask": question, "code": code}
        self.pending[qid] = slot
        self.emit({"type": "ask", "id": qid, **question})
        p = getattr(self, "patience", None)
        wait = None if not p else (codes.AGAIN if p.get("no_code") else codes.WAIT) if code else p["then"] if p["away"] else p["first"]      # a code has to reach their mail first
        end = time.time() + wait if p else None
        if code:
            codes.opened(qid, question, wait)
        while not slot["done"].is_set() and (tick or end):
            if tick:
                if tick() is True:                 # the step is plainly done (a sign-in page went away)
                    self.answer(qid, "yes")
            else:
                slot["done"].wait(1)
            if end and time.time() > end and not slot["done"].is_set():      # a list of jobs doesn't stand still for one of them
                p["missed"] += 1
                p["away"] = True
                if code:
                    p["no_code"] = True
                    codes.closed(qid, "missed")
                self.answer(qid, _declined(slot["kind"]))
                break
        else:
            if p:
                p["away"] = False
                p.pop("no_code", None)
        slot["done"].wait()
        self.pending.pop(qid, None)
        if code:
            codes.closed(qid, "used" if isinstance(slot["answer"], dict) else "stopped")
        return slot["answer"]

    def answer(self, qid: str, answer) -> bool:
        slot = self.pending.get(qid)
        if not slot or slot["done"].is_set():
            return False
        slot["answer"] = answer
        self.emit({"type": "answered", "id": qid, "answer": "code" if slot.get("code") and isinstance(answer, dict) else answer})      # a code isn't kept
        slot["done"].set()
        return True

    def abort(self) -> None:
        if not self.busy:
            return
        self.stop.set()
        self.emit({"type": "stopping"})          # wakes every window so it can show "Stopping..."
        for qid, slot in list(self.pending.items()):   # a stop counts as "no" to every open question
            self.answer(qid, _declined(slot["kind"]))

    def start_turn(self, text: str, files: list[str] | None = None, quiet: bool = False) -> bool:
        with self.cond:
            if self.busy:
                return False
            self.busy = True
        self.stop.clear()
        self.task = {"title": text[:120], "started": time.time()}
        try:                                  # Lulu learns from how the owner writes to her
            from . import style
            style.log_prompt(text, source="lulu")
        except Exception:
            pass
        names = []
        for uid in files or []:
            try:
                names.append(uploads.get(uid)[0]["name"])
            except uploads.UploadError:
                pass
        if not quiet:                          # a queued message is already on screen
            self.emit({"type": "user", "text": text, **({"files": names} if names else {})})
        self.save()
        threading.Thread(target=self._turn, args=(text, files or []), daemon=True).start()
        return True

    def side(self, text: str) -> None:
        """A message while a task runs (lulu/aside.py): answered now if it's about what Lulu is
        waiting on, otherwise queued for when she's done. The task is never interrupted."""
        from . import aside
        asks = aside.open_questions(self.events)
        given = aside.code_in(text) and any(a.get("id") in self.pending and aside.wants_code(a) for a in asks)
        self.emit({"type": "user", "text": "(the code)" if given else text, "aside": True})      # a code isn't kept
        self.save()
        if getattr(self, "patience", None):          # they're here after all: the next questions wait for them again
            self.patience["away"] = False
            self.patience.pop("no_code", None)
        code, want = aside.code_in(text), next((a for a in reversed(asks) if a.get("id") in self.pending and aside.wants_code(a)), None)
        fits = aside.code_answers(want, code) if code and want else {}
        if fits:
            self.answer(want["id"], fits)
            self.emit({"type": "info", "text": "Thanks, I'm putting that code in now."})
            return
        if code and not want and getattr(self, "patience", None):
            self.emit({"type": "info", "text": "That code came just after I'd moved on. I come back to that job at the end and ask for a new one then."})
            return
        turn = next((a for a in reversed(asks) if a.get("kind") == "browser" and a.get("id") in self.pending), None)
        if turn and aside.done_saying(text):         # "I've logged in, go on": her browser step is done
            self.answer(turn["id"], "yes")
            self.emit({"type": "info", "text": "Going on from here."})
            return
        if not asks:
            self.queued.append(text)
            self.emit({"type": "info", "text": "I'll get to this as soon as I finish what I'm doing."})
            return

        def answer():
            try:
                out = aside.reply(text, (self.task or {}).get("title", ""), asks, store.profile_text())
            except Exception as e:
                out = f"I couldn't answer that just now ({type(e).__name__}). The question card is still waiting for you."
            self.emit({"type": "assistant", "text": out, "aside": True})
            self.asides.append({"q": text, "a": out})
            self.save()
        threading.Thread(target=answer, daemon=True).start()

    def _turn(self, text: str, files: list[str] | None = None):
        s = self

        class WindowHooks:
            def text(self, t): s.emit({"type": "assistant", "text": t})
            def tool_start(self, tid, name, label, detail):
                s.emit({"type": "tool_start", "id": tid, "name": name, "label": label, "detail": detail})
            def tool_end(self, tid, ok, output):
                s.emit({"type": "tool_end", "id": tid, "ok": ok, "output": output})
            def stopped(self): return s.stop.is_set()

        ui.use_here(self)
        try:
            attachments = []
            if files:
                attachments, notes = uploads.blocks(files, confidential.allow_read)
                for n in notes:
                    self.emit({"type": "info", "text": n})
                if not attachments and not text.strip():
                    return
            self.lulu.turn(text or "Please look at the attached file(s).", WindowHooks(), attachments)
            if self.stop.is_set():
                self.emit({"type": "aborted"})
        except Exception as e:
            with LOG.open("a", encoding="utf-8") as f:
                f.write(traceback.format_exc() + "\n")
            self.emit({"type": "error", "text": f"{type(e).__name__}: {e}"})
        finally:
            self.task = None
            for a in self.asides:                # what was asked meanwhile joins the history now
                self.lulu.messages += [{"role": "user", "content": f"(Asked while you were working) {a['q']}"},
                                       {"role": "assistant", "content": a["a"]}]
            self.asides = []
            self.save()                          # saved before anyone sees Lulu as idle
            with self.cond:
                self.busy = False
            self.emit({"type": "done"})
            ui.use_here(None)
            self.on_done(self)


class Session:
    """Every chat that is open or still working; `current` is the one on screen. Leaving a chat
    doesn't stop its task: it finishes in the background and is saved as usual."""

    def __init__(self):
        self.cond = threading.Condition()
        self.running: dict[str, Conversation] = {}
        self.current = self._make(chats.new_id(), [], [], time.time())
        try:                                    # after a restart, carry on where the owner was
            last = chats.latest()
            if last:
                self.open_conversation(last)
        except Exception:
            with LOG.open("a", encoding="utf-8") as f:
                f.write(traceback.format_exc() + "\n")

    def __getattr__(self, name):                # busy, events, answer... mean the chat on screen
        if name in ("current", "cond", "running"):
            raise AttributeError(name)
        return getattr(self.current, name)

    def _make(self, cid, events, messages, created) -> Conversation:
        return Conversation(self.cond, cid, events, messages, created, self._finished)

    def _finished(self, c: Conversation) -> None:
        with self.cond:
            if not c.busy:
                self.running.pop(c.chat_id, None)
            nxt = c.queued.pop(0) if c.queued and not c.busy and not c.stop.is_set() else None
            if nxt:
                self.running[c.chat_id] = c
        if nxt:                                  # a message sent while she was busy
            c.start_turn(nxt, quiet=True)
            return
        if c is not self.current:
            self._summarize_later(c.chat_id)

    def _show(self, c: Conversation) -> None:
        old = self.current
        with self.cond:
            self.current = c
            self.cond.notify_all()
        if old is not c and old.events and not old.busy:
            self._summarize_later(old.chat_id)

    def _summarize_later(self, cid: str) -> None:
        """The chat being left gets a short summary (context for later chats), in the background."""
        def run():
            try:
                chats.summarize(cid)
            except Exception:
                with LOG.open("a", encoding="utf-8") as f:
                    f.write(traceback.format_exc() + "\n")
        threading.Thread(target=run, daemon=True, name="chat-summary").start()

    def new_conversation(self, save: bool = True) -> None:
        if save:
            self.current.save()
        self._show(self._make(chats.new_id(), [], [], time.time()))

    def open_conversation(self, cid: str) -> None:
        if cid == self.current.chat_id:
            return
        c = self.running.get(cid)
        if not c:
            d = chats.load(cid)
            c = self._make(d["id"], d["events"], d["messages"], d.get("created", time.time()))
            c.lulu.updated_since = chats.outdated(d)
        self.current.save()
        self._show(c)

    def start_turn(self, text: str, files: list[str] | None = None) -> bool:
        c = self.current
        with self.cond:
            if c.busy:
                return False
            self.running[c.chat_id] = c
        return c.start_turn(text, files)

    def answer(self, qid: str, answer) -> bool:
        return any(c.answer(qid, answer) for c in {id(c): c for c in [self.current, *self.running.values()]}.values() if qid in c.pending)

    def code(self, qid: str, text: str) -> tuple[int, dict]:
        """A code typed on the Codes page, for whichever chat waits for it: (HTTP status, what to tell the page)."""
        from . import codes
        c = next((c for c in {id(c): c for c in [self.current, *self.running.values()]}.values() if qid in c.pending), None)
        if not c or not c.pending[qid].get("code"):
            return 409, {"error": "Lulu isn't waiting for this code any more. She comes back to that job at the end of the list and asks for a new one."}
        ask = c.pending[qid]["ask"]
        if not (put := codes.fits(ask, text)):
            n = codes.length(ask)
            return 400, {"error": f"This site's code has {n} characters." if n else "That doesn't look like a code: letters and numbers only."}
        if getattr(c, "patience", None):                         # they're here: the next questions wait for them again
            c.patience["away"] = False
        return (200, {"ok": True}) if c.answer(qid, put) else (409, {"error": "Lulu had just moved on. She asks for a new code at the end of the list."})

    def working(self) -> dict:
        """Chats with a task going, for the list: "working", or "waiting" for the owner's answer."""
        with self.cond:
            return {cid: "waiting" if c.pending else "working" for cid, c in self.running.items() if c.busy}

    def poll(self, since: int, epoch: str = "", timeout: float = 25.0) -> tuple["Conversation", list[dict]]:
        """New events of the chat on screen. A window still showing another chat (`epoch`) gets the
        whole new one at once, never a wait: it would keep the old chat's busy state meanwhile."""
        with self.cond:
            c = self.current
            if epoch and epoch != c.epoch:
                return c, list(c.events)
            if len(c.events) == since:
                self.cond.wait_for(lambda: self.current is not c or len(c.events) != since, timeout)
                if self.current is not c:
                    return self.current, list(self.current.events)
            return c, c.events[since:]


def _declined(kind):
    return [] if kind == "multi" else ("ok" if kind == "continue" else "no")


SESSION: Session | None = None
PAIRING = Pairing()


# ---------------------------------------------------------------- data for the panels
def _mtime(p: Path):
    return p.stat().st_mtime if p.exists() else None


def status() -> dict:
    g = store.load("grades") or {}
    from . import version
    return {"gpa": g.get("gpa"), "version": version.current(), "models": models.load(),
            "available": models.choices(), "tasks": models.TASKS}


def state() -> dict:
    pending = [e for e in SESSION.events if e["type"] == "ask" and e["id"] in SESSION.pending]
    steps = [e for e in SESSION.events if e["type"] in ("tool_start", "tool_end")][-40:]
    # busy counts chats working in the background too: the auto-updater must not restart over them
    from . import daily_apply
    return {"busy": SESSION.busy or bool(SESSION.working()), "applying": daily_apply.running(), "task": SESSION.task, "pending": pending, "steps": steps,
            "presence": PRESENCE.state() if PRESENCE else {"state": "off"}}


def memory() -> dict:
    gh = store.load("github") or {"repos": []}
    repos = [{k: r.get(k) for k in ("name", "description", "language", "pushed_at", "private", "url")}
             for r in gh["repos"]
             if not confidential.is_confidential(f"{r['name']} {r.get('description', '')}")]
    return {"profile": store.profile_text(), "grades": store.load("grades"), "academics": _academics_view(),
            "notes": store.notes_public(), "github": {"synced": gh.get("synced"), "repos": repos}}


def _academics_view() -> dict | None:
    """Undergraduate grades, school marks and certificates for the Memory page (no ID numbers)."""
    a = store.load("academics")
    if not a:
        return None
    u = a.get("undergraduate") or {}
    keep = ("institution", "degree", "classification", "passed", "cgpa", "scale", "credits", "grade_scale")
    return {"undergraduate": {**{k: u.get(k) for k in keep},
                              "semesters": [{k: s.get(k) for k in ("semester", "exam", "sgpa", "credits", "courses")}
                                            for s in u.get("semesters", [])]},
            "school": [{k: s.get(k) for k in ("level", "board", "year", "result", "subjects")} for s in a.get("school", [])],
            "certificates": [c for c in a.get("certificates", [])
                             if not confidential.is_confidential(f"{c.get('name', '')} {c.get('issuer', '')}")]}


def digests() -> dict:
    def read(name):
        p = DIGESTS / name
        return p.read_text(encoding="utf-8") if p.exists() else ""
    return {"links": read("links_latest.md"), "links_updated": _mtime(DIGESTS / "links_latest.md"), "jobs": read("jobs_latest.md"), "jobs_updated": _mtime(DIGESTS / "jobs_latest.md"),
            "research": read("research_latest.md"),
            "research_updated": _mtime(DIGESTS / "research_latest.md")}


# ---------------------------------------------------------------- HTTP
MAX_BODY = 1 << 20           # 1 MB for paired devices / the desktop
MAX_BODY_UNAUTHED = 4096     # the pairing request


class TooLarge(Exception):
    pass


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    timeout = 60                 # idle/slow connections are dropped (the event long-poll waits 25 s)

    def log_message(self, *a):
        pass

    @property
    def host(self) -> str:
        return self.headers.get("Host", "").lower()

    def proxied(self) -> bool:
        """Came through a reverse proxy (tailscale serve/funnel, cloudflared...). Those pass the
        client's Host header through unchanged, so Host alone can't prove a request is local;
        they always add forwarding headers, which a client can't remove."""
        return any(k.lower().startswith(("x-forwarded-", "tailscale-", "cf-")) or k.lower() == "forwarded"
                   for k in self.headers.keys())

    def is_local(self) -> bool:
        return self.host in LOCAL_HOSTS and not self.proxied()

    def is_phone_host(self) -> bool:
        # Tailscale serve forwards https://<pc>.<tailnet>.ts.net to us with that Host.
        return self.host.split(":")[0].endswith(".ts.net")

    def authed(self) -> bool:
        if self.is_local():
            return secrets.compare_digest(self.headers.get("X-Lulu-Token", ""), TOKEN)
        if self.is_phone_host():
            return device_ok(self.headers.get("X-Lulu-Device", ""))
        return False

    def send(self, code: int, body, ctype="application/json", cache="no-store", more: dict | None = None):
        data = body if isinstance(body, bytes) else json.dumps(body).encode()
        self.send_response(code)
        for k, v in (more or {}).items():
            self.send_header(k, v)
        self.send_header("Content-Type", ctype)
        self.send_header("Cache-Control", cache)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.end_headers()
        self.wfile.write(data)

    def body(self, limit: int = MAX_BODY) -> dict:
        try:
            n = int(self.headers.get("Content-Length", 0) or 0)
        except ValueError:
            n = 0
        if n > limit:
            raise TooLarge()
        self._body_read = True
        try:
            return json.loads(self.rfile.read(n) or b"{}") if n > 0 else {}
        except ValueError:
            return {}

    # static files + index.html with the desktop token
    def static(self, path: str):
        if not WEB.exists():
            return self.send(500, b"Lulu's interface isn't built yet (run npm run build in web/).",
                             "text/plain")
        rel = path.lstrip("/") or "index.html"
        f = (WEB / rel).resolve()
        if WEB.resolve() not in f.parents and f != WEB.resolve() or not f.is_file():
            f = WEB / "index.html"          # single-page app: unknown paths get the app
        if f.name == "index.html":
            html = f.read_text(encoding="utf-8").replace(
                "__LULU_TOKEN__", TOKEN if self.is_local() else "")
            return self.send(200, html.encode(), "text/html; charset=utf-8")
        ctype = mimetypes.guess_type(f.name)[0] or "application/octet-stream"
        cache = "public, max-age=31536000, immutable" if "/assets/" in f.as_posix() else "no-cache"
        return self.send(200, f.read_bytes(), ctype, cache)

    def do_GET(self):
        url = urlparse(self.path)
        if url.path == "/api/ping":
            return self.send(200, {"lulu": True})
        if not (self.is_local() or self.is_phone_host()):
            return self.send(403, {"error": "forbidden"})
        if not url.path.startswith("/api/"):
            return self.static(url.path)
        if not self.authed():
            return self.send(401, {"error": "not paired"})
        q = parse_qs(url.query)
        routes = {
            "/api/status": status, "/api/state": state, "/api/memory": memory,
            "/api/digests": digests, "/api/job-login": lambda: __import__("lulu.accounts", fromlist=["x"]).status(),
            "/api/codes": lambda: __import__("lulu.codes", fromlist=["x"]).listing(),
            "/api/progress": lambda: __import__("lulu.progress", fromlist=["x"]).overview(),
            "/api/applications": lambda: {"rows": [{**r, **store.tracker_dates(r)} for r in store.tracker_rows()], "today": store.today(), "replies": __import__("lulu.replies", fromlist=["x"]).status()},
            "/api/auto-submit": lambda: {"on": __import__("lulu.apply", fromlist=["x"]).auto_submit()},
            "/api/daily-apply": lambda: __import__("lulu.daily_apply", fromlist=["x"]).status(),
            "/api/google-calendar": lambda: __import__("lulu.gcal", fromlist=["x"]).status(),
            "/api/chats": lambda: {"chats": chats.listing(), "current": SESSION.chat_id, "working": SESSION.working()},
        }
        if url.path == "/api/events":
            since = int(q.get("since", ["0"])[0])
            c, evs = SESSION.poll(since, q.get("epoch", [""])[0])          # one chat throughout, even if another comes on screen now
            try:
                ctx = c.lulu.context()
            except Exception:
                ctx = None
            return self.send(200, {"events": evs, "busy": c.busy, "epoch": c.epoch, "app": APP, "working": SESSION.working(),
                                   "stopping": c.busy and c.stop.is_set(), "context": ctx})
        if url.path == "/api/devices" and self.is_local():
            return self.send(200, {"devices": [{k: v for k, v in d.items() if k != "hash"}
                                               for d in _devices()["devices"]],
                                   "host": phone_host()})
        if url.path.startswith("/api/documents/"):      # a document Lulu gave in the chat
            from . import library
            hit = library.get(url.path.rsplit("/", 1)[1])
            return self.send(200, hit[1].read_bytes(), hit[0]["mime"]) if hit else \
                self.send(404, {"error": "That document isn't here any more."})
        if url.path.startswith("/api/preview/"):        # the live picture of an application
            from . import takeover
            pid = url.path.rsplit("/", 1)[1]
            if "live" in q and (t := takeover.OPEN.get(pid)):
                try:
                    pic, n, focus = t.wait_frame(int(q["live"][0]), want=min(1920, max(0, int(q.get("want", ["0"])[0]))))
                except ValueError:
                    return self.send(400, {"error": "bad frame"})
                if "raw" in q:                          # the picture itself, its facts in headers: no base64, no JSON
                    from urllib.parse import quote as _q
                    return self.send(200, pic, "image/jpeg", more={"X-Frame": str(n), "X-Focus": focus, "X-Hands": "1" if t.hands else "", "X-Held": "1" if t.grab else "",
                                                                   "X-Url": _q(getattr(t, "url", ""), safe=":/?&=#%")})
                return self.send(200, {"n": n, "focus": focus, "url": getattr(t, "url", ""), "hands": t.hands, "image": base64.b64encode(pic).decode()})
            if "live" in q:
                return self.send(409, {"error": "closed"})
            pic = PREVIEWS.get(pid)
            return self.send(200, pic, "image/jpeg") if pic else self.send(404, {"error": "That picture isn't kept."})
        if url.path in routes:
            return self.send(200, routes[url.path]())
        self.send(404, {"error": "not found"})

    def do_POST(self):
        self._body_read = False
        try:
            self._post()
        except TooLarge:
            self.send(413, {"error": "too large"})
        finally:
            # A body we didn't read would be taken for the next request on this (proxied,
            # kept-alive) connection, so close it instead.
            if not self._body_read and self.headers.get("Content-Length", "0") not in ("", "0"):
                self.close_connection = True

    def _post(self):
        path = urlparse(self.path).path
        if not (self.is_local() or self.is_phone_host()):
            return self.send(403, {"error": "forbidden"})
        if path == "/api/pair" and self.is_phone_host():      # the one unauthenticated call
            if PAIRING.throttled():
                return self.send(429, {"error": "too many attempts, wait a minute"})
            b = self.body(MAX_BODY_UNAUTHED)
            key = PAIRING.redeem(str(b.get("code", "")), str(b.get("name", "")))
            return self.send(200 if key else 403, {"key": key} if key else {"error": "wrong or expired code"})
        if not self.authed():
            return self.send(401, {"error": "not paired"})
        if path == "/api/upload":                       # raw file bytes; name in X-Filename
            from urllib.parse import unquote
            try:
                n = int(self.headers.get("Content-Length", 0) or 0)
            except ValueError:
                n = 0
            if n > uploads.MAX_FILE:
                raise TooLarge()
            self._body_read = True
            data = self.rfile.read(n) if n > 0 else b""
            try:
                meta = uploads.save(unquote(self.headers.get("X-Filename", "")), data)
            except uploads.UploadError as e:
                return self.send(400, {"error": str(e)})
            return self.send(200, meta)
        b = self.body()
        if path == "/api/push/key":
            from . import push
            return self.send(200, {"key": push.public_key()})
        if path == "/api/push/subscribe":
            from . import push
            try:
                push.subscribe(b.get("subscription"), self.host.split(":")[0] if self.is_phone_host()
                               else "localhost", _h(self.headers.get("X-Lulu-Device", "") or "desktop"))
            except ValueError as e:
                return self.send(400, {"error": str(e)})
            return self.send(200, {"ok": True})
        if path == "/api/push/test":
            from . import push
            n = push.send("Notifications from Lulu are on.", title="Lulu")
            return self.send(200, {"sent": n})
        if path == "/api/chat":
            from . import accounts
            text, hid = accounts.scrub(str(b.get("text", "")).strip())       # a password never enters chat history
            files = [str(f) for f in (b.get("files") or [])][:10]
            if not text and not files:
                return self.send(400, {"error": "empty"})
            from . import aside
            login = aside.login_in(str(b.get("text", "")))
            saved = ""
            if login:                                   # email + password together: the job-site login
                try:
                    accounts.save(*login)
                    saved = (f"Saved your job-site login ({login[0][:2]}…@{login[0].split('@')[-1]}), encrypted. "
                             "The password is hidden here and was never kept in the chat. I'll use it on job sites you allow.")
                except ValueError as e:
                    saved = f"I didn't save that login: {e}"
            if SESSION.busy and not files:              # she's working: answer or queue it, never refuse
                SESSION.side(text)
                ok = True
            else:
                ok = SESSION.start_turn(text, files)
            if ok and (saved or hid):
                SESSION.emit({"type": "info", "text": saved or "I hid the password you typed and didn't keep it. Save it in **Settings → Job-site login** instead."})
            return self.send(200 if ok else 409, {"ok": ok})
        if path == "/api/answer":
            return self.send(200, {"ok": SESSION.answer(str(b.get("id")), b.get("answer"))})
        if path == "/api/browser/open":                 # the globe: the running application's browser, or her own
            from . import freebrowser, takeover
            app = next((k for k in takeover.OPEN if k != freebrowser.ID), None)
            if app:
                return self.send(200, {"id": app, "kind": "application"})
            why = freebrowser.open_(str(b.get("url") or ""))
            return self.send(200 if not why else 503, {"id": freebrowser.ID, "kind": "free"} if not why else {"error": why})
        if path == "/api/browser/close":
            from . import freebrowser
            threading.Thread(target=freebrowser.close, daemon=True).start()
            return self.send(200, {"ok": True})
        if path == "/api/browser":                      # the owner's clicks and keys on Lulu's browser: never logged
            from . import takeover
            t = takeover.OPEN.get(str(b.get("id")))
            if not t:
                return self.send(409, {"ok": False})
            t.push(b.get("do"))
            return self.send(200, {"ok": True})
        if path == "/api/job-login":                    # write-only: the password never comes back out
            from . import accounts
            try:
                if b.get("site"):                       # one site's own, older password
                    accounts.forget_own(str(b["site"])) if b.get("forget") else accounts.save_own(str(b["site"]), str(b.get("password", "")))
                else:
                    accounts.forget() if b.get("forget") else accounts.save(str(b.get("email", "")), str(b.get("password", "")))
            except ValueError as e:
                return self.send(400, {"error": str(e)})
            except Exception:
                return self.send(500, {"error": "Couldn't lock the login: the vault passphrase isn't available on this machine."})
            return self.send(200, accounts.status())
        if path == "/api/auto-submit":
            from . import apply
            if not isinstance(b.get("on"), bool):
                return self.send(400, {"error": "on or off?"})
            return self.send(200, {"on": apply.auto_submit(b["on"])})
        if path == "/api/daily-apply":
            from . import daily_apply
            if not isinstance(b.get("on"), bool):
                return self.send(400, {"error": "on or off?"})
            daily_apply.switch(b["on"])
            return self.send(200, daily_apply.status())
        if path == "/api/google-calendar":              # write-only: the key never comes back out
            from . import gcal
            try:
                if b.get("forget"):
                    gcal.disconnect()
                else:
                    gcal.connect(str(b.get("calendar", "")), str(b.get("key", "")))
            except ValueError as e:
                return self.send(400, {"error": str(e)})
            except Exception:
                return self.send(500, {"error": "Couldn't lock the key: the vault passphrase isn't available on this machine."})
            return self.send(200, gcal.status())
        if path == "/api/code":                      # typed on the Codes page
            return self.send(*SESSION.code(str(b.get("id", "")), str(b.get("code", ""))))
        if path == "/api/abort":
            SESSION.abort()
            return self.send(200, {"ok": True})
        if path == "/api/new":
            SESSION.new_conversation()
            return self.send(200, {"ok": True})
        if path in ("/api/chats/open", "/api/chats/delete"):
            cid = str(b.get("id", ""))
            if path.endswith("delete") and cid in SESSION.working():
                return self.send(409, {"ok": False, "error": "Lulu is still working in that chat. Open it and stop the task first."})
            try:
                if path.endswith("open"):
                    SESSION.open_conversation(cid)
                elif cid == SESSION.chat_id:
                    chats.delete(cid)
                    SESSION.new_conversation(save=False)
                else:
                    chats.delete(cid)
            except (ValueError, OSError):
                return self.send(404, {"ok": False, "error": "No such chat."})
            return self.send(200, {"ok": True})
        if path == "/api/models":
            try:
                models.set_model(str(b.get("task")), str(b.get("model")))
            except ValueError as e:
                return self.send(400, {"error": str(e)})
            return self.send(200, status())
        # desktop-only controls
        if self.is_local():
            if path == "/api/notify/test":       # `lulu notify`: the server sends, no passphrase needed
                from . import vault
                try:
                    vault.notify(str(b.get("text") or "Test notification from Lulu"),
                                 priority=str(b.get("priority") or "default"))
                except Exception as e:
                    return self.send(502, {"error": f"{type(e).__name__}: {e}"})
                return self.send(200, {"ok": True})
            if path == "/api/pair/start":
                return self.send(200, PAIRING.start())
            if path == "/api/devices/revoke":
                d = _devices()
                from . import push                 # an unpaired phone stops getting alerts too
                for x in d["devices"]:
                    if x["id"] == b.get("id"):
                        push.unsubscribe_device(x["hash"])
                d["devices"] = [x for x in d["devices"] if x["id"] != b.get("id")]
                _save_devices(d)
                return self.send(200, {"ok": True})
            if path == "/api/quit":
                self.send(200, {"ok": True})
                threading.Thread(target=self.server.shutdown, daemon=True).start()
                return
        self.send(404, {"error": "not found"})


class CappedServer(ThreadingHTTPServer):
    """At most MAX_CONN connections at once; extra ones are closed straight away."""
    MAX_CONN = 64

    def __init__(self, *a, **kw):
        self.slots = threading.BoundedSemaphore(self.MAX_CONN)
        super().__init__(*a, **kw)

    def process_request(self, request, client_address):
        if not self.slots.acquire(blocking=False):
            self.shutdown_request(request)
            return
        try:
            super().process_request(request, client_address)
        except Exception:
            self.slots.release()
            raise

    def process_request_thread(self, request, client_address):
        try:
            super().process_request_thread(request, client_address)
        finally:
            self.slots.release()


def open_window():
    url = f"http://127.0.0.1:{PORT}/"
    if EDGE.exists():
        subprocess.Popen([str(EDGE), f"--app={url}", "--window-size=1280,860"])
    else:
        webbrowser.open(url)


def already_running() -> bool:
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{PORT}/api/ping", timeout=1) as r:
            return json.loads(r.read()).get("lulu", False)
    except Exception:
        return False


PRESENCE = None


def _start_presence() -> None:
    """Home Wi-Fi phone presence (lulu/presence.py); only once `lulu presence setup` has run."""
    global PRESENCE
    try:
        from . import presence
        PRESENCE = presence.Presence()
        PRESENCE.listeners.append(lambda old, new: SESSION.emit({"type": "presence", "state": new}))
        PRESENCE.start()
    except Exception:
        with LOG.open("a", encoding="utf-8") as f:
            f.write("presence: " + traceback.format_exc() + "\n")
        PRESENCE = None


def _log_line(msg: str) -> None:
    with LOG.open("a", encoding="utf-8") as f:
        f.write(f"{time.strftime('%Y-%m-%d %H:%M:%S')} {msg}\n")


def main():
    global SESSION
    if already_running():
        open_window()
        return
    SESSION = Session()
    ui.use_window(SESSION)
    _start_presence()
    TOKEN_FILE.write_text(TOKEN, encoding="utf-8")
    try:
        os.chmod(TOKEN_FILE, 0o600)
    except OSError:
        pass
    server = CappedServer(("127.0.0.1", PORT), Handler)
    server.daemon_threads = True
    from . import crashalert                  # "back up" if the last run crashed
    threading.Thread(target=crashalert.back_up, daemon=True).start()
    from . import vault                       # new records/documents from the vault, private text out
    threading.Thread(target=vault.catch_up, args=(_log_line,), daemon=True).start()
    from . import resume                      # the resume to upload, made and checked in advance
    threading.Thread(target=resume.ready, args=(_log_line,), daemon=True).start()
    from . import style_retrain               # nightly: retrain the writing-style model when due
    style_retrain.start(_log_line)
    from . import formgym                     # nightly: thousands of practice forms, then learn (00:05)
    formgym.start(_log_line)
    from . import replies                     # every 15 min: answers to applications, once Outlook is connected
    replies.start(_log_line)
    from . import daily_apply                 # once a day, when her last check has passed its test: applies by herself
    daily_apply.start(_log_line, lambda: SESSION.busy or bool(SESSION.working()))
    if "--no-window" not in sys.argv:
        open_window()
    server.serve_forever()


if __name__ == "__main__":
    try:
        main()
    except Exception:
        with LOG.open("a", encoding="utf-8") as f:
            f.write(traceback.format_exc() + "\n")
        raise
# Cups_Y1106
