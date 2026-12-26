"""The four things the owner allowed once for all on 2026-12-26, and how far each one goes. Made-up people only.

    python -m tests.test_permissions
"""
from types import SimpleNamespace as N
from unittest import mock

from playwright.sync_api import sync_playwright

from lulu import accounts, answers as A, apply, forms

F = {"export_person": "No", "homes": ["freedonia", "united states", "freedonia"], "education": [], "history": []}


def q(label, options=("Yes", "No"), kind="radio"):
    return {"label": label, "options": list(options), "kind": kind}


def citizenship():
    """Facts are answered; anything to sign, any licence, any unknown country or missing fact is the owner's."""
    no = ["Are you a national, citizen, or permanent resident of Cuba, Iran, North Korea, Sudan, Syria, or Crimea (region of Ukraine)?", "Are you a citizen of Cuba, Iran or Syria?",
          "Are you one of the following: U.S. Citizen or National. U.S. Lawful Permanent Resident. Person granted Refugee status. Person granted Asylum in the United States"]
    assert all(A._status(q(x), F) == "No" for x in no), [A._status(q(x), F) for x in no]
    for x in ["Would you require an export license?", "Are you a citizen of Atlantis or Cuba?", "I certify that I am not a citizen of Cuba", "Are you not a citizen of Cuba?", "Have you ever been a citizen of Iran?",
              "Are you a citizen of a country other than Cuba?", "Are you a U.S. citizen or permanent resident?", "Do you agree that you are not a resident of Iran?", "Are you a dual citizen of Iran and another country?"]:
        assert A._status(q(x), F) == "", x
    assert A._status(q(no[1]), {**F, "homes": ["freedonia", "", "freedonia"]}) == "" == A._status(q(no[1]), {**F, "homes": ["freedonia", "syria", "freedonia"]})
    assert A._status(q(no[1]), {**F, "homes": ["cuba", "united states", "cuba"]}) == "Yes" and A._status(q(no[2]), {**F, "export_person": "Yes"}) == ""
    assert A._status(q(no[1], (), "text"), F) == ""


def told():
    """Only the very same question, only an answer the form offers, and never an agreement or a signature."""
    T = {**F, "told": [{"questions": ["Are you willing to work onsite?"], "answer": True}, {"questions": ["Areas you know"], "answer": ["Mapping", "Control"]}, {"questions": ["I agree to the terms"], "answer": "Yes"}]}
    assert A._told(q("Are you willing to work on-site? *"), T, "onsite") is None and A._told(q("Are you willing to work onsite? *"), T, "onsite") == "Yes"
    assert A._told(q("Are you willing to work onsite?", ("5 days", "3 days")), T, "onsite") is None and A._told(q("Are you willing to work onsite 5 days a week?"), T, "onsite") is None
    assert A._told(q("Areas you know", ("Mapping", "Planning", "Control"), "checks"), T, "") == ["Mapping", "Control"] and A._told(q("Areas you know", ("Mapping",), "checks"), T, "") is None
    assert A._told(q("I agree to the terms"), T, "consent") is None
    kind, box = {**F, "told": [{"questions": ["What kind of permit?"], "answer": {"internship": "CPT", "full_time": "OPT"}}]}, q("What kind of permit?", ("CPT", "OPT", "Other"))
    assert [A._told(box, kind, "", r) for r in ("Robotics Intern Internship", "Robot Engineer Full-time", "PhD position", "")] == ["CPT", "OPT", None, None]


def major():
    """A list without the owner's subject: their own stand-ins, in their order, for that degree only."""
    ms, bs = {"major": "Robot Making", "major_also": ["Mechatronics", "Computer Science"]}, {"major": "Physics"}
    assert A._major(ms, ["Robot Making", "Mechatronics"]) == "Robot Making" and A._major(ms, ["Computer Science", "Mechatronics"]) == "Mechatronics"
    assert A._major(ms, ["Computer Science", "History"]) == "Computer Science" and A._major(ms, ["History"]) == "Robot Making" == A._major(ms, [])
    assert A._major(bs, ["Mechatronics"]) == "Physics"


