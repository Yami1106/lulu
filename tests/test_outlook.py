"""Outlook calendar through Microsoft Graph, against a fake Microsoft server (no account needed).

  python -m tests.test_outlook
"""
import os
import json
import tempfile
import threading
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from unittest import mock

from lulu import calendar_tool, gcal, llm, outlook, ui


class FakeMicrosoft:
    def __init__(self):
        self.events = {"AAA1": {"id": "AAA1", "subject": "Advisor meeting", "isAllDay": False,
                                "start": {"dateTime": "2026-12-22T15:00:00.0000000"},
                                "end": {"dateTime": "2026-12-22T16:00:00.0000000"},
                                "location": {"displayName": "Unity Hall"}}}
        self.polls, self.refreshed, self.auth = 0, 0, []
        fake = self

        class H(BaseHTTPRequestHandler):
            def log_message(self, *a): pass

            def reply(self, code, obj=None):
                b = json.dumps(obj).encode() if obj is not None else b""
                self.send_response(code); self.send_header("Content-Length", str(len(b))); self.end_headers()
                self.wfile.write(b)

            def body(self):
                n = int(self.headers.get("Content-Length") or 0)
                return self.rfile.read(n).decode() if n else ""

            def do_POST(self):
                if self.path.endswith("/devicecode"):
                    return self.reply(200, {"device_code": "DC", "user_code": "ABCD-EFGH", "interval": 0,
                                            "expires_in": 60, "verification_uri": "https://microsoft.com/devicelogin",
                                            "message": "Go to https://microsoft.com/devicelogin and enter ABCD-EFGH"})
                if self.path.endswith("/token"):
                    f = dict(urllib.parse.parse_qsl(self.body()))
                    if f["grant_type"] == "refresh_token":
                        fake.refreshed += 1
                        return self.reply(200, {"access_token": "AT2", "expires_in": 3600})
                    fake.polls += 1
                    if fake.polls < 2:
                        return self.reply(400, {"error": "authorization_pending"})
                    return self.reply(200, {"access_token": "AT1", "refresh_token": "RT", "expires_in": 3600})
                fake.auth.append(self.headers.get("Authorization"))
                b = json.loads(self.body())
                ev = {"id": f"NEW{len(fake.events)}", "isAllDay": False, **b}
                ev["start"]["dateTime"] += ":00"; ev["end"]["dateTime"] += ":00"
                fake.events[ev["id"]] = ev
                return self.reply(201, ev)

            def do_GET(self):
                fake.auth.append(self.headers.get("Authorization"))
                u = urllib.parse.urlparse(self.path)
                if u.path.endswith("/calendarView"):
                    q = dict(urllib.parse.parse_qsl(u.query))
                    hits = [e for e in fake.events.values()
                            if e["start"]["dateTime"][:16] < q["endDateTime"] and e["end"]["dateTime"][:16] > q["startDateTime"]]
                    return self.reply(200, {"value": hits})
                return self.reply(200, fake.events[urllib.parse.unquote(u.path.rsplit("/", 1)[1])])

            def do_PATCH(self):
                eid = urllib.parse.unquote(self.path.rsplit("/", 1)[1])
                b = json.loads(self.body())
                for k in ("start", "end"):
                    if k in b:
                        b[k]["dateTime"] += ":00"
                fake.events[eid].update(b)
                return self.reply(200, fake.events[eid])

            def do_DELETE(self):
                fake.events.pop(urllib.parse.unquote(self.path.rsplit("/", 1)[1]))
                return self.reply(204)

        self.srv = ThreadingHTTPServer(("127.0.0.1", 0), H)
        self.url = f"http://127.0.0.1:{self.srv.server_address[1]}"
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()


