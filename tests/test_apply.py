"""Filling and submitting applications on the practice sites (tests/practice.py), and the rules around
it: nothing sent without a yes, no guessing, the login only where allowed. Run: python -m tests.test_apply"""
import re
import sys
from concurrent.futures import ThreadPoolExecutor
import subprocess
from unittest import mock

from lulu import accounts, answers as A, apply, confidential, resume, ui
from tests import practice as P


def test_sites(name):
    site = P.Site(name)
    with P.applicant() as log:
        out = apply.run(site.url)
        ok, wrong = P.score(site.key, site.sent[0] if site.sent else {})
        assert not wrong and len(site.sent) == 1 and not site.bad, (name, wrong, out)
        assert out.startswith("Submitted") and log["rows"][-1]["Status"].startswith("Submitted")
        last = log["confirm"][-1]
        assert last["q"].startswith("Submit") and last["image"].startswith("data:image/jpeg") and "Alex" in last["detail"]
        assert P.LOGIN["password"] not in repr(log), "the password must never be shown, asked or logged"
        if name == "workday":                          # made its own account, once, after one yes for the site
            assert site.accounts == {P.LOGIN["email"]: P.LOGIN["password"]}
            assert sum("job-site login" in c["q"] for c in log["confirm"]) == 1
            again = apply.run(site.url)                # second time: signs in, no new question about the login
            assert again.startswith("Submitted") and sum("job-site login" in c["q"] for c in log["confirm"]) == 1


def test_rules():
    site = P.Site("greenhouse")
    with P.applicant(approve=False) as log:            # declined at the last step
        out = apply.run(site.url)
        assert out.startswith("Not submitted") and not site.sent and "declined" in log["rows"][-1]["Status"]
    with P.applicant() as log:                         # from a list of links: preparing was approved already, submitting never is
        assert apply.run(site.url, prepare=True).startswith("Submitted") and len(site.sent) == 1
        assert not any("prepare the application" in c["q"] for c in log["confirm"]) and log["confirm"][-1]["q"].startswith("Submit")
    site = P.Site("greenhouse")
    with P.applicant(approve=False) as log:
        assert apply.run(site.url, prepare=True).startswith("Not submitted") and not site.sent
    with P.applicant() as log, mock.patch("lulu.tailor.knockouts", lambda *a: ["They don't sponsor visas"]):
        assert apply.run(site.url, prepare=True) == "Skipped Acme - Perception Intern: They don't sponsor visas" and not log["confirm"] and not site.sent
    with P.applicant(answer=False) as log:             # nobody answers her questions
        out = apply.run(site.url)
        assert re.search(r"needs? your answer", out) and "Why do you want to work" in out and not site.sent
        assert not any(c["q"].startswith("Submit") for c in log["confirm"])
    site = P.Site("captcha")
    with P.applicant() as log:
        out = apply.run(site.url)
        assert "CAPTCHA" in out and not site.sent and not any(c["q"].startswith("Submit") for c in log["confirm"])
    site = P.Site("people")
    with P.applicant() as log, mock.patch.object(apply.forms, "fill", side_effect=AssertionError("nothing is typed there")):
        out = apply.run(site.url)
        assert "wants a person" in out and "Lulu app" in out and not any("job-site login" in c["q"] for c in log["confirm"]), out
    site = P.Site("guard")
    with P.applicant() as log, mock.patch.object(apply, "make_plan", side_effect=AssertionError("no plan from a security check")):
        out = apply.run(site.url)                      # said plainly, nothing made up about the job, no "try again"
        assert "security check" in out and "Lulu app" in out and not log["confirm"], out
    site = P.Site("workday")
    with P.applicant(login=False):                     # no login saved: says where to add it
        out = apply.run(site.url)
        assert "Job-site login" in out and not site.sent and not site.accounts
    with P.applicant(), mock.patch.object(ui, "confirm", side_effect=lambda q, **k: "login" not in q):
        out = apply.run(site.url)                      # login refused for this site: never typed
        assert "chose not to" in out and not site.accounts