def digits():
    from lulu import aside
    six = {"fields": [{"id": f"q{n}", "label": f"Enter verification code digit {n} of six", "required": True} for n in range(1, 7)]}
    assert aside.wants_code(six) and aside.code_answers(six, "123456") == {f"q{n}": str(n) for n in range(1, 7)} and aside.code_answers(six, "1234") == {}
    one = {"fields": [{"id": "a", "label": "Passcode", "required": True}]}
    assert aside.code_answers(one, "98765") == {"a": "98765"}
    assert not aside.wants_code({"fields": [*six["fields"], {"id": "z", "label": "First name", "required": True}]})


def blocks():
    """One school box is already there, under a heading that doesn't say Education: with two degrees she adds one, not two."""
    with sync_playwright() as p:
        b = p.chromium.launch()
        app = apply.Application.__new__(apply.Application)
        app.page, app.added = b.new_page(), {}
        app.page.set_content("<h2>Ready to Apply?</h2><div id=e><input placeholder=\"Start typing your school's name\"></div><button onclick=\"e.insertAdjacentHTML('beforeend',e.firstChild.outerHTML)\">Add another education</button>")
        app.add_blocks({"history": [], "education": [1, 2]})
        assert len(forms.read(app.page)) == 2, len(forms.read(app.page))
        b.close()


def ways_on():
    """With no Apply button she never goes back to the list or into a general-interest form."""
    from lulu import ways
    b = lambda t: {"text": t, "does": "", "link": False, "href": "", "disabled": False}
    for t in ["Go back to the job list", "clicking here.", "View all jobs", "Join our talent community", "Search other openings", "General application"]:
        assert not ways.usable(b(t), "https://x.example/job/1"), t
    for t in ["I want this job", "Start", "Complete profile", "To the application form"]:
        assert ways.usable(b(t), "https://x.example/job/1"), t


def sap():
    """A plain privacy text is accepted when the account is made; anything that gives up rights, or can't be read, is the owner's."""
    page = "<a role=button onclick='d.hidden=false'>YOU MUST CLICK HERE TO READ and ACCEPT the data privacy statement BEFORE you click Create Account</a><div role=dialog id=d hidden><p>%s</p><button onclick=\"document.title='yes';d.remove()\">Accept</button><button>Cancel</button></div>"
    plain = "Privacy notice. We store your personal data to handle your application, share it with our recruiters and delete it after a year. You may ask us to correct or delete it."
    with sync_playwright() as p:
        b = p.chromium.launch()
        app, asked = apply.Application.__new__(apply.Application), []
        app.page, app.person, app.agreed = b.new_page(), asked.append, []
        app.page.set_content(page % plain)
        app.statement("x")
        assert app.page.title() != "yes" and asked.pop()           # not an SAP site: the owner's
        b.close()
        b = p.chromium.launch()
        app.page = b.new_page()
        app.page.route("**/*", lambda r: r.fulfill(body="<p></p>", content_type="text/html"))
        app.page.goto("https://career8.successfactors.com/career")
        app.page.set_content(page % plain)
        app.statement("x")
        assert app.page.title() == "yes" and not asked
        for more in ("I agree that any claim must be brought within 6 months of the action.", "I certify that this is true.", "Disputes go to arbitration."):
            app.page.set_content(page % (plain + " " + more))
            app.statement("x")
            assert app.page.title() != "yes" and asked.pop(), more
        app.page.evaluate("document.title = ''")                  # it names cookies and has a Decline: no cookie notice (New York Power Authority)
        app.page.set_content((page % (plain + " This website uses cookies.")).replace("<div role=dialog", "<div style='position:fixed;inset:0' role=dialog").replace("<button>Cancel", "<button onclick=\"document.title='no';d.remove()\">Decline"))
        app.statement("x")
        assert app.page.title() == "yes" and not asked, app.page.title()
        app.page.set_content("<button>Create Account</button>")
        app.statement("x")
        assert not asked
        b.close()


