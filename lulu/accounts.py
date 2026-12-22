"""The login Lulu uses on job sites: one email + password the owner saves in Settings.

Rules, all enforced here in code:
  - It is typed in Settings, never in the chat (chat history is kept; scrub() blanks it if tried).
  - Kept only on this machine, encrypted with the vault passphrase (data/job_login.bin). It is not
    put in the GitHub vault, never shown again, never given to a model, never logged.
  - Used only on a site the owner has said yes to, over https, and never on an email or social
    sign-in page (Google, Microsoft, LinkedIn...), which would hand over the owner's real account.
"""
from __future__ import annotations

import os
import re
from urllib.parse import urlparse

from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from . import store, vault
from .config import DATA

FILE = DATA / "job_login.bin"
AAD = b"lulu-job-login-v1"
NEVER_ON = re.compile(r"(^|\.)(google|gmail|microsoft|microsoftonline|live|outlook|office|apple|icloud|yahoo|linkedin|facebook|github|okta|amazon|paypal)\.(com|net|org)$", re.I)


def save(email: str, password: str) -> None:
    import json
    email, password = email.strip(), password.strip("\r\n")
    if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", email):
        raise ValueError("That doesn't look like an email address.")
    if len(password) < 8:
        raise ValueError("Use at least 8 characters: job sites refuse shorter passwords.")
    salt, iv = os.urandom(16), os.urandom(12)
    key = vault._derive(vault.passphrase(), salt)
    FILE.parent.mkdir(parents=True, exist_ok=True)
    FILE.write_bytes(salt + iv + AESGCM(key).encrypt(iv, json.dumps({"email": email, "password": password}).encode(), AAD))
    try:
        FILE.chmod(0o600)
    except OSError:
        pass


def load() -> dict | None:
    import json
    if not FILE.exists():
        return None
    raw = FILE.read_bytes()
    return json.loads(AESGCM(vault._derive(vault.passphrase(), raw[:16])).decrypt(raw[16:28], raw[28:], AAD))


def forget() -> None:
    FILE.unlink(missing_ok=True)


def status() -> dict:
    """For Settings: whether one is saved, never what it is."""
    try:
        d = load()
    except Exception:
        return {"saved": False, "error": "The saved login can't be opened any more. Save it again."}
    who = d["email"] if d else ""
    return {"saved": bool(d), "email": f"{who[:2]}…@{who.split('@')[-1]}" if d else "", "sites": sorted(sites())}


# ---------------------------------------------------------------- where it may be used
def sites() -> dict:
    return (store.load("job_sites") or {})


def host(url: str) -> str:
    return (urlparse(url).hostname or "").lower()


def refuse(url: str) -> str:
    """Why the login may not be typed on this page, or ""."""
    u, h = urlparse(url), host(url)
    if NEVER_ON.search(h):
        return f"{h} is a personal account sign-in, not a job site"
    if u.scheme != "https" and h not in ("127.0.0.1", "localhost", "::1"):
        return f"{h or 'this page'} isn't a secure (https) page"
    return ""


def allowed(url: str) -> bool:
    return bool(sites().get(host(url)))


def allow(url: str) -> None:
    store.save("job_sites", {**sites(), host(url): sites().get(host(url)) or {"since": store.today(), "account": False}})


def has_account(url: str) -> bool:
    return bool((sites().get(host(url)) or {}).get("account"))


def created(url: str) -> None:
    store.save("job_sites", {**sites(), host(url): {"since": store.today(), "account": True}})


# ---------------------------------------------------------------- passwords typed in the chat
_IN_CHAT = re.compile(r"(\b(?:password|passwd|pwd|passcode)\b\s*(?:is|are|:|=|-|to be)?\s*[\"'`]?)(?!(?:is|for|to|and|on|in|the|my|a|i|field|manager|reset|so|you|she|it|that|which|when|if|or|with|please|protected|again|works?|page|box|here|into|from)\b)([^\s\"'`]{6,})", re.I)


def scrub(text: str) -> tuple[str, bool]:
    """Blank a password typed in the chat before it's stored, learned from or sent to a model."""
    def looks(m):
        w = m.group(2)
        return re.search(r"[\d\W_]", w.rstrip(".,!?")) or re.search(r"(is|:|=)\s*[\"'`]?$", m.group(1), re.I)
    out = _IN_CHAT.sub(lambda m: m.group(1) + "[hidden]" if looks(m) else m.group(0), text)
    return out, out != text
# Cups_Y1106
