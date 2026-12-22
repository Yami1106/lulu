"""Saved conversations: data/chats/<id>.json (git-ignored, on this machine only).

Each file holds what the app shows (`events`) and the model's message history (`messages`), so a
chat can be reopened and continued after a restart or from another device. The server saves after
every message and at the end of every turn (lulu/server.py, Session).
"""
from __future__ import annotations

import json
import os
import re
import secrets
import time
from pathlib import Path

from .config import DATA

CHATS = DATA / "chats"
_ID = re.compile(r"^[0-9a-f]{12}$")
_BIG = 200_000     # attached file bytes over this are kept only as a note (the file isn't stored twice)


def new_id() -> str:
    return secrets.token_hex(6)


def _path(cid: str) -> Path:
    if not _ID.match(cid or ""):
        raise ValueError("bad chat id")
    return CHATS / f"{cid}.json"


def _plain(x):
    """SDK objects (Claude's content blocks, the local backend's) -> JSON-safe dicts."""
    if not isinstance(x, dict) and callable(getattr(x, "model_dump", None)):   # ollama.Block is a dict
        x = x.model_dump(exclude_none=True)
    if isinstance(x, dict):
        x = {k: _plain(v) for k, v in x.items()}
        src = x.get("source")
        if x.get("type") in ("document", "image") and isinstance(src, dict) \
                and len(str(src.get("data", ""))) > _BIG:
            name = x.get("title") or x["type"]
            return {"type": "text", "text": f"[Attached earlier: {name}. Not kept in the saved chat; "
                                            "attach it again to look at it.]"}
        return x
    if isinstance(x, (list, tuple)):
        return [_plain(v) for v in x]
    return x


def title_of(events: list[dict]) -> str:
    for e in events:
        if e.get("type") == "user" and (e.get("text") or "").strip():
            t = " ".join(e["text"].split())
            return t[:80] + ("…" if len(t) > 80 else "")
    return "New chat"


def save(cid: str, events: list[dict], messages: list, created: float) -> None:
    if not any(e.get("type") == "user" for e in events):
        return                                     # nothing said yet: not worth a history entry
    CHATS.mkdir(parents=True, exist_ok=True)
    body = {"id": cid, "title": title_of(events), "created": created, "updated": time.time(),
            "events": events, "messages": _plain(messages)}
    p = _path(cid)
    tmp = p.with_suffix(".tmp")
    tmp.write_text(json.dumps(body, ensure_ascii=False), encoding="utf-8")
    os.replace(tmp, p)                             # never a half-written file
    try:
        os.chmod(p, 0o600)
    except OSError:
        pass


def load(cid: str) -> dict:
    d = json.loads(_path(cid).read_text(encoding="utf-8"))
    answered = {e.get("id") for e in d["events"] if e.get("type") == "answered"}
    # a question left open by a crash can't be answered any more
    d["events"] = [e for e in d["events"] if not (e.get("type") == "ask" and e.get("id") not in answered)]
    return d


def listing() -> list[dict]:
    out = []
    for p in CHATS.glob("*.json") if CHATS.exists() else []:
        try:
            d = json.loads(p.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            continue
        out.append({"id": d["id"], "title": d.get("title") or "New chat", "updated": d.get("updated", 0),
                    "messages": sum(1 for e in d.get("events", []) if e.get("type") == "user")})
    return sorted(out, key=lambda c: c["updated"], reverse=True)


def latest() -> str | None:
    items = listing()
    return items[0]["id"] if items else None


def delete(cid: str) -> bool:
    p = _path(cid)
    if p.exists():
        p.unlink()
        return True
    return False

# Cups_Y1106
