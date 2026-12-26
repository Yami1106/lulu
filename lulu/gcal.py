"""The owner's Google Calendar: read, create, change, delete. That one calendar only, never Gmail.

How it gets in: a Google "service account", a robot account with its own address. The owner shares one calendar
with that address, so Google itself keeps Lulu out of everything else (mail, files, other calendars). No Google
password is involved, and nothing expires every week. The owner can stop it any time by un-sharing the calendar.

Set up once, by the owner (Settings > Google Calendar shows the same steps):
  1. console.cloud.google.com: make a project, and enable "Google Calendar API" in it.
  2. IAM & Admin > Service Accounts > Create service account (no roles needed). Open it > Keys > Add key >
     Create new key > JSON. A small file downloads.
  3. calendar.google.com > the calendar's Settings and sharing > Shared with > Add people: the robot's address
     (it ends in .iam.gserviceaccount.com), "Make changes and see event details".
  4. Settings > Google Calendar in Lulu: the calendar's address (for the main one, the Gmail address) and that file.

The key stays on this machine, encrypted with the vault passphrase (data/google_calendar.bin): never shown again,
never given to a model, never in git. Every change is approved by the owner first (lulu/calendar_tool.py).
"""
from __future__ import annotations

import base64
import datetime as dt
import json
import os
import re
import time
import urllib.error
import urllib.parse
import urllib.request
from zoneinfo import ZoneInfo

from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import padding, rsa
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from . import vault
from .config import DATA, TIMEZONE

TOKEN_URL = "https://oauth2.googleapis.com/token"          # fixed here: the address inside a key file is not trusted
API = "https://www.googleapis.com/calendar/v3"
SCOPE = "https://www.googleapis.com/auth/calendar.events"
FILE = DATA / "google_calendar.bin"
AAD = b"lulu-google-calendar-v1"
_token: dict = {}                                          # access token, in memory only


class CalendarError(Exception):
    pass


def _write(d: dict) -> None:
    salt, iv = os.urandom(16), os.urandom(12)
    key = vault._derive(vault.passphrase(), salt)
    FILE.parent.mkdir(parents=True, exist_ok=True)
    tmp = FILE.with_suffix(".tmp")
    tmp.touch(mode=0o600)
    tmp.write_bytes(salt + iv + AESGCM(key).encrypt(iv, json.dumps(d).encode(), AAD))
    tmp.replace(FILE)


def _read() -> dict:
    if not FILE.exists():
        raise CalendarError("Google Calendar isn't connected yet: Settings > Google Calendar.")
    raw = FILE.read_bytes()
    try:
        return json.loads(AESGCM(vault._derive(vault.passphrase(), raw[:16])).decrypt(raw[16:28], raw[28:], AAD))
    except Exception:
        raise CalendarError("Couldn't unlock the Google Calendar key on this machine; add it again in Settings.") from None


def connected() -> bool:
    return FILE.exists()


def status() -> dict:
    """For the settings page. The key itself never leaves this module."""
    if not connected():
        return {"connected": False}
    try:
        d = _read()
        return {"connected": True, "calendar": d["calendar"], "robot": d["email"]}
    except CalendarError as e:
        return {"connected": False, "error": str(e)}


def connect(calendar: str, key_file: str) -> dict:
    """Check the calendar address and key by reading one day, then keep them. Nothing is saved if Google says no."""
    calendar = calendar.strip()
    if not re.fullmatch(r"[^@\s/?#]+@[^@\s/?#]+\.[^@\s/?#]+", calendar):
        raise ValueError("Type the calendar's address. For your main calendar that is your Gmail address.")
    try:
        k = json.loads(key_file)
        d = {"calendar": calendar, "email": str(k["client_email"]), "key": str(k["private_key"])}
        ok = k.get("type") == "service_account" and isinstance(serialization.load_pem_private_key(d["key"].encode(), None), rsa.RSAPrivateKey)
    except Exception:
        ok = False
    if not ok:
        raise ValueError("That isn't a service account key. It is the .json file Google downloads under Keys > Add key.")
    _token.clear()
    today = dt.date.today().isoformat()
    try:
        _call("GET", "", params={"timeMin": _rfc(today + "T00:00"), "maxResults": 1}, who=d)
    except CalendarError as e:
        _token.clear()
        raise ValueError(str(e)) from None
    _write(d)
    return status()


def disconnect() -> None:
    _token.clear()
    FILE.unlink(missing_ok=True)


def _b64(b: bytes) -> str:
    return base64.urlsafe_b64encode(b).rstrip(b"=").decode()


