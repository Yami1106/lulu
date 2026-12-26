"""What went wrong on 2026-12-26, and the exam of forms she has never seen.

  python -m tests.test_surprise
"""
import threading
import time
from unittest import mock

from playwright.sync_api import sync_playwright

from lulu import answers, apply, crew, formgen, formgym, forms, leads, server, sitegen, surprise, ui


def words():
    known = {" ".join(w.lower().split()) for ws in formgen.WORDS.values() for w in ws}
    assert set(surprise.HELD) == set(formgen.WORDS), "every kind of question is in the exam"
    assert not [w for ws in surprise.HELD.values() for w in ws if w.lower() in known], "the exam's wordings are never practised"
    seen = {}
    with mock.patch.object(formgym, "learn_crew", lambda data, test, log: seen.update(rows=data) or {}), mock.patch("lulu.fieldnet.train", side_effect=lambda d: seen.update(net=d) or (_ for _ in ()).throw(StopIteration)):
        try:
            formgym.learn([{"field": {"label": w, "kind": "text"}, "key": k, "role": "fact"} for k, w in (("city", surprise.HELD["city"][0]), ("city", "Town / city"))], [], log=lambda *_: None)
        except (StopIteration, RuntimeError):
            pass
    said = {f["label"] for f, _ in seen["net"]}
    assert "Town / city" in said and surprise.HELD["city"][0] not in said, "a wording of the exam is dropped from the lessons"
    a = surprise.Form(3)
    assert a.page() == surprise.Form(3).page() and not any(t["required"] and t["key"] == "marketing" for s in range(200) for t in formgen.Form(s).truth)


def street():
    F = {"zip": "01101", "city": "Springfield", "state": "Massachusetts"}
    pick = answers.own_street(F)
    far = ["12 ELM ST, ASHTON, IDAHO", "12 Elm St, Springfield, IL 62701", "12 Elm Street Extension, Springfield, MA 01101", "112 Elm St, Springfield, MA 01101"]
    assert pick("12 Elm St", far) is None, "the same street somewhere else is not their address"
    assert pick("12 Elm St", far + ["12 ELM ST, SPRINGFIELD, MASSACHUSETTS"]) == 4 and pick("12 Elm St", ["12 Elm St, Springfield, MA, 01101, USA"]) == 0 and pick("12 Elm St", ["12 Elm St"]) == 0
    k = lambda s: answers.key_of({"label": s, "kind": "text"})
    assert k("You are a citizen of which country?") == "citizenship" and k("Country") == "country" and k("Which country do you live in now?") != "citizenship" and k("Country where you were born") not in ("country", "citizenship")
    assert crew.misfit({"kind": "text", "label": "When will you graduate?"}, "M.S. in Robotics") and not crew.misfit({"kind": "text", "label": "When can you start?"}, "Immediately") \
        and not crew.misfit({"kind": "text", "label": "When will you graduate?"}, "May 2027")


def page():
    """An answer is never the way on, a "#" link is a button, a choice shown as a chip counts, a covered list still opens."""
    html = """<form><fieldset><legend>Gender</legend><button type=button class=pill>Male</button><button type=button class=pill>Female</button><button type=button class=pill>Decline to self-identify</button></fieldset>
      <p>x</p><a href="#">Submit</a></form>"""
    with sync_playwright() as p:
        b = p.chromium.launch()
        pg = b.new_page()
        pg.set_content(html)
        app = apply.Application.__new__(apply.Application)
        app.page, app.filled = pg, {"a": 1}
        with mock.patch("lulu.doors.meaning", side_effect=lambda x: x["does"] or "next"):
            n = app.next_button(forms.read(pg))
        assert n and n["text"] == "Submit", n
        pg.set_content(surprise.Form(1).page())
        pg.set_content("""<div style="position:relative"><label id=l>State</label><button type=button id=s aria-haspopup=listbox aria-labelledby=l onclick="m.hidden=false">Select One</button>
          <div style="position:absolute;inset:0;opacity:0"></div><ul id=m role=listbox hidden><li role=option onclick="s.textContent=this.textContent;m.hidden=true">Maine</li></ul></div>""")
        f = next(x for x in forms.read(pg) if x["label"] == "State")
        assert forms.fill(pg, f, "Maine", answers.choose) == "" and pg.inner_text("#s") == "Maine"
        b.close()


