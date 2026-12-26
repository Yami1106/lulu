"""The owner's Outlook calendar through Microsoft Graph (issue #7): read, create, change, delete.

Sign-in is OAuth's device-code flow: `lulu outlook connect` shows a short code; the owner opens
Microsoft's own page (microsoft.com/devicelogin), types it and signs in there. Lulu never sees the
password; it keeps only the tokens Microsoft gives it, in data/outlook_token.json (owner-only file,
git-ignored, server only). `lulu outlook disconnect` deletes them.

Needs, once (owner): a free app registration in the Microsoft Entra admin center
(entra.microsoft.com > App registrations > New registration; supported accounts: personal and
work/school; Authentication > Allow public client flows: Yes; API permissions: Microsoft Graph,
delegated, Calendars.ReadWrite, Mail.Read and offline_access), and its Application (client) ID in
data/private.yaml:

    outlook:
      client_id: 00000000-0000-0000-0000-000000000000
      tenant: common          # or consumers (personal accounts only) or your organization's
      account: you@school.edu # optional: the only mailbox Lulu may read (checked after sign-in)

A university account may need its IT admin to allow the app; a personal Outlook account works.
Every change is shown to the owner and approved in the app first (lulu/calendar_tool.py).
Uses only the standard library.
"""
from __future__ import annotations

import json
import os
import time
import urllib.error
import urllib.parse
import urllib.request

import yaml

from .config import DATA, TIMEZONE

LOGIN = "https://login.microsoftonline.com"
GRAPH = "https://graph.microsoft.com/v1.0"
SCOPES = "offline_access Calendars.ReadWrite Mail.Read"
TOKEN_FILE = DATA / "outlook_token.json"


class OutlookError(Exception):
    pass


def settings() -> dict | None:
    try:
        d = yaml.safe_load((DATA / "private.yaml").read_text(encoding="utf-8")) or {}
    except OSError:
        return None
    o = d.get("outlook") or {}
    if not o.get("client_id"):
        return None
    out = {"client_id": str(o["client_id"]), "tenant": str(o.get("tenant", "common"))}
    if o.get("account"):
        out["account"] = str(o["account"]).lower()
    return out


def connected() -> bool:
    return settings() is not None and TOKEN_FILE.exists()


def _post_form(url: str, fields: dict) -> dict:
    req = urllib.request.Request(url, data=urllib.parse.urlencode(fields).encode(),
                                 headers={"Content-Type": "application/x-www-form-urlencoded"})
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            return json.loads(r.read())
    except urllib.error.HTTPError as e:
        try:
            return json.loads(e.read())
        except ValueError:
            raise OutlookError(f"Microsoft sign-in error {e.code}") from None


def _save(tok: dict) -> None:
    tok["expires_at"] = time.time() + int(tok.get("expires_in", 3600)) - 120
    TOKEN_FILE.write_text(json.dumps(tok), encoding="utf-8")
    try:
        os.chmod(TOKEN_FILE, 0o600)
    except OSError:
        pass


def connect(show=print, timeout: float = 900) -> str:
    """Device-code sign-in. show(message) tells the owner where to go and which code to type."""
    s = settings()
    if not s:
        raise OutlookError("No Outlook app set up yet: add outlook.client_id to data/private.yaml "
                           "(see lulu/outlook.py for the one-time steps).")
    base = f"{LOGIN}/{s['tenant']}/oauth2/v2.0"
    dc = _post_form(f"{base}/devicecode", {"client_id": s["client_id"], "scope": SCOPES})
    if "device_code" not in dc:
        raise OutlookError(dc.get("error_description") or dc.get("error") or "Couldn't start the sign-in.")
    show(dc.get("message") or f"Open {dc['verification_uri']} and enter {dc['user_code']}")
    interval, end = int(dc.get("interval", 5)), time.time() + min(timeout, int(dc.get("expires_in", 900)))
    while time.time() < end:
        time.sleep(interval)
        tok = _post_form(f"{base}/token", {"client_id": s["client_id"], "device_code": dc["device_code"],
                                           "grant_type": "urn:ietf:params:oauth:grant-type:device_code"})
        if "access_token" in tok:
            _save(tok)
            return "Connected to Outlook."
        err = tok.get("error")
        if err == "slow_down":
            interval += 5
        elif err != "authorization_pending":
            raise OutlookError(tok.get("error_description") or err or "Sign-in failed.")
    raise OutlookError("The sign-in code expired; run `lulu outlook connect` again.")


def disconnect() -> None:
    TOKEN_FILE.unlink(missing_ok=True)


def _access_token() -> str:
    s = settings()
    if not s or not TOKEN_FILE.exists():
        raise OutlookError("Outlook isn't connected; run `lulu outlook connect` on the server.")
    tok = json.loads(TOKEN_FILE.read_text(encoding="utf-8"))
    if time.time() < tok.get("expires_at", 0):
        return tok["access_token"]
    new = _post_form(f"{LOGIN}/{s['tenant']}/oauth2/v2.0/token",
                     {"client_id": s["client_id"], "grant_type": "refresh_token",
                      "refresh_token": tok.get("refresh_token", ""), "scope": SCOPES})
    if "access_token" not in new:
        raise OutlookError("Outlook sign-in expired; run `lulu outlook connect` again. "
                           f"({new.get('error_description') or new.get('error')})")
    new.setdefault("refresh_token", tok.get("refresh_token"))
    _save(new)
    return new["access_token"]