def test_answers():
    with P.applicant() as log:
        F = A.facts()
        q = lambda label, options=(), kind=None, required=True: A.answer({"label": label, "options": list(options), "kind": kind or ("select" if options else "text"),
                                                                         "required": required, "name": "", "section": ""}, F, {"company": "Acme"})
        yn = ["Yes", "No"]
        for label, opts in [("Do you have any relatives employed here?", yn), ("Candidate AI usage attestation", ["I agree"]), ("Have you ever been convicted of a felony?", yn),
                            ("I agree to the mutual arbitration agreement", ["I agree"]), ("Are you subject to a non-compete?", yn), ("Gender", ["Male", "Female"]), ("Date of birth", ()),
                            ("What are your salary expectations?", ()), ("Are you legally authorized to work in Canada?", yn), ("Enter the verification code we emailed you", ())]:
            assert q(label, opts) is A.ASK, label                       # hers to ask, never to answer
        for label, opts, want in [("Are you currently enrolled in a PhD program?", yn, "No"), ("Are you currently located in the US?", yn, "Yes"), ("Do you live in Mexico?", yn, "No"),
                                  ("Are you a U.S. citizen?", yn, "No"), ("What year will you graduate?", ["2026", "2027"], "2027"), ("GRE score", ["Did not take", "340"], "Did not take"),
                                  ("Will you require sponsorship now or in the future?", yn, "Yes"), ("Have you previously worked at Acme?", yn, "No")]:
            assert q(label, opts).value == want, (label, q(label, opts))
        assert q("What is your preferred end date for the internship?") is A.ASK           # not "referred"
        assert q("From where do you intend to work?") is A.ASK                             # not "end ... work"
        # options: the right one or none, never a near miss
        assert A.choose("Springfield, Massachusetts, United States", ["Springfield, Illinois, United States", "Boston, Massachusetts, United States"]) is None
        assert A.choose("Yes", ["I am authorized for any employer", "I need sponsorship"]) is None
        assert A.choose("Master's", ["Bachelor's Degree", "Master's Degree"]) == 1 and A.choose("Massachusetts", ["CA", "MA"]) == 1
        # memory: stable facts are reused, job-specific answers only offered again, declarations never kept
        f = lambda label: {"label": label, "kind": "select", "options": ["Man", "Woman", "Decline"], "required": True, "name": "", "section": ""}
        A.remember(f("Gender"), "Decline")
        assert A.answer(f("What is your gender identity?"), F, {}).value == "Decline"
        A.remember({"label": "Salary expectations", "kind": "text"}, "35 per hour")
        assert q("What is your desired salary?") is A.ASK and A.suggestion({"label": "What is your desired salary?"}) == "35 per hour"
        A.remember({"label": "Do you have any relatives here?", "kind": "select"}, "No")
        assert "relatives" not in repr(log["mem"])


def test_login():
    with P.applicant():
        raw = accounts.FILE.read_bytes()
        assert P.LOGIN["password"].encode() not in raw and accounts.load() == P.LOGIN
        assert P.LOGIN["password"] not in repr(accounts.status()) and P.LOGIN["email"] not in repr(accounts.status())
        for url in ("https://accounts.google.com/signin", "https://www.linkedin.com/login", "https://login.microsoftonline.com/x", "http://jobs.example.com/login"):
            assert accounts.refuse(url), url
        assert not accounts.refuse("https://acme.wd5.myworkdayjobs.com/en-US/careers") and not accounts.allowed("https://acme.wd5.myworkdayjobs.com/x")
    for typed, hidden in [("use email a@b.co and password: Hunter-22x for accounts", True), ("my password is correcthorse", True), ("password Rob0ts!99", True),
                          ("I forgot my password again, how do I reset the password for workday?", False), ("does the password field show up", False)]:
        out, hid = accounts.scrub(typed)
        assert hid == hidden and not any(w in out for w in ("Hunter-22x", "correcthorse", "Rob0ts!99")), (typed, out)


