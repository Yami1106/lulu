"""Codes a site sends the owner: shown with the site's name, told to the phone, used once and kept nowhere; and v1, v2 version names."""
import importlib.util
import json
import re
import threading
import time
from pathlib import Path
from unittest import mock

from lulu import apply, codes, server, vault, version

BOX = {"kind": "form", "question": "Valley: 1 question for you", "fields": [{"id": "q0", "label": "Passcode", "required": True}],
       "about": {"site": "valley.example.com", "company": "Valley", "job": "Robotics Intern"}}
SIX = {**BOX, "fields": [{"id": f"q{n}", "label": f"Enter verification code digit {n} of six", "required": True} for n in range(1, 7)]}


def chat(patience=None):
    c = server.Conversation.__new__(server.Conversation)
    c.stop, c.pending, c.events, c.cond, c.busy, c.save, c.chat_id = threading.Event(), {}, [], threading.Condition(), True, lambda: None, "x"
    c.emit, c.patience = c.events.append, patience
    return c


def session(c):
    s = server.Session.__new__(server.Session)
    s.current, s.running, s.cond = c, {}, c.cond
    return s


def asked(c, ask):
    out = {}
    t = threading.Thread(target=lambda: out.update(got=c.ask(ask)), daemon=True)
    t.start()
    end = time.time() + 5
    while not codes.listing()["waiting"] and time.time() < end:
        time.sleep(.02)
    return t, out, codes.listing()["waiting"][-1]


def page_and_phone():
    told = []
    with mock.patch.object(vault, "notify", lambda text, title="", priority="", url="": told.append((text, title, priority, url))):
        c = chat({"first": 5, "then": .1, "missed": 0, "away": True})
        s = session(c)
        t, out, w = asked(c, SIX)
        assert (w["site"], w["company"], w["job"], w["length"], w["again"]) == ("valley.example.com", "Valley", "Robotics Intern", 6, False), w
        assert 500 < w["until"] - time.time() <= codes.WAIT, "ten minutes, though they were away for the question before"
        assert s.code(w["id"], "12345")[0] == 400 and s.code(w["id"], "<b>")[0] == 400 and t.is_alive(), "a code that can't be right is not typed in"
        assert s.code(w["id"], "482 913") == (200, {"ok": True})
        t.join(3)
        assert out["got"] == dict(zip([f"q{n}" for n in range(1, 7)], "482913")) and not c.patience["away"]
        assert s.code(w["id"], "482913")[0] == 409, "used once"
        assert "482913" not in json.dumps([c.events, codes.listing()]) and '"4"' not in json.dumps(c.events), "kept nowhere"
        assert codes.listing()["recent"][0]["state"] == "used" and not codes.listing()["waiting"]

        t, out, w = asked(c, BOX)                                 # the site refused it and asks again
        assert w["again"] and w["length"] == 0
        assert s.code(w["id"], "AB12CD")[0] == 200
        t.join(3)
        assert out["got"] == {"q0": "AB12CD"} and "AB12CD" not in json.dumps(c.events)

        with mock.patch.object(codes, "WAIT", 1.2), mock.patch.object(codes, "AGAIN", .3):      # nobody there
            assert c.ask(BOX) == "no" and c.patience["no_code"] and codes.listing()["recent"][0]["state"] == "missed"
            t0 = time.time()
            assert c.ask(BOX) == "no" and time.time() - t0 < 1.2, "the next one doesn't hold up the list as long"
        time.sleep(.2)
    assert len(told) == 4 and all(x[2] == "high" and x[3] == "/#codes" for x in told)
    assert told[0][0] == "Valley (valley.example.com) sent you a code for Robotics Intern. Tap to type it in. I wait 10 minutes.", told[0]
    assert "didn't take the last code" in told[1][0] and not re.search(r"482913|AB12CD", str(told))


def other_questions():
    """Only codes go to the page; a code can't answer another question."""
    c = chat()
    n = len(codes.listing()["recent"])
    t = threading.Thread(target=c.ask, args=({**BOX, "fields": [{"id": "a", "label": "Salary", "required": True}]},), daemon=True)
    t.start()
    time.sleep(.3)
    qid = next(iter(c.pending))
    assert not codes.listing()["waiting"] and session(c).code(qid, "123456")[0] == 409
    c.answer(qid, {"a": "1"})
    t.join(3)
    assert len(codes.listing()["recent"]) == n and c.events[-1]["answer"] == {"a": "1"}


def versions():
    spec = importlib.util.spec_from_file_location("v", Path(__file__).parents[1] / "scripts" / "version.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    n, one = m.merged("", "First", "2026-12-26")
    n2, two = m.merged(one, "Second", "2026-12-27")
    assert (n, n2) == (1, 2) and version.lines(two) == [(2, "2026-12-27", "Second"), (1, "2026-12-26", "First")]
    t = one
    for i in range(2, 12):
        _, t = m.merged(t, f"Change {i}", "2026-12-28")
    assert version.lines(t)[0][0] == 11 and t.index("**v11**") < t.index("**v9**"), "eleven comes after nine"
    import subprocess                                            # the updater reads the same file
    sed = re.search(r"name_of\(\).*?\| (sed .*?) \| head", (Path(__file__).parents[1] / "server" / "update.sh").read_text()).group(1)
    assert subprocess.run(["bash", "-c", sed + " | head -1"], input=t, text=True, capture_output=True).stdout.strip() == "v11"
    assert re.fullmatch(r"v\d+", version.current()["name"])


page_and_phone()
other_questions()
versions()
print("codes ok: named, told to the phone, used once, kept nowhere; versions count v1, v2, v3")
# Cups_Y1106
