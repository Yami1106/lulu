"""Which model (and which backend) Lulu uses for each task.

Default: the local model (Ollama on this machine) for every task except the job radar, which
needs Claude's web search. Claude stays one click away: the model picker in the chat box, the
Settings panel, or `lulu model <task|all> <opus|sonnet|haiku|fable|local|local:<ollama tag>>`.

Two layers, the later one wins:
1. data/settings.yaml (what the picker / Settings / `lulu model` write).
2. data/private.yaml -> `llm:` (inside the vault), for the local server and per-task overrides:

    llm:
      local:                                    # the Ollama server (these are the defaults)
        url: http://127.0.0.1:11434
        model: qwen3:4b-instruct-2507-q4_K_M    # what "local" means
        vision_model: qwen2.5vl:3b              # optional: describes attached images as text
        num_ctx: 16384                          # context window (VRAM grows with it)
      tasks:                                    # optional per-task overrides
        writing: {backend: local, model: lulu-style}
        jobs: {backend: anthropic, model: sonnet}

    `llm: {local: false}` turns the local backend off (everything on Claude, as before 2026-12).

Privacy route: while the local backend is on, anything matching the protected keywords and the
style corpus go only to it, whatever a task is set to (see llm.py).
"""
from __future__ import annotations

import re
import time
from dataclasses import dataclass

import yaml

from . import persona
from .config import DATA

SETTINGS = DATA / "settings.yaml"

MODELS = {
    "local":  {"id": "local", "label": "Local model", "price": "free · on this machine",
               "note": "private: never leaves the server; no web search"},
    "opus":   {"id": "claude-opus-5-5", "label": "Claude Opus 5.5", "price": "$4 in / $20 out per million tokens",
               "note": "best balance"},
    "sonnet": {"id": "claude-sonnet-5-5", "label": "Claude Sonnet 5.5", "price": "$2 in / $10 out",
               "note": "half the cost of Opus; good for scanning and digests"},
    "haiku":  {"id": "claude-haiku-5-5", "label": "Claude Haiku 5.5", "price": "$0.10 in / $0.50 out",
               "note": "cheapest and fastest Claude"},
    "fable":  {"id": "claude-fable-5-2", "label": "Claude Fable 5.2", "price": "$8 in / $40 out",
               "note": "most capable, 2x Opus price"},
}
CLAUDE = [k for k in MODELS if k != "local"]

DEFAULT_LOCAL_URL = "http://127.0.0.1:11434"
DEFAULT_LOCAL_MODEL = "qwen3:4b-instruct-2507-q4_K_M"
_TAG = re.compile(r"[\w][\w.\-/]*(:[\w.\-]+)?")

TASKS = {
    "chat":     "talking to Lulu",
    "jobs":     "job / PhD radar (web search)",
    "research": "research digest",
    "resume":   "resume edit suggestions",
    "apply":    "applications (cover letters, form filling)",
    "calendar": "turning your text into calendar events",
    "writing": "emails and documents in your voice",
}

# The job radar searches the web, which only Claude can do here (until SearXNG).
DEFAULTS = {t: ("opus" if t == "jobs" else "local") for t in TASKS}


@dataclass(frozen=True)
class Route:
    backend: str          # "anthropic" or "local"
    model: str            # Claude model id, or Ollama model tag


def local_settings() -> dict | None:
    """Settings for the local backend, or None when it's turned off (`llm: {local: false}`)."""
    loc = (persona._load().get("llm") or {}).get("local", {})
    if loc is False:
        return None
    loc = dict(loc) if isinstance(loc, dict) else {}
    loc.setdefault("url", DEFAULT_LOCAL_URL)
    loc.setdefault("model", DEFAULT_LOCAL_MODEL)
    return loc


def local_route(task: str | None = None) -> Route | None:
    """Where a private request for this task goes: its own local model if it has one."""
    loc = local_settings()
    if loc is None:
        return None
    r = route(task) if task else None
    return r if r and r.backend == "local" else Route("local", loc["model"])


def load() -> dict:
    data = yaml.safe_load(SETTINGS.read_text(encoding="utf-8")) if SETTINGS.exists() else {}
    chosen = (data or {}).get("models", {})
    out = {t: chosen.get(t, DEFAULTS[t]) for t in TASKS}
    if local_settings() is None:            # local turned off: fall back to Claude
        out = {t: ("opus" if str(v).startswith("local") else v) for t, v in out.items()}
    return out


def _resolve(name: str) -> Route:
    """'opus' / 'claude-opus-5-5' -> Claude; 'local' / 'local:<tag>' -> Ollama."""
    name = str(name).strip()
    if name == "local" or name.startswith("local:"):
        tag = name.partition(":")[2]
        loc = local_settings() or {}
        return Route("local", tag or loc.get("model", DEFAULT_LOCAL_MODEL))
    if name in MODELS:
        return Route("anthropic", MODELS[name]["id"])
    return Route("anthropic", name)        # a full Claude model id


