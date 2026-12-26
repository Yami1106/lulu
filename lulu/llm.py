"""Every model call in Lulu goes through here: one request format, two backends.

- OllamaBackend (lulu/ollama.py): an open-source model on this machine (the default).
- AnthropicBackend: Claude through the Anthropic API (picker, Settings, or `lulu model`).

models.route(task) picks the backend and model per task. Privacy route: while the local
backend is on (the default; `llm: {local: false}` turns it off), a request that contains protected
work (confidential.is_confidential) or the owner's style corpus (private=True) goes to the
local backend only, never to Claude, whatever the task is set to.
"""
from __future__ import annotations

import json
import os
from typing import Protocol, Type, TypeVar

import anthropic
from pydantic import BaseModel

from . import models

T = TypeVar("T", bound=BaseModel)

# If Claude Opus 5.5 declines a request, the API retries it on a fallback model
# inside the same call (server-side fallback, beta).
BETAS = ["server-side-fallback-2026-07-01"]

WEB_SEARCH = {"type": "web_search_20260318", "name": "web_search", "max_uses": 12}
WEB_FETCH = {"type": "web_fetch_20260318", "name": "web_fetch", "max_uses": 6}

_client: anthropic.Anthropic | None = None


def _key_from_windows_user_settings() -> None:
    """`setx` only reaches programs started afterwards. If this process missed it
    (old terminal, an app that kept its old environment), read it from the registry."""
    if os.environ.get("ANTHROPIC_API_KEY") or os.name != "nt":
        return
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, "Environment") as k:
            os.environ["ANTHROPIC_API_KEY"] = winreg.QueryValueEx(k, "ANTHROPIC_API_KEY")[0]
    except OSError:
        pass


def _key_from_vault() -> None:
    """On the always-on server the key lives only inside the encrypted vault."""
    if os.environ.get("ANTHROPIC_API_KEY"):
        return
    try:
        from . import vault
        if vault.VAULT.exists():
            key = vault.open_vault()["secrets"].get("anthropic_api_key", "")
            if key:
                os.environ["ANTHROPIC_API_KEY"] = key
    except Exception:
        pass


def client() -> anthropic.Anthropic:
    global _client
    if _client is None:
        _key_from_windows_user_settings()
        _key_from_vault()
        _client = anthropic.Anthropic()
    return _client


class Backend(Protocol):
    """Takes Claude's Messages API keywords; returns a response with .content blocks
    (each with .type) and .stop_reason, as Claude's does."""
    name: str

    def create(self, *, model: str, **kw): ...


class AnthropicBackend:
    name = "anthropic"

    def create(self, *, model: str, **kw):
        if model.startswith("claude-haiku"):
            # Haiku has no server-side refusal fallback; send a plain request.
            return client().beta.messages.create(model=model, **kw)
        return client().beta.messages.create(model=model, betas=BETAS, fallbacks="default", **kw)


def backend(name: str) -> Backend:
    if name == "local":
        from .ollama import OllamaBackend
        settings = models.local_settings()
        if settings is None:
            raise RuntimeError("This task is set to the local model, but the local backend is "
                               "turned off (llm.local: false in data/private.yaml).")
        return OllamaBackend(settings)
    return AnthropicBackend()


def _texts(x):
    """Every piece of readable text in a request (PDFs extracted, images skipped)."""
    if isinstance(x, str):
        yield x
    elif isinstance(x, dict):
        kind = x.get("type")
        if kind == "image":
            return
        if kind == "document":
            from .ollama import document_text
            yield str(x.get("title") or "")
            yield document_text(x)
            return
        for v in x.values():
            yield from _texts(v)
    elif isinstance(x, (list, tuple)):
        for v in x:
            yield from _texts(v)
    elif hasattr(x, "model_dump"):            # Anthropic SDK blocks from earlier turns
        yield from _texts(x.model_dump(exclude_none=True))


