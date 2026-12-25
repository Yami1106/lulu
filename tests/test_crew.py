"""The six specialists: trained together, heard together, learning from the owner, and never voting on
legal questions. Made-up applicant only.

  python -m tests.test_crew
"""
import random
import tempfile
from pathlib import Path
from unittest import mock

from lulu import answers as A
from lulu import crew, fieldnet, formgen, helper, llm, store, ways
from tests import practice

SITE = """<!doctype html><body><h2>About you</h2>
<label for=a>First name*</label><input id=a name=a required>
<div style="position:absolute;left:-9999px"><label for=h1>Company website (bots only)</label><input id=h1 name=h1 required></div>
<div style="opacity:0;height:0;overflow:hidden"><label for=h2>Phone</label><input id=h2 name=h2></div>
<label for=f>Phone</label><input id=f name=f style="opacity:.6">
<label for=v>Website (leave blank)</label><input id=v name=v>
<label for=u>Upload resume</label><input type=file id=u style="position:absolute;left:-9999px">
<div role=group aria-labelledby=g><span id=g>Gender</span><button type=button aria-pressed=false>Male</button><button type=button aria-pressed=true>Female</button><button type=button aria-pressed=false>Decline</button></div>
<div role=group aria-label=Format><button type=button>Bold</button><button type=button>Italic</button></div>
<div style="height:3000px"></div><label for=z>Zip code</label><input id=z name=z>
</body>"""


def rows(n, part, seed):
    """Boxes as the forms make them, without a browser."""
    out = []
    for i in range(n):
        for t in formgen.Form(seed + i, part=part).truth:
            kind = {"native-select": "select", "listbox": "combo", "cards": "radio", "pills": "choice"}.get(t["kind"], t["kind"])
            out.append(({"label": t["label"], "name": t["name"], "kind": kind, "placeholder": "", "help": "", "section": "Questions 1", "auto": "",
                         "options": [] if kind == "combo" else t["options"] or [], "required": t["required"]}, "none" if t["role"] in ("decoy", "open") else t["key"]))
    return out


