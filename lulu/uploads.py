"""Documents the owner attaches in the app: stored in data/uploads/ (git-ignored), sent to Claude.

PDFs go to Claude as PDF documents (it reads text, tables and figures); images as images;
Word, PowerPoint and plain-text files (.txt .md .tex .bib .csv .json, code) as text documents.
Protected work: a file whose text matches the protected keywords is only read after the owner
says yes twice (confidential.allow_read), as with everything else Lulu reads.
"""
from __future__ import annotations

import base64
import io
import json
import re
import secrets
import time
from pathlib import Path

from .config import DATA

UPLOADS = DATA / "uploads"
MAX_FILE = 20 * 1024 * 1024           # base64 grows it by a third; Claude's request limit is 32 MB
MAX_TURN = 24 * 1024 * 1024           # all files attached to one message
MAX_TEXT_CHARS = 1_500_000            # ~375k tokens; anything longer is refused, not cut

IMAGE_TYPES = {".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg",
               ".gif": "image/gif", ".webp": "image/webp"}
TEXT_EXT = {".txt", ".md", ".tex", ".bib", ".sty", ".cls", ".csv", ".tsv", ".json", ".yaml", ".yml",
            ".xml", ".html", ".py", ".ipynb", ".m", ".c", ".cpp", ".h", ".hpp", ".js", ".ts", ".java",
            ".rs", ".go", ".sh", ".r", ".jl", ".log"}
ACCEPT = sorted({".pdf", ".docx", ".pptx", *IMAGE_TYPES, *TEXT_EXT})


class UploadError(ValueError):
    pass


def kind_of(name: str) -> str | None:
    ext = Path(name).suffix.lower()
    if ext == ".pdf":
        return "pdf"
    if ext in IMAGE_TYPES:
        return "image"
    if ext in (".docx", ".pptx"):
        return ext[1:]
    if ext in TEXT_EXT:
        return "text"
    return None


def _safe(name: str) -> str:
    base = Path(name).name.strip() or "file"
    return re.sub(r"[^\w.\- ()]+", "_", base)[:120]


def save(name: str, data: bytes) -> dict:
    """Store one upload; returns {id, name, size, kind}."""
    kind = kind_of(name)
    if not kind:
        raise UploadError(f"Lulu can't read {Path(name).suffix or 'this kind of'} files. "
                          f"Try PDF, Word, PowerPoint, an image, or a text/LaTeX file.")
    if not data:
        raise UploadError("The file is empty.")
    if len(data) > MAX_FILE:
        raise UploadError(f"That file is {len(data) / 2**20:.0f} MB; the limit is {MAX_FILE // 2**20} MB.")
    uid = secrets.token_hex(8)
    folder = UPLOADS / uid
    folder.mkdir(parents=True, exist_ok=True)
    safe = _safe(name)
    (folder / safe).write_bytes(data)
    meta = {"id": uid, "name": safe, "size": len(data), "kind": kind, "uploaded": int(time.time())}
    (folder / "meta.json").write_text(json.dumps(meta), encoding="utf-8")
    return meta


def get(uid: str) -> tuple[dict, Path]:
    if not re.fullmatch(r"[0-9a-f]{16}", uid or ""):
        raise UploadError("Unknown attachment.")
    folder = UPLOADS / uid
    try:
        meta = json.loads((folder / "meta.json").read_text(encoding="utf-8"))
    except OSError:
        raise UploadError("That attachment is no longer on the server; attach it again.")
    return meta, folder / meta["name"]


def text_of(meta: dict, path: Path) -> str:
    """Plain text of a document (for Word/PowerPoint/text files, and to check PDFs for protected work)."""
    k = meta["kind"]
    if k == "pdf":
        from pypdf import PdfReader
        try:
            return "\n".join((p.extract_text() or "") for p in PdfReader(str(path)).pages)
        except Exception:
            return ""
    if k == "docx":
        import docx
        d = docx.Document(str(path))
        parts = [p.text for p in d.paragraphs]
        for t in d.tables:
            for row in t.rows:
                parts.append(" | ".join(c.text.strip() for c in row.cells))
        return "\n".join(parts)
    if k == "pptx":
        from pptx import Presentation
        out = []
        for i, slide in enumerate(Presentation(str(path)).slides, 1):
            out.append(f"--- Slide {i} ---")
            for sh in slide.shapes:
                if sh.has_text_frame:
                    out.append(sh.text_frame.text)
            if slide.has_notes_slide and slide.notes_slide.notes_text_frame is not None:
                notes = slide.notes_slide.notes_text_frame.text.strip()
                if notes:
                    out.append(f"(Speaker notes: {notes})")
        return "\n".join(out)
    if k == "text":
        raw = path.read_bytes()
        for enc in ("utf-8", "utf-16", "latin-1"):
            try:
                return raw.decode(enc)
            except UnicodeDecodeError:
                continue
    return ""


def blocks(ids: list[str], allow_protected) -> tuple[list[dict], list[str]]:
    """Content blocks for Claude, plus notes for the owner about files that were left out.

    allow_protected(name) -> bool asks the owner (twice) before a protected file is read."""
    from . import confidential
    out, notes, total = [], [], 0
    for uid in ids:
        try:
            meta, path = get(uid)
        except UploadError as e:
            notes.append(str(e))
            continue
        name, kind = meta["name"], meta["kind"]
        total += meta["size"]
        if total > MAX_TURN:
            notes.append(f"Left out {name}: the files attached to one message can be {MAX_TURN // 2**20} MB at most.")
            continue
        text = text_of(meta, path) if kind != "image" else ""
        if text and confidential.is_confidential(text) and not allow_protected(f"the attached file {name}"):
            notes.append(f"Left out {name}: it matches your protected-work keywords and you didn't allow it.")
            continue
        if kind == "pdf":
            out.append({"type": "document", "title": name,
                        "source": {"type": "base64", "media_type": "application/pdf",
                                   "data": base64.standard_b64encode(path.read_bytes()).decode()}})
        elif kind == "image":
            out.append({"type": "image",
                        "source": {"type": "base64", "media_type": IMAGE_TYPES[path.suffix.lower()],
                                   "data": base64.standard_b64encode(path.read_bytes()).decode()}})
        else:
            if not text.strip():
                notes.append(f"Left out {name}: no readable text in it.")
                continue
            if len(text) > MAX_TEXT_CHARS:
                notes.append(f"Left out {name}: it's too long to read in one go "
                             f"({len(text):,} characters). Split it or attach the part you need.")
                continue
            out.append({"type": "document", "title": name,
                        "source": {"type": "text", "media_type": "text/plain", "data": text}})
    return out, notes
# Cups_Y1106
