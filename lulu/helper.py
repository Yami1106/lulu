"""The laptop's bigger model, for odd form questions, while the owner has it switched on.

The owner starts it by hand on their Windows laptop (scripts/helper_on.ps1): Ollama on the laptop's Tailscale
address, for a set time. crew.huddle asks it what a box is asking for; when it is off, slow or answers badly,
ask() returns None and the server's own model is asked, as before. It is never woken, switched on or changed from here.

Sent: only huddle's question (a box's label, heading and options). Never an answer, the profile, documents or
writing; a question that touches protected work isn't sent either. Practice never uses it (tests/practice.py).

  lulu helper          is it on, and how often was it used
  lulu helper test     ask it one made-up question
"""
from __future__ import annotations

import json
import queue
import subprocess
import threading
import time
import urllib.request
from typing import Callable, TypeVar

from pydantic import BaseModel

from .config import DATA

T = TypeVar("T", bound=BaseModel)

FILE = DATA / "helper.json"        # the laptop's name and address, and how often it helped: never in git
MODEL = "qwen3.5:9b"
PORT = 11434
CHECK = 1.0                        # s to find out whether it's there
REMEMBER = 60.0                    # s that answer counts
FIRST, NEXT = 60.0, 10.0           # s for a question that loads the model, and for one that doesn't
LOADED = 240.0                     # s after an answer the model is surely still loaded (the laptop unloads it after 5 min)
REST = 600.0                       # s without it after it was too slow: a form mustn't wait again and again

_direct = urllib.request.build_opener(urllib.request.ProxyHandler({}))      # straight to the laptop, never through a proxy
_lock = threading.Lock()
_now: dict = {"until": 0.0, "url": "", "answered": 0.0}


def reset() -> None:
    _now.update(until=0.0, url="", answered=0.0)


# ---------------------------------------------------------------- what is kept
def _load() -> dict:
    try:
        d = json.loads(FILE.read_text(encoding="utf-8"))
        return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


def _keep(add: str = "", **new) -> None:
    """Save what changed; add= counts one more. Never a reason for a form to fail."""
    try:
        with _lock:
            old = _load()
            d = {**old, **new}
            if add:
                d[add] = int(d.get(add) or 0) + 1
            if d != old:
                FILE.parent.mkdir(parents=True, exist_ok=True)
                tmp = FILE.with_suffix(".tmp")
                tmp.write_text(json.dumps(d), encoding="utf-8")
                tmp.replace(FILE)
    except (OSError, ValueError, TypeError):
        pass


# ---------------------------------------------------------------- finding it
def laptops() -> list[tuple[str, str]]:
    """The owner's own Windows computers that Tailscale says are online: (name, address)."""
    try:
        d = json.loads(subprocess.run(["tailscale", "status", "--json"], capture_output=True, text=True, timeout=3).stdout)
        me = d["Self"]["UserID"]
        out = []
        for p in (d.get("Peer") or {}).values():
            ip = next((a for a in p.get("TailscaleIPs") or [] if "." in a), "")
            if p.get("OS") == "windows" and p.get("UserID") == me and p.get("Online") and ip:
                out.append(((p.get("DNSName") or p.get("HostName") or "").split(".")[0], ip))
        return out
    except (OSError, subprocess.SubprocessError, ValueError, KeyError, TypeError, AttributeError):
        return []


def _within(seconds: float, fn: Callable):
    """fn's result, or TimeoutError once the time is up, even if the other side keeps sending a little."""
    q: queue.Queue = queue.Queue()

    def run():
        try:
            q.put((True, fn()))
        except Exception as e:
            q.put((False, e))
    threading.Thread(target=run, daemon=True, name="helper").start()
    try:
        ok, got = q.get(timeout=seconds)
    except queue.Empty:
        raise TimeoutError("the helper took too long") from None
    if not ok:
        raise got
    return got


def _call(url: str, seconds: float, body: dict | None = None) -> dict:
    req = urllib.request.Request(url, json.dumps(body).encode() if body else None, {"Content-Type": "application/json"})

    def go():
        with _direct.open(req, timeout=seconds) as r:
            return json.loads(r.read(1_000_000))
    return _within(seconds, go)


def _has_model(url: str) -> bool:
    try:
        return any(m.get("name") == MODEL for m in _call(url + "/api/tags", CHECK)["models"])
    except Exception:
        return False


def where() -> str:
    """The helper's address if it is on, else "". Looked up at most once a minute."""
    if time.time() < _now["until"]:
        return _now["url"]
    from . import models
    url = ""
    if models.local_settings() is not None:            # Lulu with local models switched off doesn't use this one either
        found = laptops()
        known = [x for x in found if x[0] == _load().get("name")]
        for name, ip in (known or found)[:3]:          # with several computers it is the one that has the model
            if _has_model(f"http://{ip}:{PORT}"):
                url = f"http://{ip}:{PORT}"
                _keep(name=name, address=ip)
                break
    _now.update(until=time.time() + REMEMBER, url=url)
    return url


# ---------------------------------------------------------------- asking it
def ask(prompt: str, model: type[T], fits: Callable[[T], bool] = lambda r: True) -> T | None:
    """The helper's answer, or None: then ask the server's own model. Never raises."""
    try:
        from . import confidential, llm
        if confidential.is_confidential(prompt) or not (url := where()):
            return None
        body = {"model": MODEL, "stream": False, "think": False, "format": llm._inline(model.model_json_schema()),
                "options": {"temperature": 0, "num_predict": 200, "num_ctx": 4096}, "messages": [{"role": "user", "content": prompt}]}
        wait = NEXT if time.time() - _now["answered"] < LOADED else FIRST
        try:
            r = model.model_validate(json.loads(_call(url + "/api/chat", wait, body)["message"]["content"]))
            if not fits(r):
                raise ValueError("not one of the choices")
        except Exception as e:
            slow = isinstance(e, TimeoutError) or isinstance(getattr(e, "reason", None), TimeoutError)
            _now.update(until=time.time() + (REST if slow else REMEMBER), url="", answered=0.0)
            _keep("fell_back")
            return None
        _now["answered"] = time.time()
        _keep("answered", last=time.strftime("%Y-%m-%d %H:%M"))
        return r
    except Exception:
        return None


# ---------------------------------------------------------------- Settings and the command line
def status() -> dict:
    on, d = bool(where()), _load()
    return {"on": on, "model": MODEL, "answered": int(d.get("answered") or 0), "fell_back": int(d.get("fell_back") or 0), "last": d.get("last") or ""}


def line() -> str:
    s = status()
    return (f"The laptop's helper ({s['model']}) is {'on' if s['on'] else 'off'}. It has answered {s['answered']} questions about odd boxes"
            + (f", last on {s['last']}" if s["last"] else "") + f"; {s['fell_back']} times it was slow, cut off or unclear and the server's own model was asked instead.")


def main(args: list[str]) -> None:
    if args[:1] != ["test"]:
        print(line())
        return

    class Reading(BaseModel):
        number: int

    if not where():
        print("The helper is off (or this computer can't see it), so there is nothing to test. The server's own model does the work.")
        return
    t = time.time()
    r = ask('A job application form has a box labelled: "Municipality"\nWhich of these does it ask for?\n1. City\n2. Phone number\n0. none of these\n\nAnswer with the number.', Reading)
    print(f"It answered in {time.time() - t:.1f} s: {'right' if r.number == 1 else 'wrong'}." if r else "It is on but gave no usable answer; the server's own model would be asked.")
# Cups_Y1106
