"""The owner's own documents (transcripts, degree, certificates, letters), handed over on request.

  data/memory/documents.json   what there is: id, title, kind, file name (travels in the vault)
  data/documents/<id>          the files themselves (git-ignored)
  vault/docs/<id>.bin          each file locked on its own with AES-256-GCM, under a random name;
                               the key is inside the main vault, so only the passphrase opens them

Rules: a file is given only when the owner explicitly asks for the document (`asked_for`, checked
in code, not left to the model); the model gets the file's name, never its contents; identity,
immigration, finance, medical and protected papers can't be added.
"""
from __future__ import annotations

import hashlib
import mimetypes
import os
import re
import secrets
from pathlib import Path

from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from . import confidential, private_docs, store
from .config import DATA, ROOT, is_blocked

FILES = DATA / "documents"
LOCKED = ROOT / "vault" / "docs"
MAX_FILE = 20 << 20
ID = re.compile(r"^[0-9a-f]{16}$")

THING = (r"documents?|docs?|pdfs?|files?|cop(?:y|ies)|scans?|certificates?|transcripts?|letters?|lors?|"
         r"mark ?sheets?|grade ?cards?|degree|provisional|migration|report|badge")
FILE_WORD = re.compile(r"\b(documents?|pdfs?|files?|cop(?:y|ies)|scans?|scanned)\b", re.I)
GIVE = re.compile(r"\b(send|give|share|show|open|download|attach|fetch|get|pull up|need|want|have|provide|export|hand)\b", re.I)
REQUEST = re.compile(rf"\b(send|give|share|show|open|download|attach|fetch|get me|(?:can|could|may) i (?:get|have)|"
                     rf"pull up|need(?! to\b)|want(?! to\b)|provide|export|hand)\b"
                     rf"(?:\W+\w+){{0,8}}?\W+(?:{THING})\b", re.I)
# "what grade does my transcript show", "tell me about the letter": questions, not requests for the file
ABOUT = re.compile(r"\b(what|which|who|when|why|how (many|much|did|do|good)|tell me|summari[sz]e|explain|say|says|"
                   r"grades?|marks?|gpa|cgpa|sgpa)\b", re.I)
# "I need help with a file in python", "how do I open a pdf": about files, not a request for one of theirs
NOT_MINE = re.compile(r"\b(help (me )?(with|to|understand)|how (do|can|to|should|would)|python|code|script|csv|json|excel|folder|directory|upload|"
                      r"attached|this (file|pdf|document)|write|draft|template|example|idea|format|convert|merge|edit)\b", re.I)
STOP = {"the", "my", "me", "a", "an", "of", "for", "and", "please", "can", "you", "i", "to", "in", "from", "send", "give",
        "share", "show", "open", "download", "attach", "get", "need", "want", "document", "documents", "pdf", "pdfs",
        "file", "files", "copy", "copies", "scan", "scans", "all", "dr", "actual", "original", "certificate", "certificates"}


def asked_for(texts: list[str]) -> bool:
    """Did the owner explicitly ask for a document, in this message or the one before it (so
    "the second one" works after Lulu asked which)? texts: what they typed, oldest first."""
    def one(t: str) -> bool:
        t = t or ""
        if NOT_MINE.search(t):
            return False
        if FILE_WORD.search(t) and GIVE.search(t):
            return True
        return bool(REQUEST.search(t)) and not ABOUT.search(t)
    return any(one(t) for t in texts[-2:])


def listing() -> list[dict]:
    return store.load("documents", []) or []


def get(doc_id: str) -> tuple[dict, Path] | None:
    if (doc_id or "").startswith("tailored-"):          # a resume made for one job
        from . import tailor
        return tailor.file(doc_id)
    if not ID.match(doc_id or ""):
        return None
    d = next((x for x in listing() if x["id"] == doc_id), None)
    p = FILES / doc_id
    return (d, p) if d and p.is_file() else None