def notices():
    """ADP's plain privacy notice is accepted without asking; other sites', look-alikes', and one that says more are asked."""
    page = "<div style='position:fixed;inset:0'><p>Please read our Privacy Policy.%s</p><button onclick=\"document.title='yes'\">Consent &amp; Continue</button><button>Decline &amp; Close</button></div>"
    with sync_playwright() as p:
        b = p.chromium.launch()
        for url, more, asks in (("https://workforcenow.adp.com/x", "", False), ("https://careers.example.com/x", "", True), ("https://notadp.com/x", "", True), ("https://adp.com.example.net/x", "", True),
                                ("http://workforcenow.adp.com/x", "", True), ("https://workforcenow.adp.com/x", " You release us from liability.", True)):
            for yes in (True, False):
                app, asked = apply.Application.__new__(apply.Application), []
                app.page, app.agreed, app.show, app.settle, app.mark = b.new_page(), [], lambda *a, **k: None, lambda *a, **k: None, lambda: ""
                app.page.route("**/*", lambda r: r.fulfill(body=page % more, content_type="text/html"))
                app.page.goto(url)
                with mock.patch.object(apply.ui, "confirm", lambda q, **k: asked.append(q) or yes):
                    try:
                        went = app.privacy_notice()
                    except apply.Stop:
                        went = False
                assert bool(asked) == asks and went == (yes or not asks) == (app.page.title() == "yes") == bool(app.agreed), (url, more, yes)
        b.close()
    assert not apply.accounts.standing("https://workforcenow.adp.com/x"), "signing in on ADP is still asked"


def covered():
    """A button something lies over doesn't end the application."""
    with sync_playwright() as p:
        b = p.chromium.launch()
        app, said = apply.Application.__new__(apply.Application), []
        app.page = b.new_page()
        app.aim = app.settle = lambda *a, **k: None
        app.mark, app.show = (lambda: ""), (lambda t, **k: said.append(t))
        app.page.set_content("<button onclick=\"document.title='on'\">Continue</button><div id=o style='position:fixed;inset:0'></div>")
        app.go(forms.buttons(app.page)[0])
        assert said and app.page.title() == ""
        app.page.evaluate("o.remove()")
        app.go(forms.buttons(app.page)[0])
        assert app.page.title() == "on" and len(said) == 1
        b.close()


def autofill():
    box = lambda label, req: {**q(label, (), "file"), "required": req}
    c = {"resume": "/x/r.pdf"}
    assert A.answer(box("Autofill from resume Upload your resume here to autofill key application fields.", False), F, c) is A.SKIP
    assert A.answer(box("Resume", True), F, c) is not A.SKIP


def searched():
    """A list that shows its choices only when searched, without the owner's subject: their first stand-in it has."""
    from unittest import mock
    app, tried = apply.Application.__new__(apply.Application), []
    app.aim = app.watch = app.show = lambda *a, **k: None
    app.shown = lambda f: f
    app.filled, app.kept, app.page = {}, {}, None
    app.fill = lambda f, v: tried.append(v) or ("" if v in ("Computer Science", "History") else f"nothing in the list matches '{v}'")
    edu = {"education": [{"major": "Physics", "major_also": ["History"]}, {"major": "Robot Making", "major_also": ["Mechatronics", "Computer Science", "History"]}]}
    box = {**q("Discipline", (), "combo"), "id": "x", "frame": 0, "section": "", "name": "d", "block": None}
    with mock.patch.object(A, "facts", lambda: edu):
        assert A.key_of(box) == "major" and app.put(box, "Robot Making", "profile") == "" and tried == ["Robot Making", "Mechatronics", "Computer Science"]
        assert [v[1] for v in app.filled.values()] == ["Computer Science"]
        assert app.put({**box, "label": "City"}, "Robot Making", "profile")


def new_tab():
    """Apply opens the form in a new tab and closes its own (First Solar): she goes on in the new one."""
    with sync_playwright() as p:
        b = p.chromium.launch()
        app = apply.Application.__new__(apply.Application)
        app.ctx = b.new_context()
        app.page = app.ctx.new_page()
        app.mark, app.loading, app.watching = (lambda: app.page.url + app.page.title()), (lambda: False), (lambda: False)
        app.page.set_content("<p>Job</p>")
        old = app.page
        old.evaluate("setTimeout(() => window.open('about:blank'), 200)")
        real, calls = old.wait_for_timeout, []
        def closing(ms):                                         # it goes away while she waits
            calls.append(ms)
            real(300)
            old.close()
            raise RuntimeError("Target page, context or browser has been closed")
        old.wait_for_timeout = closing
        app.settle("", seconds=3)
        assert calls and app.page is not old and not app.page.is_closed()
        b.close()


