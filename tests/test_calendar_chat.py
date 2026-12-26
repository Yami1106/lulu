"""Adding an event from the chat, start to finish (the owner's chat of 2026-12-25, where "Saturday December 26th 8am" was refused as "08:00").
A pretend calendar and a scripted model: nothing real is read or written.

  python -m tests.test_calendar_chat            python -m tests.test_calendar_chat live      the same chat with this machine's own model
"""
import datetime as dt
import sys
from unittest import mock

from lulu import calendar_tool as C, chat, llm, ollama, router, ui

ASK = "Can you add an event to the calander for Saturday December 26th 8am"


class Cal:
    def __init__(self): self.made = []
    def events(self, *a): return []
    def create(self, *a): self.made.append(a)


class Now(dt.datetime):
    @classmethod
    def now(cls, tz=None): return cls(2026, 12, 25, 22, 40, tzinfo=tz)       # a Friday night


class Said(chat.Hooks):
    def __init__(self): self.out, self.ran = [], []
    def text(self, t): self.out.append(t)
    def tool_end(self, tid, ok, out): self.ran.append((ok, out))


def read(**k):
    return C.Events(events=[C.Read(**{"title": "", "date": "", "start_time": "", "end_date": "", "end_time": "", "location": "", "notes": "", **k})])


def test_parse():
    def one(text, **k):
        with mock.patch.object(llm, "ask_json", return_value=read(**k)), mock.patch.object(C.dt, "datetime", Now):
            e, = C.parse(text)
        return e.title, e.start, e.end
    assert one(ASK, title="Add event to calendar for Saturday December 26th 8am", date="2026-12-26", start_time="08:00") == ("", "2026-12-26T08:00", "2026-12-26T09:00")
    assert one("x", title="Gym", start_time="2026-12-26T08:00:00") == ("Gym", "2026-12-26T08:00", "2026-12-26T09:00")
    assert one("dentist at 3:30pm for 45 minutes", title="dentist", date="2026-12-26", start_time="3:30 PM")[2] == "2026-12-26T16:15"
    assert one("team meeting next Tuesday 2-4pm", title="team meeting", date="2027-01-05", start_time="14:00")[1:] == ("2026-12-29T14:00", "2026-12-29T16:00")
    assert one("standup friday 9-10:30am", title="standup", date="2026-12-25", start_time="09:00")[1:] == ("2027-01-01T09:00", "2027-01-01T10:30")   # today's 9 has passed
    assert one("flight", title="flight", date="2026-12-30", start_time="23:00", end_date="2026-12-31", end_time="06:00")[2] == "2026-12-31T06:00"
    assert one("gym on the 28th", title="gym", date="2026-12-28")[1:] == ("2026-12-28", "")          # no time said: asked, never made up
    for bad in ("25:00", "soon", "8:75"):
        assert one("x", title="x", date="2026-02-31", start_time=bad)[1:] == ("", ""), bad


def lulu(answers):
    """A chat with a scripted model; [] means it must not be asked."""
    it = iter(answers)
    call = lambda *a, **k: ollama.Response([ollama.Block(**b) for b in next(it)], "end_turn", "small", {"input_tokens": 1, "output_tokens": 1})
    return chat.Lulu(), mock.patch.object(llm, "_create", call)


def test_chat():
    use = {"type": "tool_use", "id": "t1", "name": "add_calendar_events", "input": {"text": "2026-12-26T08:00:00"}}
    cal, cards = Cal(), []
    form = lambda q, fields, **k: cards.append([f["label"] for f in fields]) or {f["id"]: "Dentist" for f in fields}
    with mock.patch.object(C, "_calendar", lambda: (cal, "Google Calendar")), mock.patch.object(ui, "form", form), mock.patch.object(ui, "confirm", lambda *a, **k: cards.append(k["detail"]) or True):
        c, model = lulu([[use]])
        h, words = Said(), []
        with model, mock.patch.object(llm, "ask_json", lambda t, p, m, **k: words.append(p) or read(date="2026-12-26", start_time="08:00")):
            c.turn(ASK, h)
        assert cal.made == [("Dentist", "2026-12-26T08:00", "2026-12-26T09:00", "", "")] and cards == [["What is it called?"], "- Dentist: Sat Dec 26, 8:00 AM - 9:00 AM"], (cal.made, cards)
        assert ASK in words[0] and h.out == ["Added to your Google Calendar:\n- Dentist: Sat Dec 26, 8:00 AM - 9:00 AM"], h.out      # her words are what happened

        c, model = lulu([[use]])                                   # something breaks: said plainly, the owner's date isn't blamed
        h = Said()
        with model, mock.patch.object(llm, "ask_json", side_effect=OSError("model away")):
            c.turn(ASK, h)
        assert "Nothing was added" in h.out[0] and len(cal.made) == 1

        c, model = lulu([[{"type": "text", "text": "**Event added:** Saturday, December 26th, 2026, at 8:00 AM."}]])               # said, not done
        h = Said()
        with model:
            c.turn(ASK, h)
        assert h.out[0].startswith("I haven't changed your calendar") and "Event added" not in str(c.messages)
        with mock.patch.object(ui, "form", lambda *a, **k: None), mock.patch.object(C, "parse", lambda t: [C.Event(title="", start="", end="", location="", notes="")]):
            assert C.add("x").startswith("Nothing added") and len(cal.made) == 1


def test_small_model():
    typed = '{"name": "add_calendar_events", "arguments": {"text": "2026-12-26T08:00:00"}}\n</tool_call>'
    assert ollama._written_call(typed, {"add_calendar_events"}) == ("add_calendar_events", {"text": "2026-12-26T08:00:00"})
    assert not ollama._written_call(typed, {"calendar_events"}) and not ollama._written_call("Like this: " + typed, {"add_calendar_events"}) and not ollama._written_call("{oops}", {"x"})
    for t in ("**Event added:** Saturday at 8 AM.", "I've added it to your calendar.", "Your meeting has been scheduled."):
        assert router.says_calendar_done(t), t
    for t in ("Would you like the event added?", "Nothing was added to your calendar.", "I can add events to your calendar.", "You have two meetings tomorrow."):
        assert not router.says_calendar_done(t), t
    c = chat.Lulu()
    c.typed = [ASK, "Yes", "Yes correct"]
    assert "add_calendar_events" in router.needs("Yes correct", c._before())[0]


def live():
    """The owner's chat again, with the real small model and a pretend calendar."""
    cal = Cal()
    with mock.patch.object(C, "_calendar", lambda: (cal, "Google Calendar")), mock.patch.object(ui, "confirm", lambda *a, **k: print("  card:", k["detail"]) or True), \
         mock.patch.object(ui, "form", lambda q, f, **k: print("  asks:", [x["label"] for x in f]) or {x["id"]: "Test" for x in f}):
        for said in ([ASK], ["Add dentist to my calendar on Monday 3-4pm"], ["hi", "put lunch with Sam on my calendar for Jan 3 at 1pm"]):
            c = chat.Lulu()
            for s in said:
                h = Said(); c.turn(s, h); print(s, "->", h.out)
    print(cal.made)


if __name__ == "__main__":
    if "live" in sys.argv:
        live(); sys.exit()
    test_parse(); test_chat(); test_small_model()
    print("calendar chat ok: day and time complete, a missing name is asked for, typed-out calls run, and she only says added when it was")
# Cups_Y1106