def add(path: Path, title: str, kind: str, also: str = "", data: bytes | None = None) -> dict:
    """Keep a copy of one document. data: its bytes if they were losslessly recompressed first."""
    if is_blocked(path) or private_docs.is_private_title(title) or private_docs.is_private_title(path.name) \
            or confidential.is_confidential(f"{path} {title}"):
        raise ValueError(f"{path.name}: private or protected, not added")
    data = data if data is not None else path.read_bytes()
    if len(data) > MAX_FILE:
        raise ValueError(f"{path.name}: too big ({len(data) >> 20} MB)")
    docs, digest = listing(), hashlib.sha256(data).hexdigest()
    if (same := next((d for d in docs if d["sha256"] == digest), None)):
        return same
    d = {"id": secrets.token_hex(8), "title": title, "kind": kind, "also": also,
         "name": re.sub(r'[\\/:*?"<>|]+', "", title).strip() + path.suffix.lower(),
         "mime": mimetypes.guess_type(path.name)[0] or "application/octet-stream", "size": len(data), "sha256": digest}
    FILES.mkdir(parents=True, exist_ok=True)
    (FILES / d["id"]).write_bytes(data)
    store.save("documents", docs + [d])
    return d


def _words(q: str) -> list[str]:
    q = re.sub(r"\blors?\b", "letter", q.lower())
    q = re.sub(r"\b(\d+)(st|nd|rd|th)\b", r"\1", q).replace("semester", "sem")
    return [w.rstrip("s") if len(w) > 4 else w for w in re.findall(r"[a-z0-9+]+", q) if w not in STOP]


def find(query: str) -> list[dict]:
    """Best matches for what was asked, best first; several mean it's ambiguous."""
    words = _words(query)
    if not words:
        return []
    scored = []
    for d in listing():
        title, rest = set(_words(d["title"])), set(_words(f"{d['kind']} {d.get('also', '')}"))
        hit = sum(2 if w in title else 1 if w in rest or any(len(w) > 3 and x.startswith(w) for x in title | rest) else 0
                  for w in words)
        got = sum(w in title | rest or any(len(w) > 3 and x.startswith(w) for x in title | rest) for w in words)
        if got:
            scored.append((got, hit, d))
    if not scored:
        return []
    top = max((g, h) for g, h, _ in scored)
    return [d for g, h, d in scored if (g, h) == top]


def give(query: str, everything: bool = False) -> str:
    """Put the matching file(s) in the chat. Returns only names for the model to mention."""
    from . import ui
    docs = find(query)
    if not docs:
        return "No document matches that. Documents on file: " + "; ".join(d["title"] for d in listing())
    if len(docs) > 1 and not everything:
        return "Several match; ask the owner which one: " + "; ".join(d["title"] for d in docs)
    sent, missing = [], []
    for d in docs[:12]:
        (sent if get(d["id"]) else missing).append(d)
    for d in sent:
        ui.document({k: d[k] for k in ("id", "title", "name", "mime", "size")}, FILES / d["id"])
    out = "Shown to the owner in the chat (they can open or save it): " + "; ".join(d["title"] for d in sent) if sent else ""
    return (out + ("\nNot on this machine yet: " + "; ".join(d["title"] for d in missing) if missing else "")).strip()


# ---------------------------------------------------------------- vault
def lock_all(key: bytes) -> int:
    """Lock files that aren't in the vault yet and drop locked files no longer listed."""
    ids, n = {d["id"] for d in listing()}, 0
    LOCKED.mkdir(parents=True, exist_ok=True)
    for i in ids:
        dest = LOCKED / f"{i}.bin"
        if not dest.exists() and (FILES / i).is_file():
            iv = os.urandom(12)
            dest.write_bytes(iv + AESGCM(key).encrypt(iv, (FILES / i).read_bytes(), i.encode()))
            n += 1
    for p in LOCKED.glob("*.bin"):
        if p.stem not in ids and listing():
            p.unlink()
    return n


def unlock_missing(key: bytes) -> int:
    """Unlock listed files this machine doesn't have. Checks each against its recorded hash."""
    n = 0
    FILES.mkdir(parents=True, exist_ok=True)
    for d in listing():
        src, dest = LOCKED / f"{d['id']}.bin", FILES / d["id"]
        if not ID.match(d["id"]) or dest.exists() or not src.exists():
            continue
        raw = src.read_bytes()
        data = AESGCM(key).decrypt(raw[:12], raw[12:], d["id"].encode())
        if hashlib.sha256(data).hexdigest() == d["sha256"]:
            dest.write_bytes(data)
            n += 1
    return n
# Cups_Y1106