def small_print():
    """A footer link is never the way on, and a tab that only shows a PDF is closed: the form is behind it (ADP)."""
    from lulu import doors
    b = lambda t: {"text": t, "does": "", "link": True, "href": "https://x.example/a", "disabled": False}
    for t in ["Artificial Intelligence", "Privacy", "Legal", "Requirements", "Terms of Use", "Cookie Policy", "Fit to page", "Fit to width", "Privacy Policy", "Terms and Conditions"]:
        assert doors.meaning(b(t)) == "", t
    assert doors.meaning({**b("Continue"), "does": "next"}) == "next" and not doors.MENU.fullmatch("Accept terms and continue") and not doors.MENU.fullmatch("Review and continue")
    pdf = b"%PDF-1.4\n1 0 obj<</Type/Catalog/Pages 2 0 R>>endobj 2 0 obj<</Type/Pages/Kids[3 0 R]/Count 1>>endobj 3 0 obj<</Type/Page/Parent 2 0 R/MediaBox[0 0 200 200]>>endobj\ntrailer<</Root 1 0 R>>"
    with sync_playwright() as p:
        br = p.chromium.launch(channel="chromium")               # the full browser, with its PDF viewer, as she uses it
        app = apply.Application.__new__(apply.Application)
        app.ctx = br.new_context()
        app.ctx.route("**/*", lambda r: r.fulfill(body=pdf, content_type="application/pdf") if "notice" in r.request.url else r.fulfill(body="<p>Form</p>", content_type="text/html"))
        app.page = form = app.ctx.new_page()
        app.mark, app.loading, app.watching = (lambda: app.page.url), (lambda: False), (lambda: False)
        form.goto("https://x.example/form")
        for url in ("https://x.example/notice.pdf", "https://x.example/notice?id=4", "https://x.example/next"):
            form.evaluate("u => { window.open(u); }", url)
            form.wait_for_timeout(800)
            app.settle("", seconds=2)
            print("   ", url, len(app.ctx.pages), app.page is form)
            assert (app.page is form and len(app.ctx.pages) == 1) == ("notice" in url), url
        br.close()


def second_try():
    """The last try's error still stands on the page (a CAPTCHA not done in time): she waits for this try's answer, which is a new CAPTCHA, and doesn't ask about sending again (Humble Robotics)."""
    html = """<div role=alert id=er>%s</div><input id=n aria-label=Name value=Alex><button onclick="%s">Submit application</button>"""
    slow = "setTimeout(() => { const f = document.createElement('iframe'); f.src = 'about:blank?hcaptcha'; f.style = 'width:400px;height:400px'; document.body.append(f); }, 1500)"
    with sync_playwright() as p:
        b = p.chromium.launch()
        for old, act, want in (("Please finish the check.", slow, "captcha"), ("", "er.textContent = 'Name is not valid.'", None), ("Please finish the check.", "er.textContent = 'Name is not valid.'", None)):
            app, asked = apply.Application.__new__(apply.Application), []
            app.page, app.plan, app.pid, app.live = b.new_page(), N(company="Acme", role="Intern"), "p", N(tick=None, touched=False)
            app.late_guesses, app.recheck, app.report, app.show, app.aim, app.settle = (lambda *a: None), (lambda: False), (lambda: ""), (lambda *a, **k: None), (lambda *a, **k: None), (lambda *a, **k: None)
            def person(why):
                asked.append(why)
                app.page.set_content("<p>Your application was successfully submitted.</p>")
            app.person, app.sent, app.filled = person, lambda: "sent", {}
            app.page.set_content(html % (old, act))
            btn = next(x for x in forms.buttons(app.page) if x["text"] == "Submit application")
            with mock.patch.object(apply, "auto_submit", lambda: False), mock.patch.object(apply.ui, "confirm", lambda *a, **k: True), mock.patch.object(apply.ui, "is_alone", lambda: False), mock.patch.object(apply.ui, "can_show_browser", lambda: True), mock.patch.object(apply.facts, "facts", lambda: {}):
                got = app.submit(btn)
            assert (got == "sent" and "CAPTCHA" in asked[0]) if want else (got is None and not asked), (old, act[:30], got, asked)
        b.close()


