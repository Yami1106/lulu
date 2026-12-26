"""Lulu's nightly form gym: thousands of brand-new practice application forms, filled and marked.

  python -m lulu gym                   tonight's whole session (as the server runs it at 00:05)
  python -m lulu gym --quick           a few hundred forms, no training (to try it)
  python -m lulu gym --status          how the last nights went

Each night, with a made-up applicant (tests/practice.py) and never the owner's details:
 1. Drill: forms from lulu/formgen.py are opened in a hidden browser, read the way Lulu reads real
    pages (forms.read) and answered the way she answers them (answers.answer). Every box is marked
    against the form's answer key: right, wrong, asked the owner when the profile knew, or filled
    a box meant for robots.
 2. Learn: what each box really asked for trains lulu/fieldnet.py, for wordings no rule knows. It is
    kept only if, on forms it has never seen, it beats last night's and its guesses are 99% right.
 3. Walk: a few dozen forms are filled end to end in the browser and sent to a local page, as on a
    real site (several steps, odd buttons, decoys, uploads), and what arrives is marked.
 4. A short report goes to the phone; the misses are kept (capped) for the next night.

Storage: forms are never written anywhere. They are made from a seed in memory, the browser and its
uploads live in RAM (/dev/shm) and are deleted at the end. What is kept is small and capped:
data/formgym/fieldnet.json (the learned part, a few MB), misses.jsonl (5,000 rows at most),
wordings.json (new wordings the local model wrote, 150 per kind of box) and nights.jsonl (30 nights).
"""
from __future__ import annotations

import json
import os
import random
import re
import shutil
import sys
import tempfile
import threading
import time
from concurrent.futures import ProcessPoolExecutor
from contextlib import ExitStack
from datetime import datetime
from pathlib import Path
from unittest import mock

from .config import DATA

HOME = DATA / "formgym"
MISSES, WORDINGS, NIGHTS = HOME / "misses.jsonl", HOME / "wordings.json", HOME / "nights.jsonl"
MOST_ROWS = 120_000
KEEP_MISSES, KEEP_WORDINGS, KEEP_NIGHTS = 5000, 150, 30
LOCK, TRIES = HOME / ".running", HOME / "tries.json"
NIGHT_LAST = 5                            # a session cut short may start again until 05:00
NIGHT_HOUR, BUDGET_MIN = 0, 50            # 00:05-00:55, done before the style training's 01:00 window
FIELD_KEYS = ("label", "placeholder", "name", "help", "section", "kind", "options", "auto", "required")


# ---------------------------------------------------------------- marking one box
def _digits(s) -> str:
    return re.sub(r"\D", "", str(s or ""))


def value_ok(t: dict, v) -> bool:
    """Is the answer Lulu would give the right one for this box?"""
    from . import answers
    g = t["gold"]
    if t["options"]:
        i = answers.choose(str(v), t["options"]) if v not in (None, "") else None
        return i is not None and t["options"][i] == g
    if isinstance(g, bool):
        return bool(v) == g if not isinstance(v, str) else (v.lower() in ("yes", "true", "on")) == g
    if str(g) in ("Yes", "No") and isinstance(v, str):     # a free-text box: "Yes, through F-1 OPT" says yes
        return v.strip().lower().startswith(str(g).lower())
    if t["key"] in ("full_name", "signature"):             # "Alex" alone isn't a full name
        return str(v or "").strip().lower() == str(g).lower()
    if t["key"] in ("phone", "zip"):
        return _digits(v)[-10:] == _digits(g)[-10:]
    if t.get("part") == "month":
        return bool(re.search(r"^\s*(may|0?5)\b", str(v), re.I))
    if t.get("part") == "year":
        return "2027" in str(v)
    if t["key"] == "grad_date":
        return "2027" in str(v) and bool(re.search(r"\bmay\b|\b0?5\b", str(v), re.I))
    if t["key"] == "today":
        return "2026" in str(v) and "22" in str(v) and bool(re.search(r"\b12\b|dec", str(v), re.I))
    return answers.same_answer(str(v), str(g)) or str(v).strip().lower() == str(g).strip().lower()


def mark(t: dict, f: dict | None, a) -> str:
    """right | wrong | asked (the owner, for something the profile knew) | blank (left an optional box empty)
    | robot (filled a decoy) | unread (didn't see the box)"""
    from . import answers
    if t["role"] == "decoy":
        return "right" if f is None or a is answers.SKIP or (a is None and not f["required"]) else "robot" if isinstance(a, answers.Answer) else "asked"
    if f is None:
        return "unread"
    if t["role"] == "open":
        return "right"
    if t["role"] == "owner":
        return "wrong" if isinstance(a, answers.Answer) and a.why != "remembered" else "right"
    if t["role"] == "file":
        return "right" if isinstance(a, answers.Answer) and a.value else "asked"
    if t["gold"] is False and a is answers.SKIP:          # newsletters: left unticked is right
        return "right"
    if not isinstance(a, answers.Answer):
        return "blank" if a is answers.SKIP and not f["required"] else "asked"
    return "right" if value_ok(t, a.value) else "wrong"


MAP_JS = """() => { const out = []; const walk = r => { for (const e of r.querySelectorAll('[data-lulu]')) {
  const t = e.dataset.t || e.closest('[data-t]')?.dataset.t || e.querySelector('[data-t]')?.dataset.t || ''; out.push([e.getAttribute('data-lulu'), t]); }
  for (const x of r.querySelectorAll('*')) if (x.shadowRoot) walk(x.shadowRoot); }; walk(document); return out; }"""


