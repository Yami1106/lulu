"""Long attachments on the local model are read in parts (lulu/summarize.py).

  python -m tests.test_summarize
"""
from unittest import mock

from lulu import llm, summarize


def doc(text, title="report.txt"):
    return {"type": "document", "title": title, "source": {"type": "text", "media_type": "text/plain", "data": text}}


def main():
    text = "\n\n".join(f"Paragraph {i}. " + "word " * 300 for i in range(40))
    parts = summarize._parts(text)
    assert all(len(p) <= summarize.CHUNK + 50 for p in parts) and len(parts) > 3
    assert "".join(parts).replace("\n", "").replace(" ", "") == text.replace("\n", "").replace(" ", "")
    one_big = "Sentence here. " * 2000                      # a single huge paragraph is still split
    assert len(summarize._parts(one_big)) > 2

    calls = []
    def fake_ask(task, prompt, **kw):
        assert task == "chat" and kw.get("private") is True and kw.get("temperature") == 0
        calls.append(prompt)
        return "- note"
    events = []
    class Hooks:
        def tool_start(self, *a): events.append(("start", a[1]))
        def tool_end(self, *a): events.append(("end", a[1]))
    with mock.patch.object(llm, "ask", side_effect=fake_ask):
        short = doc("A short memo.")
        out = summarize.condense([short, {"type": "image", "source": {}}], Hooks())
        assert out[0] is short and out[1]["type"] == "image" and not calls, "short files go in whole"
        out = summarize.condense([doc(text)], Hooks())
        assert out[0]["type"] == "text" and "Part 1/" in out[0]["text"] and len(calls) == len(parts)
        assert events == [("start", "read_document"), ("end", True)]
        out = summarize.condense([doc("   ")])
        assert "OCR" in out[0]["text"], "unreadable files say so"
    print("summarize ok: parts, short files whole, long ones read in parts locally, unreadable flagged")


if __name__ == "__main__":
    main()
# Cups_Y1106
