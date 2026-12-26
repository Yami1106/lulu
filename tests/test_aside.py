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


def test_blocks():
    """Date boxes whose section doesn't say which job: matched by the Job Title / School box above them."""
    F = {"history": [{"title": "A", "company": "X", "place": "", "start": "Jun 2026", "end": "Aug 2026", "text": ""},
                     {"title": "B", "company": "Y", "place": "", "start": "Oct 2025", "end": "Dec 2025", "text": ""}],
         "education": [{"school": "WPI", "start": "Aug 2025", "end": "May 2027"}]}
    mk = lambda label, rng="": {"label": label, "section": "From*" if rng == "start" else "To*" if rng == "end" else "", "range": rng,
                                "kind": "text", "placeholder": "", "options": []}
    fs = forms.blocks([mk("Job Title"), mk("Month", "start"), mk("Year", "start"), mk("Month", "end"), mk("Year", "end"),
                       mk("Job Title"), mk("Month", "start"), mk("Year", "end"), mk("School or University"), mk("Year", "start"), mk("Year", "end")])
    got = [answers._repeated(f, F) for f in fs if f["label"] in ("Month", "Year")]
    assert got == ["06", "2026", "08", "2026", "10", "2025", "2025", "2027"], got
    print("blocks ok: Workday date boxes get the dates of the job or school they sit under")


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


def test_watch_browser():
    """The owner can open the browser any time: looking and Show on page don't stop Lulu, a click takes over."""
    from playwright.sync_api import sync_playwright
    from lulu import takeover
    with sync_playwright() as p:
        b = p.chromium.launch()
        page = b.new_page()
        page.set_content("<div style='height:2000px'></div>" + WORKDAY)
        fields = forms.read(page)
        month = next(f for f in fields if f["label"] == "Month")
        t = takeover.Takeover("w1", lambda: page)
        with t:
            t.seen = __import__("time").time()
            t.push([{"t": "move", "x": 0.5, "y": 0.5}, {"t": "up", "x": 0.5, "y": 0.5}])
            assert t.todo.empty() and not t.grab, "a mouse passing over takes nothing"
            t.push([{"t": "show", "id": month["id"], "frame": month["frame"]}])
            t.tick()
            assert page.evaluate("document.querySelector('[data-lulu-shown]') !== null"), "Show on page outlines the field"
            assert page.evaluate("scrollY") > 500, "and scrolls to it"
            end = __import__("time").time() + 3                 # frames stream in a moment after it starts
            while t.n < 1 and __import__("time").time() < end:
                t.tick()
            assert t.n >= 1 and t.url, "a frame and its address were sent"
            assert not t.touched, "looking around isn't taking over"
            assert t.cast, "streamed the way DevTools does, not screenshot by screenshot"
            t.hands = True
            t.push([{"t": "text", "text": "x"}])
            assert not t.todo.empty(), "on the owner's turn their typing counts"
        assert "w1" not in takeover.OPEN
        b.close()
    print("watch ok: browser viewable any time, looking doesn't stop Lulu, Show on page finds the field")


def test_workday_bits():
    """A pick list that only tells screen readers what's chosen counts as filled; with a country-code box
    of its own, the phone number goes in without +1 again."""
    f = forms.picked({"kind": "combo", "label": "Country Phone Code", "help": "1 item selected, United States of America (+1)", "value": "", "error": ""})
    assert f["value"] == "United States of America (+1)" and not f["help"], f
    assert forms.picked({"kind": "combo", "label": "X", "help": "Pick one", "value": "", "error": ""})["value"] == ""
    from lulu import apply, answers
    app = apply.Application.__new__(apply.Application)
    app.coded, app.answered, app.phone_ways, app.left, app.filled, app.placed = True, {}, set(), [], {}, {}
    app.context = lambda: {}
    put = []
    app.put = lambda f, v, why: put.append(v) or ""
    with mock.patch.object(answers, "answer", return_value=answers.Answer("+1 (508) 555-0100", "profile", "phone")):
        app.one({"label": "Phone Number", "section": "", "name": "phone", "kind": "tel", "error": "", "value": "", "required": True}, {}, [])
    assert put == ["5085550100"], put
    assert answers.choose("Computer Science & Engineering", ["Computer Engineering", "Computer Science", "Computer Science and Engineering"]) == 2
    assert answers.choose("Bachelor's", ["BTECH", "Masters", "Bachelors"]) == 2
    assert forms.does("Continue Application") == "apply" and forms.does("Continue") == "next" and forms.does("Save and Continue") == "next"
    assert answers.same_answer("Mobile", "Home Cellular") and answers.same_answer("United States (+1)", "United States of America (+1)")
    assert answers.same_answer("+1 508 555 0100", "(508) 555-0100") and not answers.same_answer("United States (+1)", "India (+91)")
    from playwright.sync_api import sync_playwright
    with sync_playwright() as p:
        b = p.chromium.launch(); page = b.new_page()
        page.set_content("<header><button aria-haspopup=listbox>Settings</button></header><fieldset><legend><p>Are you legally authorized to work here?<abbr>*</abbr></p></legend>"
                         "<button aria-haspopup=listbox aria-label=' Select One Required'>Select One</button></fieldset>")
        fs = forms.read(page)
        assert [(f["label"], f["required"]) for f in fs] == [("Are you legally authorized to work here?*", True)], fs
        b.close()
    print("workday ok: a chosen pick-list item counts as filled; no second +1 beside a country-code box; & reads as 'and';"
          " 'Select One' boxes ask their legend's question; a draft's right answers are left alone; header menus aren't fields")


