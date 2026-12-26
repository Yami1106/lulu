"""Read unofficial university transcripts and keep an exact record of grades and GPA.

Parsing is deterministic (no AI), so the numbers are exactly what the transcript says.
Lulu recomputes the GPA itself and flags any mismatch with the transcript's own figure.
"""
from __future__ import annotations

import re
from pathlib import Path

from pypdf import PdfReader

from . import persona, store
from .config import GRADES_DIR, is_blocked

POINTS = {"A": 4.0, "B": 3.0, "C": 2.0, "D": 1.0, "F": 0.0}   # graduate 4.0 scale
NO_GPA = {"P", "NR", "W", "I", "AU", "SP"}                    # not counted in GPA

SEM_RE = re.compile(r"^(\d{4} (?:Fall|Spring|Summer|Winter) Semester)\s*$")
COURSE_RE = re.compile(
    r"^([A-Z]\d{2})\s+([A-Z]{2,4} \d{3,4})\s+-\s+(.+?)\s+([A-F][+-]?|P|NR|W|I|AU|SP)\s+"
    r"(\d+(?:\.\d+)?)\s+(\d+(?:\.\d+)?)\s*$")
CUM_RE = re.compile(r"Cumulative GPA:\s*([\d.]+)")
TERM_GPA_RE = re.compile(r"Term GPA:\s*([\d.]+)")
PRINT_RE = re.compile(r"Print Date:\s*(.+)")


def trunc2(x: float) -> float:
    """Transcript GPAs are truncated to 2 decimals (3.875 -> 3.87), not rounded."""
    return int(x * 100 + 1e-9) / 100


def latest_transcript() -> Path | None:
    """The newest one in Downloads (the laptop), else among the owner's documents (the server: they come in the vault)."""
    files = [p for p in GRADES_DIR.glob("*.pdf")
             if "transcript" in p.name.lower() and not is_blocked(p)]
    if files:
        return max(files, key=lambda p: p.stat().st_mtime)
    from . import library
    best, most = None, 0
    for d in library.listing():
        p = library.FILES / d["id"]
        if d.get("kind") != "masters" or "transcript" not in d["title"].lower() or not p.is_file():
            continue
        try:                                            # each new transcript lists every course so far
            n = sum(len(s["courses"]) for s in parse(p)["semesters"])
        except Exception:
            continue
        if n >= most and n:                             # as many: the one added later
            best, most = p, n
    return best


def parse(pdf: Path) -> dict:
    text = "\n".join(page.extract_text() or "" for page in PdfReader(pdf).pages)
    semesters, current = [], None
    for line in (l.strip() for l in text.splitlines()):
        if m := SEM_RE.match(line):
            current = {"semester": m.group(1), "courses": [], "stated_term_gpa": None}
            semesters.append(current)
        elif (m := COURSE_RE.match(line)) and current is not None:
            term, code, title, grade, att, earned = m.groups()
            current["courses"].append({"term": term, "code": code, "title": title.strip(),
                                       "grade": grade, "credits": float(att),
                                       "earned": float(earned)})
        elif (m := TERM_GPA_RE.search(line)) and current is not None:
            current["stated_term_gpa"] = float(m.group(1))
    cum = CUM_RE.search(text)
    printed = PRINT_RE.search(text)
    return {"source": str(pdf), "print_date": printed.group(1).strip() if printed else None,
            "semesters": semesters,
            "stated_cumulative_gpa": float(cum.group(1)) if cum else None}


def gpa(courses: list[dict]) -> float | None:
    pts = cr = 0.0
    for c in courses:
        g = c["grade"].rstrip("+-")
        if c["grade"] in NO_GPA or g not in POINTS:
            continue
        pts += POINTS[g] * c["credits"]
        cr += c["credits"]
    return trunc2(pts / cr) if cr else None


def refresh(pdf: Path | None = None) -> dict:
    pdf = pdf or latest_transcript()
    if not pdf:
        raise FileNotFoundError(f"No transcript PDF found in {GRADES_DIR}")
    data = parse(pdf)
    all_courses = []
    for s in data["semesters"]:
        s["computed_term_gpa"] = gpa(s["courses"])
        all_courses += s["courses"]
    data["computed_cumulative_gpa"] = gpa(all_courses)
    data["credits_earned"] = sum(c["earned"] for c in all_courses)
    issues = []
    if data["stated_cumulative_gpa"] is not None and \
            data["stated_cumulative_gpa"] != data["computed_cumulative_gpa"]:
        issues.append(f"Transcript says cumulative GPA {data['stated_cumulative_gpa']}, "
                      f"Lulu computes {data['computed_cumulative_gpa']}")
    for s in data["semesters"]:
        if s["stated_term_gpa"] and s["computed_term_gpa"] is not None and \
                s["stated_term_gpa"] != s["computed_term_gpa"]:
            issues.append(f"{s['semester']}: transcript {s['stated_term_gpa']}, "
                          f"computed {s['computed_term_gpa']}")
    data["issues"] = issues
    data["gpa"] = data["stated_cumulative_gpa"] or data["computed_cumulative_gpa"]

    previous = store.load("grades")
    data["changes"] = _diff(previous, data) if previous else []
    store.save("grades", data)
    return data


def _diff(old: dict, new: dict) -> list[str]:
    def flat(d):
        return {c["code"]: c["grade"] for s in d["semesters"] for c in s["courses"]}
    o, n = flat(old), flat(new)
    out = [f"New grade: {k} = {v}" for k, v in n.items() if k not in o]
    out += [f"Grade changed: {k} {o[k]} -> {v}" for k, v in n.items() if k in o and o[k] != v]
    if old.get("gpa") != new.get("gpa"):
        out.append(f"GPA {old.get('gpa')} -> {new.get('gpa')}")
    return out


def report(data: dict) -> str:
    lines = [f"{persona.owner()['school_label']} - transcript printed {data['print_date']}", ""]
    for s in data["semesters"]:
        lines.append(f"{s['semester']}  (term GPA {s['stated_term_gpa']})")
        for c in s["courses"]:
            lines.append(f"  {c['code']:<9} {c['title'][:55]:<55} {c['grade']:>2}  {c['credits']:.0f} cr")
    lines += ["", f"Cumulative GPA: {data['gpa']}  |  credits earned: {data['credits_earned']:.0f}"]
    lines += [f"! {i}" for i in data["issues"]]
    if data["changes"]:
        lines += ["", "Since last check:"] + [f"  * {c}" for c in data["changes"]]
    return "\n".join(lines)
# Cups_Y1106
