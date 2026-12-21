"""Who Lulu works for. Loaded from data/private.yaml, which never goes public unencrypted,
so none of the owner's personal details live in the code."""
from __future__ import annotations

from functools import lru_cache

import yaml

from .config import DATA

PRIVATE = DATA / "private.yaml"


@lru_cache(maxsize=1)
def _load() -> dict:
    if not PRIVATE.exists():
        return {}
    return yaml.safe_load(PRIVATE.read_text(encoding="utf-8")) or {}


def owner() -> dict:
    o = _load().get("owner", {})
    return {"name": o.get("name", "the owner"), "first_name": o.get("first_name", "the owner"),
            "summary": o.get("summary", ""), "school_label": o.get("school_label", "Graduate program"),
            "github_user": o.get("github_user", ""), "resume_file_stem": o.get("resume_file_stem", "Resume"),
            "research_context": o.get("research_context", "")}


def protected() -> dict:
    p = _load().get("protected", {})
    return {"label": p.get("label", "confidential work"), "rule": " ".join(str(p.get("rule", "")).split()),
            "patterns": list(p.get("patterns", [])), "resume_markers": list(p.get("resume_markers", []))}


def name() -> str:
    return owner()["first_name"]
# Cups_Y1106
