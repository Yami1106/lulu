"""Saved conversations: data/chats/<id>.json (git-ignored, on this machine only).

Each file holds what the app shows (`events`) and the model's message history (`messages`), so a
chat can be reopened and continued after a restart or from another device. The server saves after
every message and at the end of every turn (lulu/server.py, Session).

Context across chats (issue #6): when the owner leaves a chat, the local model writes a short
`summary` of it. search() finds earlier chats related to a question (word overlap on titles and
summaries); a new chat gets the best matches automatically, and the recall_past_chats tool
searches on request.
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


_VERSION = None


def version() -> str:
    """The code version (git commit) Lulu is running, saved with each chat: a chat reopened after an
    update is told so (chat.Lulu.updated_since), so she doesn't repeat what the old version said."""
    global _VERSION
    if _VERSION is None:
        import subprocess
        try:
            _VERSION = subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=Path(__file__).parent,
                                      capture_output=True, text=True, timeout=5).stdout.strip()
        except (OSError, subprocess.SubprocessError):
            _VERSION = ""
    return _VERSION


def outdated(d: dict) -> bool:
    """Was this saved chat written by an older version of Lulu than the one running now?"""
    return bool(d.get("messages")) and bool(version()) and d.get("version") != version()


def save(cid: str, events: list[dict], messages: list, created: float) -> None:
    if not any(e.get("type") == "user" for e in events):
        return                                     # nothing said yet: not worth a history entry
    CHATS.mkdir(parents=True, exist_ok=True)
    old = {}
    try:
        old = json.loads(_path(cid).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        pass
    body = {"id": cid, "title": title_of(events), "created": created, "updated": time.time(),
            "events": events, "messages": _plain(messages),
            "summary": old.get("summary", ""), "summary_of": old.get("summary_of", 0), "version": version()}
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


# ---------------------------------------------------------------- context across chats
def transcript(events: list[dict], limit: int = 12_000) -> str:
    lines = []
    for e in events:
        if e.get("type") == "user":
            lines.append(f"Owner: {e.get('text', '')}")
        elif e.get("type") == "assistant":
            lines.append(f"Lulu: {e.get('text', '')}")
        elif e.get("type") == "tool_start":
            lines.append(f"(Lulu used: {e.get('label', e.get('name', ''))})")
    t = "\n".join(lines)
    return t if len(t) <= limit else t[:limit // 3] + "\n…\n" + t[-2 * limit // 3:]


def summarize(cid: str) -> str | None:
    """Write (or refresh) a chat's summary with the local model. Returns it, or None if unchanged."""
    from . import llm
    d = json.loads(_path(cid).read_text(encoding="utf-8"))
    n = sum(1 for e in d["events"] if e.get("type") in ("user", "assistant"))
    if n == d.get("summary_of") and d.get("summary"):
        return None
    text = llm.ask("chat", "Summarize this conversation between the owner and their assistant Lulu in "
                   "2-5 short bullets: what was asked, what was decided or produced (with key names, "
                   "dates, numbers), and anything left open. No preamble.\n\n" + transcript(d["events"]),
                   effort="low", max_tokens=300, private=True, temperature=0)
    d = json.loads(_path(cid).read_text(encoding="utf-8"))      # may have changed meanwhile
    d["summary"], d["summary_of"] = text.strip(), n
    p = _path(cid)
    tmp = p.with_suffix(".tmp")
    tmp.write_text(json.dumps(d, ensure_ascii=False), encoding="utf-8")
    os.replace(tmp, p)
    return d["summary"]


_STOP = set("a an the and or but if of to in on at for with from by is are was were be been it this that "
            "these those i me my you your we our he she they them what which who when where how why do does "
            "did can could would should will about into than then there here just also not no yes please "
            "lulu hi hey ok okay thanks thank".split())


def _words(t: str) -> set[str]:
    return {w for w in re.findall(r"[a-z0-9][a-z0-9'+#.-]*", (t or "").lower()) if len(w) > 2 and w not in _STOP}


def search(query: str, k: int = 3, exclude: str = "", min_score: int = 1) -> list[dict]:
    """Earlier chats sharing the most meaningful words with `query` (title, summary, first
    messages). Each hit: id, title, updated, summary, score."""
    q = _words(query)
    if not q or not CHATS.exists():
        return []
    hits = []
    for p in CHATS.glob("*.json"):
        try:
            d = json.loads(p.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if d.get("id") == exclude:
            continue
        users = " ".join(e.get("text", "") for e in d.get("events", []) if e.get("type") == "user")[:3000]
        hay = _words(d.get("title", "") + " " + d.get("summary", "") + " " + users)
        score = len(q & hay)
        if score >= min_score:
            hits.append({"id": d["id"], "title": d.get("title", ""), "updated": d.get("updated", 0),
                         "summary": d.get("summary") or transcript(d.get("events", []), 1200), "score": score})
    hits.sort(key=lambda h: (h["score"], h["updated"]), reverse=True)
    return hits[:k]


def recall_text(hits: list[dict]) -> str:
    return "\n\n".join(f"Chat \"{h['title']}\" ({time.strftime('%Y-%m-%d', time.localtime(h['updated']))}):\n"
                       f"{h['summary']}" for h in hits)


def delete(cid: str) -> bool:
    p = _path(cid)
    if p.exists():
        p.unlink()
        return True
    return False

# Cups_Y1106
