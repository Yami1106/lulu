"""Documents and academic questions get their tool picked in code (lulu/router.py).

  python -m tests.test_router
"""
from unittest import mock

from lulu import chat, router

DOCS = [{"id": "a1", "title": "B.Tech consolidated transcript (all 8 semesters)", "kind": "undergraduate",
         "also": "undergrad grade card srm marksheet cgpa consolidated final", "name": "t.pdf",
         "mime": "application/pdf", "size": 1}]


def test_detect():
    with mock.patch.object(router.library, "listing", return_value=DOCS):
        assert router.document("can you give me the overall transcript for the undergraduate")[0] == "send_document"
        assert router.document("give me a summary of my undergraduate") is None
        assert router.document("what does my transcript say about semester 5") is None
    cases = {"give me a summary of my undergraduate": "undergraduate", "what was my sgpa in semester 5": "undergraduate",
             "what are my 12th marks": "school", "how many certificates do I have": "certificates",
             "who wrote my recommendation letters": "letters", "what is my masters gpa": "masters",
             "what is my cgpa": "summary"}
    for q, sec in cases.items():
        r = router.academics(q)
        assert r and r[1]["section"] == sec, (q, r)
    for q in ("write an email to my professor about my grades", "hi lulu", "add my exam to the calendar"):
        assert router.academics(q) is None, q
    print("detect ok: file requests -> send_document, questions -> academic_records")


class Hooks(chat.Hooks):
    def __init__(self):
        self.said = []
    def text(self, t):
        self.said.append(t)


def test_chat():
    with mock.patch.object(chat.store, "profile_text", return_value=""), \
         mock.patch.object(chat.store, "notes_public", return_value=""):
        lulu = chat.Lulu()
    lulu._with_recall = lambda u, c: c
    h = Hooks()
    with mock.patch.object(router.library, "listing", return_value=DOCS), \
         mock.patch.object(chat, "_run_tool", return_value="Shown to the owner in the chat (they can open or save it): "
                           "B.Tech consolidated transcript (all 8 semesters)") as run, \
         mock.patch.object(chat.llm, "_create", side_effect=AssertionError("no model for a file request")):
        lulu.turn("can you give me the overall transcript for the undergraduate", h)
    assert run.call_args[0][0] == "send_document"
    assert h.said == ["Here it is: **B.Tech consolidated transcript (all 8 semesters)**. Tap the card to open or save it."], h.said
    print("chat ok: the transcript is handed over without the chat model")


def main():
    test_detect(); test_chat()
    print("ALL ROUTER TESTS PASSED")


if __name__ == "__main__":
    main()
# Cups_Y1106
