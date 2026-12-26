"""Today's job links: up to 60 open jobs that fit the owner, each linking to the company's own application page.

Every morning (lulu daily) and whenever the owner asks. Two sources, both open to programs:
  - the community job lists on GitHub (LISTS below): one public file each, updated all day, direct links;
  - the companies' own public boards (lulu/boards.py).
Never LinkedIn or Indeed: their terms forbid programs, and the owner could lose the account.

Plain rules pick and order the jobs (no model): in the owner's areas (each field gets a share of the places), in the US, not senior, not PhD-only, no citizenship
or sponsorship wall, at most a few per company. Applied, skipped and closed jobs leave the list and new ones take their place.
`apply(which)` goes through chosen links: the owner says yes once to the named jobs. Each finished form
is then sent by the owner's rule (apply.review): the crew alone when everything checks out, else after the owner's own yes.
"""
from __future__ import annotations

import datetime as dt
import json
import re
import time
import urllib.request
from contextlib import nullcontext
from urllib.parse import urlparse

from . import boards, confidential, jobs, store, tailor, ui
from .config import DIGESTS

A_DAY = 60
PER_COMPANY = 3
OLDEST = 60                    # days since it was posted
MAX_FILE = 60_000_000
LISTS = {"internships": "https://raw.githubusercontent.com/SimplifyJobs/Summer2027-Internships/dev/.github/scripts/listings.json",
         "new grad": "https://raw.githubusercontent.com/SimplifyJobs/New-Grad-Positions/dev/.github/scripts/listings.json"}
NEVER = re.compile(r"(^|\.)(linkedin|indeed|glassdoor|ziprecruiter|handshake|joinhandshake)\.", re.I)

CORE = re.compile(r"robot|perception|slam|computer vision|\bvision\b|autonom|autopilot|self.driving|locali[sz]ation|\b3d\b|lidar|sensor fusion|"
                  r"state estimation|motion planning|navigation|calibration|\bdrones?\b|\buav\b|embodied|manipulation", re.I)
AI = re.compile(r"machine learning|deep learning|reinforcement learning|\bml\b|\bai\b|artificial intelligence|multimodal|simulation|\bnlp\b|natural language|\bllms?\b|generative", re.I)
# The owner (2026-12-25): robotics, computer science, AI, deep learning and computer vision are all good. Plain software and data jobs:
CS = re.compile(r"software (?:engineer|develop)|\bsw?e\b|\bsde\b|computer (?:science|engineer)|computer scientist|back.?end|full.?stack|front.?end|data (?:scien|engineer)|"
                r"\bdevelopers?\b|embedded|firmware|applied scientist|algorithm|programmer|platform engineer|infrastructure engineer", re.I)
SHARE = {"robotics": .5, "ai": .3, "cs": .2}          # of the day's places; what one field can't fill goes to the best of the rest
NOT_THEM = re.compile(r"undergrad|high.?school|bachelor|\bbs\b(?!\s*/)|sophomore|freshman|rising (junior|senior)|\bmba\b|marketing|sales|account|legal|\bhr\b|"
                      r"recruit|finance|learning (and|&) development|clinical|nurs|\boperator\b|post.?doc|teacher|tutor|\bpolicy\b|technician|user research|market research", re.I)
OTHER_TRADE = re.compile(r"mechanical|electrical|manufacturing|optical|radiometr|\bfpga\b|quantum|structures|\bdesigner\b|process engineer|hardware|civil|chemical", re.I)
# Mostly US-person work (export control, clearance): last in the list unless the owner is one. The posting itself is read before applying.
DEFENSE = re.compile(r"lockheed|northrop|raytheon|\brtx\b|general dynamics|l3 ?harris|\bbae\b|anduril|shield ai|aerovironment|saronic|leidos|\bsaic\b|booz allen|"
                     r"applied physics|draper|mitre\b|sandia|lincoln lab|general atomics|huntington ingalls|national laborator|\bdefen[cs]e\b", re.I)
