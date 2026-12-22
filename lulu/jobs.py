"""Job and PhD-position radar: reads company job boards (and searches the web when the model
can), scores fit against the owner's profile, skips what they've seen or applied to.

Boards (lulu/boards.py) work on the local model; web search needs Claude (`lulu model jobs opus`).
"""
from __future__ import annotations

import re

from pydantic import BaseModel

from . import llm, store
from .config import DIGESTS


class Opening(BaseModel):
    company: str          # company, lab or university
    role: str
    kind: str             # Full-time / Internship / PhD / RA
    location: str
    url: str              # direct posting or application URL
    posted_or_deadline: str
    fit_score: int        # 1-10
    why_fit: str
    red_flags: str        # e.g. citizenship required; "" if none


class Openings(BaseModel):
    openings: list[Opening]


class Score(BaseModel):       # reasons before the number: small models score better that way
    n: int                # the posting's number in the list
    kind: str             # Full-time / Internship / PhD / RA
    why_fit: str
    red_flags: str
    fit_score: int        # 1-10


class Scores(BaseModel):
    scores: list[Score]


MAX_SCORED = 40          # postings scored per scan (the newest early-career ones first)
BATCH = 8
NON_US = ("canada", "switzerland", "zurich", "singapore", "united kingdom", "london", "germany", "japan",
          "india", "vancouver", "toronto", "korea", "taiwan", "china", "israel", "netherlands", "france")


PHD_ONLY = re.compile(r"\bph\.?d\b", re.I)
MS_OK = re.compile(r"\b(ms|m\.s|master'?s?|bs/ms|ms/phd)\b", re.I)
CLEARANCE = re.compile(r"(security|secret|government) clearance|u\.?s\.? citizen(ship)?\s+(is\s+)?required|"
                       r"must be a u\.?s\.? citizen|requires? u\.?s\.? citizenship", re.I)
EXPORT = re.compile(r"\bitar\b|export control|\bear\b.{0,20}(regulat|control)|u\.?s\.? person", re.I)


def checks(job: dict, kind: str) -> tuple[list[str], int]:
    """Red flags the model tends to miss, from the posting and the profile; and a score cap."""
    p = store.profile()
    degree = str(((p.get("education") or [{}])[0]).get("degree", ""))
    wa = p.get("work_authorization") or {}
    us_person = str(wa.get("us_person_itar_ear", "")).strip().lower().startswith("y")
    flags, cap = [], 10
    if (kind.lower().startswith("intern") or "intern" in job["role"].lower()) and \
            PHD_ONLY.search(job["role"]) and not MS_OK.search(job["role"]) and not PHD_ONLY.search(degree):
        flags.append("for PhD students only")
        cap = 4
    if not us_person:
        if CLEARANCE.search(job["text"]):
            flags.append("asks for US citizenship or a clearance")
            cap = min(cap, 3)
        elif EXPORT.search(job["text"]):
            flags.append("mentions export-control rules (check eligibility)")
    return flags, cap


