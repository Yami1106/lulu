"""What a button does, for wordings no rule knows, and which page is a way in.

Two of the crew work here (lulu/crew.py):
  Spirit  the door in:  sign-in and create-account pages: which kind this is, and which button to press
  Lac     the last one: which button sends the application, however it is worded

A rule (forms.DOES) decides first. Then what a wording did on a real site before (BOARD). Then a small
learner trained at night on made-up portals (lulu/gategen.py), only when it's sure. The one mistake that
must not happen is pressing a Submit believing it is a Next, so a button that might send the application
is treated as Submit: the owner is asked first (might_send).

Only button labels are kept: never an email, a password or anything typed.
"""
from __future__ import annotations

import json
import re

from . import fieldnet, store
from .config import DATA

FILE = DATA / "formgym" / "doors.json"
BOARD = "button_meanings"                      # store: wording -> {meaning: times seen on real sites}
MEANS = ("sign_in", "create", "next", "submit", "other")
_cache: dict = {"at": 0.0, "net": None}

SIGN = re.compile(r"\b(sign|log)[ -]?in\b|\bcreate (an? |your )?(\w+ )?(account|profile)\b|\bregister\b|\bsign ?up\b|\breturning (user|candidate|applicant)|\bnew (user|candidate|applicant)", re.I)
ASKS_IN = re.compile(r"(sign|log) ?in (or|to) (create|register|continue|apply|start|your)|(create|need|register for) an? (\w+ )?(account|profile) (to|or|before)|(already )?have an account|"
                     r"returning (user|candidate|applicant)|new (user|candidate|applicant)|before (you|we) (can )?(apply|start|begin|continue)", re.I)
NOT_FOUND = re.compile(r"(no|not|n't|couldn.?t|unable to)\b.{0,30}\b(account|user|profile|record|email)\b.{0,30}\b(found|exists?|match|recogni[sz]e|registered)|(find|recogni[sz]e) (an? |that |this |your )?(account|user|email|profile)|"
                       r"\b(account|user|email|profile)\b.{0,25}\b(not (found|exist|registered|recogni[sz]ed)|does ?n.?t exist|is ?n.?t registered)", re.I)
WRONG = re.compile(r"\b(password|credentials?|log ?in|sign ?in)\b.{0,60}\b(wrong|incorrect|invalid|not (valid|correct|match|recogni[sz]ed)|does ?n.?t match|did ?n.?t match|failed)|\b(wrong|incorrect|invalid|bad)\b.{0,60}\b(password|credentials?|log ?in|sign ?in)\b", re.I)
EITHER = re.compile(r"\b(e-?mail|user ?(name|id)?|account|log ?in)( address)?\b.{0,12}\b(or|and|/|and/or)\b.{0,12}\bpassword|\bpassword\b.{0,12}\b(or|and)\b.{0,12}\b(e-?mail|user)|credentials", re.I)
MAIL_CHECK = re.compile(r"(verification|confirmation|activation) (link|code|e-?mail).{0,60}(sent|to\b)|(sent|emailed) (you )?an? (verification|confirmation|activation)|check your (e-?mail|inbox) (to|for (a|the|your)) |"
                        r"verify your e-?mail|activate your account", re.I)
FINAL = re.compile(r"\b(send|submit|finish|finali[sz]e|complete|done|lodge|transmit|turn (it )?in|hand (it )?in|deliver|file (my|your|the|this)|apply)\b", re.I)
GUEST = re.compile(r"\b(as (a )?guest|without (an |creating an )?(account|registering|signing)|skip (sign|log|account|registration))", re.I)


def norm(t: str) -> str:
    return " ".join(re.sub(r"[^\w ]+", " ", (t or "").lower()).split())


def features(b: dict) -> list[str]:
    w = norm(b.get("text", "")).split()
    s = f" {' '.join(w)} "
    return ([f"w:{x}" for x in w] + [f"b:{x}_{y}" for x, y in zip(w, w[1:])] + [f"c:{s[i:i + 4]}" for i in range(len(s) - 3)] + ([f"w0:{w[0]}", f"we:{w[-1]}"] if w else [])
            + [f"link:{bool(b.get('link'))}", f"form:{bool(b.get('submit'))}"] + [f"s:{x}" for x in norm(b.get("section", "")).split()[:5]])


