"""Protected (confidential) work.

The owner decides what is protected in data/private.yaml (kept out of the public code,
so the keywords themselves stay secret). Rules:
1. Lulu never reads protected material unless the owner says yes AND then confirms
   "are you sure?" with yes again, each time. With nobody at the keyboard (scheduled
   runs), the answer is always no.
2. Nothing specific about protected work goes into the resume, cover letters, form answers,
   or any application. Lulu never edits that part of the resume.
"""
from __future__ import annotations

import re

from . import persona

_P = persona.protected()
LABEL = _P["label"]
PATTERNS = _P["patterns"]
_RE = re.compile("|".join(PATTERNS), re.IGNORECASE) if PATTERNS else None


def reload() -> None:
    """Take up new keywords while running (the laptop's vault brought some)."""
    global PATTERNS, _RE
    persona._load.cache_clear()
    PATTERNS = persona.protected()["patterns"]
    _RE = re.compile("|".join(PATTERNS), re.IGNORECASE) if PATTERNS else None


RULE_FOR_CLAUDE = _P["rule"] or "Respect any confidentiality the owner has asked for."
RESUME_MARKERS = re.compile("|".join(_P["resume_markers"]), re.IGNORECASE) if _P["resume_markers"] else None


def is_confidential(text: str) -> bool:
    return bool(text) and _RE is not None and bool(_RE.search(text))


def allow_read(what: str) -> bool:
    """Two-step yes from the owner, asked fresh every time. Default and unattended: no."""
    from . import ui
    if not ui.interactive():
        print(f"[confidential] Skipped {what}: protected content needs your approval.")
        return False
    if not ui.confirm(f"Allow Lulu to read {what}?",
                      detail=f"This is {LABEL}-related and covered by confidentiality.",
                      yes="Allow", no="Don't allow"):
        ui.say("Not read.")
        return False
    if not ui.confirm("Are you sure?", detail=f"Lulu will read: {what}",
                      yes="Yes, I'm sure", no="No"):
        ui.say("Not read.")
        return False
    return True


def assert_clean(text: str, where: str) -> None:
    """Stop before anything protected leaves Lulu in generated text."""
    m = _RE.search(text or "") if _RE else None
    if m:
        raise ConfidentialLeak(f"{where} mentions protected {LABEL} content ('{m.group(0)}'); "
                               "Lulu stopped instead of using it.")


class ConfidentialLeak(RuntimeError):
    pass
# Cups_Y1106
