"""Which Claude model Lulu uses for each task. Stored in data/settings.yaml.

Change it with `lulu model` (shows current choices) or
`lulu model <task|all> <opus|sonnet|haiku|fable>`.
"""
from __future__ import annotations

import yaml

from .config import DATA

SETTINGS = DATA / "settings.yaml"

MODELS = {
    "opus":   {"id": "claude-opus-5-5",   "price": "$4 in / $20 out per million tokens",
               "note": "best balance; default"},
    "sonnet": {"id": "claude-sonnet-5-5", "price": "$2 in / $10 out",
               "note": "half the cost of Opus; good for scanning and digests"},
    "haiku":  {"id": "claude-haiku-5-5",  "price": "$0.10 in / $0.50 out",
               "note": "cheapest and fastest; fine for calendar and simple chat"},
    "fable":  {"id": "claude-fable-5-2",  "price": "$8 in / $40 out",
               "note": "most capable, 2x Opus price; for the hardest writing/applications"},
}

TASKS = {
    "chat":     "talking to Lulu",
    "jobs":     "job / PhD radar (web search)",
    "research": "research digest",
    "resume":   "resume edit suggestions",
    "apply":    "applications (cover letters, form filling)",
    "calendar": "turning your text into calendar events",
    "writing": "emails and documents in your voice",
}

DEFAULTS = {t: "opus" for t in TASKS}


def load() -> dict:
    data = yaml.safe_load(SETTINGS.read_text(encoding="utf-8")) if SETTINGS.exists() else {}
    chosen = (data or {}).get("models", {})
    return {t: chosen.get(t, DEFAULTS[t]) for t in TASKS}


def model_for(task: str) -> str:
    return MODELS[load().get(task, "opus")]["id"]


def set_model(task: str, name: str) -> dict:
    name = name.lower()
    if name not in MODELS:
        raise ValueError(f"Unknown model '{name}'. Choose from: {', '.join(MODELS)}")
    current = load()
    targets = list(TASKS) if task == "all" else [task]
    for t in targets:
        if t not in TASKS:
            raise ValueError(f"Unknown task '{t}'. Choose from: all, {', '.join(TASKS)}")
        current[t] = name
    SETTINGS.write_text("# Which Claude model Lulu uses per task: opus, sonnet, haiku or fable\n"
                        + yaml.safe_dump({"models": current}, sort_keys=False)
                        + "# Cups_Y1106\n", encoding="utf-8")
    return current


def describe() -> str:
    cur = load()
    lines = ["Lulu's models per task:"]
    lines += [f"  {t:<9} {cur[t]:<7} ({TASKS[t]})" for t in TASKS]
    lines += ["", "Available:"]
    lines += [f"  {k:<7} {v['id']:<18} {v['price']:<22} {v['note']}" for k, v in MODELS.items()]
    lines += ["", "Change with:  lulu.cmd model <task|all> <opus|sonnet|haiku|fable>",
              "Example:      lulu.cmd model jobs sonnet"]
    return "\n".join(lines)
# Cups_Y1106
