"""The owner's academic records: undergraduate grades, school marks, certificates, letters.

Kept in data/memory/academics.json (git-ignored; travels in the encrypted vault). The numbers
were read from the official documents and checked against the printed averages, so answers are
looked up here, never worked out by the model. Graduate grades come from grades.json, which
`lulu grades` keeps current.
"""
from __future__ import annotations

import re

from . import confidential, store

SECTIONS = ["summary", "undergraduate", "masters", "school", "certificates", "letters"]
STOP = {"the", "my", "in", "of", "and", "for", "what", "grade", "grades", "did", "get", "from", "all", "dr", "prof",
        "letter", "letters", "subject", "subjects", "course", "courses", "marks", "sem", "semester", "how", "was", "is"}
# Small models often pick the wrong section; a query that plainly names one wins.
SCHOOL = re.compile(r"\b(?:1[02]th|10|12|tenth|twelfth|class\s*1[02]|school|intermediate|secondary|ssc|hsc|board)\b", re.I)
MASTERS = re.compile(r"\bmaster'?s?\b|\bgrad(?:uate)?\s+(?:gpa|grades?)\b", re.I)
MISSING = "No academic records on this machine yet (data/memory/academics.json is missing; restore it from the vault)."


def _words(q: str) -> list[str]:
    return [w for w in re.findall(r"[a-z0-9+]+", q.lower()) if w not in STOP and (len(w) > 1 or w == "o")]


def _match(words: list[str], text: str) -> bool:
    have = re.findall(r"[a-z0-9+]+", text.lower())
    return all(any(h == w or (len(w) > 3 and h.startswith(w)) for h in have) for w in words)


def _course(c: dict) -> str:
    return f"  {c['code']} {c['title']}: {c['grade']} ({c['credits']} credits)"


def _undergraduate(d: dict, query: str) -> str:
    u = d["undergraduate"]
    head = [f"{u['degree']}, {u['institution']}",
            f"CGPA {u['cgpa']}/{u['scale']} | {u['classification']} | passed {u['passed']} | {u['credits']} credits",
            f"US GPA: {u['us_equivalent']}", f"Grade scale: {u['grade_scale']}"]
    sems, note = u["semesters"], ""
    if m := re.search(r"\b(?:sem(?:ester)?\s*(\d)|(\d)(?:st|nd|rd|th)\s+sem)", query.lower()):
        n = int(m.group(1) or m.group(2))
        sems = [s for s in sems if s["semester"] == n]
        if not sems:
            return "\n".join(head + [f"There is no semester {n}."])
    elif words := _words(query):
        found = [{**s, "courses": [c for c in s["courses"] if _match(words, f"{c['code']} {c['title']} {c['grade']}")]}
                 for s in sems]
        found = [s for s in found if s["courses"]]
        note = "" if found else f"No undergraduate subject matches '{query}'. All of them:"
        sems = found or sems
    out = head + ([note] if note else [])
    for s in sems:
        out.append(f"Semester {s['semester']} ({s['exam']}): SGPA {s['sgpa']:.2f}, {s['credits']} credits")
        out += [_course(c) for c in s["courses"]]
    return "\n".join(out)


def _masters() -> str:
    from . import grades
    g = store.load("grades")
    return grades.report(g) if g else "No graduate transcript read yet."


def _school(d: dict) -> str:
    return "\n".join(f"{s['level']}, {s['board']}, {s['year']}"
                     + (f", {s['school']}" if s.get("school") else "") + f": {s['result']}\n  " + "; ".join(s["subjects"])
                     for s in d["school"])


def _certificates(d: dict, query: str) -> str:
    rows, words = d["certificates"], _words(query)
    hits = [c for c in rows if _match(words, f"{c['name']} {c['issuer']} {c['kind']}")] if words else rows
    return "\n".join(f"- {c['name']} - {c['issuer']}" + (f", {c['date']}" if c["date"] else "") + f" ({c['kind']})"
                     for c in hits or rows)


def _letters(d: dict, query: str) -> str:
    rows, words = [l for l in d["letters"] if not confidential.is_confidential(l["text"])], _words(query)
    hits = [l for l in rows if words and _match(words, f"{l['author']} {l['institution']} {l['relationship']}")]
    out = []
    for l in hits or rows:
        out.append(f"{l['author']}, {l['title']}, {l['institution']}" + (f" ({l['email']})" if l["email"] else "")
                   + f"\n  Knows the owner as: {l['relationship']}\n  Written for: {l['purpose']}\n  Key points: "
                   + "; ".join(l["points"]))
        if hits:
            out.append("  Full letter: " + l["text"])
    if not hits:
        out.append("(For a letter's full text, ask again with the writer's name.)")
    return "\n".join(out)


def _summary(d: dict) -> str:
    u, g = d["undergraduate"], store.load("grades") or {}
    n = sum(len(s["courses"]) for s in u["semesters"])
    return "\n".join([
        f"Undergraduate: {u['degree']}, {u['institution']}. CGPA {u['cgpa']}/{u['scale']}, {u['classification']}, "
        f"passed {u['passed']}, {n} subjects, {u['credits']} credits.",
        "Semester SGPAs: " + ", ".join(f"{s['semester']}: {s['sgpa']:.2f}" for s in u["semesters"]),
        f"Undergraduate documents: {'; '.join(u['documents'])}. Provisional certificate dated "
        f"{u['provisional_certificate_dated']}; degree certificate dated {u['degree_dated']}.",
        f"Masters: current GPA {g.get('gpa', 'not read yet')}.",
        "School: " + "; ".join(f"{s['level']} {s['year']}: {s['result']}" for s in d["school"]),
        f"Certificates: {len(d['certificates'])}. Recommendation letters from: "
        + ", ".join(l["author"] for l in d["letters"]) + "."])


def lookup(section: str = "summary", query: str = "") -> str:
    d = store.load("academics")
    query = query or ""
    if section != "school" and SCHOOL.search(query):
        section = "school"
    elif section != "masters" and MASTERS.search(query):
        section = "masters"
    if section == "masters":
        return _masters()
    if not d:
        return MISSING
    return {"undergraduate": lambda: _undergraduate(d, query), "school": lambda: _school(d),
            "certificates": lambda: _certificates(d, query), "letters": lambda: _letters(d, query)
            }.get(section, lambda: _summary(d))()
# Cups_Y1106
