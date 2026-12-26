"""The owner's calendar: add, list, change and delete events (issue #7).

With Google Calendar connected (lulu/gcal.py; else Outlook, lulu/outlook.py), Lulu writes to that calendar
directly, after the owner approves each change in the app, and warns about clashes. Without one,
adding falls back to pre-filled "new event" links (shown in the chat, since Lulu runs on a
server with no screen) and an .ics file. Lulu only adds events the owner described themselves.
"""
from __future__ import annotations

import datetime as dt
import functools
import json
import re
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


class Read(BaseModel):  # each part in a box of its own: asked for one ISO time, the small model answered "08:00" and left the day out (2026-12-25)
    title: str
    date: str
    start_time: str
    end_date: str
    end_time: str
    location: str
    notes: str


class Events(BaseModel):
    events: list[Read]


_DAYS = "monday tuesday wednesday thursday friday saturday sunday".split()
_MONTHS = "january|february|march|april|may|june|july|august|september|october|november|december|jan|feb|mar|apr|jun|jul|aug|sept?|oct|nov|dec"
# words that only ask for an event or say when it is: a title of nothing else isn't one ("Add event to calendar for Saturday 8am")
_FILLER = re.compile(rf"\b(?:an?|the|my|me|new|add|put|make|create|set|up|schedule|can|could|you|please|to|in|on|at|for|from|of|and|calend[ae]r|calander|events?|titles?|untitled|unnamed|none|"
                     rf"today|tonight|tomorrow|next|this|week|morning|afternoon|evening|noon|midnight|{'|'.join(_DAYS)}|{_MONTHS}|\d+(?:st|nd|rd|th)?|\d*\s*[ap]\.?m)\b\.?|[\W_]+", re.I)


def _title(s: str) -> str:
    return "" if not _FILLER.sub("", s) or s.strip().lower() in ("n/a", "null") else s.strip()


_RANGE = re.compile(r"\b(\d{1,2}(?::\d\d)?)\s*([ap]\.?m\.?)?\s*(?:-|\u2013|to|until|till)\s*(\d{1,2}(?::\d\d)?)\s*([ap]\.?m)\b", re.I)
_LENGTH = re.compile(r"\bfor (?:(an?|\d+(?:\.\d+)?) ?(?:h|hrs?|hours?)\b)?(?: ?(?:and )?(\d+|half) ?(?:m|mins?|minutes?|an hour)\b)?", re.I)


def _said_end(text: str, start: str) -> str:
    """The end of a single event when the owner gave a length ("for 45 minutes") or hours ("2-4pm"): worked out here, the small model drops it."""
    for m in _LENGTH.finditer(text):
        if m[1] or m[2]:
            mins = 60 * (1 if (m[1] or "0").lower() in ("a", "an") else float(m[1] or 0)) + (30 if m[2] == "half" else float(m[2] or 0))
            return (dt.datetime.fromisoformat(start) + dt.timedelta(minutes=mins)).isoformat(timespec="minutes")
    m = _RANGE.search(text)
    at = m and (_time(m[1] + (m[2] or m[4])), _time(m[1] + (m[2] or "am")))
    if m and start[11:] in at and _time(m[3] + m[4]) > start[11:]:
        return start[:11] + _time(m[3] + m[4])
    return ""


def _said_day(text: str, now: dt.datetime, at: str = "") -> str:
    """"on Friday" with no date is the coming Friday, always: today only if that time is still ahead."""
    named = {d for d in _DAYS if re.search(rf"\b{d}\b", text, re.I)}
    if len(named) != 1 or re.search(rf"\b(?:{_MONTHS})\b|\bafter\b|\bweeks?\b|\b(?:today|tomorrow)\b|\d+(?:st|nd|rd|th)\b|\d[/-]\d+[/-]\d|\b\d{{1,2}}/\d", text, re.I):
        return ""
    ahead = (_DAYS.index(named.pop()) - now.weekday()) % 7
    if not ahead and (re.search(r"\bnext\b", text, re.I) or at and at <= now.strftime("%H:%M")):
        ahead = 7
    return (now + dt.timedelta(days=ahead)).strftime("%Y-%m-%d")


def _day(s: str) -> str:
    m = re.search(r"\d{4}-\d\d-\d\d", s or "")
    try:
        return dt.date.fromisoformat(m[0]).isoformat() if m else ""
    except ValueError:
        return ""


def _time(s: str) -> str:
    """'8am', '8:30 PM', '08:00', '2026-12-26T08:00:00' -> '08:00'; "" when there is no time in it."""
    s = re.sub(r"\d{4}-\d\d-\d\dT?", "", s or "").strip()
    m = re.match(r"(\d{1,2})(?::(\d\d))?(?::\d\d)?\s*(?:([ap])\.?m\.?)?$", s, re.I)
    if not m:
        return {"noon": "12:00", "midday": "12:00", "midnight": "00:00"}.get(s.lower(), "")
    h, mins, half = int(m[1]), int(m[2] or 0), (m[3] or "").lower()
    if half and 1 <= h <= 12:
        h = h % 12 + (12 if half == "p" else 0)
    return f"{h:02}:{mins:02}" if h < 24 and mins < 60 else ""


