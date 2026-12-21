"""Job and PhD-position radar: searches the web, filters for fit, skips what you've seen."""
from __future__ import annotations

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


def scan(extra: str = "") -> list[Opening]:
    p = store.profile()
    seen = store.load("jobs_seen", [])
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
    fresh = [o for o in found
             if o.url not in seen and not store.already_tracked(o.company, o.role, o.url)]
    fresh.sort(key=lambda o: -o.fit_score)
    store.save("jobs_seen", seen + [o.url for o in fresh])
    store.save("jobs_latest", [o.model_dump() for o in fresh])
    write_digest(fresh)
    return fresh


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
