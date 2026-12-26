"""Applying by herself, every day, to jobs in the owner's fields (the owner's yes, 2026-12-25: "once it passes").

Locked until Lulu's last look (crew.second_look) has passed a test on this machine: made-up forms, each with one answer in
the wrong box, and she must notice at least 95% of them. The result belongs to that wording and that model: change either and
it is locked again until the new one passes. One wording is tested once, so it can't be retried until it's lucky.

Then, once a day between 10:00 and 20:00: up to PER_DAY sent, from Today's links, shared over the fields, one per company.
Nobody is there (ui.alone), so every question she would ask means "leave this one to the owner": a CAPTCHA, a login on a
site the owner hasn't allowed, a question she can't answer, any doubt in apply.review. Those stay on the list with the reason.
A job is started once and never again by herself: if she is cut off after pressing Submit, it isn't sent twice.
Switch: Settings > Sending applications. Nothing said on a website or by a model turns it on.
"""
from __future__ import annotations

import hashlib
import inspect
import re
import subprocess
import sys
import threading
import time
from datetime import datetime

from . import store, ui
from .config import ROOT

PER_DAY, TRIES = 10, 25          # sent, and started: many sites need the owner
NOTICED, FORMS = 95, 100         # percent of wrong boxes noticed, on this many forms
FIRST_SEED = 700_001             # forms no wording is tuned on
HOURS = range(10, 20)
_running = threading.Event()


# ---------------------------------------------------------------- the switch and what is kept
def _load() -> dict:
    return {"on": True, "test": {}, "day": "", "sent": 0, "tried": {}, **(store.load("daily_apply") or {})}


def _save(**new) -> dict:
    d = {**_load(), **new}
    store.save("daily_apply", d)
    return d


def switch(on: bool | None = None) -> bool:
    return bool((_load() if on is None else _save(on=bool(on)))["on"])


def running() -> bool:
    return _running.is_set()


# ---------------------------------------------------------------- the lock
def wording() -> str:
    """Which last look this is: its code, its examples and the model that reads."""
    from . import crew, models
    r = models.route("apply")
    return hashlib.sha256("\n".join([inspect.getsource(crew.second_look), str(getattr(crew, "FITS", "")), r.backend, r.model]).encode()).hexdigest()[:16]


def passed() -> bool:
    t = _load()["test"]
    return t.get("wording") == wording() and t.get("bad", 0) >= FORMS * .9 and 100 * t.get("noticed", 0) >= NOTICED * t["bad"]


def tested() -> bool:
    return _load()["test"].get("wording") == wording()


RESULT = re.compile(r"objected to (\d+) of (\d+) correct forms.*?noticed (\d+) of (\d+) wrong boxes", re.S)


def test(log=print) -> bool:
    """Try the last look on made-up forms (scripts/look_bench.py); nothing is sent. Returns whether it passed."""
    now = wording()
    r = subprocess.run([sys.executable, "scripts/look_bench.py", str(FORMS), str(FIRST_SEED)], cwd=ROOT, capture_output=True, text=True, timeout=3 * 3600)
    if not (m := RESULT.search(r.stdout)):
        log(f"daily apply: the test didn't finish: {(r.stderr or r.stdout).strip().splitlines()[-1:]}")
        return False                                         # not a result: tried again another time
    objected, good, noticed, bad = map(int, m.groups())
    _save(test={"wording": now, "date": store.today(), "objected": objected, "good": good, "noticed": noticed, "bad": bad})
    log(f"daily apply: noticed {noticed} of {bad} wrong boxes, objected to {objected} of {good} correct forms; {'passed' if passed() else 'not passed'}")
    return passed()


# ---------------------------------------------------------------- one day
def choose(links: list[dict], tried: dict, n: int) -> list[dict]:
    """The best of each field in turn, one per company, none that was started before."""
    from . import leads
    free = [x for x in links if leads._same(x["url"]) not in tried]
    rows = {f: [x for x in free if leads.field(x["role"]) == f] for f in leads.SHARE}
    out, had = [], set()
    while len(out) < n and any(rows.values()):
        f = min((f for f in rows if rows[f]), key=lambda f: sum(leads.field(x["role"]) == f for x in out) / leads.SHARE[f])
        x = rows[f].pop(0)
        if (c := x["company"].lower().strip()) not in had:
            had.add(c)
            out.append(x)
    return out