def folded():
    """SAP's form is folded into sections, and "Options" in its menu is not the way on."""
    from lulu import doors, ways
    b = lambda t: {"text": t, "does": "", "link": True, "href": "", "disabled": False}
    assert not any(doors.meaning(b(t)) or ways.usable(b(t)) for t in ("Options", "Sign Out", "English US (English US)"))
    with sync_playwright() as p:
        br = p.chromium.launch()
        app = apply.Application.__new__(apply.Application)
        app.page = br.new_page()
        app.page.set_content("<a href='#' onclick='s.hidden=!s.hidden'>Expand all sections</a><div id=s hidden><label for=a>City</label><input id=a></div>")
        assert not forms.read(app.page)
        app.unfold(); app.unfold()                               # once per page
        assert [f["label"] for f in forms.read(app.page)] == ["City"]
        br.close()


def visible():
    """Who may see the SAP profile: only the recruiters of the jobs applied to, on SAP's sites, when that is offered."""
    class Page: url = "https://career55.sapsf.eu/career"
    app = apply.Application.__new__(apply.Application)
    app.page = Page()
    wide = ("Any company recruiter worldwide", "Any company recruiter in my country/region of residence")
    box = q("Make My Profile Visible to:*", (*wide, "Only recruiters managing jobs I apply to"))
    assert app.visible_to(box).value == "Only recruiters managing jobs I apply to"
    assert app.visible_to(q("Make My Profile Visible to:*", wide)) is None and app.visible_to(q("Country", ("India", "Canada"))) is None
    app.page.url = "https://careers.example.com/"
    assert app.visible_to(box) is None


def code_sent():
    """ADP asks where to send its code: the owner's own email, once; never the phone, never another address."""
    html = """<p>Name, email</p><button>Continue</button><div style="position:fixed;inset:0;background:#0008"><div style="background:#fff;margin:90px auto;width:420px">
      <h2>Get your verification code</h2><p>Where would you like to receive a verification code?</p>
      <label><input type=radio name=w value=phone>+1-555-010-4477</label><br><label><input type=radio name=w value=mail>%s</label><br><button id=s onclick="window.sent=(window.sent||[]).concat(document.querySelector('[name=w]:checked')?.value)">Send</button></div></div>"""
    with sync_playwright() as p:
        b = p.chromium.launch()
        pg = b.new_page()
        app = apply.Application.__new__(apply.Application)
        app.page, app.login_tried, app.show, app.mark, app.settle = pg, set(), lambda *a, **k: None, lambda: "", lambda was: None
        with mock.patch.object(apply.facts, "facts", lambda: {"email": "alex.chen@example.test"}), mock.patch.object(apply.accounts, "host", lambda u: "adp.example"):
            pg.set_content(html % "someone.else@example.test")
            assert not app.send_code() and not pg.evaluate("window.sent")
            pg.set_content("<p>Enter the verification code</p><button>Send</button><p>alex.chen@example.test</p>")
            assert not app.send_code()
            pg.set_content(html % "alex.chen@example.test")
            assert app.send_code() and pg.evaluate("window.sent") == ["mail"]
            assert not app.send_code() and pg.evaluate("window.sent") == ["mail"], "asked for once"
        b.close()


def errored():
    """SAP's bare error page (another company's sign-in in the same browser): that site's cookies go, the job is opened again, once."""
    with sync_playwright() as p:
        b = p.chromium.launch()
        ctx = b.new_context()
        ctx.add_cookies([{"name": "s", "value": "old", "domain": "sap.example", "path": "/"}, {"name": "k", "value": "keep", "domain": "other.example", "path": "/"}])
        ctx.route("**/*", lambda r: r.fulfill(content_type="text/html", body="<a href=/x>SuccessFactors</a><b>An error occurred while processing your request. Then try your request again.</b>"
                                              if "sap.example" in r.request.url else "<h1>Robotics Intern</h1><button>Apply now</button>"))
        app = apply.Application.__new__(apply.Application)
        app.ctx, app.page, app.url, app.filled, app.login_tried, app.show, app.arrive = ctx, ctx.new_page(), "https://jobs.example/1", {}, set(), lambda *a, **k: None, lambda *a: None
        app.page.goto("https://sap.example/careers")
        assert app.site_error() and app.page.url == "https://jobs.example/1" and [c["name"] for c in ctx.cookies()] == ["k"]
        assert not app.site_error()                               # a job's page is no error
        app.page.goto("https://sap.example/careers")
        assert not app.site_error(), "once"
        app.login_tried, app.filled = set(), {"a": 1}
        assert not app.site_error(), "never when something was filled"
        b.close()


