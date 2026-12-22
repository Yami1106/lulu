"""Job boards read directly (issue #8): public Greenhouse, Lever and Ashby postings.

The local model can't search the web, so the job radar reads companies' own applicant-tracking
boards through their public JSON APIs (no key, no login, no scraping of search engines). Titles
are filtered for the owner's areas, senior roles are skipped, and the local model scores fit
(lulu/jobs.py). Which boards: BOARDS below, plus any in the profile:

    job_search:
      boards: [greenhouse:waymo, lever:anybotics, ashby:skydio]    # added to the defaults

A board name is the part after the ATS host in a company's careers URL
(job-boards.greenhouse.io/<name>, jobs.lever.co/<name>, jobs.ashbyhq.com/<name>).
"""
from __future__ import annotations

import concurrent.futures as cf
import html
import json
import re
import urllib.request

# Robotics, autonomy and perception companies with public boards (checked 2026-12-21).
BOARDS = [f"greenhouse:{n}" for n in (
    "waymo", "nuro", "figureai", "agilityrobotics", "scaleai", "locusrobotics", "apptronik", "kodiak",
    "torcrobotics", "stackav", "motional", "diligentrobotics", "outrider")] + \
    [f"lever:{n}" for n in ("dexterity", "anybotics", "field-ai", "brightmachines")] + \
    [f"ashby:{n}" for n in ("skydio", "wayve", "physicalintelligence", "1x", "machina-labs",
                            "serverobotics", "saronic")]

URLS = {"greenhouse": "https://boards-api.greenhouse.io/v1/boards/{}/jobs?content=true",
        "lever": "https://api.lever.co/v0/postings/{}?mode=json",
        "ashby": "https://api.ashbyhq.com/posting-api/job-board/{}"}

AREA = re.compile(r"robot|perception|slam|computer vision|\bvision\b|autonom|locali[sz]ation|mapping|"
                  r"\b3d\b|lidar|sensor fusion|state estimation|calibration|machine learning|\bml\b|"
                  r"deep learning|learning|research|\bai\b|motion planning|navigation|simulation", re.I)
EARLY = re.compile(r"intern|new grad|university grad|graduate|early career|entry|junior|\bi\b|\b1\b|"
                   r"associate|resident|fellow|phd", re.I)
SENIOR = re.compile(r"senior|\bsr\b|staff|principal|lead\b|manager|director|head of|\bvp\b|chief|"
                    r"\biii\b|\biv\b|\b[3-9]\b|architect", re.I)


def _get(url: str):
    req = urllib.request.Request(url, headers={"User-Agent": "lulu-jobs/1.0", "Accept": "application/json"})
    with urllib.request.urlopen(req, timeout=20) as r:
        return json.loads(r.read())


def _plain(h: str) -> str:
    t = re.sub(r"<[^>]+>", " ", html.unescape(html.unescape(h or "")))
    return re.sub(r"\s+", " ", t).strip()


def fetch(board: str) -> list[dict]:
    """Postings on one board, as {company, role, location, url, posted, text}."""
    ats, name = board.split(":", 1)
    d = _get(URLS[ats].format(name))
    out = []
    if ats == "greenhouse":
        for j in d.get("jobs", []):
            out.append({"company": j.get("company_name") or name, "role": j["title"],
                        "location": (j.get("location") or {}).get("name", ""), "url": j["absolute_url"],
                        "posted": (j.get("first_published") or j.get("updated_at") or "")[:10],
                        "text": _plain(j.get("content", ""))})
    elif ats == "lever":
        for j in d:
            c = j.get("categories") or {}
            out.append({"company": name, "role": j["text"], "location": c.get("location", ""),
                        "url": j["hostedUrl"], "posted": "", "text": j.get("descriptionPlain", "")
                        + " " + " ".join(_plain(x.get("content", "")) for x in j.get("lists", []))})
    elif ats == "ashby":
        for j in d.get("jobs", []):
            if j.get("isListed") is False:
                continue
            out.append({"company": name, "role": j["title"], "location": j.get("location", ""),
                        "url": j["jobUrl"], "posted": (j.get("publishedAt") or "")[:10],
                        "text": j.get("descriptionPlain", "")})
    return out


def relevant(job: dict) -> bool:
    """In the owner's areas and not a senior role (titles like 'Engineer II' count as early)."""
    t = job["role"]
    return bool(AREA.search(t)) and not SENIOR.search(t)


def search(boards: list[str] | None = None, skip=lambda job: False) -> tuple[list[dict], list[str]]:
    """Relevant postings across boards (early-career first), and the boards that failed."""
    boards = list(dict.fromkeys((boards or []) + BOARDS))
    found, failed = [], []
    with cf.ThreadPoolExecutor(12) as ex:
        for b, res in zip(boards, ex.map(lambda b: _safe(fetch, b), boards)):
            if res is None:
                failed.append(b)
                continue
            found += [j for j in res if relevant(j) and not skip(j)]
    seen, out = set(), []
    for j in found:
        if j["url"] not in seen:
            seen.add(j["url"])
            out.append(j)
    out.sort(key=lambda j: (bool(EARLY.search(j["role"])), j["posted"]), reverse=True)   # early-career, newest
    return out, failed


def _safe(f, *a):
    try:
        return f(*a)
    except Exception:
        return None

# Cups_Y1106
