"""Google Calendar through a service account, against a fake Google on 127.0.0.1 (no account needed).

  python -m tests.test_gcal
"""
import base64
import json
import tempfile
import threading
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from unittest import mock

from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import padding, rsa

from lulu import calendar_tool, confidential, gcal, llm, ui, vault

KEY = rsa.generate_private_key(public_exponent=65537, key_size=2048)
PEM = KEY.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()).decode()
ROBOT = "lulu@example-project.iam.gserviceaccount.com"
KEYFILE = json.dumps({"type": "service_account", "client_email": ROBOT, "private_key": PEM, "token_uri": "https://evil.example/token"})
CAL = "alex@example.com"


class FakeGoogle:
    def __init__(self):
        self.events = {"a1": {"id": "a1", "summary": "Advisor meeting", "location": "Room 5", "start": {"dateTime": "2026-12-22T20:00:00Z"}, "end": {"dateTime": "2026-12-22T21:00:00Z"}},
                       "a2": {"id": "a2", "summary": "Holiday", "start": {"date": "2026-12-23"}, "end": {"date": "2026-12-24"}},
                       "a3": {"id": "a3", "summary": "Zebra project review", "start": {"dateTime": "2026-12-22T17:00:00Z"}, "end": {"dateTime": "2026-12-22T18:00:00Z"}}}
        self.shared, self.tokens, self.writes = False, 0, []
        fake = self

        class H(BaseHTTPRequestHandler):
            def log_message(self, *a): pass

            def reply(self, code, obj=None):
                b = json.dumps(obj).encode() if obj is not None else b""
                self.send_response(code); self.send_header("Content-Length", str(len(b))); self.end_headers(); self.wfile.write(b)

            def body(self):
                return self.rfile.read(int(self.headers.get("Content-Length") or 0)).decode()

            def handle_api(self):
                u = urllib.parse.urlparse(self.path)
                if u.path == "/token":
                    f = dict(urllib.parse.parse_qsl(self.body()))
                    h, c, s = f["assertion"].split(".")
                    un = lambda x: base64.urlsafe_b64decode(x + "=" * (-len(x) % 4))
                    KEY.public_key().verify(un(s), f"{h}.{c}".encode(), padding.PKCS1v15(), hashes.SHA256())
                    c = json.loads(un(c))
                    assert f["grant_type"].endswith("jwt-bearer") and c["iss"] == ROBOT and c["exp"] - c["iat"] <= 3600
                    assert c["scope"] == "https://www.googleapis.com/auth/calendar.events", "the calendar's events and nothing else"
                    fake.tokens += 1
                    return self.reply(200, {"access_token": "AT", "expires_in": 3600})
                assert self.headers["Authorization"] == "Bearer AT"
                parts, q = u.path.strip("/").split("/"), dict(urllib.parse.parse_qsl(u.query))
                assert parts[0] == "calendars" and urllib.parse.unquote(parts[1]) == CAL and parts[2] == "events", self.path
                if not fake.shared:
                    return self.reply(404, {"error": {"message": "Not Found"}})
                eid = parts[3] if len(parts) > 3 else ""
                if self.command != "GET":
                    assert q["sendUpdates"] == "none", "nobody is emailed"
                    fake.writes.append(self.command)
                if self.command == "GET" and not eid:
                    assert q["timeMin"][-6] in "+-", "ranges carry their offset"
                    items = sorted(fake.events.values(), key=lambda e: str(e["start"]))
                    if q.get("singleEvents") and not q.get("pageToken"):          # two pages
                        return self.reply(200, {"items": items[:1], "nextPageToken": "p2"})
                    return self.reply(200, {"items": items[1:] if q.get("pageToken") else items})
                if self.command == "POST":
                    e = {"id": f"n{len(fake.events)}", **json.loads(self.body())}
                    e["start"]["dateTime"] += "-05:00"; e["end"]["dateTime"] += "-05:00"
                    e["start"].pop("date"); e["end"].pop("date")
                    fake.events[e["id"]] = e
                    return self.reply(200, e)
                if eid not in fake.events:
                    return self.reply(404, {"error": {"message": "Not Found"}})
                if self.command == "PATCH":
                    for k, v in json.loads(self.body()).items():
                        fake.events[eid][k] = {a: b + "-05:00" if a == "dateTime" else b for a, b in v.items() if b} if isinstance(v, dict) else v
                if self.command == "DELETE":
                    fake.events.pop(eid)
                    return self.reply(204)
                return self.reply(200, fake.events[eid])

            do_GET = do_POST = do_PATCH = do_DELETE = handle_api

        self.srv = ThreadingHTTPServer(("127.0.0.1", 0), H)
        self.url = f"http://127.0.0.1:{self.srv.server_address[1]}"
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()