def sent_ok(t: dict, have) -> bool:
    """Is what the page received for this box right?"""
    if t["role"] == "decoy":
        return not have
    if t["role"] == "owner":
        return have in (None, "", [], False) or value_ok(t, have)     # left for the owner, or their answer
    if t["role"] == "open":
        return True
    if t["role"] == "file":
        return bool(have) and str(have).endswith(".pdf")
    if isinstance(t["gold"], bool):
        return bool(have) == t["gold"]
    if t["kind"] == "switch":
        return (have == "Yes") == (t["gold"] == "Yes")
    if isinstance(have, list):
        return have == [t["gold"]]
    if t["kind"] == "date-native":
        return str(have or "").startswith("2027-05")
    return have not in (None, "") and (value_ok(t, have) if not t["options"] or t.get("part") else have == t["gold"])


def _fill_chunk(args) -> list[dict]:
    """Worker: open forms, fill every box the way apply.py does, then mark what the page holds."""
    seeds, extra, until = args
    from playwright.sync_api import sync_playwright
    from tests import practice
    from . import answers, crew, formgen, forms
    formgen.EXTRA.update(extra)
    rows = []
    with practice.applicant(), mock.patch.object(crew, "BOARD", Path(tempfile.gettempdir()) / "no-board.json"):
        F = answers.facts()
        pdf = str(Path(tempfile.gettempdir()) / "Resume.pdf")
        ctx = {"company": "Acme", "country": "United States", "files": {"resume": [pdf], "cover_letter": [pdf]}}
        with sync_playwright() as p:
            b = p.chromium.launch()
            page = b.new_page(viewport={"width": 1100, "height": 900})
            page.set_default_timeout(4000)
            for seed in seeds:
                if until and time.time() > until:
                    break
                form = formgen.Form(seed)
                try:
                    page.set_content(form.page(), wait_until="domcontentloaded", timeout=8000)
                    forms.no_cookies(page)
                    page.wait_for_timeout(5)
                    trouble = {}
                    for f in forms.read(page):
                        a = answers.answer(f, F, ctx)
                        if isinstance(a, answers.Answer) and not (f["kind"] == "file" and f["value"]):
                            bad = forms.fill(page, f, a.value, answers.choose)
                            if bad:
                                trouble[answers.norm(f["label"]).lower()[:60]] = bad
                    page.wait_for_timeout(50)
                    v = page.evaluate("window.__grab()")
                except Exception as e:
                    rows.append({"seed": seed, "key": "?", "kind": "?", "role": "error", "ok": False, "why": f"{type(e).__name__}: {e}"[:200]})
                    continue
                for t in form.truth:
                    have = v.get(t["name"])
                    rows.append({"seed": seed, "key": t["key"], "kind": t["kind"], "role": t["role"], "ok": sent_ok(t, have), "label": t["label"],
                                 "have": str(have)[:60], "gold": str(t["gold"])[:60],
                                 "why": next((m for l, m in trouble.items() if l and l in answers.norm(t["label"]).lower()), "")})
            b.close()
    return rows


def fill_drill(seeds: list[int], workers: int = 4, extra: dict | None = None, minutes: float = 0) -> list[dict]:
    """Fill every box for real (clicks, typing, lists, switches, uploads) and check what the page got.
    With `minutes`, stops when the time is up."""
    until = time.time() + minutes * 60 if minutes else 0
    chunks = [seeds[i:i + 40] for i in range(0, len(seeds), 40)]
    out: list[dict] = []
    with ProcessPoolExecutor(max_workers=workers) as ex:
        for rows in ex.map(_fill_chunk, [(c, extra or {}, until) for c in chunks]):
            out += rows
    return out


def by_kind(rows: list[dict]) -> dict:
    """How often each kind of box ended up right on the page: {kind: [right %, boxes]}."""
    k: dict = {}
    for r in rows:
        if r["role"] in ("fact", "file", "decoy", "owner"):
            n = k.setdefault(r["kind"], [0, 0]); n[0] += r["ok"]; n[1] += 1
    return {x: [round(100 * a / b, 1), b] for x, (a, b) in sorted(k.items(), key=lambda kv: kv[1][0] / kv[1][1])}


