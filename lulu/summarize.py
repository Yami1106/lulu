"""Long attachments on the local model (issue #5): read in parts, answer from the notes.

Qwen3 4B sees about 16k tokens, so a long PDF used to be cut off silently. When chat runs on the
local model and an attached document is longer than LIMIT, Lulu reads it in parts, writes notes
for each part (main points, facts, numbers, names, dates; nothing invented), and gives the model
those notes in place of the full text. Notes that are still too long are condensed again.
Short documents go in whole, as before. With Claude (huge context) nothing changes.
"""
from __future__ import annotations

import re

LIMIT = 30_000        # characters (~7.5k tokens) a document may take in a local request
CHUNK = 10_000        # characters per part when reading a long one


def _parts(text: str, size: int = CHUNK) -> list[str]:
    """Split at paragraph (else sentence) boundaries into parts of about `size` characters."""
    paras = re.split(r"\n\s*\n", text)
    out, cur = [], ""
    for p in paras:
        while len(p) > size:                      # one huge paragraph: cut at a sentence end
            cut = max(p.rfind(". ", 0, size), size // 2)
            out.append((cur + "\n\n" + p[:cut + 1]).strip()) if cur else out.append(p[:cut + 1])
            cur, p = "", p[cut + 1:]
        if len(cur) + len(p) + 2 > size and cur:
            out.append(cur.strip())
            cur = ""
        cur += ("\n\n" if cur else "") + p
    if cur.strip():
        out.append(cur.strip())
    return out


def notes(text: str, title: str, progress=None) -> str:
    """Notes on a long text, part by part, on the local model. progress(i, n) after each part."""
    from . import llm
    parts = _parts(text)
    out = []
    for i, part in enumerate(parts, 1):
        out.append(f"Part {i}/{len(parts)}:\n" + llm.ask(
            "chat",
            f"This is part {i} of {len(parts)} of \"{title}\". Write notes on it for someone who will "
            "answer questions about the whole document: its main points, then every important fact, "
            "number, name, date, definition and conclusion, as short bullets. Keep section headings "
            "if there are any. Use only what this part says; don't guess.\n\n" + part,
            effort="low", max_tokens=700, private=True, temperature=0))
        if progress:
            progress(i, len(parts))
    joined = "\n\n".join(out)
    if len(joined) > LIMIT:                       # very long document: condense the notes once more
        return notes(joined, f"notes on {title}", progress)
    return joined


def condense(blocks: list[dict], hooks=None) -> list[dict]:
    """Replace long document blocks with notes (see module doc). Other blocks pass through."""
    from . import ollama
    out = []
    for n, b in enumerate(blocks):
        if b.get("type") != "document":
            out.append(b)
            continue
        title = b.get("title") or "the attached document"
        text = ollama.document_text(b)
        if not text.strip():
            out.append({"type": "text", "text": f"[{title}: no readable text (a scanned PDF needs OCR first). "
                                                 "Tell the owner you couldn't read it.]"})
            continue
        if len(text) <= LIMIT:
            out.append(b)
            continue
        tid = f"read_{n}"
        if hooks:
            hooks.tool_start(tid, "read_document", f"Reading {title}", f"{len(text):,} characters, in parts")
        try:
            body = notes(text, title)
        except Exception as e:
            if hooks:
                hooks.tool_end(tid, False, f"{type(e).__name__}: {e}")
            raise
        if hooks:
            hooks.tool_end(tid, True, f"Read {title} in {len(_parts(text))} parts.")
        out.append({"type": "text", "text": f"<document title=\"{title}\">\n[This document is long "
                    f"({len(text):,} characters), so here are notes made from all of it, part by part. "
                    f"Answer from these notes; say so if something isn't covered.]\n\n{body}\n</document>"})
    return out

# Cups_Y1106