def main():
    ms = FakeMicrosoft()
    tmp = Path(tempfile.mkdtemp())
    (tmp / "private.yaml").write_text("outlook:\n  client_id: test-client\n  tenant: consumers\n")
    confirms = []
    def confirm(q, detail="", yes="Yes", no="No"):
        confirms.append((q, detail))
        return True
    with mock.patch.object(outlook, "DATA", tmp), mock.patch.object(outlook, "TOKEN_FILE", tmp / "outlook_token.json"), \
         mock.patch.object(gcal, "FILE", tmp / "none.bin"), mock.patch.object(outlook, "LOGIN", ms.url), mock.patch.object(outlook, "GRAPH", ms.url), \
         mock.patch.object(ui, "confirm", side_effect=confirm):
        assert outlook.settings() == {"client_id": "test-client", "tenant": "consumers"} and not outlook.connected()
        shown = []
        assert outlook.connect(shown.append) == "Connected to Outlook." and "ABCD-EFGH" in shown[0]
        assert outlook.connected() and ms.polls == 2, "waits while the owner signs in"
        if os.name != "nt":   # POSIX permission bits; on Windows the user's profile folder is already private
            assert (tmp / "outlook_token.json").stat().st_mode & 0o077 == 0, "token file is owner-only"

        # list -> refs; add with a clash warning; change keeps the length; delete
        out = calendar_tool.list_events("2026-12-22", "2026-12-22")
        assert out.startswith("[e1]") and "Advisor meeting" in out and "Unity Hall" in out
        ev = calendar_tool.Event(title="Lab sync", start="2026-12-22T15:30", end="2026-12-22T16:30", location="", notes="")
        with mock.patch.object(calendar_tool, "parse", return_value=[ev]):
            r = calendar_tool.add("lab sync tomorrow 3:30")
        assert "Added to your Outlook" in r and "overlaps Advisor meeting" in confirms[-1][1]
        assert any(e["subject"] == "Lab sync" for e in ms.events.values())
        with mock.patch.object(llm, "ask_json", return_value=calendar_tool.Change(
                title="", start="2026-12-23T10:00", end="", location="", notes="")):
            r = calendar_tool.change("e1", "move it to Wednesday 10am")
        assert ms.events["AAA1"]["start"]["dateTime"].startswith("2026-12-23T10:00")
        assert ms.events["AAA1"]["end"]["dateTime"].startswith("2026-12-23T11:00"), "keeps the 1-hour length"
        assert "Before:" in confirms[-1][1] and "After:" in confirms[-1][1]
        assert calendar_tool.remove("e1").startswith("Deleted") and "AAA1" not in ms.events
        assert "Unknown event ref" in calendar_tool.remove("e9")
        assert all(a == "Bearer AT1" for a in ms.auth)

        # an expired access token is refreshed with the refresh token
        t = json.loads((tmp / "outlook_token.json").read_text()); t["expires_at"] = 0
        (tmp / "outlook_token.json").write_text(json.dumps(t))
        calendar_tool.list_events("2026-12-22", "2026-12-24")
        assert ms.refreshed == 1 and ms.auth[-1] == "Bearer AT2"

        # declined: nothing changes
        with mock.patch.object(ui, "confirm", return_value=False), mock.patch.object(calendar_tool, "parse", return_value=[ev]):
            n = len(ms.events)
            assert "declined" in calendar_tool.add("x") and len(ms.events) == n

        # not connected: links in the chat instead of browser tabs on a server with no screen
        outlook.disconnect()
        with mock.patch.object(calendar_tool, "parse", return_value=[ev]), \
             mock.patch.object(calendar_tool, "write_ics", return_value=tmp / "x.ics"):
            r = calendar_tool.add("lab sync")
        assert "outlook.office.com" in r and "calendar.google.com" in r and "Settings > Google Calendar" in r
    ms.srv.shutdown()
    print("outlook ok: device-code sign-in, owner-only token, list/add/change/delete with approval, "
          "clash warning, refresh, links when not connected")


if __name__ == "__main__":
    main()
# Cups_Y1106
