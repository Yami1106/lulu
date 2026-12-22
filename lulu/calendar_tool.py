"""The owner's calendar: add, list, change and delete events (issue #7).

With Outlook connected (lulu/outlook.py, Microsoft Graph), Lulu writes to the Outlook calendar
directly, after the owner approves each change in the app, and warns about clashes. Without it,
adding falls back to pre-filled "new event" links (shown in the chat, since Lulu runs on a
server with no screen) and an .ics file. Lulu only adds events the owner described themselves.
"""
from __future__ import annotations

import datetime as dt
import json
import urllib.parse
import uuid
from zoneinfo import ZoneInfo

from pydantic import BaseModel

from . import llm, store, ui
from .config import CAL_DIR, TIMEZONE


class Event(BaseModel):
    title: str
    start: str        # ISO 8601 local time, e.g. 2026-12-22T15:00
    end: str
    location: str
    notes: str


class Events(BaseModel):
    events: list[Event]


def parse(text: str) -> list[Event]:
    now = dt.datetime.now(ZoneInfo(TIMEZONE))
    return llm.ask_json("calendar",
        f"""Today is {now:%A, %Y-%m-%d %H:%M} ({TIMEZONE}). Turn the owner's text into calendar
events. Only include what they wrote. If no end time is given, use 1 hour. Use local times
without a timezone suffix. Empty string for missing location/notes.

Text: {text}""", Events, effort="low").events


def _utc(s: str) -> str:
    t = dt.datetime.fromisoformat(s).replace(tzinfo=ZoneInfo(TIMEZONE))
    return t.astimezone(dt.timezone.utc).strftime("%Y%m%dT%H%M%SZ")


def write_ics(events: list[Event]):
    lines = ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//Lulu//EN"]
    for e in events:
        lines += ["BEGIN:VEVENT", f"UID:{uuid.uuid4()}@lulu",
                  f"DTSTAMP:{dt.datetime.now(dt.timezone.utc):%Y%m%dT%H%M%SZ}",
                  f"DTSTART:{_utc(e.start)}", f"DTEND:{_utc(e.end)}", f"SUMMARY:{e.title}",
                  f"LOCATION:{e.location}", f"DESCRIPTION:{e.notes}", "END:VEVENT"]
    lines.append("END:VCALENDAR")
    path = CAL_DIR / f"{store.today()}_{uuid.uuid4().hex[:6]}.ics"
    path.write_text("\r\n".join(lines) + "\r\n", encoding="utf-8")
    return path


def google_link(e: Event) -> str:
    q = {"action": "TEMPLATE", "text": e.title, "dates": f"{_utc(e.start)}/{_utc(e.end)}",
         "details": e.notes, "location": e.location}
    return "https://calendar.google.com/calendar/render?" + urllib.parse.urlencode(q)


def outlook_link(e: Event) -> str:
    def iso(s):
        return dt.datetime.fromisoformat(s).replace(tzinfo=ZoneInfo(TIMEZONE)).isoformat()
    q = {"path": "/calendar/action/compose", "rru": "addevent", "subject": e.title,
         "startdt": iso(e.start), "enddt": iso(e.end), "body": e.notes, "location": e.location}
    return "https://outlook.office.com/calendar/deeplink/compose?" + urllib.parse.urlencode(q)


def _nice(start: str, end: str) -> str:
    """'Mon Dec 21, 2:00 PM - 2:30 PM' (dates repeated only when they differ)."""
    s, e = dt.datetime.fromisoformat(start), dt.datetime.fromisoformat(end)
    def t(x):
        return x.strftime("%I:%M %p").lstrip("0")
    day = s.strftime("%a %b %d").replace(" 0", " ")
    if s.date() == e.date():
        return f"{day}, {t(s)} - {t(e)}"
    return f"{day} {t(s)} - {e.strftime('%a %b %d').replace(' 0', ' ')} {t(e)}"


def _line(e) -> str:
    g = e.get if isinstance(e, dict) else lambda k, d="": getattr(e, k, d)
    return (f"{g('title')}: {_nice(g('start'), g('end'))}{' @ ' + g('location') if g('location') else ''}"
            f"{' - ' + g('notes', '') if g('notes', '') else ''}")