def test_owner_helps_in_the_app():
    """In the app the owner does the check, the sign-in and the CAPTCHA on Lulu's own page, and she does the rest."""
    from lulu import takeover
    acts = {"clicks": [], "asked": [], "pics": 0}

    class App:                                         # stands in for the chat window
        stop = None
        def emit(self, e): pass
        def preview(self, *a): pass
        def ask(self, q, tick=None):
            assert q["kind"] == "browser", q
            acts["asked"].append(q["question"])
            t = takeover.OPEN[q["browser"]]
            tick()
            acts["pics"] += t.frame[:2] == b"\xff\xd8"
            if "security check" in q["question"]:
                t.push([{"t": "down", "x": 200 / 1280, "y": 230 / 900}, {"t": "up", "x": 200 / 1280, "y": 230 / 900}, {"t": "evil", "js": "1"}])
            tick(); tick()
            return "yes"
    site = P.Site("check")
    with P.applicant() as log, mock.patch.object(ui, "_default", App()):
        out = apply.run(site.url)
        ok, wrong = P.score(P.SITES["lever"][2], site.sent[0] if site.sent else {})
        assert out.startswith("Submitted") and not wrong and len(site.sent) == 1, (out, wrong)
        assert len(acts["asked"]) == 2 and "security check" in acts["asked"][0] and "CAPTCHA" in acts["asked"][1] and acts["pics"] == 2, acts
        assert not takeover.OPEN, "the browser is handed back"
    site = P.Site("guard")                             # still blocked after the owner looked: said plainly
    with P.applicant() as log, mock.patch.object(ui, "_default", App()):
        out = apply.run(site.url)
        assert "isn't letting this browser in" in out and not log["confirm"], out
    good = takeover.clean([{"t": "click", "x": 5, "y": -1}, {"t": "key", "key": "F12"}, {"t": "key", "key": "Enter"}, {"t": "text", "text": 3}, "x", {"t": "down"}, {"t": "goto", "url": "x"}])
    assert good == [{"t": "click", "x": 1.0, "y": 0.0}, {"t": "key", "key": "Enter"}] and takeover.clean("x") == []


def test_concerns():
    fine = ["no citizenship required", "no security clearance needed", "deadline not passed", "degree matches", "no application fee", "No deadline passed (application window open)",
            "No application fee mentioned", "Degree mismatch: M.S. Robotics Engineering aligns with the role", "Work authorization: F-1 with STEM OPT eligibility, valid for intern role"]
    real = ["U.S. citizenship is required", "Requires an active security clearance", "Application fee of $50", "The deadline passed on Dec 1", "No visa sponsorship is offered", "F-1 students are not eligible",
            "Degree does not match: asks for a PhD", "Citizenship required: no F-1 visa, clearance needed", "Must be eligible for a security clearance"]
    assert apply.real_concerns(fine) == [] and apply.real_concerns(real) == real, (apply.real_concerns(fine), [c for c in real if c not in apply.real_concerns(real)])
    may = ["Legal authorization to work in the U.S. is required", "Must be authorized to work in the United States"]
    not_so = ["Must be authorized to work in the U.S. without sponsorship", "Permanent work authorization in the US is required", "Must be authorized to work in the US for any employer"]
    with mock.patch.object(apply.facts, "facts", lambda: {"authorized": "Yes"}):
        assert apply.real_concerns(may + not_so) == not_so, apply.real_concerns(may + not_so)
    with mock.patch.object(apply.facts, "facts", lambda: {"authorized": "No"}):
        assert apply.real_concerns(may) == may


def test_attached_resume():
    """The attached resume is the one uploaded; one that mentions protected work never is."""
    import tempfile
    from pathlib import Path
    from lulu import printing
    tmp = Path(tempfile.mkdtemp())
    good = printing.pdf("<h1>Alex Chen</h1>" + "<p>Robotics engineer with SLAM and perception projects.</p>" * 5, tmp / "a.pdf").read_bytes()
    with mock.patch.object(resume, "ATTACHED", tmp / "attached"):
        assert resume.attach("My CV.pdf", good) == ("My CV.pdf", "") and resume.attached("My CV.pdf")
        for name in ("", "../a.pdf", "a.pdf", "missing.pdf"):
            assert resume.attached(name) is None, name
        with mock.patch.object(confidential, "is_confidential", lambda t: "SLAM" in (t or "")):
            assert resume.attached("My CV.pdf") is None and resume.attach("x.pdf", good)[0] == "" and not (tmp / "attached" / "x.pdf").exists()
        assert resume.attach("scan.pdf", b"%PDF-1.4 no text")[0] == ""
        site = P.Site("lever")
        with P.applicant() as log:
            assert apply.run(site.url, "", "My CV.pdf").startswith("Submitted")
        assert any(u.get("row", {}).get("value") == "My CV.pdf" for u in log["preview"])


