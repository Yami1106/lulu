"""Research digest: newest arXiv papers in CV / robotics / ML, ranked for the owner."""
from __future__ import annotations

import re
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET

from pydantic import BaseModel

from . import llm, persona, store
from .config import DIGESTS

CATS = ["cs.CV", "cs.RO", "cs.LG", "cs.AI", "eess.IV"]
ATOM = {"a": "http://www.w3.org/2005/Atom"}
KEYWORDS = ["slam", "odometry", "visual-inertial", "gaussian splatting", "nerf", "neural field",
            "3d reconstruction", "depth", "pose", "localization", "mapping", "perception",
            "autonomous", "robot", "manipulation", "motion planning", "world model",
            "vision-language-action", "vla", "diffusion policy", "tracking", "optical flow",
            "scene", "lidar", "event camera", "imitation", "reinforcement"]


def fetch(max_results: int = 300) -> list[dict]:
    q = "+OR+".join(f"cat:{c}" for c in CATS)
    url = ("http://export.arxiv.org/api/query?search_query=" + q +
           f"&sortBy=submittedDate&sortOrder=descending&max_results={max_results}")
    req = urllib.request.Request(url, headers={"User-Agent": "lulu-agent"})
    with urllib.request.urlopen(req, timeout=60) as r:
        root = ET.fromstring(r.read())
    papers = []
    for e in root.findall("a:entry", ATOM):
        papers.append({
            "id": e.findtext("a:id", "", ATOM).rsplit("/", 1)[-1],
            "title": " ".join(e.findtext("a:title", "", ATOM).split()),
            "summary": " ".join(e.findtext("a:summary", "", ATOM).split()),
            "published": e.findtext("a:published", "", ATOM)[:10],
            "authors": [a.findtext("a:name", "", ATOM) for a in e.findall("a:author", ATOM)][:6],
            "url": e.findtext("a:id", "", ATOM),
        })
    return papers


def prefilter(papers: list[dict], keep: int = 60) -> list[dict]:
    def score(p):
        t = (p["title"] + " " + p["summary"]).lower()
        return sum(2 if k in p["title"].lower() else 1 for k in KEYWORDS if k in t)
    return sorted((p for p in papers if score(p) > 0), key=score, reverse=True)[:keep]


class Pick(BaseModel):
    arxiv_id: str
    title: str
    one_line: str          # what it does, plain words
    why_for_owner: str     # link to their interests or projects
    relevance: int         # 1-10


class Idea(BaseModel):
    title: str
    pitch: str             # 2-3 sentences
    builds_on: str         # which papers / which of his projects
    first_step: str


class Digest(BaseModel):
    trends: str
    picks: list[Pick]
    ideas: list[Idea]


def digest(focus: str = "") -> Digest:
    seen = set(store.load("papers_seen", []))
    papers = [p for p in prefilter(fetch()) if p["id"] not in seen]
    if not papers:
        return Digest(trends="No new matching papers since the last digest.", picks=[], ideas=[])
    listing = "\n\n".join(f"[{p['id']}] {p['title']} ({p['published']})\n{p['summary'][:900]}"
                          for p in papers)
    d = llm.ask_json("research",
        f"""You are the owner's research scout. Their interests: {store.profile()['research_interests']}
Their projects: {persona.owner()['research_context']}
{('Extra focus today: ' + focus) if focus else ''}

From these new arXiv papers, pick the 8-12 most worth their time, then propose 3 concrete,
feasible research ideas (at the owner's level, per their profile) that build on them and on
their projects. Use only the papers given; quote arXiv ids exactly.

{listing}""", Digest, effort="medium")
    store.save("papers_seen", list(seen | {p["id"] for p in papers}))
    write(d)
    return d


def write(d: Digest):
    lines = [f"# Lulu research digest - {store.today()}", "", f"**Trends:** {d.trends}", "",
             "## Papers"]
    for p in sorted(d.picks, key=lambda x: -x.relevance):
        lines.append(f"- **{p.title}** ({p.relevance}/10) - https://arxiv.org/abs/{p.arxiv_id}  \n"
                     f"  {p.one_line}  \n  *Why you:* {p.why_for_owner}")
    lines += ["", "## Research ideas"]
    for i in d.ideas:
        lines.append(f"- **{i.title}** - {i.pitch}  \n  Builds on: {i.builds_on}  \n"
                     f"  First step: {i.first_step}")
    text = "\n".join(lines) + "\n"
    (DIGESTS / f"research_{store.today()}.md").write_text(text, encoding="utf-8")
    (DIGESTS / "research_latest.md").write_text(text, encoding="utf-8")
# Cups_Y1106