def popped():
    """A sign-in window that opens while the new account is typed: the password never lands in a box that shows it, and she signs in there."""
    from unittest import mock
    login = {"email": "dana@example.test", "password": "Made-up-1!"}
    with sync_playwright() as p:
        b = p.chromium.launch()
        pg = b.new_page()
        pg.set_content("<label for=a>Password</label><input id=a type=password onfocus='m.focus()'><label for=m>Email</label><input id=m value=''>")
        f = next(f for f in forms.read(pg) if f["kind"] == "password")
        assert forms.fill(pg, f, login["password"], None) == "" and pg.evaluate("[a.value===%r, m.value]" % login["password"]) == [True, ""]
        pg.evaluate("m.value='x%s'" % login["password"])
        forms.fill(pg, f, login["password"], None)
        assert pg.evaluate("m.value") == ""                      # spilt before: wiped
        assert forms.secret(pg, pg.locator("#m"), login["password"]) and pg.evaluate("m.value") == ""      # not a password box: refused
        app, asked, made = apply.Application.__new__(apply.Application), [], []
        app.page, app.login_tried, app.person = pg, set(), asked.append
        app.show = app.settle = lambda *a, **k: None
        app.mark = lambda: ""
        page = ("<input type=password><div role=dialog><b>Sign In</b><input id=e><input id=w type=password><button onclick=\"document.title=e.value+(w.value.length>5);document.body.innerHTML='ok'\">Sign In</button><a href=#>Forgot your password?</a></div>")
        with mock.patch.object(apply.accounts, "was_wrong", lambda u: False), mock.patch.object(apply.accounts, "created", made.append):
            pg.set_content("<input type=password>")
            assert not app.known_here(login, "h", "u")
            pg.set_content(page)
            assert app.known_here(login, "h", "u") and pg.title() == "dana@example.testtrue" and made == ["u"] and not asked
            pg.set_content(page)
            assert app.known_here(login, "h", "u") and len(asked) == 1       # tried once: then it's the owner's
            wrong = []                                           # the window says so itself, seconds later (Hubbell)
            app.wrong_password, app.login_tried = lambda *a: wrong.append(a), set()
            pg.set_content("<div role=dialog><b>Sign In</b><p>Enter your email and password.</p><p id=no></p><input id=e><input type=password><button onclick=\"setTimeout(()=>no.textContent='Invalid email address or password.',1500)\">Sign In</button></div>")
            assert app.known_here(login, "h", "u") and wrong == [("h", "u")] and len(asked) == 1 and made == ["u"]
        b.close()


def place():
    ok = [("Boston, MA, USA", "Boston, Massachusetts, United States"), ("Boston, Massachusetts, United States", "Boston, MA")]
    bad = [("Boston, MA, USA", "Boston, NY, USA"), ("Boston, MA, USA", "Boston, United Kingdom"), ("Boston, MA, USA", "Austin, MA, USA"), ("Boston, MA, USA", "Boston")]
    assert all(A.same_answer(*x) for x in ok) and not any(A.same_answer(*x) for x in bad[:3]), [A.same_answer(*x) for x in bad]


def login():
    yes = ["https://career8.successfactors.com/career?company=x", "https://career2.successfactors.eu/a", "https://career55.sapsf.eu/careers", "https://career41.sapsf.com/careers"]
    no = ["http://career8.successfactors.com/", "https://successfactors.com.evil.example/", "https://evilsuccessfactors.com/", "https://acme.wd1.myworkdayjobs.com/", "https://sapsf.com.evil.example/", "http://career41.sapsf.com/"]
    assert all(map(accounts.standing, yes)) and not any(map(accounts.standing, no))
    assert "if self.prepare and not accounts.allowed(url) and accounts.standing(url)" in open(apply.__file__, encoding="utf-8").read()      # only for a job on the owner's list


