"""How the nights went and how each of the crew is doing, for the app's Progress page. Only reads.

Where the numbers come from:
  data/formgym/nights.jsonl          form practice (formgym.night), the last 30 nights
  data/formgym/crew.json, data/crew  the six specialists' last exam, and what real forms taught them (counts only)
  data/style/models/retrain.log      the nightly writing-style training (ml/style/retrain.py)
Practice uses a made-up applicant. From the style log only numbers are taken, never the test drafts in
it, and nothing the owner answered on a real form is returned: only how many lessons there are.
"""
from __future__ import annotations

import json
import re

from . import crew, formgym
from .config import DATA

STYLE_LOG = DATA / "style" / "models" / "retrain.log"
LOOKS_AT = {"Doomking": "the words of the question", "Cupsy": "the box's type and technical name", "Haba": "the options on offer",
            "Spirit": "where the box sits and its hints", "Mel": "pieces of words, so odd spellings too", "Lac": "the most similar question ever seen"}
CHOICE = ("cards", "radio", "pills", "pills-plain", "listbox", "native-select", "select-odd", "combo", "search", "async", "switch", "checklist")
KINDS = {"date-native": "Date picker", "async": "List that loads as you type", "cards": "Choice cards", "native-select": "Dropdown", "file": "File upload", "search": "Searchable list",
         "listbox": "Custom dropdown", "pills": "Choice buttons", "radio": "Radio buttons", "combo": "Type-or-pick box", "text": "Text box", "pills-plain": "Plain choice buttons",
         "checklist": "Tick several", "select-odd": "Unusual dropdown", "switch": "On/off switch", "check": "Checkbox", "date-split": "Date in three parts"}
SITES = {"workday": "Workday", "taleo": "Taleo", "greenhouse": "Greenhouse", "icims": "iCIMS", "successf": "SuccessFactors", "smartrec": "SmartRecruiters", "oracle": "Oracle"}
_style: dict = {"at": None, "nights": []}


def _asks(key: str) -> str:
    from . import formgen
    words = formgen.WORDS.get(key) or [key.replace("_", " ")]
    return words[0].replace("{p}", "").strip()


# ---------------------------------------------------------------- form practice
def _outcome(t: dict) -> dict:
    n = t.get("boxes", 0)
    other = sum(t.get(k, 0) for k in ("wrong", "asked", "blank", "robot", "unread"))
    return {"boxes": n, "right": max(0, n - other), "asked": t.get("asked", 0), "blank": t.get("blank", 0) + t.get("unread", 0), "wrong": t.get("wrong", 0) + t.get("robot", 0)}


def practice(n: dict) -> dict:
    """One night of form practice, as the page shows it."""
    learn, walk, portals, sites, fill = (n.get(k) or {} for k in ("learn", "walk", "portals", "sites", "fill"))
    after, before = n.get("after") or {}, n.get("exam_rules_only") or {}
    return {"night": n.get("night", ""), "minutes": n.get("minutes"), "forms": n.get("drilled_forms", 0), "boxes": (n.get("before") or {}).get("boxes", 0),
            "lessons": learn.get("rows", 0), "buttons": (n.get("doors") or {}).get("buttons", 0), "kept": bool(learn.get("kept")),
            "rules": before.get("right"), "learned": after.get("right"), "outcome": _outcome(after),
            "together": _pct((learn.get("crew") or {}).get("together")),
            "hardest": [{"name": _asks(k), "missed": c} for k, c in after.get("worst") or []],
            "learning": _learning(n), "walk": {k: walk.get(k, 0) for k in ("forms", "sent", "asked_you", "pressed_wrong_button")},
            "portals": {k: portals.get(k, 0) for k in ("portals", "got_in", "sent", "all_right", "wrong_buttons")},
            "sites": [{"name": SITES.get(k, k), "forms": v["forms"], "sent": v["sent"]} for k, v in (sites.get("sites") or {}).items()],
            "kinds": [{"name": KINDS.get(k, k), "right": v[0], "boxes": v[1]} for k, v in (fill.get("kinds") or {}).items()]}


def _learning(n: dict) -> dict | None:
    """Learning or memorizing: the same questions on the kind of form she practises and on forms unlike any of them."""
    if not (g := n.get("learning")):
        return None
    w = n.get("unseen_walk") or {}
    return {"known": g["known"]["right"], "unseen": g["unseen"]["right"], "boxes": g["unseen"]["boxes"], "wrong": g["unseen"]["wrong"] + g["unseen"]["robot"],
            "forms": w.get("forms", 0), "sent": w.get("sent", 0), "hardest": [_asks(k) for k, _ in g["unseen"].get("worst", [])[:4]]}


def _pct(x) -> float | None:
    return None if x is None else round(100 * x, 1)