def parse(text: str) -> list[Event]:
    """The events in the owner's words. start and end are complete, or "" when the day or the time wasn't said."""
    now = dt.datetime.now(ZoneInfo(TIMEZONE))
    days = "\n".join(f"{now + dt.timedelta(n):%A %B %d} = {now + dt.timedelta(n):%Y-%m-%d}" + {0: " (today)", 1: " (tomorrow)"}.get(n, "") for n in range(15))
    got = llm.ask_json("calendar",
        f"""It is {now:%A, %Y-%m-%d %H:%M}. Turn the owner's text into calendar events. Only include what they wrote; the same event said twice is one event.
title: what the event is, in a few of their words. Empty string if they didn't say what it is.
date: YYYY-MM-DD. start_time: 24-hour HH:MM. Empty string if they didn't say.
end_date, end_time: only if they gave an end or a length, else empty strings.
location, notes: empty strings if not given.
The coming days:
{days}

Text: {text}""", Events, effort="low").events
    out = []
    for r in got:
        at = _time(r.start_time)
        day = len(got) == 1 and _said_day(text, now, at) or _day(r.date) or _day(r.start_time)
        start = f"{day}T{at}" if day and at else ""
        e = Event(title=_title(r.title), start=start or day or at, end="", location=r.location, notes=r.notes)
        if start:
            end = len(got) == 1 and _said_end(text, start) or (f"{_day(r.end_date) or day}T{_time(r.end_time)}" if _time(r.end_time) else "")
            e.end = end if end > start else _later(start)
        if e not in out:
            out.append(e)
    return out


def _later(start: str, hours: int = 1) -> str:
    return (dt.datetime.fromisoformat(start) + dt.timedelta(hours=hours)).isoformat(timespec="minutes")


def _complete(events: list[Event]) -> str:
    """Ask the owner for what they didn't say (a name, a day, a time), once. Returns what is still missing, or ""."""
    fields = []
    for i, e in enumerate(events):
        which = f" ({e.title or _day(e.start) or 'event'} {i + 1})" if len(events) > 1 else ""
        if not e.title:
            fields.append({"id": f"{i}title", "label": "What is it called?" + which, "kind": "text", "options": [], "value": "", "why": "", "required": True})
        if not _day(e.start):
            fields.append({"id": f"{i}day", "label": "Which day? (like 2026-12-26)" + which, "kind": "text", "options": [], "value": "", "why": "", "required": True})
        if not _time(e.start):
            fields.append({"id": f"{i}time", "label": "What time does it start? (like 8:00 AM)" + which, "kind": "text", "options": [], "value": "", "why": "", "required": True})
    if not fields:
        return ""
    got = ui.form("One thing about your event" if len(fields) == 1 else "A few things about your event", fields, send="Continue")
    if got is None:
        return "Nothing added: I still need its name, day and time."
    for i, e in enumerate(events):
        e.title = e.title or str(got.get(f"{i}title") or "").strip()
        day, at = _day(e.start) or _day(str(got.get(f"{i}day") or "")), _time(e.start) or _time(str(got.get(f"{i}time") or ""))
        if not (e.title and day and at):
            return "Nothing added: I couldn't read " + ("the day" if not day else "the time" if not at else "the name") + ". Tell me the event again, like: dentist, December 26, 8 AM."
        if not e.end:
            e.start = f"{day}T{at}"
            e.end = _later(e.start)
    return ""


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


def _calendar():
    """The connected calendar and its name: Google first, else Outlook; (None, "") when there is none."""
    from . import gcal, outlook
    return (gcal, "Google Calendar") if gcal.connected() else (outlook, "Outlook") if outlook.connected() else (None, "")


def _told(f):
    """A calendar that can't be reached gives the owner a plain sentence, not a crash."""
    @functools.wraps(f)
    def run(*a):
        from . import gcal, outlook
        try:
            return f(*a)
        except (gcal.CalendarError, outlook.OutlookError) as e:
            return f"That didn't work. {e}"
    return run


def _shown(ev: dict) -> str:
    """An event as the model may see it: protected work is only "busy"."""
    from . import confidential
    line = ("(all day) " if ev.get("all_day") else "") + _line(ev)
    return _line({**ev, "title": "Busy (private)", "location": ""}) if confidential.is_confidential(line) else line