def essay():
    box = lambda label, kind="textarea": {"label": label, "kind": kind, "options": [], "name": "", "section": "", "help": "", "placeholder": "", "required": True, "auto": ""}
    assert all(apply.is_essay(box(x)) for x in ["What interests you about this internship, and why Acme?", "Describe a project you are proud of.", "How are you currently using agents in your development workflows?"])
    for x in ["Please explain any criminal convictions.", "Describe any conflicts of interest.", "Did you use AI to write this application? Explain.", "Describe your visa status", "What salary are you looking for?", "Please describe any accommodation you need",
              "Export control: please list and explain your citizenships", "Middle name"]:
        assert not apply.is_essay(box(x)), x
    plan, good = N(role="Intern", company="Acme"), "I built a small robot in Python for a class, and I tested it with my friends every week. I would like to learn how Acme builds larger ones."
    with mock.patch.object(apply, "draft_answer", return_value=good), mock.patch.object(apply, "_owner_text", return_value="Python robot"), mock.patch("lulu.purpose.owner_facts", return_value="Python robot"):
        with mock.patch.object(apply, "proven", return_value=True):
            assert apply.checked_answer("Why us?", plan, "Acme builds robots") == good and apply.checked_answer("Why us?", plan, "", 40) == ""
        with mock.patch.object(apply, "proven", side_effect=[True, False]):
            assert apply.checked_answer("Why us?", plan, "") == ""                       # one unsupported sentence: the owner reads it
        with mock.patch.object(apply, "proven", side_effect=RuntimeError):
            assert apply.checked_answer("Why us?", plan, "") == ""                       # the check couldn't run
        long = good + " I also enjoy finding out why a robot fails and fixing it step by step until it works."
        with mock.patch.object(apply, "draft_answer", return_value=long + " I flew to the moon."), mock.patch.object(apply, "proven", side_effect=[True, True, True, False]):
            assert apply.checked_answer("Why us?", plan, "") == long                     # the unproven sentence never goes out
    with mock.patch.object(apply, "draft_answer", return_value=good + " I won 7 prizes with Kubernetes."), mock.patch.object(apply, "_owner_text", return_value="Python robot"), \
            mock.patch("lulu.purpose.owner_facts", return_value=""), mock.patch.object(apply, "proven", return_value=True):
        assert "Kubernetes" not in apply.checked_answer("Why us?", plan, "")


TOM = """<label for=d-ts>Degree (required)</label><div><select id=d class="tomselected ts-hidden-accessible" style="position:absolute;width:1px;height:1px;opacity:0"><option value="">Start typing<option>Master's Degree</select>
<div class=ts-wrapper><div class=ts-c><input id=d-ts role=combobox placeholder="Start typing your degree"></div><div role=listbox id=l></div></div></div>
<label for=s>Start date (required)</label><input id=s type=number placeholder=MM><input type=number placeholder=YYYY aria-label=YYYY>
<script>const i=document.getElementById('d-ts');i.onclick=i.oninput=()=>{l.innerHTML='<div role=option>Master\\'s Degree</div>';l.firstChild.onclick=()=>{i.insertAdjacentHTML('beforebegin','<div class=item>Master\\'s Degree</div>');l.innerHTML='';i.value=''}}</script>"""