def waiting():
    """In a list one unanswered question doesn't hold up the rest; it comes back at the end and waits as long as it takes."""
    c = server.Conversation.__new__(server.Conversation)
    c.stop, c.pending, c.events, c.cond, c.busy = threading.Event(), {}, [], threading.Condition(), True
    ui.use_here(c)
    links = [{"url": f"https://x.test/{i}", "role": f"Job {i}", "company": "Acme", "location": ""} for i in range(3)]
    runs = []

    def run(url, prepare, title, company):
        runs.append(title)
        if title == "Job 0":
            got = ui.form("q", [{"id": "a", "label": "Salary", "kind": "text"}])
            return "Submitted: Acme" if got else "Stopped before finishing: 1 question needs your answer: Salary"
        return "Submitted: Acme"

    def owner():                                             # says yes to the list, misses the first question, answers when she comes back
        done = set()
        while len(done) < 3:
            for q, s in list(c.pending.items()):
                if q not in done:
                    done.add(q)
                    if s["kind"] == "yesno" or len(done) == 3:
                        time.sleep(1.5 if len(done) == 3 else 0)
                        c.answer(q, "yes" if s["kind"] == "yesno" else {"a": "35"})
            time.sleep(.05)
    threading.Thread(target=owner, daemon=True).start()
    try:
        with mock.patch.object(leads, "today", return_value={"links": links}), mock.patch.object(leads, "_finished"), mock.patch.object(leads, "WAIT_FIRST", 1), mock.patch.object(leads, "WAIT_THEN", 1), \
             mock.patch.object(apply, "run", side_effect=run):
            out = leads.apply("all links")
    finally:
        ui.use_here(None)
    assert runs == ["Job 0", "Job 1", "Job 2", "Job 0"] and out.startswith("3 of 3 submitted"), (runs, out)
    assert not getattr(c, "patience", None)


def title():
    with mock.patch("lulu.llm.ask_json", return_value=apply.Plan(company="A", role="Robotics Software Engineer", kind="Full-time", fit_summary="x", concerns=[], cover_letter="x", should_apply=True)), \
         mock.patch.object(apply, "_resume_text", return_value=""), mock.patch.object(apply, "_read", return_value=""), mock.patch.object(apply, "find", return_value=None), mock.patch.object(apply.store, "profile_text", return_value=""), \
         mock.patch.object(apply.store, "profile", return_value={"documents": {"cover_letter_template": ""}}), mock.patch.object(apply.store, "notes_public", return_value=""), mock.patch.object(apply.store, "load", return_value={}):
        p = apply.make_plan("text", "u", "C++ Robotics Algorithm Developer Intern")
    assert (p.role, p.kind) == ("C++ Robotics Algorithm Developer Intern", "Internship")


def code():
    """A code by email: she gives the owner time to find it, and takes it from the chat."""
    from lulu import aside
    assert aside.code_in("You verification code for ADP is 123456") == aside.code_in("123456") == "123456" and not aside.code_in("I graduated in 2027") and not aside.code_in("is the code 1234?") and not aside.code_in("codes 1234 and 5678")
    c = server.Conversation.__new__(server.Conversation)
    c.stop, c.pending, c.events, c.cond, c.busy, c.save = threading.Event(), {}, [], threading.Condition(), True, lambda: None
    c.emit = c.events.append
    c.patience = {"first": 4, "then": .2, "missed": 1, "away": True}
    box = {"kind": "form", "question": "Valley: 1 question for you", "fields": [{"id": "q0", "label": "Passcode", "required": True}]}
    threading.Timer(1.5, lambda: c.side("the code for ADP is 123456")).start()
    assert c.ask(box) == {"q0": "123456"} and not c.patience["away"]
    c.patience["away"], t = True, time.time()
    assert c.ask({**box, "fields": [{"id": "q0", "label": "Salary", "required": True}]}) == "no" and time.time() - t < 3


def twice():
    """A job already applied to is not applied to again because its link has something on the end."""
    rows = [{"Link": "https://jobs.ashbyhq.com/acme/12-ab", "Status": "Submitted 2026-11-25", "Notes": ""}, {"Link": "https://jobs.ashbyhq.com/acme/34-cd", "Status": "To apply", "Notes": ""}]
    with mock.patch.object(apply.store, "tracker_rows", return_value=rows):
        assert apply.run("https://jobs.ashbyhq.com/acme/12-ab/application?embed=true", prepare=True, title="Intern", company="Acme") == "Skipped Acme - Intern: you already applied to it on 2026-11-25"
        assert not apply.applied_on("https://jobs.ashbyhq.com/acme/34-cd/application?embed=true")


def receipt():
    """Thanks written on the empty form is no receipt; only words that appear after Submit are."""
    with sync_playwright() as p:
        b = p.chromium.launch()
        app = apply.Application.__new__(apply.Application)
        app.page = b.new_page()
        app.page.set_content("<p>Thanks for your interest in applying to this role!</p><p id=x></p><button>Submit</button>")
        was = app.receipts()
        assert was and not app.receipts() - was
        app.page.evaluate("x.textContent = 'Your application was successfully submitted.'")
        assert app.receipts() - was
        b.close()