STATES = set("AL AK AZ AR CA CO CT DE DC FL GA HI ID IL IN IA KS KY LA ME MD MA MI MN MS MO MT NE NV NH NJ NM NY NC ND OH OK OR PA RI SC SD TN TX UT VT VA WA WV WI WY".split())
US = re.compile(r"united states|\busa?\b|\bu\.s\.|^\s*(sf|nyc|la|dc)\s*$|san francisco|new york|bay area|seattle|boston|austin|pittsburgh|california|texas|massachusetts|washington", re.I)
ABROAD = re.compile(r"canada|\buk\b|united kingdom|england|london|india|china|singapore|germany|france|japan|korea|taiwan|israel|netherlands|switzerland|zurich|ireland|"
                    r"poland|spain|sweden|australia|brazil|mexico|toronto|vancouver|montreal|bangalore|bengaluru|shanghai|beijing|tokyo|berlin|munich|, (ON|BC|QC|AB)\b", re.I)
START = {"winter": 12, "spring": 1, "summer": 5, "fall": 8}


def in_us(places: list[str]) -> bool:
    def one(p: str) -> bool:
        if ABROAD.search(p):
            return False
        return bool(US.search(p) or any(s in STATES for s in re.findall(r"\b[A-Z]{2}\b", p)) or re.fullmatch(r"\s*remote\s*", p, re.I))
    return any(one(p) for x in places for p in re.split(r"[;|]", x or ""))


def started(terms: list[str]) -> bool:
    """Every term this job is for has already begun ("Summer 2026"). No term given: it hasn't."""
    now, known = dt.date.fromisoformat(store.today()), []
    for t in terms or []:
        if (m := re.fullmatch(r"\s*(winter|spring|summer|fall)\s+(\d{4})\s*", str(t), re.I)):
            known.append((int(m[2]), START[m[1].lower()]) < (now.year, now.month))
        else:
            return False
    return bool(known) and all(known)


def _same(url: str) -> str:
    """One address for one posting: without tracking words, "/apply" or a changed board name."""
    u = urlparse(url)
    keep = "&".join(p for p in u.query.split("&") if p and not re.match(r"(utm_|ref=|source=|src=|gh_src=|lever-source|embed=|iis=|iisn=)", p, re.I))
    host = re.sub(r"^www\.|^job-boards\.|^boards\.", "", u.netloc.lower())
    return host + re.sub(r"/(apply|application)/?$", "", u.path.rstrip("/"), flags=re.I).lower() + ("?" + keep if keep else "")


def _clean(url: str) -> str:
    u = urlparse(url)
    keep = "&".join(p for p in u.query.split("&") if p and not re.match(r"utm_|ref=Simplify", p, re.I))
    return u._replace(query=keep).geturl()


def score(role: str, degrees: list[str] = (), company: str = "") -> int:
    """How close the title is to the owner's work: 5-6 robotics and perception, 3-4 AI, 1-2 the rest of their areas; less for
    another trade, a bachelor's-only opening, or a defense company when the owner isn't a US person."""
    us = str((store.profile().get("work_authorization") or {}).get("us_person_itar_ear", "")).strip().lower().startswith("y")
    n = 5 if CORE.search(role) else 3 if AI.search(role) else 1
    return n + (1 if boards.EARLY.search(role) else 0) - (1 if degrees and "Master's" not in degrees else 0) \
        - (2 if OTHER_TRADE.search(role) else 0) - (3 if not us and DEFENSE.search(f"{company} {role}") else 0)


def field(role: str) -> str:
    return "robotics" if CORE.search(role) else "ai" if AI.search(role) else "cs"


def _fits(role: str, company: str, url: str) -> bool:
    phd = "ph" in str(((store.profile().get("education") or [{}])[0]).get("degree", "")).lower()
    if not url.startswith("https://") or NEVER.search(urlparse(url).netloc) or confidential.is_confidential(f"{company} {role}"):
        return False
    if not (boards.relevant({"role": role}) or (CS.search(role) or AI.search(role)) and not boards.SENIOR.search(role)) or NOT_THEM.search(role):
        return False
    return phd or not (jobs.PHD_ONLY.search(role) and not jobs.MS_OK.search(role))


def _download(url: str) -> list[dict]:
    req = urllib.request.Request(url, headers={"User-Agent": "lulu-jobs/1.0", "Accept": "application/json"})
    with urllib.request.urlopen(req, timeout=90) as r:
        raw = r.read(MAX_FILE + 1)
    if len(raw) > MAX_FILE:
        raise ValueError("the list is too big")
    return json.loads(raw)