# ---------------------------------------------------------------- what it learned
def load() -> fieldnet.Net | None:
    try:
        at = FILE.stat().st_mtime
        if at != _cache["at"]:
            d = json.loads(FILE.read_text())
            _cache.update(at=at, net=fieldnet.Net(d["w"], d["margin"], list(MEANS)))
        return _cache["net"]
    except (OSError, ValueError, KeyError):
        return None


def _top(net: fieldnet.Net, b: dict) -> tuple[str, float]:
    s = sorted(net.scores(features(b)).items(), key=lambda kv: -kv[1])
    return (s[0][0], s[0][1] - (s[1][1] if len(s) > 1 else 0.0)) if s else ("", 0.0)


def seen(text: str) -> str:
    """What this wording did on real sites, if it always did the same."""
    m = (store.load(BOARD) or {}).get(norm(text)) or {}
    return next(iter(m)) if len(m) == 1 else ""


def wordless(b: dict) -> bool:
    """Only a picture (a calendar, a pencil, a bin): it opens something small, it never moves the form on.
    The learner sees no words in it and would go by the rest (2026-12-26: she kept pressing Workday's
    calendars). An arrow by itself is a word here."""
    t = b.get("text", "")
    return not any(c.isalnum() for c in t) and not re.fullmatch(r"\s*[→›»>⟶➔➜▶]+\s*", t)


MENU = re.compile(r"\s*(options|settings|preferences|menu|help|languages?|english\b.*|my (account|profile|jobs)|(sign|log) ?(out|off)|"
                  # the small print under every page, and a PDF viewer's own buttons (ADP's "Artificial Intelligence" and "Fit to page" were taken for "next", 2026-12-26)
                  r"(internet |data )?(privacy|legal|cookies?|terms|accessibility|requirements|artificial intelligence|ai)( (and|&) (privacy|cookies?|terms|conditions))?( (policy|policies|notices?|statements?|preferences|settings|requests?|of (use|service)))?|"
                  r"fit to (page|width)|zoom (in|out)|rotate.{0,20}|print|download|draw|undo|redo)\s*", re.I)


def meaning(b: dict) -> str:
    """The rule's word, else what it did before, else the learner's when it is sure, else ""."""
    if b.get("does"):
        return b["does"]
    if MENU.fullmatch(b.get("text", "")):                    # the page's own menu, whatever was learned: "Options" on SAP was taken for "next" (Teleflex, 2026-12-26)
        return ""
    if (m := seen(b.get("text", ""))):
        return m
    if wordless(b):
        return ""
    net = load()
    k, sure = _top(net, b) if net else ("", 0.0)
    return k if k and k != "other" and sure >= net.margin else ""


def might_send(b: dict) -> bool:
    """On a filled form: could this button send it? Only a clear No counts; in doubt the owner is asked first."""
    if b.get("does") == "submit":
        return True
    if b.get("does"):
        return False
    m = seen(b.get("text", ""))
    if m:
        return m == "submit"
    if FINAL.search(b.get("text", "")):
        return True
    return b.get("way") != "remembered" and meaning(b) != "next"


def likely_last(btns: list[dict]) -> dict | None:
    """Lac's best bet for the button that sends a filled form, when no wording is known for sure. The
    owner is asked before it is pressed, so a good guess is enough; a menu link never qualifies."""
    net, best = load(), []
    for b in btns:
        if b.get("does") or b.get("disabled") or b.get("field") or wordless(b) or b.get("link") and (b.get("href") or "").split("#")[0]:
            continue
        k, sure = _top(net, b) if net else ("", 0.0)
        final = bool(FINAL.search(b.get("text", "")))
        if k == "submit" or final and not (k == "other" and sure >= net.margin):      # past the sign-in, "lodge my application" can't be one
            best.append(((k == "submit") + final, sure, b))
    return {**max(best, key=lambda x: x[:2])[2], "does": "submit"} if best else None