def posting():
    """She waits for the job itself, not the chat box and footer that come first; open "until filled" is open."""
    assert not apply.CLOSED.search("We review resumes until the position is filled.") and apply.CLOSED.search("This position has been filled.") and apply.CLOSED.search("Sorry, the position is closed")
    assert apply.posting_url("https://jobs.lever.co/acme/12-ab/apply?x=1") == "https://jobs.lever.co/acme/12-ab?x=1" and apply.posting_url("https://jobs.ashbyhq.com/acme/12-ab/application") == "https://jobs.ashbyhq.com/acme/12-ab"
    assert apply.posting_url("https://apply.workable.com/acme/j/AB12/apply") == "https://apply.workable.com/acme/j/AB12/"
    with sync_playwright() as p:
        b = p.chromium.launch()
        app = apply.Application.__new__(apply.Application)
        app.page, app.title = b.new_page(), "Perception Intern - Mapping"
        app.page.set_content(sitegen.Site(1, "oracle").job_page)
        assert "Acme builds robots" in app.read_posting()
        app.page.set_content("<p>Privacy policy</p><input role=combobox aria-label='Ask me something'>")
        try:
            app.read_posting(2)
            raise AssertionError("made do without the job description")
        except apply.Stop:
            pass
        b.close()


PICKY = """<label for=c>Where are you based? *</label><div><input id=c required><div id=d></div></div><script>
let ok = ''; c.oninput = () => { ok = ''; d.innerHTML = ''; setTimeout(() => { d.innerHTML = '';
  for (const t of ['Boston, NY, USA', 'Boston, MA, USA'].filter(t => c.value && t.startsWith(c.value))) {
    const o = document.createElement('div'); o.textContent = t; o.onmousedown = () => { ok = c.value = t; }; d.append(o); } }, 500) };
c.onblur = () => { if (!ok) c.value = ''; };</script>"""


def picky():
    """A plain box that wipes what isn't picked from the suggestions under it (Lever's location)."""
    from lulu import answers, forms
    with sync_playwright() as p:
        b = p.chromium.launch()
        page = b.new_page()
        page.set_content(PICKY)
        for v, want in (("Boston, Massachusetts, United States", "Boston, MA, USA"), ("Boston, Texas, United States", "")):
            bad = forms.fill(page, forms.read(page)[0], v, answers.choose)
            assert page.locator("#c").input_value() == want and bool(bad) == (not want), (v, bad)
        b.close()


def definitions():
    """A question with its options defined in between (Ashby) is asked by its title; a declaration in that place is kept."""
    from lulu import forms
    form = lambda title, text, opts: f"<fieldset><label for=zz>{title}</label><div><p>{text}</p></div>" + "".join(f"<div><input type=radio name=r id=o{i}><label for=o{i}>{o}</label></div>" for i, o in enumerate(opts)) + "</fieldset>"
    with sync_playwright() as p:
        b = p.chromium.launch()
        page = b.new_page()
        page.set_content(form("Race", "Asian (not X) - a person from Asia. White (not X) - a person from Europe.", ["Asian (not X)", "White (not X)"]))
        assert forms.read(page)[0]["label"] == "Race"
        page.set_content("<div><div>Are you a national of North Korea?</div><div><label><input type=radio name=n>Yes</label><label><input type=radio name=n>No</label></div></div>")
        assert forms.read(page)[0]["label"] == "Are you a national of North Korea?", forms.read(page)[0]["label"]
        page.set_content(form("Acknowledgement", "I certify that everything here is true.", ["Yes", "No"]))
        assert "I certify" in forms.read(page)[0]["label"]
        b.close()


def menu():
    """The site menu's "Apply Now" opens a job search; this job's own button is the one to press."""
    from lulu import forms
    with sync_playwright() as p:
        b = p.chromium.launch()
        app = apply.Application.__new__(apply.Application)
        app.page, app.filled = b.new_page(), {}
        app.page.set_content("<a href='https://x.example/search/?q='>Apply Now</a><h1>AI Intern</h1><a href='https://x.example/talentcommunity/apply/12/?locale=en_US'>Apply now »</a>")
        assert "/apply/12/" in app.next_button([])["href"]
        # Sephora: "Apply now" opens a menu with the real "Apply Now" in it; pressing the first again only closes it
        app.page.set_content("<div id=g><button data-toggle=dropdown aria-haspopup=true onclick=\"g.className=g.className?'':'open';m.hidden=!m.hidden\">Apply now</button><div id=m hidden><a href='#in'>Apply Now</a></div></div>")
        forms.press(app.page, app.next_button([]))
        assert app.next_button([])["href"].endswith("#in")
        b.close()


def oracle():
    for seed in (1, 13):                                     # both failed on 2026-12-26's code
        s = sitegen.Site(seed, "oracle")
        got, err = formgym.apply_site(s)
        bad = [(w, h) for w, ok, h in s.check(got or {}) if not ok]
        assert got and not bad, (seed, err, bad)


if __name__ == "__main__":
    for t in (words, street, page, posting, picky, definitions, menu, code, receipt, twice, waiting, title, oracle):
        t()
        print("ok", t.__name__)
    print("surprise: ok")
# Cups_Y1106
