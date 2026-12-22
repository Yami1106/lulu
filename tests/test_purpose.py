"""An email keeps the reason it was asked for. Made-up people; no model. Run: python -m tests.test_purpose"""
from unittest import mock

from lulu import compose, confidential, grammar, llm, persona, purpose, style

ASK = "wite a mail to university regarding the phd openings and mention my profile in brief however the mail must be proffessional"
FACTS = "- M.S. Robotics, Example University, current student, NOT graduated yet, finishing May 2027, GPA 3.9/4.0"
# The shape of the draft that failed: a stranger's name, all profile, no question, no sign-off.
PROFILE_ONLY = ("Dear Professor Rivera,\n\nI hope this message finds you well. I am Alex Chen, pursuing MS Robotics. I am writing to "
                "express my interest in a PhD at your institution.\n\nI completed my B.Tech with a robot project.\n\n"
                "My experience includes workshops on embedded systems and mentoring students in a competition.")
GOOD = ("Dear Admissions Committee,\n\nI am writing to ask about the PhD openings in robotics. I am a current master's student with a "
        "GPA of 3.9.\n\nCould you tell me which positions are open and how to apply?\n\nBest regards,\nAlex Chen")
OLD = [{"subject": "Plan of study", "audience": "professor", "text": "Dear Professor Rivera,\n\nPlease sign the form for Kestrel Hall.\n\nAlex"}]


def main():
    assert compose.detect(ASK, None) == ("draft_in_my_style", {"request": ASK, "kind": "email"})      # typos and all
    for q, topic, form, inquiry in [
            (ASK, "the PhD openings", "about", True),
            ("write an email to Professor Lee asking to meet next week", "meet next week", "to", True),
            ("write a mail asking him if he could review my draft", "you could review my draft", "if", True),
            ("write a mail to the team telling them that the meeting moved to 3pm", "the meeting moved to 3pm", "about", False)]:
        with mock.patch.object(purpose, "owner_facts", return_value=FACTS):
            b = purpose.brief(q)
        assert (b.topic, b.form, b.inquiry) == (topic, form, inquiry), (q, b)

    b = purpose.Brief(ASK, "the PhD openings", "about", True, FACTS, OLD)
    assert purpose.missing(GOOD, b, "Alex Chen") == {}, purpose.missing(GOOD, b, "Alex Chen")
    assert set(purpose.missing(PROFILE_ONLY, b, "Alex Chen")) == {"ask", "signoff", "name"}
    assert "numbers" in purpose.missing(GOOD.replace("3.9", "3.2"), b, "Alex Chen")
    assert "student" in purpose.missing(GOOD.replace("a current master's student", "a recent graduate"), b, "Alex Chen")
    for claim, bad in [("I have earned an M.S. degree in Robotics", 1), ("I hold a master's in Robotics", 1), ("I am a recent graduate", 1),
                       ("I am completing my M.S. in May 2027", 0), ("I completed my B.Tech and am pursuing an MS", 0)]:
        assert bool(purpose._GRADUATED.search(claim)) == bool(bad), claim
    assert "leak" in purpose.missing(GOOD.replace("in robotics", "near Kestrel Hall"), b, "Alex Chen")
    fixed = purpose.patch(PROFILE_ONLY, b, "Alex Chen")
    assert not purpose.missing(fixed, b, "Alex Chen"), fixed
    assert fixed.startswith("Dear Professor,") and "how I can apply?" in fixed and fixed.endswith("Alex Chen")
    assert purpose.patch(GOOD, b, "Alex Chen") == GOOD                                   # a good draft isn't touched

    # the whole writer: fixed by a second try, and still right when the model never learns
    prof = {"per_1000_words": dict.fromkeys(("em_dash", "semicolon", "exclamation", "contractions"), 0), "greetings": [], "signoffs": [],
            "sentence_words": {"median": 14}, "samples": {"emails": 5}, "ai_markers_from_your_ai_docs": []}
    for replies, want in [([PROFILE_ONLY, GOOD], "which positions are open"), ([PROFILE_ONLY] * 9, "how I can apply?")]:
        seen, it = [], iter(replies)
        def ask(task, prompt, **kw):
            seen.append(prompt); return next(it)
        with mock.patch.object(llm, "ask", ask), mock.patch.object(style, "profile", return_value=prof), \
             mock.patch.object(style, "similar", return_value=OLD), mock.patch.object(style, "lint", return_value=[]), \
             mock.patch.object(purpose, "owner_facts", return_value=FACTS), \
             mock.patch.object(persona, "owner", return_value={"name": "Alex Chen"}), \
             mock.patch.object(grammar, "proofread", side_effect=lambda t, keep="": {"text": t}), \
             mock.patch.object(confidential, "assert_clean"):
            out = style.draft(ASK)["text"]
        assert want in out and "Rivera" not in out and out.endswith("Alex Chen"), out
        assert "PhD openings" in seen[0] and FACTS in seen[0] and "Rivera" not in seen[0]     # told why, with facts, no old names

    # a follow-up ("more professional") may not drop the question
    assert purpose.lost(PROFILE_ONLY, GOOD) == ["the question to the reader", "the sign-off"] and purpose.lost(GOOD, GOOD) == []
    outs = iter([PROFILE_ONLY, GOOD])
    with mock.patch.object(style, "_rewrite", side_effect=lambda *a: {"text": next(outs), "issues_left": []}) as rw:
        assert style.rewrite(GOOD, "more formal")["text"] == GOOD and "Keep the question" in rw.call_args[0][1]

    typed = compose.with_own_words({"request": "Introduce the owner to a university"}, ASK)["request"]
    assert typed.startswith(ASK) and "Introduce the owner" in typed                     # the chat model can't lose the point
    print("purpose ok: found in the request, up front and asked for in every draft, no strangers, no made-up numbers")


if __name__ == "__main__":
    main()
# Cups_Y1106
