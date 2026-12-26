"""Applying by herself each day: locked until her last look passes its test, never past a question, never twice.
Practice sites on this machine only.

  python -m tests.test_daily_apply
"""
import subprocess
import tempfile
from contextlib import ExitStack
from pathlib import Path
from unittest import mock

from lulu import apply, crew, daily_apply as D, freebrowser, leads, models, ollama, store, ui, vault
from tests import practice as P

ASK = (ui.confirm, ui.form, ui.say, ui.preview)          # the practice applicant answers these; here nobody is there
LOCAL = models.Route("local", "small")


def plain():
    """A form with nothing on it that only the owner may answer (salary and relatives always ask)."""
    s = P.Site("lever")
    s.form = "\n".join(x for x in s.form.splitlines() if "salary expectations" not in x and "any relatives" not in x)
    return s


class Chat:
    """A chat that is open while she works: nothing may reach it."""
    def __init__(self): self.got = []
    def ask(self, *a, **k): self.got.append(a); return "yes"
    def emit(self, e): self.got.append(e)
    def preview(self, *a): self.got.append(a)


def result(noticed, bad=100, objected=3, good=100):
    return subprocess.CompletedProcess([], 0, f"x\nsmall: objected to {objected} of {good} correct forms (4 answers); noticed {noticed} of {bad} wrong boxes; 0.4s a box, seeds 1-2\n", "")


def world(cm, sites, chat):
    rows = [{"company": f"Acme {i}", "role": "Perception Intern", "location": "Boston", "url": s if isinstance(s, str) else s.url, "posted": "", "score": 5} for i, s in enumerate(sites)]
    store.save("job_links", {"date": store.today(), "links": rows, "done": [], "failed": []})
    for t, n, v in [(leads, "DIGESTS", Path(tempfile.mkdtemp())), (models, "route", lambda *a: LOCAL), (ui, "confirm", ASK[0]), (ui, "form", ASK[1]), (ui, "say", ASK[2]), (ui, "preview", ASK[3]),
                    (ui, "_default", chat), (freebrowser, "running", lambda: False), (ollama, "training_now", lambda: False), (D, "HOURS", range(24))]:
        cm.enter_context(mock.patch.object(t, n, v))


def test_lock():
    with P.applicant(auto=True) as log, ExitStack() as cm:
        world(cm, [], None)
        ran = []
        cm.enter_context(mock.patch.object(D, "day", lambda log: ran.append(1)))
        bench = cm.enter_context(mock.patch.object(subprocess, "run", return_value=result(94)))
        for _ in range(3):                                                     # 94%: locked, and not tried again until lucky
            D._once(print, lambda: False)
        assert bench.call_count == 1 and not ran and "Locked" in D.status()["says"] and "94 of 100" in D.status()["says"]
        with mock.patch.object(crew, "FITS", "another wording", create=True):  # an improved check: tested the next day, then open
            store.load("daily_apply")["test_tried"] = "yesterday"
            bench.return_value = result(95)
            D._once(print, lambda: True)
            assert bench.call_count == 1, "tested while she was busy"
            D._once(print, lambda: False)
            assert bench.call_count == 2 and not ran and any("passed its test" in x for x in log["notified"])
            for _ in range(3):
                D._once(print, lambda: False)
            assert ran == [1] and D.status()["says"].startswith("On.")         # once a day
            for no in (dict(target=models, attribute="route", new=lambda *a: models.Route("local", "another model")),):
                with mock.patch.object(**no):
                    assert not D.passed()
            D.switch(False); D._save(done="")
            D._once(print, lambda: False)
            D.switch(True); apply.auto_submit(False)
            D._once(print, lambda: False)
            assert ran == [1] and "Waiting" in D.status()["says"]
            apply.auto_submit(True)
        assert not D.passed()                                                  # back to the old wording: locked
        for out in (result(20, 20), subprocess.CompletedProcess([], 1, "", "it broke")):   # too few forms, or no result at all
            store.save("daily_apply", {})
            bench.return_value = out
            assert not D.test(lambda *_: None)