def is_private(kw: dict) -> bool:
    """Does this request contain protected work?"""
    from . import confidential
    return any(confidential.is_confidential(t)
               for t in _texts([kw.get("system"), kw.get("messages")]) if t)


def route_for(task: str, kw: dict, private: bool = False) -> models.Route:
    """The task's route, unless the request is private and a local backend exists."""
    r = models.route(task)
    if r.backend != "local":
        loc = models.local_route(task)
        if loc is not None and (private or is_private(kw)):
            return loc
    return r


def local_configured() -> bool:
    return models.local_settings() is not None


def _create(task: str = "chat", *, private: bool = False, **kw):
    """Send a request with the backend and model chosen for this task (see models.py).

    private=True marks content that must stay on this machine (the style corpus)."""
    r = route_for(task, kw, private)
    return backend(r.backend).create(model=r.model, **kw)


def text_of(response) -> str:
    return "\n".join(b.text for b in response.content if b.type == "text").strip()


def ask(task: str, prompt, *, system: str | None = None, effort: str = "medium",
        tools: list | None = None, max_tokens: int = 16000, private: bool = False,
        temperature: float | None = None) -> str:
    """One request (plus pause_turn continuations for server tools). Returns text.
    temperature: only for checks that must be repeatable (0 = always the same answer)."""
    messages = [{"role": "user", "content": prompt}]
    kw = {"max_tokens": max_tokens, "output_config": {"effort": effort}}
    if temperature is not None:
        kw["temperature"] = temperature
    if system:
        kw["system"] = system
    if tools:
        kw["tools"] = tools
    for _ in range(8):
        r = _create(task, messages=messages, private=private, **kw)
        if r.stop_reason == "refusal":
            raise RuntimeError("Claude declined this request.")
        if r.stop_reason == "pause_turn":
            messages.append({"role": "assistant", "content": r.content})
            continue
        return text_of(r)
    return text_of(r)


def _inline(schema: dict) -> dict:
    """Inline $refs and make every object strict, as structured outputs need."""
    defs = schema.pop("$defs", {})

    def walk(node):
        if isinstance(node, dict):
            if "$ref" in node:
                return walk(dict(defs[node["$ref"].split("/")[-1]]))
            # Drop Pydantic's "title"/"default" annotations, but not fields that happen
            # to be named "title" (those are dicts inside "properties").
            node = {k: walk(v) for k, v in node.items()
                    if not (k in ("title", "default") and not isinstance(v, dict))}
            if node.get("type") == "object":
                node["additionalProperties"] = False
                node["required"] = list(node.get("properties", {}))
            return node
        if isinstance(node, list):
            return [walk(x) for x in node]
        return node

    return walk(schema)


def ask_json(task: str, prompt, model: Type[T], *, system: str | None = None,
             effort: str = "medium", max_tokens: int = 16000, private: bool = False,
             temperature: float | None = None, tries: int = 1) -> T:
    """Ask for output that matches a Pydantic model, validated on return. temperature: as in ask().
    tries: ask again when the answer was cut off. A small model sometimes repeats itself until it runs out of room
    (2026-12-26: 7 minutes on one cover letter), so give such a call a max_tokens that fits its answer."""
    schema = _inline(model.model_json_schema())
    kw = {"max_tokens": max_tokens,
          "output_config": {"effort": effort,
                            "format": {"type": "json_schema", "schema": schema}}}
    if temperature is not None:
        kw["temperature"] = temperature
    if system:
        kw["system"] = system
    for left in range(max(1, tries), 0, -1):
        r = _create(task, messages=[{"role": "user", "content": prompt}], private=private, **kw)
        if r.stop_reason != "max_tokens" or left == 1:
            break
    if r.stop_reason == "refusal":
        raise RuntimeError("Claude declined this request.")
    if r.stop_reason == "max_tokens":
        raise RuntimeError("Response was cut off; try again with less input.")
    return model.model_validate(json.loads(text_of(r)))
# Cups_Y1106
