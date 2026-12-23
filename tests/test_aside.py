"""Messages while Lulu is busy, and the context on her questions.

  python -m tests.test_aside
"""
import threading
import time
from unittest import mock

from lulu import aside, answers, forms

WORKDAY = """<h3>Work Experience 1</h3>
<label for=t>Job Title</label><input id=t value="Robotics Intern">
<label for=c>Company</label><input id=c value="Kodacy">
<div data-automation-id="formField-startDate"><label>From*</label>
  <div><label for=m1>Month</label><input id=m1 aria-required=true><label for=y1>Year</label><input id=y1 aria-required=true></div></div>
<div data-automation-id="formField-endDate"><label>To*</label>
  <div><label for=m2>Month</label><input id=m2><label for=y2>Year</label><input id=y2></div></div>"""
BARE = """<h3>Work Experience 1</h3><label for=a>Month</label><input id=a><label for=b>Year</label><input id=b>
<label for=c>Month</label><input id=c><label for=d>Year</label><input id=d>"""


def test_ranges():
    from playwright.sync_api import sync_playwright
    with sync_playwright() as p:
        b = p.chromium.launch()
        page = b.new_page()
        for html in (WORKDAY, BARE):
            page.set_content(html)
            got = [(f["label"], f["range"]) for f in forms.read(page) if f["label"] in ("Month", "Year")]
            assert got == [("Month", "start"), ("Year", "start"), ("Month", "end"), ("Year", "end")], got
        page.set_content(WORKDAY)
        fs = forms.read(page)
        b.close()
    F = {"history": [{"title": "Robotics Intern", "company": "Kodacy", "place": "", "start": "Jun 2023", "end": "Aug 2023", "text": ""}],
         "education": []}
    month_from = next(f for f in fs if f["label"] == "Month" and f["range"] == "start")
    year_to = next(f for f in fs if f["label"] == "Year" and f["range"] == "end")
    with mock.patch.object(answers, "_entry", return_value=F["history"][0]):
        assert answers._repeated(month_from, F) not in (None, answers.SKIP), answers._repeated(month_from, F)
        assert "2023" in str(answers._repeated(year_to, F)), answers._repeated(year_to, F)
    print("ranges ok: Month/Year boxes know start or end (Workday ids, From/To labels, or order) and get the resume's dates")


def test_login_in_chat():
    assert aside.login_in("my email is alex@example.com and password is Sup3r$ecret") == ("alex@example.com", "Sup3r$ecret")
    assert aside.login_in("email alex@example.com password: hunter2hunter2") == ("alex@example.com", "hunter2hunter2")
    assert aside.login_in("send it to alex@example.com please") is None
    assert aside.login_in("the password field is empty") is None
    print("login ok: an email and password together are recognised; nothing else is")


def test_questions_while_busy():
    asks = aside.open_questions([{"type": "ask", "id": "a", "kind": "form", "question": "NVIDIA: 4 questions",
                                  "fields": [{"label": "Month", "context": "Work Experience 1 (Robotics Intern, Kodacy) · start date"}]},
                                 {"type": "ask", "id": "b", "kind": "confirm", "question": "old"}, {"type": "answered", "id": "b"}])
    assert [a["id"] for a in asks] == ["a"]
    seen = {}
    def fake_ask(task, prompt, **kw):
        seen.update(kw, prompt=prompt)
        return "It's the month you started at Kodacy."
    with mock.patch.object(aside.llm, "ask", side_effect=fake_ask):
        out = aside.reply("what does Month mean?", "Apply to NVIDIA", asks)
    assert out.startswith("It's the month") and seen["private"] is True and "tools" not in seen
    assert "start date" in seen["prompt"] and "Kodacy" in seen["prompt"]
    print("aside ok: a question about the card is answered from its context, locally, without tools")


def test_server_side_and_queue():
    from lulu import server
    events = []
    with mock.patch.object(server.chats, "save"), mock.patch.object(server.ui, "use_here"):
        c = server.Conversation(threading.Condition(), "x", [], [], time.time(), lambda c: None)
        c.emit = lambda e: events.append(e)
        c.busy = True
        c.side("then write to Luke")               # nothing waiting on the owner: queued
        assert c.queued == ["then write to Luke"] and events[-1]["type"] == "info"
        c.events = [{"type": "ask", "id": "q1", "kind": "form", "question": "2 questions", "fields": []}]
        with mock.patch.object(aside, "reply", return_value="That's your start month."), \
             mock.patch.object(server.store, "profile_text", return_value=""):
            c.side("what is Month?")
            for _ in range(50):
                if c.asides:
                    break
                time.sleep(0.05)
        assert c.asides == [{"q": "what is Month?", "a": "That's your start month."}]
        assert any(e.get("aside") and e["type"] == "assistant" for e in events)
    print("server ok: questions answered while she works, other messages queued for after")


def main():
    test_login_in_chat(); test_questions_while_busy(); test_server_side_and_queue(); test_ranges()
    print("ALL ASIDE TESTS PASSED")


if __name__ == "__main__":
    main()
# Cups_Y1106
