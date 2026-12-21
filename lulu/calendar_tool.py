"""Turn what you type into calendar events for Google Calendar and Outlook.

Lulu only adds events you described yourself. It shows them first; on "yes" it writes an
.ics file and opens pre-filled "new event" pages in Google Calendar and Outlook, where
you press Save. No calendar passwords or OAuth apps needed.
"""
from __future__ import annotations

import datetime as dt
import urllib.parse
import uuid
import webbrowser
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


def add(text: str, targets=("google", "outlook")) -> str:
    events = parse(text)
    if not events:
        ui.say("Lulu couldn't find an event in that text.")
        return "No events found."
    listing = "\n".join(f"- {e.title}: {_nice(e.start, e.end)}"
                        f"{' @ ' + e.location if e.location else ''}"
                        f"{' - ' + e.notes if e.notes else ''}" for e in events)
    if not ui.confirm("Add these to Google Calendar and Outlook?", detail=listing,
                      yes="Add them", no="Don't add"):
        return "Nothing added (you declined)."
    path = write_ics(events)
    for e in events:
        if "google" in targets:
            webbrowser.open(google_link(e))
        if "outlook" in targets:
            webbrowser.open(outlook_link(e))
    ui.say(f"Opened pre-filled events in your browser: press **Save** in each tab. "
           f"Also saved {path.name} (double-click it to import into Outlook desktop).")
    return f"Opened {len(events)} event(s) for saving in Google Calendar and Outlook."
# Cups_Y1106
