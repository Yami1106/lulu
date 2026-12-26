"""Sending without asking: only when the whole crew accepts and 98-100% checks out against the owner's details.

  python -m tests.test_autosubmit
"""
from concurrent.futures import ThreadPoolExecutor
import subprocess
import sys
from itertools import count
from unittest import mock

from lulu import apply, crew, store, tailor
from tests import practice as P

asked = lambda log: [c for c in log["confirm"] if c["q"].startswith("Submit")]


def test_sends(name):
    site = P.Site(name)
    with P.applicant(auto=True) as log:
        out = apply.run(site.url)
        _, wrong = P.score(site.key, site.sent[0] if site.sent else {})
        assert out.startswith("Submitted") and "without asking" in out and not asked(log), (name, out, [c["detail"][:900] for c in asked(log)])
        assert len(site.sent) == 1 and not wrong, wrong
        rec = next(apply.SENT.iterdir())
        assert "All six agreed" in (rec / "answers.txt").read_text(encoding="utf-8") and (rec / "form.jpg").stat().st_size > 1000
        assert any("Applied to Acme" in x for x in log["notified"]) and "Sent without asking" in log["rows"][-1]["Notes"]
        assert P.LOGIN["password"] not in repr(log)


def test_asks(part=0, parts=1):
    """Each of these alone is enough for Lulu to ask first; a no then sends nothing."""
    turn = count()
    def run(why, *patches, site="greenhouse", auto=True):
        if next(turn) % parts != part:
            return
        s = P.Site(site)
        with P.applicant(auto=auto, approve=False) as log:
            for p in patches:
                p.start()
            try:
                out = apply.run(s.url)
            finally:
                for p in patches:
                    p.stop()
            assert out.startswith("Not submitted") and not s.sent and len(asked(log)) == 1, (why, out)
            assert why in asked(log)[0]["detail"], (why, asked(log)[0]["detail"][:700])
            assert not apply.SENT.exists()
    look = lambda f: mock.patch.object(crew, "second_look", f)
    real, first = apply.Application.next_button, apply.Application.put
    def away(rows, job, sure=False):
        raise OSError("model away")
    def site_fills(self, b, had):                               # the site wrote something of its own into a legal box
        self.lac["read"][("", "Will you require visa sponsorship?", "x", "select", ())] = ("Will you require visa sponsorship?", "No", "already on the page")
        return review(self, b, had)
    def many(n):
        def f(self, b, had):
            for i in range(n):
                self.lac["read"][("", f"Site extra {i}", f"x{i}", "text", ())] = (f"Site extra {i}", "x", "already on the page")
            return review(self, b, had)
        return f
    def model_wrote(self, f, value, why):
        return first(self, f, value, "a guess" if "Phone" in f["label"] else why)
    review = apply.Application.review
    R = lambda f: mock.patch.object(apply.Application, "review", f)
    run("Where: Acme", auto=False)                              # switched off: as it always was
    run("may not answer this", look(lambda rows, job, sure=False: [(0, "“x” may not answer this")]))
    run("her own model was away", look(away))
    run("not from your details", R(site_fills))
    run("answers come from you", R(many(2)))                    # under 98%
    run("isn't from your details", mock.patch.object(apply.Application, "put", model_wrote))
    run("nobody is sure what the button", mock.patch.object(apply.Application, "next_button", lambda self, fields: (b := real(self, fields)) and ({**b, "guess": True} if b["does"] == "submit" else b)))
    def moves(self):                                            # the page rewrites an answer after the crew agreed
        self.looks = getattr(self, "looks", 0) + (1 if self.alone_check else 0)
        return again(self) or int(self.looks == 1)
    again = apply.Application.recheck
    def reviewed(self, b, had):
        out = review(self, b, had)
        self.alone_check = True
        return out
    run("page changed an answer", mock.patch.object(apply.Application, "recheck", moves), mock.patch.object(apply.Application, "alone_check", False, create=True), R(reviewed))
    run("sponsor", mock.patch.object(tailor, "knockouts", lambda *a: ["They don't sponsor visas"]))
    run("cover letter says things", mock.patch.object(tailor, "true_letter", lambda *a: (a[0], "the cover letter says things your profile and resume don't")))


def test_small():
    """The letter keeps only true sentences; the switch is the owner's."""
    filler = "I am a robotics student and I enjoy building careful, well tested systems with other people. " * 5
    with P.applicant(auto=True):
        good, why = tailor.true_letter(filler + "I shipped 47 products. I know Kubernetes well. I built a SLAM demo.", "robotics student SLAM demo", "robots")
        assert not why and "47" not in good and "Kubernetes" not in good and "SLAM demo" in good, good
        assert tailor.true_letter("I shipped 47 products and led 12 teams there. " * 12, "robotics", "robots")[1]
        assert "unfinished" in tailor.true_letter(filler + "Dear [Company name],", "", "")[1]
        assert apply.auto_submit() and "without asking" in apply.sending_rule()
        assert not apply.auto_submit(False) and not apply.auto_submit() and "until you approve" in apply.sending_rule()
    try:
        with mock.patch("lulu.llm.ask_json", side_effect=OSError):
            assert crew.second_look([("City", "Boston")], "x") == []
            crew.second_look([("City", "Boston")], "x", sure=True)
        raise AssertionError("a check that didn't run must say so")
    except OSError:
        pass


if __name__ == "__main__":
    jobs = ["sends:greenhouse", "sends:ashby", "sends:workday", "asks:0", "asks:1", "asks:2", "small"]
    if len(sys.argv) > 1:
        kind, _, name = sys.argv[1].partition(":")
        {"sends": lambda: test_sends(name), "asks": lambda: test_asks(int(name or 0), 3 if name else 1), "small": test_small}[kind]()
        sys.exit()
    with ThreadPoolExecutor(4) as ex:                           # browsers are heavy: four at a time
        res = list(ex.map(lambda j: subprocess.run([sys.executable, "-m", "tests.test_autosubmit", j], capture_output=True, text=True, encoding="utf-8", errors="replace"), jobs))
    for j, r in zip(jobs, res):
        if r.returncode:
            print(j, "FAILED\n", r.stderr[-2500:])
    assert not any(r.returncode for r in res)
    print("auto-submit ok: sent alone only when all six accept and it all checks out; any doubt, failed check or odd button asks the owner")

# Cups_Y1106