def test_preview():
    """The owner sees each answer as it goes in, where it came from, and the page itself; never the password."""
    with P.applicant() as log:
        site = P.Site("greenhouse")
        assert apply.run(site.url).startswith("Submitted")
    rows = {u["row"]["label"]: u["row"] for u in log["preview"] if u.get("row")}
    assert len({u["id"] for u in log["preview"]}) == 1 and log["preview"][-1]["state"] == "sent"
    assert any(r["file"] and r["value"] == "Resume.pdf" for r in rows.values()), rows
    assert len(rows) >= 12 and all(r["value"] and r["why"] for r in rows.values()), rows
    assert log["pictures"] > 5 and P.LOGIN["password"] not in repr(log["preview"])


def test_pdf_without_a_desktop_browser():
    """The server has no Edge, and Ubuntu 24.04 won't start Chromium by itself (2026-12-22: no resume to upload)."""
    import tempfile
    from pathlib import Path
    from unittest import mock
    from pypdf import PdfReader
    from lulu import printing
    out = Path(tempfile.mkdtemp()) / "new folder" / "r.pdf"
    with mock.patch.object(printing, "PLAYWRIGHT_CHANNEL", None), mock.patch("subprocess.run", side_effect=AssertionError("starts a browser itself")):
        printing.pdf("<h1>Resume of Alex</h1><script>document.body.innerText='changed'</script>", out)
    assert "Resume of Alex" in PdfReader(out).pages[0].extract_text()


def test_told_when_resume_fails():
    from unittest import mock
    told, logged = [], []
    with mock.patch.object(resume, "for_applications", side_effect=RuntimeError("no browser")), mock.patch("lulu.vault.notify", lambda *a, **k: told.append(a)):
        with mock.patch.dict("os.environ", {"CREDENTIALS_DIRECTORY": "x"}):
            resume.ready(logged.append)
        assert len(told) == 1 and "no browser" in logged[0]
    with mock.patch.object(apply.resume if hasattr(apply, "resume") else resume, "for_applications", side_effect=RuntimeError("no browser")):
        assert "Nothing was filled or sent" in apply.run("https://jobs.example.com/1")


def test_resume_is_clean():
    from pypdf import PdfReader
    from lulu.config import PROFILE_FILE
    if not PROFILE_FILE.exists():                      # a clean copy of the code has no resume to look at
        print("(resume check skipped: no data/ here. Run it where Lulu's data is)")
        return
    text = " ".join((p.extract_text() or "") for p in PdfReader(resume.for_applications()).pages)
    assert len(text) > 500 and not confidential.is_confidential(text)


if __name__ == "__main__":
    if len(sys.argv) > 1:
        test_sites(sys.argv[1])
    else:
        names = [n for n in P.SITES if P.SITES[n][2]]
        with ThreadPoolExecutor(3) as ex:                  # one browser each, a few at a time
            for n, r in zip(names, ex.map(lambda n: subprocess.run([sys.executable, "-m", "tests.test_apply", n], capture_output=True, text=True), names)):
                assert r.returncode == 0, (n, r.stderr[-1500:])
        test_answers(); test_login(); test_owner_helps_in_the_app(); test_concerns(); test_attached_resume(); test_preview(); test_pdf_without_a_desktop_browser(); test_told_when_resume_fails(); test_resume_is_clean(); test_rules()
        print(f"apply ok: {len(names)} kinds of career site filled and submitted with every field right; nothing sent without a yes; "
              "declarations, CAPTCHAs and unknown sites handed over; login encrypted and never shown; protected work kept out of the resume")
# Cups_Y1106