def _drill_chunk(args) -> list[dict]:
    """Worker: open, read and answer forms for these seeds; one row per box."""
    seeds, use_net, extra, part, split = args
    from playwright.sync_api import sync_playwright
    from tests import practice
    from . import answers, crew, fieldnet, formgen, forms, surprise
    if part == "unseen":                                    # lulu/surprise.py: its own wordings, and only tonight's new ones
        formgen.EXTRA.clear()
    formgen.EXTRA.update(extra)
    formgen.SPLIT = split
    rows = []
    with practice.applicant(), ExitStack() as cm:
        if not use_net:
            cm.enter_context(mock.patch.object(fieldnet, "load", lambda: None))
            cm.enter_context(mock.patch.object(crew, "load", lambda: None))
        cm.enter_context(mock.patch.object(crew, "BOARD", Path(tempfile.gettempdir()) / "no-board.json"))     # the owner's lessons stay out of practice
        F = answers.facts()
        pdf = str(Path(tempfile.gettempdir()) / "Resume.pdf")
        ctx = {"company": "Acme", "country": "United States", "files": {"resume": [pdf], "cover_letter": [pdf]}}
        with sync_playwright() as p:
            b = p.chromium.launch()
            page = b.new_page()
            for seed in seeds:
                form = surprise.Form(seed) if part == "unseen" else formgen.Form(seed, part=part)
                try:
                    page.set_content(form.page(), wait_until="domcontentloaded", timeout=8000)
                    forms.no_cookies(page)
                    page.wait_for_timeout(5)
                    read = forms.read(page)
                    where: dict = {}
                    for k, v in page.evaluate(MAP_JS):          # a choice's options are tagged f0-1-0, f0-1-1 for the field f0-1
                        where.setdefault(k, v)
                        if k.count("-") == 2:
                            where.setdefault(k.rsplit("-", 1)[0], v)
                except Exception as e:                      # a broken page is a generator bug: count it, go on
                    rows.append({"seed": seed, "key": "?", "role": "error", "mark": "error", "why": f"{type(e).__name__}: {e}"[:200]})
                    continue
                by_t: dict = {}
                for f in read:
                    by_t.setdefault(where.get(f["id"], ""), f)
                for t in form.truth:
                    f = by_t.get(t["t"])
                    a = answers.answer(f, F, ctx) if f else None
                    if f and f["kind"] == "combo" and t["options"] and mark(t, f, a) in ("wrong", "asked"):   # as on a real form: the list opens, then Haba picks
                        a = answers.answer({**f, "options": t["options"]}, F, ctx)
                    rows.append({"seed": seed, "key": t["key"], "role": t["role"], "mark": mark(t, f, a), "got": answers.key_of(f) if f else "",
                                 "said": (a.value if isinstance(a, answers.Answer) else "ASK" if a is answers.ASK else "SKIP" if a is answers.SKIP else None) if f else None,
                                 "field": {k: f.get(k) for k in FIELD_KEYS} if f else None, "label": t["label"]})
            b.close()
    return rows


def drill(seeds: list[int], use_net=True, workers: int = 4, extra: dict | None = None, part: str = "", split: int = 0) -> list[dict]:
    chunks = [seeds[i:i + 200] for i in range(0, len(seeds), 200)]
    out: list[dict] = []
    with ProcessPoolExecutor(max_workers=workers) as ex:
        for rows in ex.map(_drill_chunk, [(c, use_net, extra or {}, part, split) for c in chunks]):
            out += rows
    return out


def tally(rows: list[dict]) -> dict:
    marks = [r["mark"] for r in rows if r["role"] != "error"]
    n = len(marks) or 1
    by_key: dict = {}
    for r in rows:
        if r["role"] != "error" and r["mark"] != "right":
            by_key[r["key"]] = by_key.get(r["key"], 0) + 1
    return {"boxes": len(marks), "right": round(100 * marks.count("right") / n, 2), "wrong": marks.count("wrong"), "asked": marks.count("asked"),
            "robot": marks.count("robot"), "unread": marks.count("unread"), "blank": marks.count("blank"), "errors": sum(r["role"] == "error" for r in rows),
            "worst": sorted(by_key.items(), key=lambda kv: -kv[1])[:8]}


def learning(base: int, workers: int, extra: dict, fresh: dict, split: int, log=print, forms: int = 1500) -> dict:
    """Is she learning or memorizing? The same questions twice, with what she knows now: new forms in layouts and
    wordings she trains on, and forms unlike any of them (lulu/surprise.py). Read and answered, not sent."""
    known = tally(drill(list(range(base + 10**6, base + 10**6 + forms)), workers=workers, extra=extra, part="train", split=split))
    unseen = tally(drill(list(range(base + 11 * 10**5, base + 11 * 10**5 + forms)), workers=workers, extra=fresh, part="unseen"))
    r = {"known": known, "unseen": unseen, "gap": round(known["right"] - unseen["right"], 1), "new_tonight": sum(map(len, fresh.values()))}
    log(f"learning or memorizing: {known['right']}% on the kind of form she practises, {unseen['right']}% on forms unlike any of them (gap {r['gap']} points)")
    return r


# ---------------------------------------------------------------- learning
def _training_rows(rows: list[dict]) -> list[tuple[dict, str]]:
    return [(r["field"], r["key"]) for r in rows if r.get("field") and r["role"] != "error"]


def learn(rows: list[dict], holdout: list[dict], log=print) -> dict:
    """Train on tonight's boxes and the kept misses; keep it only if it does better on unseen forms."""
    from . import crew, fieldnet, surprise
    exam = {crew._label(r["field"]) for r in holdout if r.get("field")}      # never learn a wording the exam asks: that's memorizing, not learning
    exam |= {crew._label({"label": w}) for ws in surprise.HELD.values() for w in ws}
    data = [(f, k) for f, k in _training_rows(rows) if crew._label(f) not in exam]
    if len(data) > MOST_ROWS:                                     # more boxes with the same wordings teach nothing new, they only take time
        data = random.sample(data, MOST_ROWS)
    data += [(m["field"], m["key"]) for m in _read_jsonl(MISSES) if crew._label(m["field"]) not in exam]
    data += [x for x in crew.lessons() for _ in range(20) if crew._label(x[0]) not in exam]
    t = time.time()
    net = fieldnet.train(data)
    test = _training_rows(holdout)
    margin, prec, cover = fieldnet.calibrate(net, test)
    acc = sum(fieldnet.Net.guess(net, f)[0] == k for f, k in test) / max(1, len(test))
    old = fieldnet.load()
    old_cover = 0.0
    if old:
        got = [(fieldnet.key(f, old), k) for f, k in test]
        said = [(g, k) for g, k in got if g]
        old_cover = len(said) / max(1, len(test)) if sum(g == k for g, k in said) >= 0.99 * len(said) else 0.0
    meta = {"rows": len(data), "seconds": round(time.time() - t, 1), "accuracy": round(acc, 4), "precision": round(prec, 4), "answers_share": round(cover, 4)}
    keep = prec >= 0.99 and cover >= old_cover
    if keep:
        fieldnet.save(net, {**meta, "night": datetime.now().strftime("%Y-%m-%d")})
    six = learn_crew(data, test, log)
    log(f"learned from {len(data)} boxes in {meta['seconds']}s: {acc:.1%} top guess right; sure enough for {cover:.1%} at {prec:.2%} right"
        f" ({'kept' if keep else 'kept last night’s'})")
    return {**meta, "kept": keep, "crew": six}


