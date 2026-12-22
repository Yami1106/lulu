"""Emails and documents go to the "in your voice" writer, decided in code, and its text reaches
the owner exactly as it came out.

  python -m tests.test_compose
"""
from types import SimpleNamespace as NS
from unittest import mock

from lulu import chat, compose, style

LAST = "Luke,\n\nDidn\u2019t see you in a while. How about coffee on Saturday?\n\nLet me know.\nAshish"
PASTED = ("Subject: Project Update Meeting\n\nHi Luke,\n\nI hope you're well. Could we meet Thursday at 2 PM "
          "to go over the project timeline and next steps? If that time doesn't work for you, please "
          "suggest another.\n\nBest regards,\nAshish\n\n\nrewrite this in my style")


def test_detect():
    rw, dr = "rewrite_in_my_style", "draft_in_my_style"
    cases = [  # (message, last draft in the chat, expected tool or None)
        (PASTED, None, rw),
        ("Rewrite the email once again", LAST, rw),
        ("Slight mire professionally", LAST, rw),
        ("now i want you to rewrite an email to Luke again", LAST, rw),
        ("write a mail which has over 50 words total", LAST, rw),
        ("make it shorter", LAST, rw),
        ("write an email to Professor Gajera asking for a meeting next week", LAST, dr),
        ("write an email to Professor Gajera asking for a meeting next week", None, dr),
        ("draft a statement of purpose for the robotics masters at CMU", None, dr),
        ("Hey,\n\nThanks for the invite to the hackathon on Friday, unfortunately I have an exam that "
         "week so I will not be able to come.\n\nreply to this saying i will come next time", None, dr),
        ("make it shorter", None, None),
        ("did i get any email from Luke?", LAST, None),
        ("summarize this email", LAST, None),
        ("what is my cgpa", LAST, None),
        ("hi lulu how are you", LAST, None),
        ("add a meeting with Luke on Saturday at 10 to my calendar", LAST, None),
    ]
    for msg, last, want in cases:
        got = compose.detect(msg, last)
        assert (got and got[0]) == want, (msg, got)
    name, args = compose.detect(PASTED, None)
    assert args["text"].startswith("Subject: Project Update") and args["text"].endswith("Ashish"), args
    assert args["how"] == "", args
    _, args = compose.detect("write a mail which has over 50 words total", LAST)
    assert args["text"] == LAST and "50 words" in args["how"], args
    assert compose.detect("write an email", LAST, has_attachments=True) is None
    print("detect ok: rewrites, follow-ups, new drafts and replies routed; questions left to the model")


def test_reply_and_last_draft():
    out = "Luke,\n\nCoffee Saturday?\n\nAshish\n\n(Spelling and grammar check: spelling fixed: teh -> the)\n(Remaining style flags: x)"
    assert compose.strip_notes(out) == "Luke,\n\nCoffee Saturday?\n\nAshish"
    r = compose.reply(out)
    assert r.startswith("```text\nLuke,") and r.endswith("(Remaining style flags: x)") and "Spelling and grammar" in r, r
    msgs = [{"role": "user", "content": "hi"},
            {"role": "assistant", "content": [{"type": "tool_use", "id": "t1", "name": "draft_in_my_style", "input": {}}]},
            {"role": "user", "content": [{"type": "tool_result", "tool_use_id": "t1", "content": out}]},
            {"role": "assistant", "content": [{"type": "text", "text": "shown"}]}]
    assert compose.last_draft(msgs) == "Luke,\n\nCoffee Saturday?\n\nAshish"
    assert compose.last_draft(msgs[:1]) is None
    print("reply ok: draft in a copyable block, check line under it; last draft found in history")


class Hooks(chat.Hooks):
    def __init__(self):
        self.said = []
    def text(self, t):
        self.said.append(t)


def _lulu():
    with mock.patch.object(chat.store, "profile_text", return_value=""), \
         mock.patch.object(chat.store, "notes_public", return_value=""):
        lulu = chat.Lulu()
    lulu._with_recall = lambda user, content: content
    return lulu