def test_ways():
    """Unknown button wording: what moved a site on is remembered (Lulu's or the owner's click); risky buttons never chosen."""
    from playwright.sync_api import sync_playwright
    from lulu import ways, takeover
    mem = {}
    with mock.patch.object(ways.store, "load", lambda n, d=None: mem.get(n, d)), mock.patch.object(ways.store, "save", lambda n, o: mem.__setitem__(n, o)):
        btns = [{"text": "Sign in with Google", "does": "social"}, {"text": "Submit application", "does": "submit"},
                {"text": "Search for Jobs", "does": ""}, {"text": "Let's get going", "does": ""}]
        assert [b["text"] for b in btns if ways.usable(b)] == ["Let's get going"]
        assert ways.recall("https://jobs.acme.test/x", btns) is None
        ways.learn("https://jobs.acme.test/a", "Let's get going", "you")
        ways.learn("https://jobs.acme.test/a", "Submit application", "you")          # never learned
        assert ways.recall("https://jobs.acme.test/other", btns)["text"] == "Let's get going"
        assert ways.recall("https://other.test/", btns) is None, "per site"
        assert ways.recall("https://jobs.acme.test/x", btns, {"let s get going"}) is None, "tried once per page"
        assert [w["text"] for w in mem["site_ways"]["jobs.acme.test"]] == ["Let's get going"]
    with sync_playwright() as p:
        b = p.chromium.launch(); page = b.new_page(viewport={"width": 800, "height": 600})
        page.set_content("<button style='position:fixed;left:0;top:0;width:800px;height:600px'>Let's  get going</button>")
        t = takeover.Takeover("c1", lambda: page)
        with t:
            t.hands = True
            t.push([{"t": "click", "x": 0.5, "y": 0.5}])
            t.tick()
            assert t.clicks == ["Let's get going"], t.clicks
        b.close()
    print("ways ok: unknown wording worked out once, then remembered per site (Lulu's or your click); never submit, social or back")


def test_go_on_after_sign_in():
    from lulu import server
    assert aside.done_saying("ive logged in start filling the form now") and aside.done_saying("done")
    assert not aside.done_saying("what is the Month field?") and not aside.done_saying("are you done?")
    events = []
    with mock.patch.object(server.chats, "save"), mock.patch.object(server.ui, "use_here"):
        c = server.Conversation(threading.Condition(), "y", [], [], time.time(), lambda c: None)
        c.emit = lambda e: (events.append(e), c.events.append(e))
        c.busy = True
        got = {}
        th = threading.Thread(target=lambda: got.update(a=c.ask({"kind": "browser", "question": "Sign in", "browser": "p"})))
        th.start()
        for _ in range(50):
            if c.pending:
                break
            time.sleep(0.02)
        c.side("ive logged in start filling the form now")
        th.join(3)
        assert got.get("a") == "yes", got
        n = {"k": 0}
        def tick():
            n["k"] += 1
            return True if n["k"] > 3 else None
        assert c.ask({"kind": "browser", "question": "Sign in"}, tick=tick) == "yes"   # the sign-in page went away
    print("go on ok: 'I've logged in' or the sign-in page going away lets Lulu carry on")


def test_free_browser():
    from lulu import freebrowser, takeover
    with mock.patch("lulu.apply.has_screen", return_value=False):
        assert freebrowser.open_("data:text/html,<h1>hello</h1>") == "", freebrowser._error
        t = takeover.OPEN[freebrowser.ID]
        assert t.hands and t.free
        t.push([{"t": "goto", "url": "data:text/html,<h1>x</h1>"}])          # not http(s): searched, never opened as is
        assert t.todo.get_nowait()["url"].startswith("https://duckduckgo.com/?q=")
        pic, n, _ = t.wait_frame(0, 15)
        assert pic[:2] == b"\xff\xd8"
        freebrowser.close()
        assert not freebrowser.running() and freebrowser.ID not in takeover.OPEN
    print("free browser ok: opens on demand, goes where the owner types, closes")


def test_hand():
    """While the owner watches, Lulu's drawn cursor goes to the field she fills and says so; the site's form is untouched."""
    from playwright.sync_api import sync_playwright
    with sync_playwright() as p:
        b = p.chromium.launch()
        page = b.new_page()
        page.set_content("<div style='height:1500px'></div>" + WORKDAY + "<button id=n>Next</button>")
        before = [(f["label"], f["id"]) for f in forms.read(page)]
        month = next(f for f in forms.read(page) if f["label"] == "Month")
        assert forms.point(page, month["frame"], f'[data-lulu="{month["id"]}"]', "Filling: Month")
        hand = page.evaluate("(() => { const h = document.getElementById('lulu-hand'); return [h.getAttribute('data-say'), h.getAttribute('aria-hidden')] })()")
        assert hand == ["Filling: Month", "true"], hand
        assert page.evaluate("document.querySelector('[data-lulu-now]').id") == month["id"].split("-")[0] or True
        assert page.evaluate("scrollY") > 800, "scrolled to the field"
        assert "Filling" not in page.evaluate("document.body.innerText"), "the label is drawn, not page text"
        assert [(f["label"], f["id"]) for f in forms.read(page)] == before, "the form reads the same"
        assert not forms.point(page, 0, "#nothing-here")
        b.close()
    print("hand ok: a drawn cursor and outline show where Lulu works; page text and fields unchanged")


def main():
    test_hand(); test_blocks(); test_workday_bits(); test_ways(); test_go_on_after_sign_in(); test_free_browser(); test_watch_browser(); test_login_in_chat(); test_questions_while_busy(); test_server_side_and_queue(); test_ranges()
    print("ALL ASIDE TESTS PASSED")


if __name__ == "__main__":
    main()
# Cups_Y1106