@_told
def add(text: str) -> str:
    cal, name = _calendar()
    events = parse(text)
    if not events:
        return "Nothing added: I couldn't find an event in that. Tell me what it is, the day and the time."
    if missing := _complete(events):
        return missing
    listing = "\n".join("- " + _line(e) for e in events)
    if not cal:
        return _add_by_links(events, listing)
    clashes = []
    for e in events:
        for other in cal.events(e.start, e.end):
            clashes.append(f"- {e.title} overlaps {_shown(other)}")
    detail = listing + ("\n\nClashes:\n" + "\n".join(clashes) if clashes else "")
    if not ui.confirm(f"Add these to your {name}?", detail=detail, yes="Add them", no="Don't add"):
        return "Nothing added (you declined)."
    for e in events:
        cal.create(e.title, e.start, e.end, e.location, e.notes)
    return f"Added to your {name}:\n{listing}" + (f"\nNote the clashes:\n" + "\n".join(clashes) if clashes else "")


def _add_by_links(events: list[Event], listing: str) -> str:
    if not ui.confirm("Add these to your calendar?", detail=listing + "\n\n(No calendar is connected: "
                      "you'll get links to save them.)", yes="Get the links", no="Don't add"):
        return "Nothing added (you declined)."
    path = write_ics(events)
    links = "\n".join(f"- {e.title}: [Outlook]({outlook_link(e)}) · [Google]({google_link(e)})" for e in events)
    return (f"No calendar is connected yet (Settings > Google Calendar), so here are pre-filled events to "
            f"save:\n{links}\n(Also saved {path.name}.)")


# ---------------------------------------------------------------- reading and changing
_REFS: dict[str, str] = {}          # short refs (e1, e2...) from the last listing -> the calendar's own ids


@_told
def list_events(start: str, end: str) -> str:
    """Events from start to end (local ISO dates or times). Gives short refs for change/delete."""
    cal, _ = _calendar()
    if not cal:
        return "No calendar is connected yet; the owner can connect Google Calendar in Settings."
    s = start if "T" in start else start + "T00:00"
    e = end if "T" in end else end + "T23:59"
    evs = cal.events(s, e)
    _REFS.clear()
    lines = []
    for i, ev in enumerate(evs, 1):
        _REFS[f"e{i}"] = ev["id"]
        lines.append(f"[e{i}] " + _shown(ev))
    return "\n".join(lines) or "No events in that range."


class Change(BaseModel):
    title: str          # "" = unchanged
    start: str          # ISO local time, "" = unchanged
    end: str
    location: str
    notes: str


@_told
def change(ref: str, what: str) -> str:
    from . import confidential
    cal, name = _calendar()
    eid = _REFS.get(ref.strip())
    if not eid:
        return "Unknown event ref; list the events first (calendar_events) and use a ref like e2."
    cur = cal.get(eid) if cal else None
    if not cur:
        return "No calendar is connected yet; the owner can connect Google Calendar in Settings."
    if confidential.is_confidential(_line(cur)):
        return "That event is private work, so Lulu leaves it alone. The owner can change it in the calendar app."
    now = dt.datetime.now(ZoneInfo(TIMEZONE))
    c = llm.ask_json("calendar", f"""Today is {now:%A, %Y-%m-%d %H:%M}. The event is:
{json.dumps(cur)}
The owner wants this change: {what}
Give only the fields that change (ISO local times without timezone; keep the duration when only
the start moves); empty string for anything that stays the same.""", Change, effort="low")
    fields = {k: v for k, v in c.model_dump().items() if v}
    for k in {"start", "end"} & set(fields):           # only a time, or only a day: the rest stays as it was
        day, at = _day(fields[k]) or _day(fields.get("start", "")) or cur[k][:10], _time(fields[k]) or cur[k][11:16]
        fields[k] = f"{day}T{at}"
    if not fields:
        return "Couldn't tell what to change."
    if "start" in fields and "end" not in fields:     # moved: keep the length
        length = dt.datetime.fromisoformat(cur["end"]) - dt.datetime.fromisoformat(cur["start"])
        fields["end"] = (dt.datetime.fromisoformat(fields["start"]) + length).isoformat(timespec="minutes")
    after = {**cur, **fields}
    if not ui.confirm(f"Change this {name} event?", detail=f"Before: {_line(cur)}\nAfter:  {_line(after)}",
                      yes="Change it", no="Leave it"):
        return "Not changed (you declined)."
    if name == "Google Calendar" and cur["all_day"] and not ({"start", "end"} & set(fields)):
        fields["all_day"] = True
    cal.update(eid, **fields)
    return f"Changed: {_line(after)}"


@_told
def remove(ref: str) -> str:
    cal, name = _calendar()
    eid = _REFS.get(ref.strip())
    if not eid:
        return "Unknown event ref; list the events first (calendar_events) and use a ref like e2."
    cur = cal.get(eid) if cal else None
    if not cur:
        return "No calendar is connected yet; the owner can connect Google Calendar in Settings."
    if not ui.confirm(f"Delete this {name} event?", detail=_line(cur), yes="Delete it", no="Keep it"):
        return "Not deleted (you declined)."
    cal.delete(eid)
    _REFS.pop(ref.strip(), None)
    return f"Deleted: {_shown(cur)}"
# Cups_Y1106