def add(text: str) -> str:
    from . import outlook
    events = parse(text)
    if not events:
        ui.say("Lulu couldn't find an event in that text.")
        return "No events found."
    listing = "\n".join("- " + _line(e) for e in events)
    if not outlook.connected():
        return _add_by_links(events, listing)
    clashes = []
    for e in events:
        for other in outlook.events(e.start, e.end):
            clashes.append(f"- {e.title} overlaps {_line(other)}")
    detail = listing + ("\n\nClashes:\n" + "\n".join(clashes) if clashes else "")
    if not ui.confirm("Add these to your Outlook calendar?", detail=detail, yes="Add them", no="Don't add"):
        return "Nothing added (you declined)."
    for e in events:
        outlook.create(e.title, e.start, e.end, e.location, e.notes)
    return f"Added {len(events)} event(s) to Outlook:\n{listing}" + (f"\nNote the clashes:\n" + "\n".join(clashes) if clashes else "")


def _add_by_links(events: list[Event], listing: str) -> str:
    if not ui.confirm("Add these to your calendar?", detail=listing + "\n\n(Outlook isn't connected: "
                      "you'll get links to save them.)", yes="Get the links", no="Don't add"):
        return "Nothing added (you declined)."
    path = write_ics(events)
    links = "\n".join(f"- {e.title}: [Outlook]({outlook_link(e)}) · [Google]({google_link(e)})" for e in events)
    return (f"Outlook isn't connected yet (`lulu outlook connect`), so here are pre-filled events to "
            f"save; give the owner these links as they are:\n{links}\n(Also saved {path.name}.)")


# ---------------------------------------------------------------- reading and changing (Outlook only)
_REFS: dict[str, str] = {}          # short refs (e1, e2...) from the last listing -> Graph ids


def list_events(start: str, end: str) -> str:
    """Events from start to end (local ISO dates or times). Gives short refs for change/delete."""
    from . import outlook
    if not outlook.connected():
        return "Outlook isn't connected yet; the owner can run `lulu outlook connect` on the server."
    s = start if "T" in start else start + "T00:00"
    e = end if "T" in end else end + "T23:59"
    evs = outlook.events(s, e)
    _REFS.clear()
    lines = []
    for i, ev in enumerate(evs, 1):
        _REFS[f"e{i}"] = ev["id"]
        lines.append(f"[e{i}] " + ("(all day) " if ev["all_day"] else "") + _line(ev))
    return "\n".join(lines) or "No events in that range."


class Change(BaseModel):
    title: str          # "" = unchanged
    start: str          # ISO local time, "" = unchanged
    end: str
    location: str
    notes: str


def change(ref: str, what: str) -> str:
    from . import outlook
    eid = _REFS.get(ref.strip())
    if not eid:
        return "Unknown event ref; list the events first (calendar_events) and use a ref like e2."
    cur = outlook._plain(outlook._call("GET", f"/me/events/{urllib.parse.quote(eid)}"))
    now = dt.datetime.now(ZoneInfo(TIMEZONE))
    c = llm.ask_json("calendar", f"""Today is {now:%A, %Y-%m-%d %H:%M}. The event is:
{json.dumps(cur)}
The owner wants this change: {what}
Give only the fields that change (ISO local times without timezone; keep the duration when only
the start moves); empty string for anything that stays the same.""", Change, effort="low")
    fields = {k: v for k, v in c.model_dump().items() if v}
    if not fields:
        return "Couldn't tell what to change."
    if "start" in fields and "end" not in fields:     # moved: keep the length
        length = dt.datetime.fromisoformat(cur["end"]) - dt.datetime.fromisoformat(cur["start"])
        fields["end"] = (dt.datetime.fromisoformat(fields["start"]) + length).isoformat(timespec="minutes")
    after = {**cur, **fields}
    if not ui.confirm("Change this Outlook event?", detail=f"Before: {_line(cur)}\nAfter:  {_line(after)}",
                      yes="Change it", no="Leave it"):
        return "Not changed (you declined)."
    outlook.update(eid, **fields)
    return f"Changed: {_line(after)}"


def remove(ref: str) -> str:
    from . import outlook
    eid = _REFS.get(ref.strip())
    if not eid:
        return "Unknown event ref; list the events first (calendar_events) and use a ref like e2."
    cur = outlook._plain(outlook._call("GET", f"/me/events/{urllib.parse.quote(eid)}"))
    if not ui.confirm("Delete this Outlook event?", detail=_line(cur), yes="Delete it", no="Keep it"):
        return "Not deleted (you declined)."
    outlook.delete(eid)
    _REFS.pop(ref.strip(), None)
    return f"Deleted: {_line(cur)}"
# Cups_Y1106
