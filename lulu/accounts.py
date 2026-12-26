"""The login Lulu uses on job sites: one email + password the owner saves in Settings.

Rules, all enforced here in code:
  - It is typed in Settings, never in the chat (chat history is kept; scrub() blanks it if tried).
  - Kept only on this machine, encrypted with the vault passphrase (data/job_login.bin). It is not
    put in the GitHub vault, never shown again, never given to a model, never logged.
  - A site that says the password is wrong is left alone and the owner is told; an older password for just
    that site is saved the same way, in Settings.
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


def _write(d: dict) -> None:
    import json
    salt, iv = os.urandom(16), os.urandom(12)
    key = vault._derive(vault.passphrase(), salt)
    FILE.parent.mkdir(parents=True, exist_ok=True)
    tmp = FILE.with_suffix(".tmp")
    tmp.touch(mode=0o600)
    tmp.write_bytes(salt + iv + AESGCM(key).encrypt(iv, json.dumps(d).encode(), AAD))
    tmp.replace(FILE)


def _read() -> dict | None:
    import json
    if not FILE.exists():
        return None
    raw = FILE.read_bytes()
    return json.loads(AESGCM(vault._derive(vault.passphrase(), raw[:16])).decrypt(raw[16:28], raw[28:], AAD))


def save(email: str, password: str) -> None:
    email, password = email.strip(), password.strip("\r\n")
    if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", email):
        raise ValueError("That doesn't look like an email address.")
    if len(password) < 8:
        raise ValueError("Use at least 8 characters: job sites refuse shorter passwords.")
    try:
        old = _read() or {}
    except Exception:                                             # locked with another passphrase: start again
        old = {}
    _write({"email": email, "password": password, **({"own": old["own"]} if old.get("own") else {})})


def load(url: str = "") -> dict | None:
    """The login for this site: its own password if the owner saved one for it, else the usual one."""
    d = _read()
    if not d:
        return None
    return {"email": d["email"], "password": (d.get("own") or {}).get(host(url)) or d["password"]}


def save_own(site: str, password: str) -> None:
    """An older password that belongs to one site (it said the usual one is wrong)."""
    h, password = host(site if "://" in site else "https://" + site.strip()), password.strip("\r\n")
    if not re.fullmatch(r"[a-z0-9-]+(\.[a-z0-9-]+)*", h) or "." not in h and h != "localhost":
        raise ValueError("That doesn't look like a website address, like acme.wd5.myworkdayjobs.com.")
    if (no := refuse(f"https://{h}")):
        raise ValueError(f"Not saved: {no}.")
    if not password:
        raise ValueError("Type the password for that site.")
    d = _read()
    if not d:
        raise ValueError("Save the usual job-site login first.")
    d["own"] = {**(d.get("own") or {}), h: password}
    d["wrong"] = [x for x in d.get("wrong") or [] if x != h]
    _write(d)


def forget_own(site: str) -> None:
    d = _read()
    if d and site in (d.get("own") or {}):
        del d["own"][site]
        _write(d)


def was_wrong(url: str) -> bool:
    """This site already refused the password saved for it: not typed there again until the owner says so."""
    return host(url) in ((_read() or {}).get("wrong") or [])


def mark_wrong(url: str, wrong: bool = True) -> None:
    d = _read()
    if d and (host(url) in (d.get("wrong") or [])) != wrong:
        d["wrong"] = [x for x in d.get("wrong") or [] if x != host(url)] + ([host(url)] if wrong else [])
        _write(d)


def forget() -> None:
    FILE.unlink(missing_ok=True)


def status() -> dict:
    """For Settings: whether one is saved, never what it is."""
    try:
        d = _read()
    except Exception:
        return {"saved": False, "error": "The saved login can't be opened any more. Save it again."}
    who = d["email"] if d else ""
    return {"saved": bool(d), "email": f"{who[:2]}…@{who.split('@')[-1]}" if d else "", "sites": sorted(sites()),
            "own": sorted((d or {}).get("own") or {}), "wrong": sorted((d or {}).get("wrong") or [])}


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


# The owner's yes once for all of these (2026-12-26): SAP's application sites, only for a job on their own list of links.
# To take it back, empty this; the sites already said yes to are listed in Settings.
STANDING = (".successfactors.com", ".successfactors.eu", ".sapsf.eu", ".sapsf.com")


def standing(url: str) -> bool:
    return host(url).endswith(STANDING) and not refuse(url)


# Where a plain privacy notice in front of the form is accepted without asking (the owner's yes, 2026-12-26: "Accept on ADP too").
# Only the notice: signing in or making an account on ADP is still asked. To take it back, empty this.
NOTICES = (".adp.com",)


def notice_ok(url: str) -> bool:
    return standing(url) or host(url).endswith(NOTICES) and not refuse(url)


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
