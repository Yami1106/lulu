"""Documents on request: matching, only-when-asked, vault, and serving. Run: python -m tests.test_library"""
import os
import tempfile
import threading
import urllib.error
import urllib.request
from pathlib import Path
from types import SimpleNamespace as NS

from lulu import chat, library, llm, server, store, ui

YES = ["give me my provisional certificate", "send me the PDF of my transcript", "can I get a copy of Dr Rivera LOR",
       "Can you show me the degree certificate document", "I need my 10th marksheet", "share all my LORs",
       "do you have the pdf of my degree?", "Get me my transcript"]
NO = ["what grades did I get in semester 5", "what does Dr Rivera say in the letter", "tell me about my undergraduate degree",
      "show me my grades", "what is my CGPA", "did I get a certificate from Red Hat", "show my undergrad subjects",
      "which certificates do I have", "I want to get a masters degree", "write a letter to my landlord"]


class Window:
    def __init__(self): self.events = []
    def emit(self, e): self.events.append(e)


def reply(*blocks, stop="end_turn"):
    return NS(content=list(blocks), stop_reason=stop, usage={})


def main():
    assert [t for t in YES if not library.asked_for([t])] == []
    assert [t for t in NO if library.asked_for([t])] == []
    assert library.asked_for(["send me my transcript", "the second one"])          # answering "which one?"
    assert not library.asked_for(["send me my transcript", "thanks", "what is my GPA"])

    saved = store.load, store.save, library.FILES, library.LOCKED, ui._default, llm._create
    data = {}
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        store.load = lambda n, default=None: data.get(n, default)
        store.save = lambda n, o: data.__setitem__(n, o)
        library.FILES, library.LOCKED = tmp / "files", tmp / "locked"
        win = Window(); ui.use_window(win)
        try:
            for name, title, kind in [("a.pdf", "Undergraduate transcript", "undergraduate"), ("b.pdf", "Masters transcript", "masters"),
                                      ("c.pdf", "Recommendation letter - Dr. Pat Rivera", "letter")]:
                (tmp / name).write_bytes(b"%PDF " + title.encode())
                library.add(tmp / name, title, kind)
            for bad in ("passport scan.pdf", "I-20.pdf", "loan sanction letter.pdf"):
                (tmp / bad).write_bytes(b"x")
                try:
                    library.add(tmp / bad, "Scan", "other")
                    raise AssertionError(bad)
                except ValueError:
                    pass
            assert [d["title"] for d in library.find("LOR Rivera")] == ["Recommendation letter - Dr. Pat Rivera"]
            assert "Several match" in library.give("transcript") and not win.events
            assert "No document matches" in library.give("passport") and not win.events

            # through a chat turn: the model tries to send it both times; only the real request works
            def model(query):
                steps = iter([reply(NS(type="tool_use", id="t1", name="send_document", input={"query": query})),
                              reply(NS(type="text", text="ok"))])
                llm._create = lambda *a, **k: next(steps)
            L = chat.Lulu()
            model("masters transcript"); L.turn("what is my masters GPA?", chat.Hooks())
            assert not win.events and "didn't ask" in str(L.messages)
            model("masters transcript"); L.turn("send me my masters transcript", chat.Hooks())
            assert [e["doc"]["title"] for e in win.events] == ["Masters transcript"]
            assert "%PDF" not in str(L.messages)                                     # the model never sees the contents

            # vault: locked under random names, unreadable, restored bit for bit, tampering refused
            key = os.urandom(32)
            assert library.lock_all(key) == 3 and library.lock_all(key) == 0
            blob = b"".join(p.read_bytes() for p in library.LOCKED.glob("*"))
            assert b"PDF" not in blob and b"transcript" not in blob
            before = {p.name: p.read_bytes() for p in library.FILES.glob("*")}
            for p in library.FILES.glob("*"):
                p.unlink()
            assert library.unlock_missing(key) == 3
            assert before == {p.name: p.read_bytes() for p in library.FILES.glob("*")}

            # over HTTP: only with the token or a paired device
            srv = server.CappedServer(("127.0.0.1", 0), server.Handler); srv.daemon_threads = True
            port = srv.server_address[1]
            server.LOCAL_HOSTS = {*server.LOCAL_HOSTS, f"127.0.0.1:{port}"}
            threading.Thread(target=srv.serve_forever, daemon=True).start()

            def fetch(path, **h):
                try:
                    with urllib.request.urlopen(urllib.request.Request(f"http://127.0.0.1:{port}{path}", headers=h), timeout=10) as r:
                        return r.status, r.read(), r.headers["Content-Type"]
                except urllib.error.HTTPError as e:
                    return e.code, b"", ""
            url, tok = f"/api/documents/{data['documents'][0]['id']}", {"X-Lulu-Token": server.TOKEN}
            assert fetch(url)[0] == 401
            assert fetch(url, Host="server.example.ts.net", **{"X-Lulu-Device": "wrong"})[0] == 401
            assert fetch(url, **tok) == (200, b"%PDF Undergraduate transcript", "application/pdf")
            for bad in ("0" * 16, "..%2f..%2fprivate.yaml", "../private.yaml"):
                assert fetch(f"/api/documents/{bad}", **tok)[0] == 404, bad
            srv.shutdown()
        finally:
            store.load, store.save, library.FILES, library.LOCKED, ui._default, llm._create = saved
    print("documents ok: matched, only when asked, contents kept from the model, locked, served to paired devices only")


if __name__ == "__main__":
    main()
# Cups_Y1106
