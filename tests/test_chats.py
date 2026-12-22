"""Saved chats: survive a restart, can be reopened and continued, listed, deleted.

  python -m tests.test_chats
"""
import json
import tempfile
import threading
import time
from pathlib import Path
from unittest import mock

from lulu import chats, ollama, server, ui


class FakeLulu:
    """Stands in for chat.Lulu (no model, no personal data needed)."""
    def __init__(self):
        self.messages = []

    def turn(self, user, hooks, attachments=None):
        self.messages.append({"role": "user", "content": user})
        reply = ollama.Response(content=[ollama.Block(type="text", text=f"echo: {user}")], stop_reason="end_turn",
                                 model="fake", usage={})
        self.messages.append({"role": "assistant", "content": reply.content})
        hooks.text(f"echo: {user}")


def _wait_idle(s, timeout=5):
    t = time.time()
    while s.busy and time.time() - t < timeout:
        time.sleep(0.02)
    assert not s.busy


def main():
    tmp = Path(tempfile.mkdtemp())
    with mock.patch.object(chats, "CHATS", tmp / "chats"), mock.patch("lulu.chat.Lulu", FakeLulu), \
         mock.patch.object(server, "LOG", tmp / "log.txt"), \
         mock.patch("lulu.style.log_prompt", lambda *a, **k: None):
        s = server.Session()
        assert chats.listing() == [], "an empty chat isn't saved"
        assert s.start_turn("plan my week please")
        _wait_idle(s)
        first = s.chat_id
        assert [c["title"] for c in chats.listing()] == ["plan my week please"]
        saved = json.loads((tmp / "chats" / f"{first}.json").read_text())
        assert saved["messages"][1]["content"][0]["text"] == "echo: plan my week please"   # SDK blocks -> JSON

        s.new_conversation()
        assert s.chat_id != first and s.events == []
        s.start_turn("second chat"); _wait_idle(s)
        assert [c["title"] for c in chats.listing()] == ["second chat", "plan my week please"]

        # a restart reopens the latest chat, with what was on screen and the model's history
        s2 = server.Session()
        assert s2.chat_id == s.chat_id and [e["type"] for e in s2.events][:2] == ["user", "assistant"]
        assert [e["seq"] for e in s2.events] == list(range(len(s2.events)))
        s2.open_conversation(first)
        assert s2.events[0]["text"] == "plan my week please" and len(s2.lulu.messages) == 2
        s2.start_turn("and next week?"); _wait_idle(s2)                 # continue an old chat
        assert len(s2.lulu.messages) == 4
        assert chats.listing()[0]["id"] == first and chats.listing()[0]["messages"] == 2

        # a new chat while another works: both run, each keeps its own messages and questions
        gate = threading.Event()
        class Slow(FakeLulu):
            def turn(self, text, hooks, attachments=None):
                if "slow" in text:
                    self.said = ui.confirm("Submit?")        # asks in its own chat, from its own thread
                    gate.wait(5)
                super().turn(text, hooks, attachments)
        ui.use_window(s2)
        with mock.patch("lulu.chat.Lulu", Slow):
            s2.new_conversation()
            assert s2.start_turn("slow job"); slow = s2.current
            while not slow.pending: time.sleep(0.01)
            s2.new_conversation()
            assert s2.current is not slow and not s2.busy and s2.working() == {slow.chat_id: "waiting"}
            with mock.patch.object(server, "SESSION", s2):
                assert server.state()["busy"], "the updater must see background work"
            c, evs = s2.poll(99)
            assert c is s2.current and evs == []
            t0 = time.time()                                  # a window still on the old chat hears at once, not after a long wait
            c, evs = s2.poll(0, slow.epoch)
            assert c is s2.current and evs == [] and not c.busy and time.time() - t0 < 1
            woke = []                                         # and one already waiting on a chat is woken by the switch
            th = threading.Thread(target=lambda: woke.append(s2.poll(0, s2.epoch))); th.start(); time.sleep(0.1)
            s2.new_conversation(); th.join(2)
            assert woke and woke[0][0] is s2.current
            assert s2.start_turn("quick question"); _wait_idle(s2)
            assert [e["text"] for e in s2.events if e["type"] == "assistant"] == ["echo: quick question"]
            quick = s2.chat_id
            assert not any(e["type"] == "ask" for e in s2.events) and slow.busy
            s2.open_conversation(slow.chat_id)                # back to it: still going, question still open
            assert s2.current is slow and s2.busy
            assert s2.answer(next(iter(slow.pending)), "yes")
            s2.open_conversation(quick)
            gate.set(); _wait_idle(slow)
            assert slow.lulu.said is True and s2.working() == {}
            assert any(e.get("text") == "echo: slow job" for e in chats.load(slow.chat_id)["events"])   # finished and saved unseen
            chats.delete(slow.chat_id); chats.delete(quick)
        ui.use_window(None)

        # an open question left by a crash is dropped on load
        d = json.loads((tmp / "chats" / f"{first}.json").read_text())
        d["events"].append({"type": "ask", "id": "q9", "kind": "yesno", "question": "?"})
        (tmp / "chats" / f"{first}.json").write_text(json.dumps(d))
        assert not any(e["type"] == "ask" for e in chats.load(first)["events"])

        # big attachments are noted, not stored again
        big = chats._plain([{"type": "document", "title": "thesis.pdf",
                             "source": {"type": "base64", "data": "A" * 300_000}}])
        assert big[0]["type"] == "text" and "thesis.pdf" in big[0]["text"]

        assert chats.delete(first) and first not in [c["id"] for c in chats.listing()]
        for bad in ("../x", "", "ABC"):
            try:
                chats.load(bad)
                raise AssertionError("bad id accepted")
            except ValueError:
                pass
    print("chats ok: saved per turn, restart reopens the last, open/continue/delete, ids checked")
    test_context()


