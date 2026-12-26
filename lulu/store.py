"""Local memory: profile, JSON state, notes, and the job tracker CSV."""
from __future__ import annotations

import csv
import datetime as dt
import json
import re
from pathlib import Path

import yaml

from .config import JOB_TRACKER, MEMORY, PROFILE_FILE

TRACKER_COLS = ["Priority", "Type", "Company", "Role", "Location", "Status", "Link", "Notes"]


def today() -> str:
    return dt.date.today().isoformat()


def profile() -> dict:
    return yaml.safe_load(PROFILE_FILE.read_text(encoding="utf-8"))


def profile_text() -> str:
    return PROFILE_FILE.read_text(encoding="utf-8")


def load(name: str, default=None):
    p = MEMORY / f"{name}.json"
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else default


def save(name: str, obj) -> Path:
    p = MEMORY / f"{name}.json"
    p.write_text(json.dumps(obj, indent=2, ensure_ascii=False), encoding="utf-8")
    return p


NOTES = MEMORY / "notes.md"


def remember(note: str) -> None:
    with NOTES.open("a", encoding="utf-8") as f:
        f.write(f"- ({today()}) {note.strip()}\n")


def notes() -> str:
    return NOTES.read_text(encoding="utf-8") if NOTES.exists() else ""


def notes_public() -> str:
    """Notes with any protected (confidential) lines removed (used for applications/resume)."""
    from .confidential import is_confidential
    return "".join(l for l in notes().splitlines(keepends=True) if not is_confidential(l))


def more_skills() -> list[str]:
    """The owner's longer skill list (`skills_more` in the profile, in groups): for matching, not for typing out."""
    more = profile().get("skills_more") or {}
    return [str(x) for xs in (more.values() if isinstance(more, dict) else [more]) for x in xs or []]


def tracker_rows() -> list[dict]:
    if not JOB_TRACKER.exists():
        return []
    with JOB_TRACKER.open(encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def tracker_dates(row: dict) -> dict:
    """When a row last changed and when it was sent, "" if the tracker doesn't say; and whether Lulu sent it.
    Kept in Status and Notes ("Submitted 2026-12-23", later "Rejected 2027-01-05" with "was: Submitted 2026-12-23")."""
    status, notes = str(row.get("Status") or ""), str(row.get("Notes") or "")
    day = r"(20\d\d-\d\d-\d\d)\b"
    sent = re.match(rf"Submitted\s+{day}", status) or re.search(rf"\bwas: Submitted\s+{day}", notes)
    last = re.search(rf"\b{day}", status)
    by = "alone" if "Sent without asking" in notes else "lulu" if "Applied via Lulu" in notes else ""
    return {"Sent": sent[1] if sent else "", "Date": last[1] if last else sent[1] if sent else "", "By": by if sent else ""}


def tracker_add(row: dict) -> None:
    new = not JOB_TRACKER.exists()
    rows = tracker_rows()
    row = {c: row.get(c, "") for c in TRACKER_COLS}
    if not row["Priority"]:
        nums = [int(r["Priority"]) for r in rows if str(r.get("Priority", "")).isdigit()]
        row["Priority"] = str(max(nums, default=0) + 1)
    with JOB_TRACKER.open("a", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=TRACKER_COLS)
        if new:
            w.writeheader()
        w.writerow(row)


def tracker_update(row: dict, new: dict) -> bool:
    """Change one row in place. Every other row and column stays as it is (the owner edits this file too)."""
    if not JOB_TRACKER.exists():
        return False
    raw = JOB_TRACKER.read_bytes()
    with JOB_TRACKER.open(encoding="utf-8-sig", newline="") as f:
        r = csv.DictReader(f)
        cols, rows = list(r.fieldnames or TRACKER_COLS), list(r)
    same = lambda a: all((a.get(c) or "") == (row.get(c) or "") for c in ("Priority", "Company", "Role", "Link"))
    hit = next((x for x in rows if same(x)), None)
    if not hit:
        return False
    hit.update(new)
    tmp = JOB_TRACKER.with_suffix(".tmp")
    with tmp.open("w", encoding="utf-8-sig" if raw.startswith(b"\xef\xbb\xbf") else "utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=[*cols, *(c for c in new if c not in cols)], extrasaction="ignore")
        w.writeheader()
        w.writerows(rows)
    tmp.replace(JOB_TRACKER)
    return True


def already_tracked(company: str, role: str, link: str = "") -> bool:
    c, r = company.lower().strip(), role.lower().strip()
    for row in tracker_rows():
        if link and row.get("Link", "").strip() == link.strip():
            return True
        if row.get("Company", "").lower().strip() == c and row.get("Role", "").lower().strip() == r:
            return True
    return False
# Cups_Y1106