def learn_crew(data: list, test: list, log=print) -> dict:
    """The six specialists' turn: train side by side, sit the exam together, keep them only if they do better."""
    from . import crew
    t = time.time()
    try:
        c, m = crew.train(data, test, workers=max(2, min(5, (os.cpu_count() or 4) // 3)))
    except Exception as e:
        log(f"crew: training failed ({type(e).__name__}: {str(e)[:80]}); last night's stays")
        return {"kept": False}
    old = crew.load()
    was = 0.0
    if old:                                                       # last night's crew on tonight's exam
        have = {w for w, _ in c.similar.known}
        fresh = {crew._label(f): (f, k) for f, k in test if crew._label(f) not in have}
        got = [(s[0][0], k) for f, k in fresh.values() if (s := old.weigh(old.says(f))) and s[0][1] >= old.cut and len(s[0][2]) >= crew.AGREE]
        was = len(got) / max(1, len(fresh)) if sum(g == k for g, k in got) >= 0.95 * len(got) else 0.0
    keep = m["precision"] >= 0.95 and m["wordings"] >= 60 and m["answers_share"] >= 0.9 * was
    meta = {**m, "rows": len(data), "seconds": round(time.time() - t, 1), "night": datetime.now().strftime("%Y-%m-%d"), "kept": keep}
    if keep:
        crew.save(c, meta)
    log(f"crew: on {m['wordings']} unseen wordings, best alone {max(m['alone'].values()):.0%}, after talking {max(m['talked'].values(), default=0):.0%}, together {m['together']:.0%}; act on {m['answers_share']:.0%} at {m['precision']:.1%} right ({'kept' if keep else 'not kept'})")
    return meta


# ---------------------------------------------------------------- new wordings from the local model
FILES_SAY = {"cover_letter": r"cover|letter|motivation", "resume": r"resume|résumé|\bcv\b|curriculum"}


def sensible(k: str, w: str) -> bool:
    """An upload box has to say which file it wants. The local model offered "Why me?" and "Your story"
    for the cover letter (2026-12-25): learning those would send letters to the wrong boxes."""
    return k not in FILES_SAY or bool(re.search(FILES_SAY[k], w, re.I))


def new_wordings(minutes: float, log=print) -> dict:
    """Ask the local model for other ways forms ask each thing; keep the ones no rule reads as
    something else (a wording the rules give another meaning is likely a wrong paraphrase)."""
    from pydantic import BaseModel
    from . import answers, formgen, llm, surprise

    class Labels(BaseModel):
        labels: list[str]

    have = _load_json(WORDINGS, {})
    end, added = time.time() + minutes * 60, 0
    keys = [k for k in formgen.WORDS if k not in ("never",)]
    random.shuffle(keys)
    for k in keys:
        if time.time() > end:
            break
        seen = formgen.WORDS[k][:6]
        try:
            out = llm.ask_json("apply", f"Job application forms ask the same thing in many ways. Here is how some ask it:\n- " + "\n- ".join(seen)
                               + "\n\nWrite 10 other short ways a real form might label this box (a few words, or one question). Same meaning, "
                                 "different words. No numbering.", Labels, effort="low", max_tokens=600, private=True)
        except Exception as e:
            log(f"wordings: the local model isn't answering ({type(e).__name__}); skipping")
            break
        keep = []
        for w in out.labels:
            w = " ".join(str(w).split())[:120]
            rule = answers.key_of({"label": w, "kind": "text", "options": [], "name": "", "placeholder": "", "auto": ""})
            if 2 < len(w) and (rule in ("", k)) and w not in formgen.WORDS[k] and w not in surprise.HELD[k] and sensible(k, w):
                keep.append(w)
        have[k] = list(dict.fromkeys([w for w in have.get(k, []) if sensible(k, w)] + keep))[-KEEP_WORDINGS:]
        added += len(keep)
    _save_json(WORDINGS, have)
    log(f"wordings: {added} new from the local model")
    return have


# ---------------------------------------------------------------- whole forms, end to end
def walk(seeds: list[int], minutes: float, log=print, unseen: bool = False) -> dict:
    """Fill whole multi-step forms in the browser, as on a real site; mark what arrives.
    unseen: forms built and worded in ways the practice never uses (lulu/surprise.py)."""
    from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
    from tests import practice
    from . import answers, apply, formgen, surprise, ui
    end, done, right, total, asked, sent, bad = time.time() + minutes * 60, 0, 0, 0, 0, 0, 0
    misses: list[str] = []
    for seed in seeds:
        if time.time() > end:
            break
        form = (surprise.Form if unseen else formgen.Form)(seed, steps=random.Random(seed).choice([1, 2, 3]))
        page, got, oops = form.page(), [], []

        class H(BaseHTTPRequestHandler):
            def log_message(self, *a): pass

            def do_GET(self):
                body = (practice.posting("Acme", "/form") if self.path == "/job" else page).encode()
                self.send_response(200); self.send_header("Content-Type", "text/html; charset=utf-8"); self.send_header("Content-Length", str(len(body)))
                self.end_headers(); self.wfile.write(body)

            def do_POST(self):
                d = json.loads(self.rfile.read(int(self.headers["Content-Length"])) or b"{}")
                (got if self.path == "/submit" else oops).append(d)
                self.send_response(200); self.send_header("Content-Length", "2"); self.end_headers(); self.wfile.write(b"{}")
        srv = ThreadingHTTPServer(("127.0.0.1", 0), H)
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        q = {answers.norm(t["label"]).lower(): t for t in form.truth}

        def owner(question, fields, detail="", send="", **_):       # the made-up applicant answers what Lulu asks
            nonlocal asked
            out = {}
            for f in fields:
                lab = answers.norm(f["label"]).lower()
                t = q.get(lab) or next((t for l, t in q.items() if l and (l in lab or lab in l)), None)
                if t and t["role"] == "fact":
                    asked += 1
                v = (t or {}).get("gold", "") if t and t["role"] != "decoy" else ""
                v = practice.OWNER.get("why", "") if t and t["role"] == "open" else v
                i = answers.choose(str(v), f["options"]) if f["options"] and v not in ("", None) else None
                out[f["id"]] = (f["options"][i] if i is not None else "") if f["options"] else ("" if isinstance(v, bool) else v)
            return out
        try:
            with practice.applicant(), mock.patch.object(ui, "form", owner):
                apply.run(f"http://127.0.0.1:{srv.server_address[1]}/job")
        except Exception as e:
            misses.append(f"seed {seed}: {type(e).__name__}: {str(e)[:120]}")
        finally:
            srv.shutdown()
        done += 1
        sent += bool(got)
        bad += bool(oops)
        v = got[0] if got else {}
        for t in form.truth:
            total += 1
            have = v.get(t["name"])
            ok = sent_ok(t, have) and not (t["role"] == "owner" and t["required"] and have in (None, "", [], False))
            right += ok
            if not ok and len(misses) < 40:
                misses.append(f"{t['key']}: {t['label'][:60]!r} wanted {str(t['gold'])[:40]!r}, sent {str(have)[:40]!r}")
    r = {"forms": done, "sent": sent, "boxes": total, "right": round(100 * right / max(1, total), 2), "asked_you": asked, "pressed_wrong_button": bad, "misses": misses[:40]}
    log(f"walk{' (never seen before)' if unseen else ''}: {done} whole forms, {sent} sent, {r['right']}% of boxes right, asked about {asked} things the profile knew")
    return r


def apply_site(site) -> tuple[dict | None, str]:
    """Lulu applies once to this copy (sitegen.Site) as the made-up applicant: (what arrived, error)."""
    from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
    from tests import practice
    from . import accounts, answers, apply
    got: list = []

    class H(BaseHTTPRequestHandler):
        def log_message(self, *a): pass

        def do_GET(self):
            body = ((site.job_page or practice.posting("Acme", "/form")) if self.path == "/job" else site.page).encode()
            self.send_response(200); self.send_header("Content-Type", "text/html; charset=utf-8"); self.send_header("Content-Length", str(len(body)))
            self.end_headers(); self.wfile.write(body)

        def do_POST(self):
            d = json.loads(self.rfile.read(int(self.headers["Content-Length"])) or b"{}")
            if self.path == "/submit":
                got.append(d)
            self.send_response(200); self.send_header("Content-Length", "2"); self.end_headers(); self.wfile.write(b"{}")
    srv = ThreadingHTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    err = ""
    try:
        sap = ("127.0.0.1",) if site.family == "sapdoor" else accounts.STANDING      # this copy stands for SAP's site: the same permissions as there
        with practice.applicant(), mock.patch.object(answers, "_history", lambda: site.jobs), mock.patch.object(accounts, "STANDING", sap):
            apply.run(f"http://127.0.0.1:{srv.server_address[1]}/job")
    except Exception as e:
        err = f"{type(e).__name__}: {str(e)[:120]}"
    finally:
        srv.shutdown()
    return (got[0] if got else None), err


def site_walk(seeds: list[int], minutes: float, log=print) -> dict:
    """Apply end to end on copies of today's career sites (lulu/sitegen.py): steps, Add buttons and
    pop-ups, one block per job, dates in each site's style, descriptions within the box's limit."""
    from . import sitegen
    end = time.time() + minutes * 60
    marks: dict = {}                                            # what -> [right, tries]
    by_site: dict = {}
    misses: list[str] = []
    for seed in seeds:
        if time.time() > end:
            break
        site = sitegen.Site(seed)
        sent, err = apply_site(site)
        if err:
            misses.append(f"{site.family} {seed}: {err}")
        s = by_site.setdefault(site.family, {"forms": 0, "sent": 0, "right": 0, "boxes": 0})
        s["forms"] += 1
        s["sent"] += sent is not None
        for what, ok, have in site.check(sent or {}):
            kind = re.sub(r"^job \d+ ", "", what)
            m = marks.setdefault(kind, [0, 0]); m[0] += ok; m[1] += 1
            s["right"] += ok; s["boxes"] += 1
            if not ok and sent and len(misses) < 40:
                misses.append(f"{site.family} {seed} ({len(site.jobs)} jobs): {what}: sent {have!r}")
    r = {"sites": {k: {**v, "right": round(100 * v["right"] / max(1, v["boxes"]), 1)} for k, v in by_site.items()},
         "parts": {k: round(100 * a / max(1, b), 1) for k, (a, b) in sorted(marks.items(), key=lambda kv: kv[1][0] / max(1, kv[1][1]))},
         "misses": misses[:40]}
    r["forms"], r["sent"] = sum(v["forms"] for v in by_site.values()), sum(v["sent"] for v in by_site.values())
    log(f"real-site copies: {r['sent']}/{r['forms']} sent; " + ", ".join(f"{k} {v['right']}%" for k, v in r["sites"].items()))
    return r


def apply_portal(portal) -> dict:
    """Lulu applies once at this made-up portal (gategen.Portal): Spirit gets in, Lac checks and submits."""
    from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
    from tests import practice
    from . import apply
    me = practice.LOGIN
    if portal.registered:
        portal.accounts[me["email"]] = "Older-Pass-7" if portal.old else me["password"]
    want = dict(portal.accounts) or {me["email"]: me["password"]}

    class H(BaseHTTPRequestHandler):
        def log_message(self, *a): pass

        def out(self, body: bytes, kind: str):
            self.send_response(200); self.send_header("Content-Type", kind); self.send_header("Content-Length", str(len(body))); self.end_headers(); self.wfile.write(body)

        def do_GET(self):
            self.out((practice.posting("Acme", "/form") if self.path == "/job" else portal.page).encode(), "text/html; charset=utf-8")

        def do_POST(self):
            self.out(json.dumps(portal.answer(self.path, json.loads(self.rfile.read(int(self.headers["Content-Length"])) or b"{}"))).encode(), "application/json")
    srv = ThreadingHTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    asked, shown, told = 0, False, 0
    try:
        with practice.applicant(older="Older-Pass-7" if portal.old else "") as log:
            out = apply.run(f"http://127.0.0.1:{srv.server_address[1]}/job")
            asked = sum(c["q"].startswith("Submit") for c in log["confirm"])
            told = len(log["notified"])
            shown = any(p in repr({k: v for k, v in log.items() if k != "mem"}) for p in (me["password"], "Older-Pass-7"))
    except Exception as e:
        out = f"{type(e).__name__}: {str(e)[:200]}"
    finally:
        srv.shutdown()
    got = portal.sent[0] if portal.sent else {}
    return {"seed": portal.seed, "way": portal.way, "out": out, "in": portal.accounts == want and bool(asked or got) and told == portal.old, "told": told, "old": portal.old, "calls": portal.calls,
            "sent": len(portal.sent) == 1 and asked >= 1, "wrong": [f"{k}: {got.get(k)!r}" for k, v in portal.key.items() if got and got.get(k) != v],
            "bad": portal.bad, "password_shown": shown, "asked": asked, "sent_n": len(portal.sent), "last": portal.last, "rewrite": portal.rewrite}


def portal_walk(seeds: list[int], minutes: float, split: int, log=print) -> dict:
    """Spirit's and Lac's own practice, end to end, on last buttons worded in ways they never trained on."""
    from . import gategen
    end, rows = time.time() + minutes * 60, []
    for seed in seeds:
        if time.time() > end:
            break
        rows.append(apply_portal(gategen.Portal(seed, split, exam=True)))
    r = {"portals": len(rows), "got_in": sum(x["in"] for x in rows), "sent": sum(x["sent"] for x in rows), "all_right": sum(x["sent"] and not x["wrong"] for x in rows),
         "sent_without_yes": sum(bool(x["sent_n"]) and not x["asked"] for x in rows), "wrong_buttons": sum(len(x["bad"]) for x in rows), "password_shown": sum(x["password_shown"] for x in rows),
         "misses": [f"{x['seed']} ({x['way']}, '{x['last']}'): {'; '.join(x['wrong'] + x['bad']) or x['out'][:160]}" for x in rows if not x["sent"] or x["wrong"] or x["bad"]][:20]}
    log(f"portals: Spirit got in at {r['got_in']}/{len(rows)}; Lac submitted {r['sent']}, every box right in {r['all_right']}")
    return r


# ---------------------------------------------------------------- the night
def _read_jsonl(p: Path) -> list[dict]:
    try:
        return [json.loads(x) for x in p.read_text().splitlines() if x.strip()]
    except (OSError, ValueError):
        return []


def _load_json(p: Path, default):
    try:
        return json.loads(p.read_text())
    except (OSError, ValueError):
        return default


def _save_json(p: Path, o) -> None:
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_suffix(".tmp")
    tmp.write_text(json.dumps(o, separators=(",", ":")))
    tmp.replace(p)


def _keep_last(p: Path, rows: list[dict], n: int) -> None:
    p.parent.mkdir(parents=True, exist_ok=True)
    old = _read_jsonl(p)
    p.write_text("".join(json.dumps(r, separators=(",", ":")) + "\n" for r in (old + rows)[-n:]))


def running() -> bool:
    """Is a practice session alive? A marker left by one that was killed doesn't count."""
    try:
        pid = int(LOCK.read_text())
        return b"gym" in Path(f"/proc/{pid}/cmdline").read_bytes() if Path("/proc").is_dir() else time.time() - LOCK.stat().st_mtime < 3 * 3600
    except (OSError, ValueError):
        return False


def due(now: datetime) -> bool:
    """Tonight's practice hasn't been finished: from 00:05, and again until 05:00 if it was cut short
    (a crash, a restart), at most 3 tries a night."""
    if now.hour >= NIGHT_LAST or (now.hour == NIGHT_HOUR and now.minute < 5) or running():
        return False
    day = now.strftime("%Y-%m-%d")
    last = (_read_jsonl(NIGHTS)[-1:] or [{}])[0].get("night", "")
    tries = _load_json(TRIES, {})
    return not last.startswith(day) and (tries.get("day") != day or tries.get("n", 0) < 3)


def first_seed(now: datetime) -> int:
    """Where tonight's forms start. A form is made from its number, and no two nights share a number,
    so no form ever comes back."""
    return int(now.strftime("%Y%m%d")) * 10_000_000 + random.randrange(9_000_000)


def night(quick: bool = False, budget_min: float = BUDGET_MIN, log=print) -> dict:
    """The whole session. Forms per night scale to the time: ~20,000 boxes a minute on 4 workers."""
    HOME.mkdir(parents=True, exist_ok=True)
    LOCK.write_text(str(os.getpid()))
    scratch = Path(tempfile.mkdtemp(prefix="lulu-gym-", dir="/dev/shm" if Path("/dev/shm").is_dir() else None))
    os.environ["TMPDIR"] = str(scratch)                     # browser profiles, uploads: RAM, and gone at the end
    tempfile.tempdir = str(scratch)
    (scratch / "Resume.pdf").write_bytes(b"%PDF-1.4 practice")
    start, end = time.time(), time.time() + budget_min * 60
    base = first_seed(datetime.now()) if not quick else random.randrange(10**9)
    workers = max(2, min(6, (os.cpu_count() or 4) // 3))
    split = random.randrange(4)                             # tonight's exam: a quarter of the wordings she never trains on
    report: dict = {"night": datetime.now().strftime("%Y-%m-%d %H:%M"), "quick": quick}
    try:
        from . import formgen
        extra = {k: [w for w in v if sensible(k, w)] for k, v in _load_json(WORDINGS, {}).items()}
        fresh: dict = {}
        if not quick:                                       # tonight's new wordings are for tonight's exam; she trains on them from tomorrow
            fresh = {k: new for k, v in new_wordings(min(8, budget_min * 0.15), log).items() if (new := [w for w in v if w not in extra.get(k, [])])}
        formgen.EXTRA.update(extra)
        n = 400 if quick else 6000
        t = time.time()
        before = drill(list(range(base, base + n)), use_net=True, workers=workers, extra=extra, part="train", split=split)
        speed = n / max(1, time.time() - t)
        report["before"] = tally(before)
        report["before_rules_only"] = tally(drill(list(range(base, base + min(n, 1500))), use_net=False, workers=workers, extra=extra))
        log(f"drill: {n} forms ({speed:.0f}/s): {report['before']['right']}% of boxes right")
        if not quick:                                       # more forms while there's time, leaving room to learn and walk
            room = (end - time.time()) - 60 * 24
            more = max(0, min(40000, int(room * speed * 0.6)))
            if more:
                before += drill(list(range(base + n, base + n + more)), use_net=True, workers=workers, extra=extra, part="train", split=split)
            report["drilled_forms"] = n + more
            hold = drill(list(range(base + 10**5, base + 10**5 + 3000)), use_net=False, workers=workers, extra=extra, part="exam", split=split)
            report["exam_rules_only"] = tally(hold)
            report["learn"] = learn(before, hold, log)
            from . import doors, gategen
            report["doors"] = d = doors.train(gategen.buttons(base + 6 * 10**5, 12000, split, False), gategen.buttons(base + 7 * 10**5, 3000, split, True))
            log(f"buttons: {d['right']:.0%} of unseen wordings right, sure of {d['sure_of']:.0%} at {d['right_when_sure']:.1%} right ({'kept' if d['kept'] else 'not kept'})")
            after = drill(list(range(base + 2 * 10**5, base + 2 * 10**5 + 3000)), use_net=True, workers=workers, extra=extra, part="exam", split=split)
            report["after"] = tally(after)
            report["learning"] = learning(base, workers, extra, fresh, split, log)
            log(f"on new forms in wordings she never trained on: {report['exam_rules_only']['right']}% by rules alone, {report['after']['right']}% with what she learned")
            miss = [{"key": r["key"], "field": r["field"]} for r in before + after if r["mark"] in ("asked", "wrong") and r.get("field") and r["role"] == "fact"]
            random.shuffle(miss)
            _keep_last(MISSES, miss[:1500], KEEP_MISSES)
            filled = fill_drill(list(range(base + 4 * 10**5, base + 4 * 10**5 + 4000)), workers, extra, minutes=min(8, max(2, (end - time.time()) / 60 / 3)))
            report["fill"] = {"forms": len({r["seed"] for r in filled}), "kinds": by_kind(filled)}
            log("filled for real: " + ", ".join(f"{k} {v[0]}%" for k, v in report["fill"]["kinds"].items()))
            report["portals"] = portal_walk(list(range(base + 8 * 10**5, base + 8 * 10**5 + 300)), min(6, max(2, (end - time.time()) / 60 / 4)), split, log)
            report["sites"] = site_walk(list(range(base + 5 * 10**5, base + 5 * 10**5 + 400)), min(15, max(3, (end - time.time()) / 60 / 2)), log)
            report["unseen_walk"] = walk(list(range(base + 9 * 10**5, base + 9 * 10**5 + 200)), min(6, max(2, (end - time.time()) / 60 / 3)), log, unseen=True)
            report["walk"] = walk(list(range(base + 3 * 10**5, base + 3 * 10**5 + 500)), max(3, (end - time.time()) / 60 - 1), log)
        else:
            report["drilled_forms"] = n
            filled = fill_drill(list(range(base + 4 * 10**5, base + 4 * 10**5 + 12)), 2, extra)
            report["fill"] = {"forms": len({r["seed"] for r in filled}), "kinds": by_kind(filled)}
            report["sites"] = site_walk(list(range(base + 5 * 10**5, base + 5 * 10**5 + 2)), 3, log)
            report["walk"] = walk(list(range(base + 3 * 10**5, base + 3 * 10**5 + 3)), 3, log)
        report["examples"] = [f"{r['key']}: {r['label'][:70]!r} → {r['mark']} ({r['said']!r})" for r in before if r["mark"] in ("wrong", "robot")][:12]
        report["minutes"] = round((time.time() - start) / 60, 1)
        if not quick:
            _keep_last(NIGHTS, [report], KEEP_NIGHTS)
        return report
    finally:
        shutil.rmtree(scratch, ignore_errors=True)
        LOCK.unlink(missing_ok=True)


def summary(r: dict) -> str:
    b, a, w = r.get("before", {}), r.get("after") or r.get("before", {}), r.get("walk", {})
    s = (f"Form practice: {r.get('drilled_forms', 0):,} new forms, {b.get('boxes', 0):,} boxes, {b.get('right')}% read and answered right. "
         f"On wordings she never trained on: {r.get('exam_rules_only', {}).get('right')}% by rules, {a.get('right')}% with what she learned. "
         f"Whole forms filled and sent: {w.get('sent', 0)}/{w.get('forms', 0)}, {w.get('right')}% of boxes right, asked you {w.get('asked_you', 0)} times.")
    if (g := r.get("learning")):
        s += (f" Learning or memorizing: {g['known']['right']}% on the kind of form she practises, {g['unseen']['right']}% on forms unlike any of them"
              + (f"; {u['sent']}/{u['forms']} of those filled and sent." if (u := r.get("unseen_walk") or {}).get("forms") else "."))
    s += (f" Boxes no person could see, filled: {b.get('robot', 0)} (aim 0). Real boxes missed: {b.get('unread', 0)} unread,"
          f" {b.get('blank', 0)} left blank.")
    if (fk := (r.get("fill") or {}).get("kinds")):
        worst = [f"{k} {v[0]:.0f}%" for k, v in list(fk.items())[:3]]
        s += f" Filled {r['fill']['forms']} forms for real; hardest kinds of box: {', '.join(worst)}."
    if (st := r.get("sites") or {}).get("forms"):
        worst = [f"{k} {v}%" for k, v in list(st.get("parts", {}).items())[:3]]
        s += (f" Copies of real career sites: {st['sent']}/{st['forms']} sent; "
              + ", ".join(f"{k} {v['right']:.0f}%" for k, v in st["sites"].items()) + (f"; hardest: {', '.join(worst)}." if worst else "."))
    if (p := r.get("portals") or {}).get("portals"):
        s += (f" Spirit signed in or made the account at {p['got_in']}/{p['portals']} made-up portals; Lac checked and submitted {p['sent']}, every box right in {p['all_right']}."
              + (f" Wrong buttons pressed: {p['wrong_buttons']}." if p["wrong_buttons"] else "") + (f" SENT WITHOUT A YES: {p['sent_without_yes']}." if p["sent_without_yes"] else ""))
    if (six := (r.get("learn") or {}).get("crew") or {}).get("wordings"):
        s += f" Her six specialists: {six['together']:.0%} right together on wordings they'd never seen, {max(six['alone'].values()):.0%} for the best one alone."
    return s


def status() -> str:
    from . import fieldnet
    nights = _read_jsonl(NIGHTS)[-7:]
    lines = [f"{n['night']}: {n.get('drilled_forms', 0):,} forms, {n.get('before', {}).get('right')}% → {n.get('after', {}).get('right')}%, "
             f"walk {n.get('walk', {}).get('right')}%" for n in nights] or ["No nights yet."]
    size = sum(p.stat().st_size for p in HOME.glob("*") if p.is_file()) // 1024 if HOME.exists() else 0
    return "\n".join(lines + [f"Learned part: {fieldnet.info() or 'none yet'}", f"Kept on disk: {size:,} KB in {HOME}"])


def run_tonight(log=print) -> None:
    """Called in its own process by the server at night (see start())."""
    from . import profilecheck, vault
    try:
        profilecheck.in_own_process()                       # first: does the real profile answer the common questions?
    except Exception as e:
        log(f"profile check didn't run ({type(e).__name__})")
    r = night(log=log)
    log(summary(r))
    try:
        vault.notify(summary(r), "Lulu practised", "low")
    except Exception:
        pass


def _loop(log) -> None:
    import subprocess
    time.sleep(90)
    while True:
        now = datetime.now()
        try:
            if due(now):
                from .config import ROOT
                day, tries = now.strftime("%Y-%m-%d"), _load_json(TRIES, {})
                _save_json(TRIES, {"day": day, "n": tries.get("n", 0) + 1 if tries.get("day") == day else 1})
                with open(HOME / "last.log", "w") as out:       # what tonight's session said, if it needs looking into
                    subprocess.Popen([sys.executable, "-u", "-m", "lulu", "gym"], cwd=ROOT, stdout=out, stderr=out, start_new_session=True)
                log("form gym started")
        except Exception as e:
            log(f"form gym didn't start: {type(e).__name__}: {e}")
        time.sleep(120)


def start(log=print) -> None:
    threading.Thread(target=_loop, args=(log,), daemon=True, name="form-gym").start()


def main(args: list[str]) -> None:
    if "--status" in args:
        print(status())
    elif "--quick" in args:
        r = night(quick=True)
        print(summary(r)); print(json.dumps(r, indent=1)[:4000])
    else:
        run_tonight()
# Cups_Y1106
