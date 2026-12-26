"""The crew's two ends of an application (lulu/doors.py, lulu/gategen.py): Spirit signs in or makes the
account, Lac reads every box back and presses Submit after the owner's yes.

  python -m tests.test_doors
"""
import tempfile
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from unittest import mock

from lulu import accounts, apply, crew, doors, formgym, gategen, llm, store, ui
from tests import practice as P


def portal(a):
    seed, file = a
    doors.FILE = Path(file)
    return formgym.apply_portal(gategen.Portal(seed, 1, exam=True))


def variant(seed, **want):
    """The first portal from `seed` on with these traits."""
    return next(p for s in range(seed, seed + 4000) if all(getattr(p := gategen.Portal(s, 1), k) == v for k, v in want.items()))


def main():
    tmp = Path(tempfile.mkdtemp())
    with mock.patch.object(store, "load", lambda *a: {}), mock.patch.object(doors, "FILE", tmp / "doors.json"):
        m = doors.train(gategen.buttons(1, 8000, 1, False), gategen.buttons(2, 2000, 1, True))
        assert m["kept"] and m["right"] > .8 and m["right_when_sure"] >= .98, m
        b = lambda t, does="", **k: {"text": t, "does": does, "disabled": False, "link": False, "href": "", "submit": True, "section": "", **k}
        # in doubt, a button on a filled form counts as the last one: the owner is asked first
        for t in ("Send it off", "Lodge my application", "Zorp", "Finish up"):
            assert doors.might_send(b(t)), t
        assert not doors.might_send(b("Next", "next")) and not doors.might_send(b("Onwards", way="remembered")) and doors.might_send(b("Send all", way="remembered"))
        assert doors.likely_last([b("Help"), b("Lodge my application")])["text"] == "Lodge my application" and doors.likely_last([b("Back", "back"), b("Send feedback", link=True, href="https://x.test/f")]) is None
        f = lambda label, kind="text", section="": {"label": label, "kind": kind, "section": section, "name": "", "placeholder": "", "required": True}
        si, cr = b("Sign In", "sign_in"), b("Create Account", "create")
        assert doors.gate([f("Email"), f("Password", "password")], [si], "") == "password" and doors.gate([f("Email")], [si], "") == "email"
        assert doors.gate([], [si, cr], "Sign in or create an account to apply.") == "choice"
        assert doors.gate([], [si, b("Apply", "apply")], "Already have an account?") == "" and doors.gate([], [si], "Perception Intern in Boston") == "", "a Sign In in the menu isn't a door"
        assert doors.gate([f("Email"), f("Phone")], [b("Submit", "submit")], "") == ""
        assert not doors.creating([f("Password", "password")], [si]) and doors.creating([f("Password", "password")], [cr]) and doors.creating([f("P", "password"), f("Q", "password")], [si])
        assert all(doors.NOT_FOUND.search(t) for t in gategen.MISSING) and not doors.NOT_FOUND.search("Wrong password. Please try again.") and all(apply.EXISTS.search(t) for t in gategen.TAKEN)

    # whole portals, last buttons in wordings the learner never saw
    with ProcessPoolExecutor(4) as ex:
        rows = list(ex.map(portal, [(s, str(tmp / "doors.json")) for s in range(500, 512)]))
    bad = [(r["seed"], r["way"], r["last"], r["wrong"], r["bad"], r["out"][:160]) for r in rows if not r["in"] or not r["sent"] or r["wrong"] or r["bad"]]
    assert not bad, bad
    assert not any(r["password_shown"] for r in rows) and {r["way"] for r in rows} == {"sign first", "new first", "choice", "email first"} and any(r["rewrite"] for r in rows)

    # the owner's order: sign in first; make the account only when there is none
    for r in rows:
        assert r["calls"][0] == ("/known" if r["way"] == "email first" else "/signin"), r
        assert r["told"] == r["old"], r

    # an older account there: the phone is told, and the older password from Settings gets in
    for vague in (True, False):
        r = formgym.apply_portal(variant(1, way="sign first", registered=True, old=True, vague=vague, last="Submit"))
        assert r["in"] and r["sent"] and r["told"] == 1 and r["calls"].count("/signin") == 2 and r["calls"].count("/create") == int(vague), r
    # no older one: told once, typed once, nothing made, nothing sent
    p = variant(1, way="sign first", registered=True, old=True, vague=False)
    with mock.patch.object(P, "applicant", lambda older="", f=P.applicant: f()):
        r = formgym.apply_portal(p)
    assert r["told"] == 1 and r["calls"] == ["/signin"] and "password is wrong" in r["out"], r

    # the login file: one site's own password, never shown, and a refused one is remembered
    with P.applicant() as log:
        u = "https://acme.wd5.myworkdayjobs.com/en-US/x"
        accounts.mark_wrong(u)
        assert accounts.was_wrong(u) and accounts.status()["wrong"] == ["acme.wd5.myworkdayjobs.com"]
        accounts.save_own(u, "old1")
        assert accounts.load(u)["password"] == "old1" and accounts.load("https://b.test/")["password"] == P.LOGIN["password"] and not accounts.was_wrong(u)
        assert "old1" not in repr(accounts.status()) and b"old1" not in accounts.FILE.read_bytes() and accounts.FILE.stat().st_mode & 0o77 == 0
        accounts.save(**P.LOGIN)
        assert accounts.load(u)["password"] == "old1"
        for bad in ("https://accounts.google.com", "not a site", ""):
            try:
                accounts.save_own(bad, "x"); raise SystemExit(f"accepted {bad!r}")
            except ValueError:
                pass
        accounts.forget_own("acme.wd5.myworkdayjobs.com")
        assert accounts.load(u) == P.LOGIN
    for t in gategen.WRONG:
        assert doors.WRONG.search(t) and not doors.EITHER.search(t) and not doors.NOT_FOUND.search(t), t
    assert all(doors.EITHER.search(t) and not doors.NOT_FOUND.search(t) for t in gategen.VAGUE)

    # said no: nothing goes out
    p = variant(1, way="new first", confirm=True, old=False)
    with mock.patch.object(P, "applicant", lambda older="", f=P.applicant: f(approve=False)):
        r = formgym.apply_portal(p)
    assert not p.sent and "declined" in r["out"], r["out"]

    # a pop-up after Submit that asks for a declaration isn't a formality: the owner's
    p = variant(1, way="new first", confirm=True, old=False)
    p.page = p.page.replace("You can\\\'t change it afterwards.", "I certify that all of this is true.")
    assert "I certify" in p.page
    r = formgym.apply_portal(p)
    assert not p.sent and "one more thing" in r["out"], r["out"]

    # Lac and Lulu: only shown to the owner, never changed; no model, no claims
    rows = [("City", "Perception Intern"), ("Why us?", "I like robots.")]
    with mock.patch.object(llm, "ask_json", lambda task, prompt, model, **k: model(fits="City -> Answer: Perception" not in prompt)):
        assert [i for i, _ in crew.second_look(rows, "x")] == [0]
    reads = lambda who: mock.patch.object(llm, "ask_json", lambda task, prompt, model, **k: model(about="work", company_wanted=who, fits=True))
    long = "I have wanted to work at Globex for years, since it builds the robots I like best."
    with reads("Globex"):                                        # she says it fits, but it names another company
        assert crew.second_look([("Why us?", long)], "Intern at Acme") and not crew.second_look([("Why us?", long)], "Intern at Globex")
    with reads("none"):                                          # or it was never finished
        assert crew.second_look([("Why us?", long + " I made [describe a project].")], "Intern at Acme") and not crew.second_look([("Why us?", long)], "Intern at Acme")
    with mock.patch.object(llm, "ask_json", side_effect=RuntimeError("away")):
        assert crew.second_look(rows, "x") == []
    assert crew.misfit({"kind": "text", "label": "City"}, "undefined") and crew.misfit({"kind": "textarea", "label": "Why us?"}, "I admire [Company Name].") and not crew.misfit({"kind": "text", "label": "Suffix"}, "None")
    print(f"doors ok: {m['right']:.0%} of unseen button wordings right; 12 portals entered, checked and submitted; nothing sent without a yes")


if __name__ == "__main__":
    main()
# Cups_Y1106