def day(log=print) -> str:
    """Today's applications. Returns what happened, for the owner's phone."""
    from . import apply, leads, vault
    d = _load()
    if d["day"] != store.today():
        d = _save(day=store.today(), sent=0, started=0)
    left, sent = [], []
    for x in choose(leads.today()["links"], d["tried"], TRIES - d.get("started", 0)):
        if not (switch() and apply.auto_submit() and passed()) or _load()["sent"] >= PER_DAY:
            break
        key, now = leads._same(x["url"]), _load()
        if now["day"] != store.today():
            break
        _save(tried={**dict(list(now["tried"].items())[-3000:]), key: "started, not finished: look on the site before you try it again"}, started=now.get("started", 0) + 1)
        try:
            out = apply.run(x["url"], prepare=True, title=x.get("role", ""), company=x.get("company", ""))
        except Exception as e:
            out = f"Stopped on an error: {type(e).__name__}"
        if out.startswith("Stopped: another chat"):             # the owner is applying: later today
            _save(tried=now["tried"], started=now.get("started", 0))
            break
        if out.startswith(("Submitted", "Skipped", "That posting is closed")):
            leads._finished(x["url"])
            if out.startswith("Submitted"):
                sent.append(x["company"])
                _save(sent=_load()["sent"] + 1)
            why = out.split(":")[0]
        else:
            left.append(x["company"])
            why = " ".join(re.sub(r"^Stopped before finishing: ", "", out).split())[:220]
        _save(tried={**_load()["tried"], key: why})
    if not sent and not left:
        return ""
    said = f"Today I applied to {len(sent)} job{'s' if len(sent) != 1 else ''} by myself" + (f": {', '.join(sent)}." if sent else ".") \
        + (f" {len(left)} need{'s' if len(left) == 1 else ''} you: see Digests, Links." if left else "")
    vault.notify(said)
    log(f"daily apply: {len(sent)} sent, {len(left)} left to the owner")
    return said


def needs(url: str) -> str:
    """Why she left this link to the owner, or ""."""
    from . import leads
    return _load()["tried"].get(leads._same(url), "")


def status() -> dict:
    from . import apply
    d, t = _load(), _load()["test"]
    score = f"noticed {t['noticed']} of {t['bad']} answers in the wrong box" if tested() else ""
    if not d["on"]:
        says = "Off."
    elif not apply.auto_submit():
        says = "Waiting: it needs the switch above."
    elif passed():
        says = f"On. Her last check {score}." + (f" Sent today: {d['sent']}." if d["day"] == store.today() else "")
    elif tested():
        says = f"Locked: her last check {score}, and it must be at least {NOTICED}%. It opens by itself once an improved check passes."
    else:
        says = "Locked until her last check has been tested on this computer."
    return {"on": d["on"], "says": says, "per_day": PER_DAY}


# ---------------------------------------------------------------- in the background, on the server
def _once(log, busy) -> None:
    from . import apply, freebrowser, models, ollama
    now, d = datetime.now(), _load()
    if now.hour not in HOURS or not d["on"] or not apply.auto_submit() or models.route("apply").backend != "local" or busy() or freebrowser.running() or ollama.training_now():
        return
    if not tested():
        if d.get("test_tried") != store.today():
            from . import vault
            _save(test_tried=store.today())
            if test(log):
                vault.notify(f"My last check passed its test, so from today I apply to up to {PER_DAY} jobs a day by myself. You can turn it off in Settings, Sending applications.", "Lulu", "high")
        return
    if passed() and d.get("done") != store.today():
        _save(done=store.today())
        _running.set()
        try:
            with ui.alone():
                day(log)
        finally:
            _running.clear()


def _loop(log, busy) -> None:
    time.sleep(180)
    while True:
        try:
            _once(log, busy)
        except Exception as e:
            log(f"daily apply: {type(e).__name__}: {e}")
        time.sleep(600)


def start(log=print, busy=lambda: False) -> None:
    if (ROOT / "scripts" / "look_bench.py").exists() and sys.platform.startswith("linux"):       # the server, never a laptop
        threading.Thread(target=_loop, args=(log, busy), daemon=True, name="daily-apply").start()
# Cups_Y1106