def page():
    with sync_playwright() as p:
        b = p.chromium.launch()
        pg = b.new_page()
        pg.set_content(TOM)
        got = forms.read(pg)
        assert [f["kind"] for f in got] == ["combo", "number", "number"] and got[1]["label"].startswith("Start date month"), got
        assert forms.fill(pg, got[0], "Master's Degree", A.choose) == "" and forms.read(pg)[0]["value"] == "Master's Degree"
        # a cookie notice over the page: declined, and a form's own "Decline" is left alone
        pg.set_content("<button onclick=\"document.title='on'\">Apply now</button><div id=k style='position:fixed;inset:0'><p>We use cookies.</p><button onclick=\"document.title='bad'\">Accept all</button><button onclick='k.remove()'>Decline all</button></div>")
        forms.press(pg, forms.buttons(pg)[0])
        assert pg.title() == "on"
        pg.set_content("<form><p>Our cookies policy</p><input name=a><button type=button onclick=\"document.title='bad'\">Decline</button></form>")
        assert not forms.no_cookies(pg) and pg.title() != "bad"
        # Paycor marks the chosen one "isSelected"; "not-selected" is not a choice
        pg.set_content("<div><p>Will you require sponsorship?</p><div><div class='x isValid isSelected' onclick='1'>Yes</div></div><div><div class='x isValid not-selected' onclick='1'>No</div></div></div>")
        assert [(f["options"], f["value"]) for f in forms.read(pg)] == [(["Yes", "No"], "Yes")], forms.read(pg)
        # Workable: each choice is named "<question> YES"
        pg.set_content("<div role=radiogroup aria-labelledby=q><p id=q>Are you authorized to work here?</p><div role=radio tabindex=0 aria-checked=true aria-labelledby='q y'><span id=y>YES</span></div><div role=radio tabindex=0 aria-labelledby='q n'><span id=n>NO</span></div></div>")
        f = forms.read(pg)[0]
        assert f["options"] == ["YES", "NO"] and f["value"] == "YES", f
        # Lever fills an optional box from the resume: emptied, but not what was there before or what Lulu put
        pg.set_content("<label>Acme <input name=x value=guess></label><label>Blog <input name=y value=mine></label>")
        app = apply.Application.__new__(apply.Application)
        app.page, app.kept, app.lac, app.answered, app.company = pg, {}, {"read": {}}, {}, "Acme"
        x, y = forms.read(pg)
        app.guessed = {app.box(x)}
        app.one(x, F, [])
        app.unguess(y)
        assert [f["value"] for f in forms.read(pg)] == ["", "mine"]
        # "I do not accept" is a no too (Waymo's own page)
        pg.set_content("<button onclick=\"document.title='go'\">Apply now</button><div role=dialog style='position:fixed;inset:0'><p>Cookies help us.</p><button onclick=\"document.title='bad'\">I accept</button><button onclick='this.parentElement.remove()'>I do not accept</button></div>")
        forms.press(pg, forms.buttons(pg)[0])
        assert pg.title() == "go"
        # a plain privacy notice is found, for the owner to be asked; one that asks for more, or for cookies, is left alone
        for more, want in (("", True), (" You also agree to arbitration.", False), (" We use cookies.", False), (" We may send you marketing.", False)):
            pg.set_content(f"<p>Job</p><div style='position:fixed;inset:0'><p>Please read our Privacy Policy.{more}</p><button onclick=\"document.title='yes'\">Consent &amp; Continue</button><button>Decline &amp; Close</button></div>")
            pg.evaluate("document.title = ''")
            assert bool(forms.privacy_notice(pg)) == want and pg.title() == "", more       # found, never pressed: that needs the owner's yes
        # a phone box that starts with its country code is empty, and keeps the code
        pg.set_content("<label for=p>Mobile Number</label><input type=tel id=p value='+1'>")
        box = forms.read(pg)[0]
        assert box["value"] == "" and forms.fill(pg, box, "555-010-4477", A.choose) == "" and pg.input_value("#p") == "+15550104477"
        # Enter searches a slow list; it never sends the form it is in, and Submit still works afterwards
        pg.set_content("<form id=f><label for=s>School*</label><input id=s role=combobox aria-expanded=false><button type=submit>Submit</button></form><script>window.sent=0;f.onsubmit=e=>{e.preventDefault();sent++}</script>")
        box = forms.read(pg)[0]
        pg.locator("#s").press("Enter")
        assert pg.evaluate("sent") == 1, "in a plain form Enter sends"
        forms.fill(pg, box, "Example University", A.choose)
        assert pg.evaluate("sent") == 1
        forms.press(pg, next(b for b in forms.buttons(pg) if b["text"] == "Submit"))
        assert pg.evaluate("sent") == 2
        # Stanford: the box went away because the resume is attached; a box that went away without it is still a failure
        app = apply.Application.__new__(apply.Application)
        app.page = pg
        pg.set_content("<p>Ashley_Acme.pdf</p>")
        f = {"id": "f0-9", "kind": "file", "frame": 0, "label": "Upload Resume", "section": "", "name": "", "value": "", "options": []}
        with mock.patch.object(forms, "fill", return_value="TimeoutError"):
            assert app.fill(f, ["/x/Ashley_Acme.pdf"]) == "" and app.fill(f, ["/x/Other.pdf"]) == "TimeoutError"
        b.close()


if __name__ == "__main__":
    for t in (citizenship, told, major, place, login, essay, digits, blocks, ways_on, sap, covered, autofill, searched, new_tab, small_print, second_try, folded, visible, code_sent, errored, popped, notices, page):
        t()
        print("ok", t.__name__)
    print("permissions: ok")
# Cups_Y1106
