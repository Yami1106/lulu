"""Replies to applications, against a fake Outlook: made-up mail, no account, no model.
Run: python -m tests.test_replies"""
import csv
import datetime as dt
import json
import re
import tempfile
import time
import urllib.parse
from contextlib import ExitStack
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Thread
from unittest import mock

from lulu import confidential, outlook, replies as R, router, store, style, vault

NO = "Hi Alex,\n\nThank you for applying to {c}. After careful review, we have decided to move forward with other candidates whose experience more closely matches. We encourage you to apply again.\n"
GOT = "Hi Alex,\nThank you for applying to {c}! We received your application. If your background is a match, a recruiter will contact you to schedule an interview.\n"
KINDS = [
    ("rejected", "Your application to Acme", NO.format(c="Acme")),
    ("rejected", "Update on your application", "Unfortunately, we will not be moving forward with your application at this time."),
    ("rejected", "Thank you for your interest", "We regret to inform you that the position has been filled."),
    ("rejected", "Application status", "Thank you for interviewing with us. While we enjoyed our interview with you, you were not selected for this role."),
    ("received", "Thank you for applying", GOT.format(c="Acme")),
    ("received", "Application received", "We have received your application. Candidates who are selected may be invited to complete an online assessment."),
    ("interview", "Next steps with Acme", "We were impressed by your resume and would like to invite you to a phone interview with our team."),
    ("interview", "Acme interview", "Please share your availability for a 30 minute call next week."),
    ("interview", "Interview time", "Unfortunately that time slot is not available for the interview. Could you share your availability for Friday?"),
    ("test", "HackerRank invitation", "Please complete the coding challenge within 5 days."),
    ("test", "Your next step", "As a next step, we invite you to take an online assessment. Unfinished tests expire."),
    ("offer", "Great news", "We are pleased to offer you the position of Robotics Intern."),
    ("action", "Your application is incomplete", "Please finish your application: your transcript is missing."),
    ("", "Checking in", "Hello Alex, hope you are well. Talk soon."),
]


def test_kinds():
    for want, subject, text in KINDS:
        assert R.kind(subject, text) == want, (want, subject, R.kind(subject, text))
    assert R.due("Please complete it within 5 days.", "2026-12-28") == "2027-01-02" and R.due("within 48 hours", "2026-12-28") == "2026-12-30"
    assert R.due("The test expires on January 4th", "2026-12-28") == "2027-01-04" and R.due("Reply by Friday, Dec 30", "2026-12-28") == "2026-12-30" and R.due("no date", "2026-12-28") == ""
    print("kinds ok: a polite no is a no, and “if you are selected for an interview” isn't one")


def mail(i, frm, name, subject, text, day, to="alex@school.edu"):
    return {"id": f"m{i}", "subject": subject, "from": {"emailAddress": {"address": frm, "name": name}}, "toRecipients": [{"emailAddress": {"address": to, "name": "Alex"}}],
            "ccRecipients": [], "receivedDateTime": f"{day}T15:00:00Z", "webLink": f"https://outlook.office365.com/m{i}", "body": {"content": text}}


class FakeGraph:
    def __init__(self, box):
        fake, self.box, self.opened, self.selects = self, box, [], []

        class H(BaseHTTPRequestHandler):
            def log_message(self, *a): pass

            def do_GET(self):
                u = urllib.parse.urlparse(self.path)
                q = urllib.parse.parse_qs(u.query)
                if u.path == "/me":
                    out = {"mail": "alex@school.edu"}
                elif u.path.startswith("/me/messages/"):
                    fake.opened.append(u.path.rsplit("/", 1)[1])
                    out = {"body": next(m for m in fake.box if m["id"] == fake.opened[-1])["body"]}
                else:
                    keys = q["$select"][0].split(",")
                    fake.selects.append(keys)
                    since = re.search(r"ge (\S+)", q["$filter"][0]).group(1)
                    out = {"value": [{k: m.get(k) for k in keys} for m in fake.box if m["receivedDateTime"] >= since]}
                raw = json.dumps(out).encode()
                self.send_response(200); self.send_header("Content-Length", str(len(raw))); self.end_headers(); self.wfile.write(raw)
        self.srv = ThreadingHTTPServer(("127.0.0.1", 0), H)
        self.url = f"http://127.0.0.1:{self.srv.server_port}"
        Thread(target=self.srv.serve_forever, daemon=True).start()