def route(task: str) -> Route:
    """Backend and model for a task: private.yaml `llm.tasks` > settings.yaml > DEFAULTS."""
    r = _resolve(load().get(task, DEFAULTS.get(task, "local")))
    over = ((persona._load().get("llm") or {}).get("tasks") or {}).get(task)
    if over:
        if isinstance(over, str):
            return _resolve(over)
        backend = over.get("backend", r.backend)
        model = over.get("model")
        if backend == "local":
            return _resolve(f"local:{model}" if model else "local")
        return _resolve(model) if model else (r if r.backend == "anthropic" else _resolve("opus"))
    return r


def model_for(task: str) -> str:
    return route(task).model


def _valid(name: str) -> bool:
    if name in MODELS:
        return name != "local" or local_settings() is not None
    return name.startswith("local:") and local_settings() is not None and bool(_TAG.fullmatch(name[6:]))


def set_model(task: str, name: str) -> dict:
    name = name.strip()
    if name.lower() in MODELS:
        name = name.lower()
    if not _valid(name):
        raise ValueError(f"Unknown model '{name}'. Choose from: {', '.join(MODELS)}, or local:<ollama tag>")
    current = load()
    targets = list(TASKS) if task == "all" else [task]
    for t in targets:
        if t not in TASKS:
            raise ValueError(f"Unknown task '{t}'. Choose from: all, {', '.join(TASKS)}")
        current[t] = name
    SETTINGS.parent.mkdir(parents=True, exist_ok=True)
    SETTINGS.write_text("# Which model Lulu uses per task: local, local:<ollama tag>, opus, sonnet, haiku or fable\n"
                        + yaml.safe_dump({"models": current}, sort_keys=False)
                        + "# Cups_Y1106\n", encoding="utf-8")
    return current


# ---------------------------------------------------------------- choices for the app
_cache: dict = {"at": 0.0, "models": None}


def _local_models() -> list[dict] | None:
    """Models the Ollama server has (cached 30 s), or None if it isn't reachable."""
    loc = local_settings()
    if loc is None:
        return None
    if time.time() - _cache["at"] < 30:
        return _cache["models"]
    import json
    import urllib.request
    try:
        with urllib.request.urlopen(loc["url"].rstrip("/") + "/api/tags", timeout=2) as r:
            found = json.loads(r.read().decode()).get("models", [])
    except Exception:
        found = None
    _cache.update(at=time.time(), models=found)
    return found


def pretty(tag: str, details: dict | None = None) -> str:
    """'qwen3:4b-instruct-2507-q4_K_M' -> 'Qwen3 4B'."""
    name = tag.split(":")[0].split("/")[-1]
    name = name[:1].upper() + name[1:]
    size = (details or {}).get("parameter_size", "")
    if not size:
        m = re.search(r"(?<![\w.])(\d+(?:\.\d+)?)b\b", tag.split(":", 1)[-1], re.I)
        size = f"{m.group(1)}B" if m else ""
    size = re.sub(r"\.0B$", "B", size)
    return f"{name} {size}".strip()


def choices() -> dict:
    """Everything a task can be set to, for the model picker and Settings.

    {key: {id, label, price, note, backend, group}} with group "main" (shown first) or "more"."""
    out: dict = {}
    loc = local_settings()
    if loc is not None:
        found = _local_models()
        default = loc["model"]
        by_tag = {m["name"]: m for m in (found or [])}
        d = by_tag.get(default, {}).get("details")
        offline = found is None
        missing = found is not None and default not in by_tag
        note = ("Ollama isn't running on the server" if offline else
                f"not pulled yet: ollama pull {default}" if missing else
                "private: never leaves the server; no web search")
        out["local"] = {**MODELS["local"], "id": default, "label": pretty(default, d), "note": note,
                        "backend": "local", "group": "main", "default": True, "ok": not (offline or missing)}
        for m in found or []:
            tag = m["name"]
            if tag == default or "embed" in (m.get("details", {}).get("family", "") + tag):
                continue
            out[f"local:{tag}"] = {"id": tag, "label": pretty(tag, m.get("details")),
                                   "price": "free · on this machine", "note": tag,
                                   "backend": "local", "group": "main", "ok": True}
    for k in CLAUDE:
        out[k] = {**MODELS[k], "backend": "anthropic", "group": "main" if k == "opus" else "more", "ok": True}
    return out


def describe() -> str:
    cur = load()
    lines = ["Lulu's models per task:"]
    for t in TASKS:
        r = route(t)
        lines.append(f"  {t:<9} {cur[t]:<7} ({TASKS[t]}) -> {r.backend}: {r.model}")
    lines += ["", "Available:"]
    lines += [f"  {k:<7} {v['id']:<18} {v['price']:<22} {v['note']}" for k, v in MODELS.items()]
    loc = local_settings()
    lines += ["", f"Local backend: {loc['url']} ({loc['model']}); protected work and the style corpus stay local."
              if loc else "Local backend: off (llm.local: false in data/private.yaml); everything uses Claude."]
    lines += ["", "Change with:  lulu model <task|all> <local|local:<ollama tag>|opus|sonnet|haiku|fable>",
              "Example:      lulu model chat opus"]
    return "\n".join(lines)
# Cups_Y1106