def from_lists() -> tuple[list[dict], list[str]]:
    out, failed, oldest = [], [], time.time() - OLDEST * 86400
    for name, url in LISTS.items():
        try:
            rows = _download(url)
        except Exception as e:
            failed.append(f"{name} list ({type(e).__name__})")
            continue
        for j in rows:
            try:
                role, company, link, deg = str(j["title"]).strip(), str(j["company_name"]).strip(), str(j["url"]), j.get("degrees") or []
                if not j.get("active") or j.get("is_visible") is False or j["date_posted"] < oldest or started(j.get("terms") or []):
                    continue
                if re.search(r"citizen|not offer", str(j.get("sponsorship")), re.I) or deg == ["PhD"] and not _fits("PhD " + role, company, link):
                    continue
                if _fits(role, company, link) and in_us(j.get("locations") or []):
                    out.append({"company": company, "role": role, "location": ", ".join(j["locations"][:2]), "url": _clean(link),
                                "posted": dt.date.fromtimestamp(j["date_posted"]).isoformat(), "score": score(role, deg, company)})
            except (KeyError, TypeError, ValueError):       # one odd row never loses the list
                continue
    return out, failed


def from_boards() -> tuple[list[dict], list[str]]:
    found, failed = boards.search((store.profile().get("job_search") or {}).get("boards") or [])
    out = []
    for j in found:
        if not _fits(j["role"], j["company"], j["url"]) or not in_us([j["location"]]) or tailor.knockouts(j["text"]) or jobs.checks(j, "")[1] < 5:
            continue
        out.append({"company": j["company"], "role": j["role"], "location": j["location"], "url": j["url"], "posted": j["posted"], "score": score(j["role"], company=j["company"])})
    return out, failed


def refresh(limit: int = A_DAY) -> dict:
    """Make today's list. If no source can be read, yesterday's stays."""
    old = store.load("job_links") or {"links": [], "done": []}
    (a, bad1), (b, bad2) = from_lists(), from_boards()
    if not a and not b:
        return {**old, "failed": bad1 + bad2}
    done, had = set(old["done"]), {_same(x["url"]) for x in old["links"]}
    tracked = {_same(r["Link"]) for r in store.tracker_rows() if r.get("Link")} | {(r.get("Company", "").lower().strip(), r.get("Role", "").lower().strip()) for r in store.tracker_rows()}
    seen, per, good = set(), {}, []
    for j in sorted(b + a, key=lambda j: (j["score"], j["posted"]), reverse=True):
        key, name = _same(j["url"]), (j["company"].lower().strip(), j["role"].lower().strip())
        if key in done or key in tracked or name in tracked or key in seen or name in seen or per.get(name[0], 0) >= PER_COMPANY:
            continue
        seen |= {key, name}
        per[name[0]] = per.get(name[0], 0) + 1
        good.append({**j, "new": key not in had})
    first = [j for f, part in SHARE.items() for j in [x for x in good if field(x["role"]) == f][:round(limit * part)]]
    links = sorted([*first, *[j for j in good if j not in first][:limit - len(first)]], key=good.index)      # best first, as before
    out = {"date": store.today(), "links": links, "done": old["done"][-5000:], "failed": bad1 + bad2}
    store.save("job_links", out)
    (DIGESTS / "links_latest.md").write_text(report(out), encoding="utf-8")
    return out


def today() -> dict:
    d = store.load("job_links")
    return d if d and d.get("date") == store.today() and d["links"] else refresh()


def report(d: dict | None = None) -> str:
    d = d or today()
    if not d["links"]:
        return "No job links right now." + (f" Couldn't read: {', '.join(d['failed'])}." if d.get("failed") else "")
    new = sum(bool(x.get("new")) for x in d["links"])
    safe = lambda s: re.sub(r"([\[\]*_`|<>])", r"\\\1", s)
    from . import daily_apply
    def note(x: dict) -> str:
        why = daily_apply.needs(x["url"])
        return f" · **needs you:** {safe(why)}" if why else ""
    lines = [f"**{len(d['links'])} open jobs for you** ({new} new), best matches first. Say \"apply to links 1-10\" to start.", ""]
    lines += [f"{i}. [{safe(x['role'])}]({x['url'].replace(' ', '%20').replace(')', '%29')}) - {safe(x['company'])} ({safe(x['location'])}"
              f"{', posted ' + x['posted'] if x['posted'] else ''}){' · new' if x.get('new') else ''}{note(x)}" for i, x in enumerate(d["links"], 1)]
    if d.get("failed"):
        lines += ["", f"Couldn't read today: {', '.join(d['failed'])}."]
    return "\n".join(lines) + "\n"


