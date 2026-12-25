"""The laptop's helper, with a stand-in on localhost: on, off, too slow, a broken answer, and going off half way.
A box is always settled, by the server's own model if need be. No Tailscale, no real laptop, made-up boxes only.

  python -m tests.test_helper
"""
import json
import subprocess
import tempfile
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from unittest import mock

from lulu import crew, helper, llm, models
from tests import practice

BOX = {"label": "What name do you go by?", "kind": "text", "options": [], "required": True, "section": "About you", "name": "x", "placeholder": "", "value": "SECRET-VALUE"}
F = {"preferred_name": "SECRET-FACT", "first_name": "Alex"}


class StandIn:
    """Speaks just enough of Ollama's API."""

    def __init__(self):
        self.asked, self.checks, self.paths, self.reply, self.wait, self.drip, self.models = [], 0, set(), '{"number": 2}', 0.0, False, [helper.MODEL]
        me = self

        class H(BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def send(self, d):
                b = json.dumps(d).encode()
                self.send_response(200); self.send_header("Content-Length", str(len(b))); self.end_headers()
                try:
                    if me.drip:                                  # a byte now and then: never silent, never done
                        for i in range(len(b)):
                            self.wfile.write(b[i:i + 1]); self.wfile.flush(); time.sleep(.1)
                    else:
                        self.wfile.write(b)
                except OSError:
                    pass

            def do_GET(self):
                me.paths.add(self.path); me.checks += 1
                self.send({"models": [{"name": m} for m in me.models]})

            def do_POST(self):
                me.paths.add(self.path)
                me.asked.append(json.loads(self.rfile.read(int(self.headers["Content-Length"]))))
                time.sleep(me.wait)
                self.send({"message": {"content": me.reply}})
        self.srv = ThreadingHTTPServer(("127.0.0.1", 0), H)
        self.port = self.srv.server_address[1]
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()

    def off(self):
        self.srv.shutdown(); self.srv.server_close()


def finding():
    """Which device it is, from what Tailscale says."""
    peer = lambda name, os, user=1, on=True: {"DNSName": f"{name}.x.ts.net.", "OS": os, "UserID": user, "Online": on, "TailscaleIPs": ["fd7a::1", "100.64.0.9"]}
    said = {"Self": {"UserID": 1}, "Peer": {"a": peer("phone", "iOS"), "b": peer("mine", "windows"), "c": peer("friends", "windows", 2), "d": peer("asleep", "windows", on=False)}}
    run = lambda out: mock.patch.object(subprocess, "run", lambda *a, **k: mock.Mock(stdout=out))
    with run(json.dumps(said)):
        assert helper.laptops() == [("mine", "100.64.0.9")]
    for bad in ("", "not json", "[]", "{}"):
        with run(bad):
            assert helper.laptops() == [], bad
    with mock.patch.object(subprocess, "run", side_effect=FileNotFoundError):
        assert helper.laptops() == []


def main():
    finding()
    tmp = Path(tempfile.mkdtemp())
    own = []                                                     # questions the server's own model got

    def server_model(task, prompt, model, **k):
        assert k.get("private") is True
        own.append(prompt)
        return model(number=2)
    six = mock.Mock(meta={}, cut=1e9, maybe=1.0, weigh=lambda s: [("preferred_name", 2.0, ["Doomking", "Mel", "Lac"]), ("first_name", 0.1, ["Haba"])])
    with mock.patch.object(helper, "FILE", tmp / "helper.json"), mock.patch.object(helper, "laptops", lambda: [("standin", "127.0.0.1")]), \
            mock.patch.object(models, "local_settings", lambda: {}), mock.patch.object(crew, "load", lambda: six), mock.patch.object(llm, "ask_json", server_model), \
            mock.patch.object(crew, "BOARD", tmp / "board.json"), mock.patch("lulu.confidential.is_confidential", lambda t: "zebra" in t):
        def settle(want_own: bool, most: float = 1.0, box=BOX):
            """The box is settled, by whom, and soon enough."""
            own.clear(); t = time.time()
            assert crew.huddle(box, F)[0] == "preferred_name"
            assert bool(own) == want_own and time.time() - t < most, (own, time.time() - t)

        # on: the helper answers, the server's model isn't asked; one check serves a minute of boxes
        s = StandIn()
        with mock.patch.object(helper, "PORT", s.port):
            helper.reset()
            settle(False); settle(False)
            assert s.checks == 1 and len(s.asked) == 2 and s.paths == {"/api/tags", "/api/chat"}
            q = s.asked[0]
            assert q["think"] is False and q["model"] == "qwen3.5:9b" and q["format"]["required"] == ["number"]
            assert BOX["label"] in str(q) and "About you" in str(q) and "SECRET" not in json.dumps(s.asked), "only the label, heading and options"
            assert helper.status() == {"on": True, "model": "qwen3.5:9b", "answered": 2, "fell_back": 0, "last": helper.status()["last"]} and "is on" in crew.report()

            # the same question, whoever answers it
            helper.reset()
            with mock.patch.object(helper, "laptops", lambda: []):
                settle(True)
            assert own == [q["messages"][0]["content"]]

            # protected work never leaves the server, and legal questions aren't asked at all
            helper.reset(); n = len(s.asked)
            settle(True, box={**BOX, "label": "Your role in zebra"})
            for k in ("consent", "authorized", "signature"):
                with mock.patch.object(six, "weigh", lambda x, k=k: [(k, 9.0, list(crew.JOBS))]):
                    assert crew.huddle(BOX, F) == ("", [])
            # practice: the same whether the laptop is on or off
            with practice.applicant():
                settle(True)
            assert len(s.asked) == n

            # broken answers: not JSON, the wrong shape, not one of the choices
            for bad in ("two", "{}", '{"number": 77}', '{"number": null}', ""):
                helper.reset(); s.reply = bad
                settle(True)
            assert helper.status()["fell_back"] == 5
            s.reply = '{"number": 2}'

            # its word counts like Lulu's own: when it disagrees with the six, nobody is overruled
            helper.reset(); s.reply = '{"number": 1}'; own.clear()
            assert crew.huddle(BOX, F) == ("", []) and not own
            s.reply = '{"number": 2}'

            # too slow, silent or dripping: given up once, then left alone for a while
            for s.wait, s.drip in ((3.0, False), (0.0, True)):
                with mock.patch.object(helper, "FIRST", .4), mock.patch.object(helper, "CHECK", 9.0):
                    helper.reset()
                    settle(True, 6.0); n = len(s.asked)
                    settle(True, .3)
                    assert len(s.asked) == n and helper._now["until"] > time.time() + helper.REMEMBER
            s.wait, s.drip = 0.0, False
            # the first question may take long (it loads the model), the next ones not
            with mock.patch.object(helper, "FIRST", 5.0), mock.patch.object(helper, "NEXT", .3):
                helper.reset(); s.wait = .7
                settle(False, 2.0); settle(True)
            s.wait = 0.0

            # another Ollama without the model isn't the helper
            helper.reset(); s.models = ["llama3.2"]
            settle(True)
            assert not helper.status()["on"]
            s.models = [helper.MODEL]

            # off half way: the box in hand and the ones after it are settled all the same
            helper.reset()
            settle(False)
            s.off()
            settle(True); settle(True, .3)
            # off from the start
            helper.reset()
            settle(True)
            assert "is off" in crew.report() and json.loads((tmp / "helper.json").read_text())["name"] == "standin"
        # local models switched off: nothing is looked up
        helper.reset()
        with mock.patch.object(models, "local_settings", lambda: None), mock.patch.object(helper, "laptops", side_effect=AssertionError):
            assert helper.where() == ""
    helper.reset()
    print("helper ok: on, off, too slow, broken answers, off half way; practice doesn't use it")


if __name__ == "__main__":
    main()
# Cups_Y1106