def refused(*a) -> str:
    try:
        gcal.connect(*a)
    except ValueError as e:
        return str(e)
    raise AssertionError("should have been refused")


def main():
    g, tmp, asked = FakeGoogle(), Path(tempfile.mkdtemp()), []
    yes = lambda q, detail="", **k: asked.append((q, detail)) or True
    with mock.patch.object(gcal, "FILE", tmp / "g.bin"), mock.patch.object(gcal, "TOKEN_URL", g.url + "/token"), mock.patch.object(gcal, "API", g.url), \
         mock.patch.object(vault, "passphrase", return_value="test words"), mock.patch.object(ui, "confirm", side_effect=yes), \
         mock.patch.object(gcal, "TIMEZONE", "America/New_York"), mock.patch.object(calendar_tool, "TIMEZONE", "America/New_York"), \
         mock.patch.object(confidential, "is_confidential", lambda t: "zebra" in t.lower()):
        # wrong things are refused in plain words, and nothing is kept
        assert "Gmail address" in refused("not an address", KEYFILE) and "service account key" in refused(CAL, "{}")
        assert "service account key" in refused(CAL, json.dumps({"type": "authorized_user", "client_email": "x", "private_key": PEM}))
        assert f"Share it with {ROBOT}" in refused(CAL, KEYFILE) and not gcal.connected()
        g.shared = True
        assert gcal.connect(f" {CAL} ", KEYFILE) == {"connected": True, "calendar": CAL, "robot": ROBOT}
        raw = (tmp / "g.bin").read_bytes()
        assert b"PRIVATE" not in raw and ROBOT.encode() not in raw and "PRIVATE" not in json.dumps(gcal.status()), "encrypted, never shown"

        out = calendar_tool.list_events("2026-12-22", "2026-12-24")
        assert "Advisor meeting: Tue" in out or "Advisor meeting" in out and "Holiday" in out and "(all day)" in out, out
        assert "Busy (private)" in out and "zebra" not in out.lower(), "protected work is only shown as busy"
        ref = lambda title: next(line[1:3] for line in calendar_tool.list_events("2026-12-22", "2026-12-24").splitlines() if title in line)
        ev = calendar_tool.Event(title="Lab sync", start="2026-12-22T15:30", end="2026-12-22T16:30", location="", notes="")
        with mock.patch.object(calendar_tool, "parse", return_value=[ev]):
            r = calendar_tool.add("lab sync at 3:30")
        assert "to your Google Calendar" in r and asked[-1][0] == "Add these to your Google Calendar?" and "overlaps Advisor meeting" in asked[-1][1]
        assert any(e["summary"] == "Lab sync" and e["start"]["dateTime"].startswith("2026-12-22T15:30") for e in g.events.values())
        ch = lambda **k: mock.patch.object(llm, "ask_json", return_value=calendar_tool.Change(**{"title": "", "start": "", "end": "", "location": "", "notes": "", **k}))
        with ch(start="2026-12-23T10:00"):
            assert calendar_tool.change(ref("Advisor"), "Wednesday 10").startswith("Changed")
        assert g.events["a1"]["start"]["dateTime"].startswith("2026-12-23T10:00") and g.events["a1"]["end"]["dateTime"].startswith("2026-12-23T11:00")
        with ch(title="Day off"):
            calendar_tool.change(ref("Holiday"), "call it Day off")
        assert g.events["a2"]["summary"] == "Day off" and g.events["a2"]["start"] == {"date": "2026-12-23"}, "stays an all-day event"
        with mock.patch.object(llm, "ask_json", side_effect=AssertionError("protected work never reaches a model")):
            assert "private work" in calendar_tool.change(ref("Busy"), "move it")
        assert calendar_tool.remove(ref("Advisor")).startswith("Deleted") and "a1" not in g.events

        n = len(g.writes)                                      # declined: nothing changes
        with mock.patch.object(ui, "confirm", return_value=False), mock.patch.object(calendar_tool, "parse", return_value=[ev]):
            assert "declined" in calendar_tool.add("x") and "declined" in calendar_tool.remove(ref("Day off")) and len(g.writes) == n
        assert g.tokens == 2, "one token per connection, reused"
        g.shared = False                                       # un-shared: said plainly, no crash
        assert "didn't work" in calendar_tool.list_events("2026-12-22", "2026-12-22")
        gcal.disconnect()
        assert not gcal.connected() and "Settings" in calendar_tool.list_events("2026-12-22", "2026-12-22")
    g.srv.shutdown()
    print("google calendar ok: signed key, one calendar only, encrypted, add/list/change/delete with approval, private work hidden")


if __name__ == "__main__":
    main()

# Cups_Y1106