def from_boards(extra: str, seen: list[str]) -> list[Opening]:
    """Postings from company boards, scored by the model in small batches."""
    from . import boards
    p = store.profile()
    js = p.get("job_search") or {}
    jobs, failed = boards.search(js.get("boards") or [],
                                 skip=lambda j: j["url"] in seen or store.already_tracked(j["company"], j["role"], j["url"]))
    if any("us" in str(l).lower().split() or "remote" in str(l).lower() for l in js.get("locations", [])):
        jobs.sort(key=lambda j: any(w in j["location"].lower() for w in NON_US))   # US first (stable)
    jobs = jobs[:MAX_SCORED]
    out = []
    for i in range(0, len(jobs), BATCH):
        part = jobs[i:i + BATCH]
        listing = "\n\n".join(f"[{n}] {j['role']} - {j['company']} ({j['location']}; posted {j['posted'] or '?'})\n"
                               f"{j['text'][:900]}" for n, j in enumerate(part))
        got = llm.ask_json("jobs", f"""Score how well each posting fits the owner (1-10). Today is {store.today()}.

Who they are:
{store.profile_text()}

They want: {js.get('targets')}
Avoid: {js.get('avoid')}. Respect the work authorization in the profile. {extra}

For each posting give its number n, the kind (Full-time / Internship / PhD / RA), one
sentence why_fit naming the matching skills or projects, red_flags, then fit_score.
red_flags: anything that rules them out or needs checking: citizenship or clearance
required, a degree level they don't have or don't want (e.g. "PhD students only" when they
want MS-eligible roles), a start date or location that doesn't match what they want; "" if none.
fit_score: 9-10 = their exact focus and level, no red flags; 7-8 = strong match;
5-6 = partly related; 1-4 = weak match, or a red flag rules them out.

{listing}""", Scores, effort="low")
        for sc in got.scores:
            if 0 <= sc.n < len(part):
                j = part[sc.n]
                flags, cap = checks(j, sc.kind)
                flags += [sc.red_flags] if sc.red_flags.strip() else []
                out.append(Opening(company=j["company"], role=j["role"], kind=sc.kind, location=j["location"],
                                   url=j["url"], posted_or_deadline=f"posted {j['posted']}" if j["posted"] else "",
                                   fit_score=max(1, min(sc.fit_score, cap, 10)), why_fit=sc.why_fit,
                                   red_flags="; ".join(flags)))
    if failed:
        out_note = f"(Couldn't read {len(failed)} board(s): {', '.join(failed)}.)"
        from . import ui
        ui.say(out_note)
    return out


def scan(extra: str = "") -> list[Opening]:
    seen = store.load("jobs_seen", [])
    found = from_boards(extra, seen)
    if llm.route_for("jobs", {}).backend != "local":       # Claude can also search the web
        found += from_web(extra)
    fresh, urls = [], set()
    for o in sorted(found, key=lambda o: -o.fit_score):
        if o.url not in seen and o.url not in urls and o.fit_score >= 4 and \
                not store.already_tracked(o.company, o.role, o.url):
            urls.add(o.url)
            fresh.append(o)
    store.save("jobs_seen", seen + [o.url for o in fresh])
    store.save("jobs_latest", [o.model_dump() for o in fresh])
    write_digest(fresh)
    return fresh


def from_web(extra: str) -> list[Opening]:
    p = store.profile()
    tracked = [f"{r['Company']} - {r['Role']}" for r in store.tracker_rows()]
    research = llm.ask("jobs",
        f"""Find current openings for the owner. Today is {store.today()}.

Who they are (from their profile):
{store.profile_text()}

They want: {p['job_search']['targets']}
Avoid: {p['job_search']['avoid']}. Respect the work authorization in the profile.
{extra}

Already applied or tracked (skip these): {tracked}

Search company career pages and ATS boards (Greenhouse, Lever, Ashby, Workday),
lab and faculty pages, and university PhD/RA announcements. Prefer postings from the last
3 weeks that are still open. For each opening give the company/lab, exact role title,
type, location, the direct posting URL, posted date or deadline, and why it fits their
projects and skills from the profile. Aim for 10-20.""",
        tools=[llm.WEB_SEARCH], effort="medium")
    found = llm.ask_json("jobs",
        "Turn these search notes into a list of openings. Keep only ones with a real URL. "
        "Score fit 1-10 against the owner's profile and work authorization:\n" + store.profile_text() + "\n"
        "put citizenship/clearance requirements in red_flags.\n\n" + research,
        Openings, effort="low").openings
    return found


def write_digest(openings: list[Opening]):
    lines = [f"# Lulu job radar - {store.today()}", ""]
    if not openings:
        lines.append("No new openings since the last scan.")
    for i, o in enumerate(openings, 1):
        flag = f"  \n  ⚠ {o.red_flags}" if o.red_flags else ""
        lines.append(f"{i}. **{o.role}** - {o.company} ({o.kind}, {o.location}) - fit {o.fit_score}/10  \n"
                     f"  {o.why_fit}  \n  {o.posted_or_deadline} · {o.url}{flag}")
    path = DIGESTS / f"jobs_{store.today()}.md"
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    (DIGESTS / "jobs_latest.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    return path
# Cups_Y1106