def test_chat_routes_without_model():
    """A routed request runs the writer and never asks the chat model."""
    lulu, h = _lulu(), Hooks()
    tool_out = "Hi Professor,\n\nCan we meet next week?\n\nAshish\n\n(Spelling and grammar check: grammar fixed: \"a\" -> \"an\")"
    with mock.patch.object(chat, "_run_tool", return_value=tool_out) as run, \
         mock.patch.object(chat.llm, "_create", side_effect=AssertionError("chat model must not run")):
        lulu.turn("write an email to Professor Gajera asking to meet next week", h)
    run.assert_called_once()
    assert run.call_args[0][0] == "draft_in_my_style"
    assert h.said == [compose.reply(tool_out)], h.said
    # the follow-up rewrites that draft, again without the chat model
    with mock.patch.object(chat, "_run_tool", return_value="Hi Professor,\n\nCould we meet?\n\nAshish") as run, \
         mock.patch.object(chat.llm, "_create", side_effect=AssertionError("chat model must not run")):
        lulu.turn("slightly more professional", h)
    name, args = run.call_args[0]
    assert name == "rewrite_in_my_style" and args["text"] == "Hi Professor,\n\nCan we meet next week?\n\nAshish", args
    print("chat ok: routed drafts and follow-ups skip the chat model")


def test_model_called_writer_shown_verbatim():
    """When the model picks the writer itself, the writer's text is still shown as is."""
    lulu, h = _lulu(), Hooks()
    tool_out = "There\u2019s a new spot downtown, I think you\u2019d enjoy it.\n\nAshish"
    first = NS(content=[NS(type="tool_use", id="t1", name="rewrite_in_my_style",
                           input={"text": "There's a new place downtown you'd like.", "kind": "email"})],
               stop_reason="tool_use", usage={})
    calls = []
    def create(*a, **kw):
        calls.append(1)
        assert len(calls) == 1, "no second model call to retype the draft"
        return first
    with mock.patch.object(compose, "detect", return_value=None), \
         mock.patch.object(chat, "_run_tool", return_value=tool_out), \
         mock.patch.object(chat.llm, "_create", side_effect=create), \
         mock.patch.object(chat.llm, "text_of", return_value=""):
        lulu.turn("hmm can you make that sound like me", h)
    assert h.said == [compose.reply(tool_out)] and "—" not in h.said[0], h.said
    print("verbatim ok: the model's writer call is shown untouched (no em dash put back)")


def test_stock_phrases():
    t = ("Luke,\n\nIt\u2019s been a while since we last connected. Let me know if that works for you. "
         "Looking forward to hearing from you.\n\nBest regards,\nAshish")
    issues = [i for i in style.lint(t) if i.startswith("Stock phrase")]
    assert len(issues) == 3, issues
    kept = style.lint(t, allow="Looking forward to hearing from you, it's been a while since we last connected")
    assert len([i for i in kept if i.startswith("Stock phrase")]) == 1, kept
    print("stock phrases ok: flagged unless the owner wrote them")


def test_length():
    assert style.length_target("write a mail which has over 50 words total") == (51, None)
    assert style.length_target("keep it under 100 words") == (None, 100)
    assert style.length_target("make it shorter") == (None, None)
    src = "Hi Luke,\n\nCoffee this Saturday downtown?\n\nAshish"
    longer = "Hi Luke,\n\nHow are you? " + "It would be good to catch up properly. " * 6 + "Coffee this Saturday downtown?\n\nAshish"
    made_up = "Hi Luke,\n\nCoffee this Saturday at 10 a.m. near Main Street, around noon? " + "word " * 50 + "\n\nAshish"
    text, note = style._fit_length(src, "over 50 words", lambda ask: longer, source=src)
    assert text == longer and note is None, note
    text, note = style._fit_length(src, "over 50 words", lambda ask: made_up, source=src)
    assert text == src and "made things up" in note and "noon" in note, note
    print("length ok: retried to the asked length; made-up times and names thrown away")


def main():
    test_length(); test_detect(); test_reply_and_last_draft(); test_chat_routes_without_model()
    test_model_called_writer_shown_verbatim(); test_stock_phrases()
    print("ALL COMPOSE TESTS PASSED")


if __name__ == "__main__":
    main()
# Cups_Y1106
