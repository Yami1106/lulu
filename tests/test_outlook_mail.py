"""Outlook Sent Items -> style corpus, against a fake Microsoft Graph (no account needed).
Run: python -m tests.test_outlook_mail"""
import json
import re
import tempfile
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Thread
from unittest import mock

from lulu import confidential, outlook, style

SENT = [
    {"subject": "Meeting on Thursday", "sentDateTime": "2026-12-01T15:00:00Z",
     "toRecipients": [{"emailAddress": {"address": "prof@wpi.edu"}}],
     "body": {"content": "Hi Professor Lee,\n\nWould Thursday at 2 PM work to go over the project timeline? "
                         "I can also do Friday morning if that is easier.\n\nBest regards,\nAlex\n"
                         "PhD student | WPI\n\nFrom: Prof Lee\nSent: Monday\nold quoted text"}},
    {"subject": "ok", "sentDateTime": "2026-12-02T15:00:00Z", "toRecipients": [], "body": {"content": "Thanks!"}},
    {"subject": "SecretClient numbers", "sentDateTime": "2026-12-03T15:00:00Z", "toRecipients": [],
     "body": {"content": "Here are the numbers for the SecretClient work from last sprint, as promised earlier today."}},
]


class FakeGraph:
    def __init__(self, me):
        fake, self.prefer, self.me = self, [], me

        class H(BaseHTTPRequestHandler):
            def log_message(self, *a): pass

            def do_GET(self):
                if self.path.startswith("/me?"):
                    out = {"mail": fake.me}
                elif "page=2" in self.path:
                    out = {"value": SENT[2:]}
                else:
                    fake.prefer.append(self.headers.get("Prefer", ""))
                    out = {"value": SENT[:2], "@odata.nextLink": fake.url + "/me/mailFolders/sentitems/messages?page=2"}
                raw = json.dumps(out).encode()
                self.send_response(200); self.send_header("Content-Type", "application/json"); self.end_headers()
                self.wfile.write(raw)
        self.srv = ThreadingHTTPServer(("127.0.0.1", 0), H)
        self.url = f"http://127.0.0.1:{self.srv.server_port}"
        Thread(target=self.srv.serve_forever, daemon=True).start()


def main():
    tmp = Path(tempfile.mkdtemp())
    (tmp / "private.yaml").write_text("outlook:\n  client_id: test\n  account: Alex@WPI.edu\n")
    (tmp / "outlook_token.json").write_text(json.dumps({"access_token": "AT", "expires_at": time.time() + 999}))
    style.STYLE_DIR, style.CORPUS, style.PROFILE = tmp, tmp / "corpus.jsonl", tmp / "profile.json"
    style._settings = lambda: {"my_addresses": [], "local_only_sources": {"uni"}}
    confidential._RE = re.compile("secretclient", re.I)
    g = FakeGraph("alex@wpi.edu")
    with mock.patch.object(outlook, "DATA", tmp), mock.patch.object(outlook, "TOKEN_FILE", tmp / "outlook_token.json"), \
         mock.patch.object(outlook, "GRAPH", g.url):
        r = style.import_outlook()
        assert r == {"added": 1, "skipped": {"too short/long": 1}, "protected_left_out": 1, "local_only": True}, r
        item = json.loads(style.CORPUS.read_text().splitlines()[0])
        assert item["kind"] == "email" and item["source"] == "uni" and item["audience"] == "professor"
        assert item["text"].endswith("Best regards,\nAlex") and "quoted" not in item["text"], item["text"]
        assert 'outlook.body-content-type="text"' in g.prefer[0], "asks Graph for plain-text bodies"
        assert style.import_outlook()["added"] == 0, "importing again adds nothing twice"
        g.me = "someone@gmail.com"
        try:
            style.import_outlook(); raise SystemExit("read the wrong mailbox")
        except outlook.OutlookError as e:
            assert "not alex@wpi.edu" in str(e)
    g.srv.shutdown()

    # .pst export: readpst (faked here) writes one mbox per folder; only mail from the owner is kept
    import mailbox, subprocess
    from email.message import EmailMessage
    style._settings = lambda: {"my_addresses": ["alex@wpi.edu"], "local_only_sources": {"uni"}}
    def fake_readpst(cmd, **kw):
        out = Path(cmd[cmd.index("-o") + 1])
        for folder, frm in (("Sent Items", "Alex@WPI.edu"), ("Inbox", "other@wpi.edu")):
            (out / folder).mkdir()
            box = mailbox.mbox(str(out / folder / "mbox"))
            m = EmailMessage()
            m["From"], m["To"], m["Subject"] = frm, "lab@wpi.edu", "Slides"
            m["Date"] = "Mon, 07 Dec 2026 10:00:00 -0500"
            m.set_content(f"Hi all,\n\nI will send the slides for Friday's group meeting tonight, from {folder}.\n\nThanks,\nAlex")
            box.add(m); box.flush()
        return subprocess.CompletedProcess(cmd, 0, "", "")
    (tmp / "mail.pst").write_bytes(b"pst")
    with mock.patch("shutil.which", return_value="/usr/bin/readpst"), mock.patch("subprocess.run", side_effect=fake_readpst):
        r = style.import_pst(tmp / "mail.pst")
    assert r["added"] == 1 and r["folders"] == 2 and r["skipped"] == {"not sent by you": 1} and r["local_only"], r
    assert any("from Sent Items" in l for l in style.CORPUS.read_text().splitlines())
    with mock.patch("shutil.which", return_value=None):
        try:
            style.import_pst(tmp / "mail.pst"); raise AssertionError("ran without readpst")
        except SystemExit as e:
            assert "pst-utils" in str(e)
    print("outlook mail ok: sent items paged, quotes/signatures cut, short + protected left out, "
          "local-only, no duplicates, wrong account refused; .pst import keeps only your sent mail")


if __name__ == "__main__":
    main()
