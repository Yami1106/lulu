"""How Lulu finds the way forward on a career site when her rules don't say, and learns it.

Every site words its buttons its own way ("Continue Application", "Let's go", "I'm ready"). Instead
of a rule for each, when the rules find nothing (or a page keeps coming back) Lulu:
  1. presses what worked on this same site before: hers, or the button the owner clicked when she
     handed them the browser;
  2. otherwise has her model read the page's buttons and pick the one that moves the application on;
  3. remembers whatever actually moved the page, so next time it is step 1.
Never chosen this way: social sign-ins, account creation, back/delete, and the final submit (that
still goes through the owner's yes). Only button labels are kept, never anything typed.
"""
from __future__ import annotations

import re
import time
from urllib.parse import urlparse

from pydantic import BaseModel

from . import store

KEY = "site_ways"
NEVER = ("social", "back", "create", "sign_in", "submit")
NAV = re.compile(r"^(skip to|home$|search( for)? jobs|settings|candidate home|privacy|cookie|accept|reject|follow us|"
                 r"(options|preferences|help)$|facebook|twitter|x$|youtube|glassdoor|instagram|menu|language|english|log ?out|sign ?out|select( one)?$|"
                 r"choose|view all|benefits|help|faq|about|contact|learn more)|polic(y|ies)|terms|cookie|privacy", re.I)


# away from this job: the list, other jobs, or a form for "general interest" (Atlas Oil's page had no Apply button, and
# "clicking here" on its job list opened that form, 2026-12-26)
AWAY = re.compile(r"^(go |return |take me )?back\b|\b(job|jobs|position|positions|career|careers|openings|vacancies) (list|board|search|home)\b|\b(all|other|more|similar|open|current) (open )?(jobs|positions|openings|roles|vacancies)\b|"
                  r"^click(ing)? here\W*$|^here\W*$|general (application|interest)|talent (community|network|pool)|(job|email) alert", re.I)


def host(url: str) -> str:
    return (urlparse(url).hostname or "").lower()


def _n(t: str) -> str:
    return " ".join(re.sub(r"[^\w ]+", " ", (t or "").lower()).split())


def usable(b: dict, url: str = "") -> bool:
    """A button that may move an application on: not risky, not a menu or policy link, not off to another site."""
    t = (b.get("text") or "").strip()
    away = bool(url and b.get("link") and b.get("href", "").startswith("http") and host(b["href"]) != host(url))
    return bool(t) and len(t) <= 60 and not b.get("disabled") and not b.get("field") and b.get("does") not in NEVER and not NAV.search(t) and not AWAY.search(t) and not away


def known(url: str) -> list[dict]:
    return (store.load(KEY) or {}).get(host(url), [])


def recall(url: str, buttons: list[dict], skip: set[str] = frozenset()) -> dict | None:
    """A button on this page that moved things on at this site before (most used first)."""
    have = {_n(b["text"]): b for b in buttons if usable(b, url) and _n(b["text"]) not in skip}
    for w in sorted(known(url), key=lambda w: (-w.get("n", 1), -w.get("last", 0))):
        if (b := have.get(_n(w["text"]))):
            return {**b, "way": "remembered"}
    return None


def elsewhere(url: str, buttons: list[dict], skip: set[str] = frozenset()) -> dict | None:
    """Spirit's shared experience: a wording that moved applications on at other sites (most sites first)."""
    n: dict[str, int] = {}
    for h, ways in (store.load(KEY) or {}).items():
        if h != host(url):
            for t in {_n(w["text"]) for w in ways}:
                n[t] = n.get(t, 0) + 1
    hit = [b for b in buttons if usable(b, url) and _n(b["text"]) not in skip and n.get(_n(b["text"]))]
    return {**max(hit, key=lambda b: n[_n(b["text"])]), "way": "elsewhere"} if hit else None


def learn(url: str, text: str, by: str) -> None:
    """This button moved the application on at this site."""
    if not text or len(text) > 60 or not usable({"text": text, "does": _does(text)}):
        return
    all_ = store.load(KEY) or {}
    ways = all_.get(host(url), [])
    hit = next((w for w in ways if _n(w["text"]) == _n(text)), None)
    if hit:
        hit["n"], hit["last"] = hit.get("n", 1) + 1, time.time()
    else:
        ways.append({"text": text.strip(), "by": by, "n": 1, "last": time.time()})
    all_[host(url)] = ways[-30:]
    store.save(KEY, all_)


def _does(text: str) -> str:
    from .forms import does
    return does(text)


class Pick(BaseModel):
    number: int          # the button's number, or -1 when none moves the application on
    why: str


def guess(url: str, page_text: str, buttons: list[dict], fields: list[dict], skip: set[str] = frozenset()) -> dict | None:
    """Her model reads the page and picks the button that moves the application on, or None."""
    from . import llm
    cands = [b for b in buttons if usable(b, url) and _n(b["text"]) not in skip]
    if not cands:
        return None
    listing = "\n".join(f"{i}. \"{b['text']}\"" + (f" (under '{b['section'][:50]}')" if b.get("section") else "") + (" [link]" if b.get("link") else "")
                        for i, b in enumerate(cands[:60]))
    labels = ", ".join(dict.fromkeys(f["label"][:40] for f in fields if f.get("label")))[:600] or "none"
    try:
        p = llm.ask_json("apply", f"""Lulu is applying to a job for her owner on {host(url)} and is stuck: none of her rules
found the way forward on this page. Which ONE button moves the job application forward: opens the
application form, continues or resumes it, or goes on to its next page?

Buttons on the page:
{listing}

Form fields on the page: {labels}

The page's text (start):
{page_text[:2000]}

Answer with that button's number, or -1 if none of them moves the application forward (site menus,
search, filters, other jobs, help and policy links never do).""", Pick, effort="low", max_tokens=400, private=True)
    except Exception:
        return None
    return {**cands[p.number], "way": "guessed"} if 0 <= p.number < len(cands) else None


# Cups_Y1106
