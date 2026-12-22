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


def test_needs():
    """Plain questions get no tools and no profile; real requests get only their own (2026-12-22: she
    recited the profile for everything and answered a Python question with a certificate)."""
    docs = [*DOCS, {**DOCS[0], "id": "b2", "title": "Provisional and migration certificates with final grade cards", "also": "provisional degree"}]
    with mock.patch.object(router.library, "listing", return_value=docs):
        for q in ("What is the capital of Australia?", "hey lulu how are you", "Explain what a Kalman filter does", "what does a masters thesis usually need?",
                  "how do I file my taxes as a student?", "is it a good idea to take 4 courses in one semester?", "give me three ideas for dinner", "tell me a joke",
                  "translate 'see you at school' to Spanish", "I need help with a file in python, how do I read it?", "what's the difference between lidar and a depth camera?"):
            assert router.needs(q) == (set(), False), (q, router.needs(q))
            assert router.document(q) is None and router.academics(q) is None, q
        for q in ("can you open a file in python and get the final line", "share a report on SLAM", "I want a document template", "give me the file format", "I need a certificate for my SSL server"):
            assert router.document(q) is None, q
        for q in ("send me my provisional certificate", "give me my undergraduate transcript", "can I get the provisional certificate pdf"):
            assert router.document(q), q
        for q, tool, about in [("what internships should I apply to", "scan_jobs", True), ("what do I have on my calendar tomorrow", "calendar_events", False),
                               ("remember that I prefer mornings", "remember", False), ("what did we decide last week", "recall_past_chats", False), ("what is my cgpa", "academic_records", False)]:
            tools, p = router.needs(q)
            assert tool in tools and p == about, (q, tools, p)
        assert router.needs("what are my research interests?") == (set(), True)
        assert "calendar_events" in router.needs("yes, the second one", "move my meeting on friday")[0]          # follow-ups keep their tools
        assert router.needs("how are you", "move my meeting on friday") == (set(), False)
    print("needs ok: general questions get no profile, tools or documents; follow-ups keep theirs")


def test_prompt():
    """What the local model is really sent."""
    sent = []
    def create(task, **kw):
        sent.append(kw); return mock.Mock(content=[mock.Mock(type="text", text="ok")], stop_reason="end_turn", usage=None)
    with mock.patch.object(chat.store, "profile_text", return_value="PROFILE-SECRET"), mock.patch.object(chat.store, "notes_public", return_value=""), \
         mock.patch.object(chat.llm, "_create", create), mock.patch.object(chat.llm, "text_of", lambda r: "ok"), \
         mock.patch.object(chat.llm, "route_for", return_value=mock.Mock(backend="local")), mock.patch("lulu.chats.search", side_effect=AssertionError("no old chats")):
        lulu = chat.Lulu()
        lulu.turn("What is the capital of Australia?", Hooks()); lulu.turn("what are my research interests?", Hooks()); lulu.turn("tell me a joke", Hooks())
    has = ["PROFILE-SECRET" in repr(kw["system"]) for kw in sent]
    assert has == [False, True, False] and not any(kw.get("tools") for kw in sent), has
    print("prompt ok: the profile is only sent with questions about the owner")


def test_application():
    """Applying always runs the real tool, and its outcome is reported as it is (2026-12-22: the model
    claimed it had "integrated" the resume and asked the owner to upload the PDF)."""
    url = "https://jobs.example.com/acme/1"
    for q in (f"apply to {url}", f"can you fill this application {url}.", f"{url} apply for me please"):
        assert router.application(q) == ("apply_to", {"url": url}), q
    for q in ("try again", "ok try that again", "upload my resume yourself", "please continue the application", "you upload it"):
        assert router.application(q, {"url": url, "resume": "a.pdf"}) == ("apply_to", {"url": url, "resume": "a.pdf"}), q
        assert router.application(q) is None, q
    for q in (f"should I apply to {url}?", f"draft a cover letter to apply for {url}", f"don't apply to {url} yet", f"what does {url} say"):
        assert router.application(q, {"url": url}) is None, q
    for q in ("thanks", "what is SLAM", "my name is on it again?"):
        assert router.application(q, {"url": url}) is None, q
    stopped = "Stopped before opening the form: your resume file couldn't be prepared (x). Nothing was filled or sent."
    with mock.patch.object(chat.store, "profile_text", return_value=""), mock.patch.object(chat.store, "notes_public", return_value=""), \
         mock.patch.object(chat, "_run_tool", return_value=stopped) as run, mock.patch.object(chat.llm, "_create", side_effect=AssertionError("no model")):
        lulu, h = chat.Lulu(), Hooks()
        lulu.turn(f"apply to {url}", h); lulu.turn("try again", h)
    assert [c.args for c in run.call_args_list] == [("apply_to", {"url": url})] * 2 and all(t.startswith(stopped) for t in h.said), h.said
    print("application ok: the real tool runs, and its own outcome is shown")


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
    test_detect(); test_needs(); test_prompt(); test_application(); test_chat()
    print("ALL ROUTER TESTS PASSED")


if __name__ == "__main__":
    main()
# Cups_Y1106