def _call(method: str, path: str, body: dict | None = None, params: dict | None = None, prefer: str = ""):
    # path may also be a full @odata.nextLink from Graph (paging).
    url = (path if path.startswith(GRAPH) else GRAPH + path) + ("?" + urllib.parse.urlencode(params) if params else "")
    req = urllib.request.Request(url, method=method, data=json.dumps(body).encode() if body is not None else None,
                                 headers={"Authorization": f"Bearer {_access_token()}",
                                          "Content-Type": "application/json",
                                          "Prefer": f'outlook.timezone="{TIMEZONE}"' + (", " + prefer if prefer else "")})
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            raw = r.read()
            return json.loads(raw) if raw else None
    except urllib.error.HTTPError as e:
        try:
            msg = json.loads(e.read())["error"]["message"]
        except Exception:
            msg = e.reason
        raise OutlookError(f"Outlook said: {msg} ({e.code})") from None


def _plain(ev: dict) -> dict:
    return {"id": ev["id"], "title": ev.get("subject") or "(no title)",
            "start": ev["start"]["dateTime"][:16], "end": ev["end"]["dateTime"][:16],
            "location": (ev.get("location") or {}).get("displayName", ""),
            "all_day": bool(ev.get("isAllDay"))}


def get(event_id: str) -> dict:
    return _plain(_call("GET", f"/me/events/{urllib.parse.quote(event_id)}"))


def events(start: str, end: str) -> list[dict]:
    """Events between two local ISO times (e.g. 2026-12-22T00:00), soonest first."""
    r = _call("GET", "/me/calendarView", params={
        "startDateTime": start, "endDateTime": end, "$orderby": "start/dateTime", "$top": "100",
        "$select": "id,subject,start,end,location,isAllDay"})
    return [_plain(e) for e in (r or {}).get("value", [])]


def _body(title=None, start=None, end=None, location=None, notes=None) -> dict:
    b = {}
    if title is not None:
        b["subject"] = title
    if start is not None:
        b["start"] = {"dateTime": start, "timeZone": TIMEZONE}
    if end is not None:
        b["end"] = {"dateTime": end, "timeZone": TIMEZONE}
    if location is not None:
        b["location"] = {"displayName": location}
    if notes is not None:
        b["body"] = {"contentType": "text", "content": notes}
    return b


def create(title: str, start: str, end: str, location: str = "", notes: str = "") -> dict:
    return _plain(_call("POST", "/me/events", _body(title, start, end, location, notes)))


def update(event_id: str, **fields) -> dict:
    return _plain(_call("PATCH", f"/me/events/{urllib.parse.quote(event_id)}", _body(**fields)))


def delete(event_id: str) -> None:
    _call("DELETE", f"/me/events/{urllib.parse.quote(event_id)}")

# Cups_Y1106


# ---------------------------------------------------------------- sent mail (style learning only)
def signed_in_as() -> str:
    me = _call("GET", "/me", params={"$select": "mail,userPrincipalName"}) or {}
    return (me.get("mail") or me.get("userPrincipalName") or "").lower()


def right_mailbox() -> str:
    """Whose mail this is; refuses any mailbox other than outlook.account in private.yaml, when that is set."""
    want = (settings() or {}).get("account")
    who = signed_in_as()
    if want and who != want:
        raise OutlookError(f"Signed in as {who or 'an unknown account'}, not {want}. "
                           "Run `lulu outlook disconnect`, then `lulu outlook connect` with the right account.")
    return who


def envelopes(since: str, limit: int = 5000):
    """Inbox mail since then: who, to whom, when, subject. Not the text, not even a preview (lulu/replies.py)."""
    path, params, n = "/me/mailFolders/inbox/messages", {
        "$select": "id,subject,from,toRecipients,ccRecipients,receivedDateTime,webLink", "$orderby": "receivedDateTime desc",
        "$filter": f"receivedDateTime ge {since}", "$top": "100"}, 0
    who = lambda x: (x or {}).get("emailAddress", {})
    while path and n < limit:
        r = _call("GET", path, params=params, prefer='IdType="ImmutableId"') or {}
        for m in r.get("value", []):
            n += 1
            to = [who(x) for x in (m.get("toRecipients") or []) + (m.get("ccRecipients") or [])]
            yield {"id": m["id"], "subject": m.get("subject") or "", "from": (who(m.get("from")).get("address") or "").lower(),
                   "name": who(m.get("from")).get("name") or "", "to": [x["address"].lower() for x in to if x.get("address")],
                   "names": [x.get("name") or "" for x in to], "date": (m.get("receivedDateTime") or "")[:10], "link": m.get("webLink") or ""}
        path, params = r.get("@odata.nextLink"), None


def text_of(message_id: str) -> str:
    """One mail's text."""
    m = _call("GET", f"/me/messages/{urllib.parse.quote(message_id, safe='')}", params={"$select": "body"},
              prefer='outlook.body-content-type="text", IdType="ImmutableId"') or {}
    return (m.get("body") or {}).get("content", "")


def sent_messages(limit: int = 2000):
    """The owner's Sent Items, newest first, as plain text. Read-only; only the right mailbox."""
    who = right_mailbox()
    path, params, n = "/me/mailFolders/sentitems/messages", {
        "$select": "subject,body,toRecipients,ccRecipients,sentDateTime", "$orderby": "sentDateTime desc",
        "$top": "50"}, 0
    while path and n < limit:
        r = _call("GET", path, params=params, prefer='outlook.body-content-type="text"') or {}
        for m in r.get("value", []):
            if n >= limit:
                return
            n += 1
            to = [x.get("emailAddress", {}).get("address", "") for x in
                  (m.get("toRecipients") or []) + (m.get("ccRecipients") or [])]
            yield {"subject": m.get("subject") or "", "to": ", ".join(a for a in to if a),
                   "date": (m.get("sentDateTime") or "")[:10], "text": (m.get("body") or {}).get("content", ""),
                   "from": who}
        path, params = r.get("@odata.nextLink"), None

