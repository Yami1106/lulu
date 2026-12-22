"""Identity, immigration, finance and medical papers never become Lulu's data (owner's rule).

Passport, visa, I-20 / I-94 / CPT papers, national IDs, bank and loan papers, health records.
style._save_corpus runs every item through `keep()`, so no importer can add them, and
anything already there goes at the next save (or now: `lulu style purge-private`).
Titles that need the owner's own words go in data/private.yaml: style.skip_titles.
"""
from __future__ import annotations

import re

from . import persona

TITLE = re.compile(
    r"passport|\bvisa\b|\bi[-_ ]?20\b|\bi[-_ ]?94\b|\bds[-_ ]?160\b|\bcpt\b|\bopt[-_ ]?(ead|approv)|\bead\b|sevis|"
    r"aadha+r|\bpan[-_ ]?card|\bssn\b|social.?security|\b(clg|college|student)[-_ ]?id\b|"
    r"loan|sanction.?letter|financ|bank|check.?book|auth_letter|"
    r"immuni[sz]ation|vaccin|\btb\b|medical|university.?heal|health.?(insurance|services|record)|"
    r"consent.?form|enrol+ment.?form|anti.?ragging|undertaking|declaration_for|student.?portal.?profile", re.I)
TEXT = re.compile(
    r"\bpassports?\b|\bvisas?\b|\bI-?20\b|\bI-94\b|\bDS-?160\b|\bSEVIS\b|"
    r"\b\d{3}-\d{2}-\d{4}\b|social security (number|no|card)|\baadha+r\b|\bPAN card\b|"
    r"\b(bank )?account (number|no\.)|\brouting number|bank statement|affidavit of support|certification of finances", re.I)


def _extra_titles() -> list[str]:
    return [str(t).lower() for t in (persona._load().get("style", {}) or {}).get("skip_titles") or []]


def is_private_title(title: str) -> bool:
    t = (title or "").lower()
    return bool(TITLE.search(t.replace("_", " ")) or TITLE.search(t)) or any(x in t for x in _extra_titles())


def is_private_text(text: str) -> bool:
    return bool(TEXT.search(text or ""))


def keep(items: list[dict]) -> list[dict]:
    """Items without private papers. One bad page drops the whole document it came from."""
    def is_doc(i):
        return i.get("source") == "downloads"
    bad_docs = {i["subject"] for i in items if is_doc(i)
                and (is_private_title(i["subject"]) or is_private_text(i["text"]))}
    return [i for i in items if not (i["subject"] in bad_docs if is_doc(i)
                                     else is_private_text(i["subject"] + " " + i["text"]))]
# Cups_Y1106
