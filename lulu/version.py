"""Lulu's version: v1, v2, v3 ... The newest line of VERSIONS.md, written by scripts/version.py before every push."""
from __future__ import annotations

import re

from .config import ROOT

FILE = ROOT / "VERSIONS.md"
LINE = re.compile(r"^- \*\*v(\d+)\*\* \((\d{4}-\d\d-\d\d)\): (.+)$", re.M)


def lines(text: str) -> list[tuple[int, str, str]]:
    """(number, date, what is new), newest first."""
    return sorted(((int(n), d, w.strip()) for n, d, w in LINE.findall(text)), reverse=True)


def current() -> dict:
    try:
        n, day, what = lines(FILE.read_text(encoding="utf-8"))[0]
        return {"name": f"v{n}", "date": day, "new": what}
    except (OSError, IndexError):
        return {"name": "", "date": "", "new": ""}
# Cups_Y1106
