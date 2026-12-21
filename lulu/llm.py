"""Thin wrapper around the Claude API used by every Lulu module."""
from __future__ import annotations

import json
import os
from typing import Type, TypeVar

import anthropic
from pydantic import BaseModel

from .models import model_for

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


def _create(task: str = "chat", **kw):
    """Send a request with the model chosen for this task (see models.py)."""
    model = model_for(task)
    if model.startswith("claude-haiku"):
        # Haiku has no server-side refusal fallback; send a plain request.
        return client().beta.messages.create(model=model, **kw)
    return client().beta.messages.create(model=model, betas=BETAS, fallbacks="default", **kw)


def text_of(response) -> str:
    return "\n".join(b.text for b in response.content if b.type == "text").strip()


def ask(task: str, prompt, *, system: str | None = None, effort: str = "medium",
        tools: list | None = None, max_tokens: int = 16000) -> str:
    """One request (plus pause_turn continuations for server tools). Returns text."""
    messages = [{"role": "user", "content": prompt}]
    kw = {"max_tokens": max_tokens, "output_config": {"effort": effort}}
    if system:
        kw["system"] = system
    if tools:
        kw["tools"] = tools
    for _ in range(8):
        r = _create(task, messages=messages, **kw)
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
             effort: str = "medium", max_tokens: int = 16000) -> T:
    """Ask for output that matches a Pydantic model, validated on return."""
    schema = _inline(model.model_json_schema())
    kw = {"max_tokens": max_tokens,
          "output_config": {"effort": effort,
                            "format": {"type": "json_schema", "schema": schema}}}
    if system:
        kw["system"] = system
    r = _create(task, messages=[{"role": "user", "content": prompt}], **kw)
    if r.stop_reason == "refusal":
        raise RuntimeError("Claude declined this request.")
    if r.stop_reason == "max_tokens":
        raise RuntimeError("Response was cut off; try again with less input.")
    return model.model_validate(json.loads(text_of(r)))
# Cups_Y1106