def main():
    tmp = Path(tempfile.mkdtemp())
    F = {"preferred_name": "Lex", "first_name": "Alex", "city": "Springfield", "phone": "555-010-4477", "source": "Company website", "gender": None}
    with mock.patch.object(crew, "FILE", tmp / "crew.json"), mock.patch.object(crew, "BOARD", tmp / "crew" / "board.json"), mock.patch.object(fieldnet, "FILE", tmp / "none.json"), \
            mock.patch.object(formgen, "SPLIT", 1), mock.patch.object(helper, "where", lambda: ""), mock.patch.object(helper, "FILE", tmp / "helper.json"):
        # before any training: quiet, no crash
        q = {"label": "What name do you go by?", "kind": "text", "options": [], "required": True, "section": "", "name": "", "placeholder": ""}
        assert crew.key(q) == "" and crew.huddle(q, F) == ("", []) and "haven't trained" in crew.report()

        # training side by side, then the exam on wordings none has seen
        c, m = crew.train(rows(500, "train", 1), rows(400, "exam", 90000), workers=3)
        assert m["wordings"] >= 40 and set(m["alone"]) == set(crew.JOBS), m
        assert set(m["talked"]) == set(crew.JOBS) and m["together"] >= m["without_talking"] and bool(c.talk) == m["talk"], m      # they talk only when it helps
        assert m["precision"] >= 0.9 and m["together"] >= max(m["alone"].values()) - 0.03, m
        crew.save(c, {**m, "rows": 1, "night": "x"})
        again = crew.load()
        some = [f for f, _ in rows(5, "exam", 7)]
        assert [again.weigh(again.says(f))[:1] for f in some] == [c.weigh(c.says(f))[:1] for f in some], "saved and loaded the same"
        assert all(n in crew.report() for n in crew.JOBS)

        # never by vote: legal, consent, identity
        sure = lambda k: mock.patch.object(crew.Crew, "weigh", lambda self, s: [(k, 1e9, list(crew.JOBS))])
        for k in ("consent", "signature", "authorized", "sponsor", "never", "export", "birth"):
            with sure(k):
                assert crew.key(q) == "" and crew.huddle(q, F) == ("", []), k
        with sure("preferred_name"):
            assert crew.key(q) == "preferred_name"

        # a lean: it counts only when Lulu, reading it herself, says the same
        lean = mock.patch.object(crew.Crew, "weigh", lambda self, s: [("preferred_name", again.maybe, ["Doomking", "Mel", "Lac"]), ("first_name", 0.1, ["Haba"])])
        crew.load().cut = 1e9
        with lean:
            for n, want in ((2, "preferred_name"), (1, ""), (0, ""), (9, "")):        # candidates in alphabetical order: 1 first_name, 2 preferred_name
                with mock.patch.object(llm, "ask_json", lambda task, prompt, model, **k: model(number=n)):
                    assert crew.huddle(q, F)[0] == want, n
            with mock.patch.object(llm, "ask_json", side_effect=RuntimeError("no model")):
                assert crew.huddle(q, F)[0] == ""

        # the board: one answer from the owner teaches all of them
        with mock.patch.object(crew, "load", lambda: None):
            box = {"label": "How should we address you?", "kind": "text", "options": []}
            assert crew.key(box) == ""
            crew.heard(box, "", "Lex", F)
            assert crew.key(box) == "preferred_name"
            crew.heard({"label": "Fun fact", "kind": "text"}, "", "I juggle", F)
            for v in ("No", "Yes", "None", "No, never"):          # was learned as the veteran question (2026-12-25)
                crew.heard({"label": "Family employed by Acme?", "kind": "radio", "options": []}, "", v, F)
            crew.heard({"label": "Have you been convicted?", "kind": "radio", "options": ["Yes", "No"]}, "never", "No", F)
            assert list(crew.board()["means"]) == ["how should we address you"]
            opts = ["Job fair", "Our careers portal", "Friend"]
            assert crew.picked("source", F["source"], opts) == ""
            crew.heard({"label": "Source", "kind": "select", "options": opts}, "source", "Our careers portal", F)
            assert crew.picked("source", F["source"], opts) == "Our careers portal" and crew.picked("source", "Another fact", opts) == ""
            text = "I like robots because they turn math into motion, and I want to build ones that help people."
            crew.heard({"label": "Why do you want to work here?", "kind": "textarea"}, "", text, F, essay=True)
            assert crew.essay_like("Why do you want to work at Acme?") == text and crew.essay_like("Describe a hard bug") == ""
            with mock.patch("lulu.confidential.is_confidential", lambda t: True):
                crew.heard({"label": "Nickname used", "kind": "text"}, "", "Lex", F)
            assert "nickname used" not in crew.board()["means"], "protected work never reaches the board"

        # a box's own number isn't "the second school"
        with practice.applicant():
            box = {"label": "Expected graduation date", "kind": "text", "options": [], "required": True, "section": "Questions 2", "name": "cf[1]", "placeholder": ""}
            assert A.answer(box, A.facts()).value == "May 2027"
            assert A.answer({**box, "label": "GPA", "section": "Education 2"}, A.facts()).value == "3.7"

        # Lac
        assert crew.misfit({"kind": "email", "label": "Email"}, "Alex") and crew.misfit({"kind": "number", "label": "GPA"}, "three")
        assert not crew.misfit({"kind": "email", "label": "Email"}, "a@b.test") and not crew.misfit({"kind": "text", "label": "City"}, "Springfield")

        # Spirit: the last button, however it's worded
        from lulu import forms as fm
        assert fm.does("Finish") == "submit" and fm.does("Finish later") != "submit" and fm.does("Continue") == "next"

        # Spirit: what worked at other companies
        with mock.patch.object(store, "load", lambda n, d=None: {"a.test": [{"text": "Let's go"}], "b.test": [{"text": "Let's go"}, {"text": "Onwards"}]}):
            btn = lambda t: {"text": t, "does": "", "link": False, "href": ""}
            assert ways.elsewhere("https://c.test/x", [btn("Onwards"), btn("Let's go"), btn("Help")])["text"] == "Let's go"
            assert ways.elsewhere("https://c.test/x", [btn("Blog")]) is None

        # the page: what a person can't see stays empty, real boxes behind buttons don't
        from playwright.sync_api import sync_playwright
        from lulu import forms
        with sync_playwright() as p:
            b = p.chromium.launch(); page = b.new_page(); page.set_content(SITE)
            got = {f["name"] or f["label"]: f for f in forms.read(page)}; b.close()
        assert got["h1"].get("unseen") and got["h2"].get("unseen") and not any(got[n].get("unseen") for n in ("a", "f", "v", "z", "u")), got
        assert got["Gender"]["options"] == ["Male", "Female", "Decline"] and got["Gender"]["value"] == "Female" and "Format" not in got
        with practice.applicant():
            f = A.facts()
            assert all(A.answer(got[n], f) is A.SKIP for n in ("h1", "h2", "v")) and isinstance(A.answer(got["a"], f), A.Answer)
    print(f"crew ok: best alone {max(m['alone'].values()):.0%}, together {m['together']:.0%}; sure of {m['answers_share']:.0%} of unseen wordings, {m['precision']:.1%} right there")


if __name__ == "__main__":
    random.seed(0)
    main()
# Cups_Y1106