def test_choose():
    rows = [{"company": f"{r[:3]}{i}", "role": r, "url": f"https://x.example/{r[:3]}{i}"} for r in ("Robotics Intern", "Deep Learning Intern", "Software Engineer Intern") for i in range(20)]
    got = D.choose(rows, {}, 10)
    n = [sum(leads.field(x["role"]) == f for x in got) for f in leads.SHARE]
    assert n == [5, 3, 2] and len({x["company"] for x in got}) == 10, n
    assert not {x["url"] for x in got} & {x["url"] for x in D.choose(rows, {leads._same(x["url"]): "" for x in got}, 10)}
    assert len(D.choose([{**rows[0], "url": f"https://x.example/{i}"} for i in range(5)], {}, 10)) == 1       # one per company


def test_day():
    good, again = plain(), plain()
    captcha, login, new = (P.Site(n) for n in ("guard", "workday", "lever"))
    chat = Chat()
    with P.applicant(auto=True) as log, ExitStack() as cm:
        world(cm, [good, captcha, login, again, new], chat)
        cm.enter_context(mock.patch.object(D, "passed", lambda: True))
        D._save(tried={leads._same(again.url): "started, not finished"})       # cut off after pressing Submit, maybe: never again by herself
        with ui.alone():
            said = D.day(lambda *_: None)
        left = {x["url"] for x in store.load("job_links")["links"]}
        assert len(good.sent) == 1 and not (captcha.sent or login.sent or again.sent or new.sent or login.accounts), (said, store.load("daily_apply")["tried"])
        assert left == {captcha.url, login.url, again.url, new.url} and "salary expectations" in D.needs(new.url) and not chat.got, (left, chat.got)
        assert "haven't said yet" in D.needs(login.url) and "needs you" in leads.report(), D.needs(login.url)
        assert said.startswith("Today I applied to 1 job by myself: Acme 0. 3 need you") and log["notified"][-1] == said, said
        assert P.LOGIN["password"] not in repr(store.load("daily_apply"))
        with ui.alone():
            assert D.day(lambda *_: None) == "" and len(good.sent) == 1


def test_doubt():
    """What would be a question in a chat is left to the owner; nothing is sent, nothing counts as declined."""
    s = plain()
    with P.applicant(auto=True) as log, ExitStack() as cm:
        world(cm, [s], None)
        cm.enter_context(mock.patch.object(D, "passed", lambda: True))
        cm.enter_context(mock.patch.object(crew, "second_look", lambda rows, job, sure=False: [(0, "“x” may not answer this")]))
        with ui.alone():
            D.day(lambda *_: None)
        assert not s.sent and "needs your look" in D.needs(s.url) and "may not answer" in D.needs(s.url), D.needs(s.url)
        assert not any("declined" in r["Status"] for r in log["rows"])


def test_limits():
    with P.applicant(auto=True), ExitStack() as cm:
        world(cm, [f"https://x.example/{i}" for i in range(40)], None)
        cm.enter_context(mock.patch.object(D, "passed", lambda: True))
        run = cm.enter_context(mock.patch.object(apply, "run", return_value="Submitted: x"))
        D.day(lambda *_: None); D.day(lambda *_: None)
        assert run.call_count == D.PER_DAY
        store.save("daily_apply", {}); run.reset_mock(); run.return_value = "Stopped before finishing: a CAPTCHA"
        D.day(lambda *_: None); D.day(lambda *_: None)
        assert run.call_count == D.TRIES
        store.save("daily_apply", {}); run.reset_mock(); run.side_effect = lambda *a, **k: D.switch(False) and "" or "Submitted: x"
        D.day(lambda *_: None)
        assert run.call_count == 1                                             # switched off in the middle: the rest isn't started


if __name__ == "__main__":
    import sys
    for t in [globals()[n] for n in sys.argv[1:]] or (test_lock, test_choose, test_limits, test_day, test_doubt):
        t()
    print("daily apply ok: locked until the test passes, 10 a day over the fields, any question is left to the owner, nothing twice")
# Cups_Y1106