# ---------------------------------------------------------------- the six
def _own_job(name: str, n: dict, lessons: dict) -> list[dict]:
    """How the part of the work that is this one's went that night: [{what, right, of}]. Whole-team
    results on that part, since they fill forms together."""
    fill = (n.get("fill") or {}).get("kinds") or {}
    p, d, b = n.get("portals") or {}, n.get("doors") or {}, n.get("before") or {}
    if name == "Doomking" and b.get("boxes"):
        return [{"what": "Boxes found on the page", "right": b["boxes"] - b.get("unread", 0), "of": b["boxes"]}]
    if name == "Cupsy" and (a := n.get("after") or {}).get("boxes"):
        o = _outcome(a)
        return [{"what": "Answers given that were true", "right": o["right"], "of": o["right"] + o["wrong"]}]
    if name == "Haba" and (rows := [fill[k] for k in CHOICE if k in fill]):
        return [{"what": "Right option picked", "right": round(sum(v[0] * v[1] / 100 for v in rows)), "of": sum(v[1] for v in rows)}]
    if name == "Spirit" and p.get("portals"):
        out = [{"what": "Signed in or made the account", "right": p["got_in"], "of": p["portals"]}]
        return out + ([{"what": "Buttons understood, new wordings", "right": round(d["right"] * d["exam"]), "of": d["exam"]}] if d.get("exam") else [])
    if name == "Lac" and p.get("sent"):
        return [{"what": "Sent with every box right", "right": p["all_right"], "of": p["sent"]}]
    return []


def six(nights: list[dict]) -> dict:
    lessons = crew.board()
    learned = {"wordings": len(lessons["means"]), "choices": sum(map(len, lessons["picks"].values())), "essays": len(lessons["essays"])}
    exams = [(n["night"][:10], c) for n in nights if (c := (n.get("learn") or {}).get("crew") or {}).get("alone")]
    last = exams[-1][1] if exams else {}
    talk = bool(last.get("talk"))
    return {"night": exams[-1][0] if exams else "", "wordings": last.get("wordings", 0), "together": _pct(last.get("together")), "acts_on": _pct(last.get("answers_share")),
            "right_when_sure": _pct(last.get("precision")), "talk": talk, "kept": bool(last.get("kept")), "learned": learned,
            "members": [{"name": n, "job": job, "looks_at": LOOKS_AT[n], "score": _pct((last.get("alone") or {}).get(n)),
                         "talked": _pct((last.get("talked") or {}).get(n)) if talk else None,
                         "history": [{"night": d, "score": _pct(c["alone"].get(n))} for d, c in exams],
                         "own": _own_job(n, nights[-1], learned) if nights else []} for n, job in crew.JOBS.items()]}


# ---------------------------------------------------------------- the writing style
START = re.compile(r"^.*?\[(\d{4}-\d\d-\d\d) (\d\d:\d\d):\d\d\] Start \(train", re.M)


def style_nights(text: str) -> list[dict]:
    """The finished (or failed) trainings in the log. One that was cut off and started again counts once."""
    at = [(m.start(), m[1], m[2]) for m in START.finditer(text)]
    out = []
    for i, (a, day, hour) in enumerate(at):
        part = text[a:at[i + 1][0] if i + 1 < len(at) else len(text)]
        done, failed = re.search(r"\] Done in (\d+) min", part), re.search(r"\] FAILED: ", part)
        if not (done or failed):
            continue
        ex, loss = re.search(r"SFT: (\d+) train / (\d+) val", part), re.findall(r"'eval_loss': '([\d.]+)'", part)
        checks = re.findall(r"\] Rewrite check: .*\((facts kept|missing)", part)
        out.append({"night": f"{day} {hour}", "ok": bool(done), "minutes": int(done[1]) if done else None, "examples": int(ex[1]) if ex else 0, "exam": int(ex[2]) if ex else 0,
                    "off": float(loss[-1]) if loss else None, "facts": checks.count("facts kept"), "checks": len(checks)})
    return out[-30:]


def style() -> dict:
    try:
        st = STYLE_LOG.stat()
        if _style["at"] != (st.st_mtime, st.st_size):
            _style.update(nights=style_nights(STYLE_LOG.read_text(encoding="utf-8", errors="replace")), at=(st.st_mtime, st.st_size))
    except OSError:
        return {"nights": [], "pieces": {}}
    try:
        with (DATA / "style" / "corpus.jsonl").open(encoding="utf-8") as f:
            kinds = [json.loads(x).get("kind") for x in f if x.strip()]
    except (OSError, ValueError):
        kinds = []
    return {"nights": _style["nights"], "pieces": {"messages": kinds.count("prompt"), "document passages": kinds.count("document"), "slides": kinds.count("slides"), "email passages": kinds.count("email")}}


def overview() -> dict:
    from . import style_retrain
    nights = [n for n in formgym._read_jsonl(formgym.NIGHTS) if not n.get("quick")]
    wordings = formgym._load_json(formgym.WORDINGS, {})
    return {"nights": [practice(n) for n in nights], "crew": six(nights), "style": style(),
            "practising": formgym.running(), "training": style_retrain.running(),
            "wordings": [{"name": _asks(k), "ways": v[-6:]} for k, v in sorted(wordings.items(), key=lambda kv: -len(kv[1]))[:8]], "wordings_total": sum(map(len, wordings.values()))}
# Cups_Y1106
