"""Which model (and which backend) Lulu uses for each task.

Two layers, the later one wins:
1. data/settings.yaml, changed with `lulu model <task|all> <opus|sonnet|haiku|fable|local>`
   or in the app's Settings panel.
2. data/private.yaml -> `llm:` (inside the vault), for the local backend and per-task overrides:

    llm:
      local:                                    # an Ollama server on this machine
        url: http://127.0.0.1:11434
        model: qwen3:4b-instruct-2507-q4_K_M    # default local model
        vision_model: qwen2.5vl:3b              # optional: describes attached images as text
        num_ctx: 8192                           # context window (VRAM grows with it)
      tasks:                                    # optional per-task overrides
        writing: {backend: local, model: lulu-style}
        chat: {backend: local}                  # model defaults to local.model
        jobs: {backend: anthropic, model: sonnet}

Privacy route: once `llm.local` is set, anything matching the protected keywords and the
style corpus go only to the local backend, whatever the task is set to (see llm.py).
"""
from __future__ import annotations

from dataclasses import dataclass

import yaml

from . import persona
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
    "local":  {"id": "local", "price": "free (runs on this machine)",
               "note": "Ollama model set in private.yaml (llm.local.model); private, no web search"},
}

DEFAULT_LOCAL_URL = "http://127.0.0.1:11434"


@dataclass(frozen=True)
class Route:
    backend: str          # "anthropic" or "local"
    model: str            # Claude model id, or Ollama model tag


def local_settings() -> dict | None:
    """The `llm.local` block of private.yaml, or None when no local backend is configured."""
    loc = (persona._load().get("llm") or {}).get("local")
    if not loc:
        return None
    loc = dict(loc) if isinstance(loc, dict) else {}
    loc.setdefault("url", DEFAULT_LOCAL_URL)
    loc.setdefault("model", "qwen3:4b-instruct-2507-q4_K_M")
    return loc


def local_route(task: str | None = None) -> Route | None:
    """Where a private request for this task goes: its own local model if it has one."""
    loc = local_settings()
    if loc is None:
        return None
    r = route(task) if task else None
    return r if r and r.backend == "local" else Route("local", loc["model"])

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


def _resolve(name: str) -> Route:
    """'opus' / 'claude-opus-5-5' -> Claude; 'local' / 'local:<tag>' -> Ollama."""
    name = str(name).strip()
    if name == "local" or name.startswith("local:"):
        tag = name.partition(":")[2]
        loc = local_settings() or {}
        return Route("local", tag or loc.get("model", "qwen3:4b-instruct-2507-q4_K_M"))
    if name in MODELS:
        return Route("anthropic", MODELS[name]["id"])
    return Route("anthropic", name)        # a full Claude model id


def route(task: str) -> Route:
    """Backend and model for a task: private.yaml `llm.tasks` > settings.yaml > opus."""
    r = _resolve(load().get(task, "opus"))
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
    SETTINGS.write_text("# Which model Lulu uses per task: opus, sonnet, haiku, fable or local\n"
                        + yaml.safe_dump({"models": current}, sort_keys=False)
                        + "# Cups_Y1106\n", encoding="utf-8")
    return current


def describe() -> str:
    cur = load()
    lines = ["Lulu's models per task:"]
    for t in TASKS:
        r = route(t)
        where = "" if (r.backend == "anthropic" and r.model == MODELS.get(cur[t], {}).get("id")) \
            else f" -> {r.backend}: {r.model}"
        lines.append(f"  {t:<9} {cur[t]:<7} ({TASKS[t]}){where}")
    lines += ["", "Available:"]
    lines += [f"  {k:<7} {v['id']:<18} {v['price']:<22} {v['note']}" for k, v in MODELS.items()]
    loc = local_settings()
    lines += ["", f"Local backend: {loc['url']} ({loc['model']}); protected work and the style corpus stay local."
              if loc else "Local backend: not configured (llm.local in data/private.yaml)."]
    lines += ["", "Change with:  lulu.cmd model <task|all> <opus|sonnet|haiku|fable|local>",
              "Example:      lulu.cmd model jobs sonnet"]
    return "\n".join(lines)
# Cups_Y1106
