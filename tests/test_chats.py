"""Saved chats: survive a restart, can be reopened and continued, listed, deleted.

  python -m tests.test_chats
"""
import json
import tempfile
import time
from pathlib import Path
from unittest import mock

from lulu import chats, ollama, server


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


if __name__ == "__main__":
    main()
# Cups_Y1106