def pick(which: str, n: int) -> list[int]:
    """"1-5, 8", "top 10", "all" -> positions from 0."""
    w = which.lower()
    if re.search(r"\b(all|every)\b", w):
        return list(range(n))
    if (m := re.search(r"\b(?:top|first)\s+(\d+)", w)):
        return list(range(min(int(m[1]), n)))
    out = []
    for a, b in re.findall(r"(\d+)(?:\s*(?:-|–|to|through)\s*(\d+))?", w):
        out += range(int(a) - 1, min(int(b or a), n))
    return [i for i in dict.fromkeys(out) if 0 <= i < n]


def _finished(url: str) -> None:
    d = store.load("job_links") or {"links": [], "done": []}
    k = _same(url)
    d["links"] = [x for x in d["links"] if _same(x["url"]) != k]
    d["done"] = [*d["done"], k]
    store.save("job_links", d)
    if d["links"]:
        (DIGESTS / "links_latest.md").write_text(report(d), encoding="utf-8")


WAIT_FIRST, WAIT_THEN = 180, 20      # seconds a question waits in a list before that job is set aside; then, while nobody answers
DONE_WITH = ("Submitted", "Skipped", "That posting is closed", "Not submitted")


def apply(which: str) -> str:
    """Apply to the chosen links, one after another. What happens to each finished form: apply.submit."""
    from . import apply as one
    links = today()["links"]
    chosen = [links[i] for i in pick(which, len(links))]
    if not chosen:
        return report() if links else "No job links right now."
    names = "\n".join(f"- {x['role']} - {x['company']} ({x['location']})" for x in chosen)
    if not ui.confirm(f"Prepare {len(chosen)} application{'s' if len(chosen) > 1 else ''}?", yes="Prepare them", no="Not now",
                      detail=names + "\n\nLulu does them one by one, and skips any that would reject you anyway. Some sites save drafts. "
                                     + one.sending_rule()):
        return "Nothing started (you declined)."
    said, aside, end = {}, [], ""

    def go(n: int, x: dict, again: bool = False) -> str:
        ui.say(f"**{'Back to ' if again else ''}{n} of {len(chosen)}: {x['role']} - {x['company']}**")
        try:
            out = one.run(x["url"], prepare=True, title=x["role"], company=x["company"])
        except Exception as e:                              # one broken site doesn't end the batch
            out = f"Stopped on an error: {type(e).__name__}: {str(e)[:150]}"
        said[n] = f"{n}. {x['role']} - {x['company']}: {out.splitlines()[0][:220]}"
        return out

    with ui.patience(WAIT_FIRST, WAIT_THEN) if len(chosen) > 1 else nullcontext({"missed": 0}) as p:
        for n, x in enumerate(chosen, 1):
            if ui.stopped():
                end = f"Stopped by you before the other {len(chosen) - n + 1}."
                break
            missed = p["missed"]
            out = go(n, x)
            if out.startswith("Stopped: another chat"):
                break
            if ui.stopped():                                # stopped in the middle of this one: it isn't finished
                continue
            if p["missed"] > missed and not out.startswith("Submitted"):
                aside.append((n, x))
                ui.say("No answer yet, so this one waits. The next job goes on, and I come back to it at the end.")
                continue
            ui.say(out.splitlines()[0][:300])
            if out.startswith(DONE_WITH):
                _finished(x["url"])
    for n, x in aside:                                      # now each question waits as long as it takes
        if ui.stopped():
            break
        out = go(n, x, again=True)
        if not ui.stopped() and out.startswith(DONE_WITH):
            _finished(x["url"])
    lines = [said[n] for n in sorted(said)] + ([end] if end else [])
    sent = sum(": Submitted" in s for s in lines)
    return f"{sent} of {len(chosen)} submitted.\n\n" + "\n".join(lines)

# Cups_Y1106