def test_inbox():
    tmp, told = Path(tempfile.mkdtemp()), []
    ago = lambda n: (dt.date.today() - dt.timedelta(days=n)).isoformat()
    rows = [("1", "Acme Robotics, Inc.", "Robotics Intern", f"Submitted {ago(20)}"), ("2", "Zenith", "Perception Engineer", f"Submitted {ago(20)}"), ("3", "Zenith", "Controls Engineer", f"Submitted {ago(20)}"),
            ("4", "Target", "Robotics Engineer", f"Submitted {ago(20)}"), ("5", "Borealis", "SLAM Intern", f"Not submitted {ago(20)} (needs you: a CAPTCHA)"), ("6", "Quill", "ML Intern", f"Submitted {ago(20)}"),
            ("7", "Later", "Intern", f"Submitted {ago(3)}"), ("8", "Vexel", "Intern", f"Submitted {ago(20)}"), ("9", "Orbit", "Intern", f"Submitted {ago(20)}")]
    tracker = tmp / "t.csv"
    with tracker.open("w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f)
        w.writerow(["Priority", "Type", "Company", "Role", "Location", "Status", "Link", "Notes", "My own column"])
        w.writerows([p, "Internship", c, r, "", s, f"https://x/{p}", "", "keep me"] for p, c, r, s in rows)
    box = [
        mail(1, "no-reply@us.greenhouse-mail.io", "Acme Robotics", "Your application to Acme Robotics", NO.format(c="Acme Robotics"), ago(18)),
        mail(2, "jobs@zenith.com", "Zenith Talent", "Next steps", "We would like to invite you to an interview for the Perception Engineer role.", ago(9)),
        mail(3, "jobs@zenith.com", "Zenith Talent", "Your application", "We will not be moving forward with your application.", ago(8)),          # which of the two?
        mail(4, "deals@target.com", "Target", "50% off sale", "Buy now", ago(5)), mail(5, "x@shop.com", "Shop", "Hit your target weight", "Diet", ago(5)),
        mail(6, "no-reply@borealis.ai", "Borealis", "Application received", GOT.format(c="Borealis"), ago(6)),
        mail(7, "hr@gmail.com", "Quill", "Interview for your application at Quill", "We are pleased to offer you the job. Contact us on Telegram and send your bank details.", ago(4)),
        mail(8, "jobs@later.com", "Later", "Your application", "We will not be moving forward.", ago(10)),                                         # before the owner applied
        mail(9, "boss@client.org", "Boss", "SecretClient plan", "private", ago(12)), mail(10, "ann@client.org", "Ann from Vexel", "Your application", "We will not be moving forward.", ago(11)),
        mail(11, "talent@orbit.dev", "Orbit", "Hello about your application", "This is about the SecretClient work.", ago(3)),
        mail(12, "friend@school.edu", "Sam", "Lunch?", "hi", ago(2)),
        mail(13, "no-reply@hackerrank.com", "HackerRank", "Orbit coding test invitation", "Please complete the coding challenge within 5 days.", ago(1))]
    g = FakeGraph(box)
    (tmp / "private.yaml").write_text("outlook:\n  client_id: test\n  account: alex@school.edu\n")
    (tmp / "outlook_token.json").write_text(json.dumps({"access_token": "AT", "expires_at": time.time() + 999}))
    with ExitStack() as cm:
        for t, n, v in [(outlook, "DATA", tmp), (outlook, "TOKEN_FILE", tmp / "outlook_token.json"), (outlook, "GRAPH", g.url), (R, "FILE", tmp / "replies.json"), (store, "JOB_TRACKER", tracker),
                        (style, "_settings", lambda: {"my_addresses": ["alex@school.edu"]}), (confidential, "_RE", re.compile("secretclient", re.I)),
                        (vault, "notify", lambda text, **k: told.append(text)), (R, "_ask_model", lambda *a: "other")]:
            cm.enter_context(mock.patch.object(t, n, v))
        got = R.check()
        now = {r["Priority"]: r for r in store.tracker_rows()}
        assert now["1"]["Status"] == f"Rejected {ago(18)}" and f"was: Submitted {ago(20)}" in now["1"]["Notes"], now["1"]
        assert now["2"]["Status"].startswith("Interview") and now["3"]["Status"].startswith("Submitted"), (now["2"], now["3"])
        assert now["4"]["Status"].startswith("Submitted"), "a shop's advert isn't an answer"
        assert now["5"]["Status"] == f"Submitted {ago(6)}" and "they confirmed it" in now["5"]["Notes"], now["5"]
        assert now["6"]["Status"].startswith("Submitted") and now["7"]["Status"].startswith("Submitted") and now["8"]["Status"].startswith("Submitted")
        assert now["9"]["Status"].startswith("Online test") and "due" in now["9"]["Status"], now["9"]
        assert all(r["My own column"] == "keep me" for r in now.values()) and tracker.read_bytes().startswith(b"\xef\xbb\xbf")
        # what was opened: only mail about a company in the list; never protected work, its people or their colleagues
        assert set(g.opened) == {"m1", "m2", "m3", "m6", "m7", "m11", "m13"}, g.opened
        assert all("body" not in k and "bodyPreview" not in k for k in g.selects)
        assert got["protected"] == 3, got
        kept = (tmp / "replies.json").read_text()
        for secret in ("client.org", "SecretClient", "Telegram", "other candidates", "@"):
            assert secret not in kept, secret
        assert len(told) == 1 and "replies may need you" in told[0], told
        shown = R.status()["items"]
        assert any("scam" in x["says"] for x in shown) and any("doesn't say which" in x["says"] for x in shown), shown
        assert "9 sent" in R.numbers() and "1 of 1 rejections came within two days" in R.numbers(), R.numbers()
        n, told[:] = len(g.opened), []
        R.check()
        assert len(g.opened) == n and not told and len(R.status()["items"]) == len(shown), "nothing twice"
        g.box.append(mail(20, "ann@client.org", "Zenith", "Your application", "We will not be moving forward.", ago(0)))
        g.box.append(mail(21, "jobs@acmerobotics.com", "Acme", "Offer", "We are pleased to offer you the role.", ago(0)))
        R.check()
        assert "m20" not in g.opened and store.tracker_rows()[0]["Status"].startswith("Rejected") and len(told) == 1 and "Acme Robotics" in told[0], told
        assert "Which one?" in R.set_status("zenith", "rejected") and "now “Rejected" in R.set_status("Zenith", "rejected", "the controls engineer one")
        assert "no application" in R.set_status("Nobody", "rejected")
        with mock.patch.object(outlook, "settings", lambda: {"client_id": "x", "tenant": "common", "account": "someone@else.edu"}):
            try:
                R.check()
                raise AssertionError("read the wrong mailbox")
            except outlook.OutlookError:
                pass
    print("inbox ok: right rows changed, protected mail never opened, no text kept, each reply once")


def test_said():
    names = ["Acme Robotics, Inc.", "Zenith"]
    for q, want in [("Acme Robotics rejected me", ("Acme Robotics, Inc.", "rejected")), ("I got rejected by Zenith today", ("Zenith", "rejected")), ("I got an interview with zenith!", ("Zenith", "interview"))]:
        h = router.heard(q, names)
        assert h and (h["company"], h["status"]) == want, (q, h)
    for q in ("write an email to Zenith who rejected me", "why did Zenith reject me?", "my friend rejected me", "Nobody Inc rejected me"):
        assert router.heard(q, names) is None, q
    for q in ("any replies to my applications?", "did any company get back? any news from my applications", "how are my applications going", "why am I getting rejected", "check for responses from companies"):
        assert router.asks_replies(q), q
    for q in ("draft a reply to the recruiter", "what is the capital of France", "how do I reply to a job offer", "reply to this email for me"):
        assert not router.asks_replies(q), q
    print("chat ok: what the owner hears goes on the list; ordinary questions don't trigger it")


def main():
    test_kinds(); test_inbox(); test_said()
    print("ALL REPLY TESTS PASSED")


if __name__ == "__main__":
    main()
# Cups_Y1106