def _access_token(d: dict) -> str:
    if _token.get("for") == d["email"] and time.time() < _token["until"]:
        return _token["value"]
    now = int(time.time())
    head = _b64(json.dumps({"alg": "RS256", "typ": "JWT"}).encode())
    claims = _b64(json.dumps({"iss": d["email"], "scope": SCOPE, "aud": "https://oauth2.googleapis.com/token",
                              "iat": now, "exp": now + 3600}).encode())
    key = serialization.load_pem_private_key(d["key"].encode(), None)
    signed = f"{head}.{claims}." + _b64(key.sign(f"{head}.{claims}".encode(), padding.PKCS1v15(), hashes.SHA256()))
    req = urllib.request.Request(TOKEN_URL, data=urllib.parse.urlencode(
        {"grant_type": "urn:ietf:params:oauth:grant-type:jwt-bearer", "assertion": signed}).encode())
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            t = json.loads(r.read())
    except urllib.error.HTTPError as e:
        raise CalendarError(f"Google didn't accept the key ({e.code}). It may have been deleted: make a new one and add it in Settings.") from None
    except OSError:
        raise CalendarError("Couldn't reach Google. Try again in a moment.") from None
    _token.update({"for": d["email"], "value": t["access_token"], "until": now + int(t.get("expires_in", 3600)) - 120})
    return _token["value"]


def _call(method: str, event_id: str = "", body: dict | None = None, params: dict | None = None, who: dict | None = None):
    d = who or _read()
    q = lambda s: urllib.parse.quote(s, safe="")
    url = f"{API}/calendars/{q(d['calendar'])}/events" + (f"/{q(event_id)}" if event_id else "")
    params = dict(params or {}, **({} if method == "GET" else {"sendUpdates": "none"}))       # never emails anyone
    req = urllib.request.Request(url + ("?" + urllib.parse.urlencode(params) if params else ""), method=method,
                                 data=json.dumps(body).encode() if body is not None else None,
                                 headers={"Authorization": f"Bearer {_access_token(d)}", "Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            raw = r.read()
            return json.loads(raw) if raw else None
    except urllib.error.HTTPError as e:
        try:
            msg = str(json.loads(e.read())["error"]["message"])
        except Exception:
            msg = str(e.reason)
        if e.code == 403 and re.search(r"has not been used|is disabled", msg):
            msg = "the Google Calendar API is off in that project. Enable it, wait a minute, and try again"
        elif e.code in (403, 404) and (not event_id or e.code == 403):
            msg = f"it can't use that calendar. Share it with {d['email']} (Make changes and see event details)"
        elif e.code in (404, 410):
            msg = "that event is gone"
        raise CalendarError(f"Google Calendar: {msg}.") from None
    except OSError:
        raise CalendarError("Couldn't reach Google Calendar. Try again in a moment.") from None


def _rfc(local: str) -> str:
    """A local ISO time with its offset, which Google requires for ranges."""
    return dt.datetime.fromisoformat(local).replace(tzinfo=ZoneInfo(TIMEZONE)).isoformat()


def _local(t: dict) -> str:
    if t.get("date"):
        return t["date"] + "T00:00"
    return dt.datetime.fromisoformat(t["dateTime"].replace("Z", "+00:00")).astimezone(ZoneInfo(TIMEZONE)).strftime("%Y-%m-%dT%H:%M")


def _plain(ev: dict) -> dict:
    return {"id": ev["id"], "title": ev.get("summary") or "(no title)", "start": _local(ev["start"]), "end": _local(ev["end"]),
            "location": ev.get("location", ""), "all_day": "date" in ev["start"]}


def get(event_id: str) -> dict:
    return _plain(_call("GET", event_id))


def events(start: str, end: str) -> list[dict]:
    """Events between two local ISO times, soonest first."""
    out, page = [], ""
    while len(out) < 1000:
        r = _call("GET", params={"timeMin": _rfc(start), "timeMax": _rfc(end), "singleEvents": "true", "orderBy": "startTime",
                                 "maxResults": 250, **({"pageToken": page} if page else {})}) or {}
        out += [_plain(e) for e in r.get("items", []) if e.get("status") != "cancelled" and "start" in e]
        page = r.get("nextPageToken")
        if not page:
            break
    return out


def _body(title=None, start=None, end=None, location=None, notes=None, all_day=False) -> dict:
    b = {}
    for k, v in (("summary", title), ("location", location), ("description", notes)):
        if v is not None:
            b[k] = v
    for k, v in (("start", start), ("end", end)):
        if v is not None:                                  # null clears the other kind, so a change can switch between them
            b[k] = {"date": v[:10], "dateTime": None} if all_day else {"dateTime": v if len(v) > 16 else v + ":00", "timeZone": TIMEZONE, "date": None}
    return b


def create(title: str, start: str, end: str, location: str = "", notes: str = "") -> dict:
    return _plain(_call("POST", body=_body(title, start, end, location, notes)))


def update(event_id: str, all_day: bool = False, **fields) -> dict:
    return _plain(_call("PATCH", event_id, _body(**fields, all_day=all_day)))


def delete(event_id: str) -> None:
    _call("DELETE", event_id)

# Cups_Y1106