def learned(text: str, what: str) -> None:
    """This button did that on a real site."""
    t = norm(text)
    if not t or len(t) > 60 or what not in MEANS:
        return
    d = store.load(BOARD) or {}
    d.setdefault(t, {})
    d[t][what] = d[t].get(what, 0) + 1
    store.save(BOARD, dict(list(d.items())[-400:]))


def train(rows: list[tuple[dict, str]], exam: list[tuple[dict, str]]) -> dict:
    """Learn from tonight's made-up buttons and sit an exam of wordings not in them. Saved when at least
    98% of what it is sure about is right and no Submit was taken for something else while sure."""
    known = [({"text": t}, next(iter(m))) for t, m in (store.load(BOARD) or {}).items() if len(m) == 1]
    have = {norm(b["text"]) for b, _ in rows}
    exam = [(b, k) for b, k in exam if norm(b["text"]) not in have]
    out = {norm(b["text"]) for b, _ in exam}
    net = fieldnet.train_feats([(features(b), k) for b, k in rows + [x for x in known if norm(x[0]["text"]) not in out for _ in range(5)]], epochs=5)
    g = sorted(((m, k == got, k == "submit" and got != "submit") for b, k in exam for got, m in [_top(net, b)]), key=lambda x: -x[0])
    right = 0
    net.margin, share, prec = 1e9, 0.0, 1.0
    for i, (m, ok, slip) in enumerate(g, 1):
        right += ok
        if slip:
            break
        if right / i >= 0.98 and (i == len(g) or g[i][0] < m):
            net.margin, share, prec = m, i / len(g), right / i
    subs = [b for b, k in exam if k == "submit"]
    caught = sum(_top(net, b)[0] == "submit" or bool(FINAL.search(b["text"])) for b in subs) / max(1, len(subs))
    keep = len(exam) >= 40 and share > 0.2
    if keep:
        FILE.parent.mkdir(parents=True, exist_ok=True)
        tmp = FILE.with_suffix(".tmp")
        tmp.write_text(json.dumps({"w": net.w, "margin": net.margin}, separators=(",", ":")))
        tmp.replace(FILE)
    return {"buttons": len(rows), "exam": len(exam), "right": round(sum(ok for _, ok, _ in g) / max(1, len(g)), 3), "sure_of": round(share, 3), "right_when_sure": round(prec, 4),
            "submits_noticed": round(caught, 4), "kept": keep}


# ---------------------------------------------------------------- Spirit: what kind of way in is this?
def gate(fields: list[dict], btns: list[dict], text: str) -> str:
    """"password" (a sign-in or create form), "email" (the address first, the password on the next
    page), "choice" (only buttons: sign in, create an account, Google...), or "" (not a way in)."""
    real = [f for f in fields if not f.get("unseen") and f["kind"] not in ("search", "check")]
    if any(f["kind"] == "password" for f in real):
        return "password"
    means = [(b, meaning(b)) for b in btns if not b.get("disabled")]
    if any(m in ("apply", "submit") for _, m in means):
        return ""
    way_in = [b for b, m in means if m in ("sign_in", "create")]
    if len(real) == 1 and real[0]["kind"] in ("text", "email") and re.search(r"e-?mail|user ?(name|id)", f"{real[0]['label']} {real[0]['placeholder']} {real[0]['name']}", re.I):
        return "email" if any(b["submit"] for b in way_in) or SIGN.search(real[0].get("section") or "") else ""
    if not real and way_in and ASKS_IN.search(text[:5000]) and not any(m == "next" and not GUEST.search(b["text"]) for b, m in means):
        return "choice"
    return ""


def creating(fields: list[dict], btns: list[dict]) -> bool:
    """Is this password form for a new account (not for signing in)?"""
    if sum(f["kind"] == "password" for f in fields) > 1:
        return True
    send = {meaning(b) for b in btns if b["submit"] and not b["link"]}
    if ("create" in send) != ("sign_in" in send):
        return "create" in send
    head = " ".join((f.get("section") or "") for f in fields if f["kind"] == "password")
    return bool(re.search(r"\b(create|register|sign ?up|new account)\b", head, re.I)) and not re.search(r"\b(sign|log) ?in\b", head, re.I)
# Cups_Y1106