def test_context():
    """Issue #6: chat summaries, search, recall in a new chat, long chats folded into a summary."""
    from lulu import chat, llm, models
    tmp = Path(tempfile.mkdtemp())
    asked = []
    def fake_ask(task, prompt, **kw):
        assert kw.get("private") is True, "summaries stay on the local model"
        asked.append(prompt)
        if "Summarize this conversation" in prompt:
            return "- Owner asked to email Prof. Varga about the lidar budget; decided 48,500 dollars."
        return "- earlier: owner planned the lidar field test for June."
    ev = lambda *pairs: [{"type": t, "text": x, "seq": i} for i, (t, x) in enumerate(pairs)]
    with mock.patch.object(chats, "CHATS", tmp / "chats"), mock.patch.object(llm, "ask", side_effect=fake_ask):
        chats.save("aaaaaaaaaaaa", ev(("user", "email Prof. Varga about the lidar budget"),
                                      ("assistant", "Here is a draft.")), [], 1.0)
        chats.save("bbbbbbbbbbbb", ev(("user", "add dentist on friday to my calendar"), ("assistant", "Added.")), [], 2.0)
        assert "48,500" in chats.summarize("aaaaaaaaaaaa")
        assert chats.summarize("aaaaaaaaaaaa") is None, "unchanged chats aren't summarized again"
        chats.save("aaaaaaaaaaaa", ev(("user", "email Prof. Varga about the lidar budget"),
                                      ("assistant", "Here is a draft.")), [], 1.0)
        assert "48,500" in json.loads((tmp / "chats" / "aaaaaaaaaaaa.json").read_text())["summary"], "kept on save"
        hits = chats.search("what budget did we agree for the lidar?")
        assert hits[0]["id"] == "aaaaaaaaaaaa" and "48,500" in hits[0]["summary"]
        assert chats.search("hello there") == [], "small talk finds nothing"
        assert [h["id"] for h in chats.search("lidar budget", exclude="aaaaaaaaaaaa")] == []

        with mock.patch.object(chat.Lulu, "__init__", lambda self: (setattr(self, "messages", []),
                                                                    setattr(self, "chat_id", "cccccccccccc"))[0]):
            lulu = chat.Lulu()
            c = lulu._with_recall("remind me what lidar budget we agreed", "remind me what lidar budget we agreed")
            assert isinstance(c, list) and "48,500" in c[0]["text"] and c[1]["text"].startswith("remind me")
            assert lulu._with_recall("hi", "hi") == "hi"

            local = models.Route("local", "fake")
            with mock.patch.object(llm, "route_for", return_value=local), mock.patch.object(chat, "HISTORY_BUDGET", 2000):
                lulu.messages = []
                for i in range(12):
                    lulu.messages += [{"role": "user", "content": f"question {i} " + "x" * 150},
                                      {"role": "assistant", "content": [{"type": "tool_use", "id": f"t{i}", "name": "remember", "input": {}}]},
                                      {"role": "user", "content": [{"type": "tool_result", "tool_use_id": f"t{i}", "content": "ok"}]},
                                      {"role": "assistant", "content": [{"type": "text", "text": f"answer {i}"}]}]
                lulu._fit()
                assert lulu.messages[0]["content"].startswith("[Summary of the earlier part")
                assert chat._size(lulu.messages) <= 2000
                assert chat._is_plain_user(lulu.messages[2]), "cut only before a typed message (tool pairs intact)"
                assert lulu.messages[-1]["content"][0]["text"] == "answer 11"
            with mock.patch.object(llm, "route_for", return_value=models.Route("anthropic", "claude-opus-5-5")), \
                 mock.patch.object(chat, "HISTORY_BUDGET", 10):
                before = list(lulu.messages)
                lulu._fit()
                assert lulu.messages == before, "Claude keeps the full history"
    print("context ok: summaries, search, recall in new chats, long local chats folded, Claude untouched")


if __name__ == "__main__":
    main()
# Cups_Y1106
