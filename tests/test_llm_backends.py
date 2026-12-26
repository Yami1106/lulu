"""Backend layer checks: Claude (mocked, never called for real) and the local Ollama backend.

Offline part: a fake Ollama server on a random port. Live part: a real Ollama on
127.0.0.1:11434 if it's running (skipped otherwise). Made-up data only.
Run: python -m tests.test_llm_backends
"""
from __future__ import annotations

import json
import os
import re
import tempfile
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from lulu import chat, confidential, llm, models, ollama, persona, uploads

SECRET = "zorblax"                       # a made-up protected keyword
LIVE_URL = os.environ.get("LULU_TEST_OLLAMA_URL", "http://127.0.0.1:11434")
LIVE_MODEL = os.environ.get("LULU_TEST_OLLAMA_MODEL", "qwen3:4b-instruct-2507-q4_K_M")
TEX = r"""\documentclass{article}
\title{Sparse Voxel Odometry for Quadrupeds}
\begin{document}\maketitle
\section{Results} Our method reaches 0.42 m drift over 1 km.
\end{document}
"""


# ---------------------------------------------------------------- fixtures
class FakeOllama:
    """Records every /api/chat body; answers from a script (or a plain text reply)."""

    def __init__(self):
        self.requests: list[dict] = []
        self.script: list[dict] = []
        fake = self

        class H(BaseHTTPRequestHandler):
            def do_POST(self):
                body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                fake.requests.append(body)
                reply = fake.script.pop(0) if fake.script else {"content": "ok"}
                out = json.dumps({"model": body["model"], "done": True, "done_reason": "stop",
                                  "message": {"role": "assistant", **reply},
                                  "prompt_eval_count": 10, "eval_count": 5}).encode()
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(out)))
                self.end_headers()
                self.wfile.write(out)

            def log_message(self, *a):
                pass

        self.srv = ThreadingHTTPServer(("127.0.0.1", 0), H)
        self.url = f"http://127.0.0.1:{self.srv.server_address[1]}"
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()

    def close(self):
        self.srv.shutdown()


class Config:
    """Swap in a private.yaml `llm:` block, a protected keyword, empty settings.yaml and a
    Claude client that fails the test if anything reaches it."""

    def __init__(self, llm_cfg: dict | None, claude=None):
        self.cfg = {"llm": llm_cfg} if llm_cfg is not None else {}
        self.claude = claude or SimpleNamespace(beta=SimpleNamespace(messages=SimpleNamespace(
            create=mock.Mock(side_effect=AssertionError("request reached the Anthropic client")))))
        self.tmp = tempfile.TemporaryDirectory()

    def __enter__(self):
        self.patches = [
            mock.patch.object(persona, "_load", lambda: self.cfg),
            mock.patch.object(confidential, "_RE", re.compile(SECRET, re.I)),
            mock.patch.object(models, "SETTINGS", Path(self.tmp.name) / "settings.yaml"),
            mock.patch.object(uploads, "UPLOADS", Path(self.tmp.name) / "uploads"),
            mock.patch.object(llm, "_client", self.claude),
            mock.patch.object(chat.store, "profile_text", lambda: "name: Test Person"),
            mock.patch.object(chat.store, "notes_public", lambda: ""),
        ]
        for p in self.patches:
            p.start()
        return self

    def __exit__(self, *a):
        for p in reversed(self.patches):
            p.stop()
        self.tmp.cleanup()

    @property
    def create(self):
        return self.claude.beta.messages.create


class Hooks(chat.Hooks):
    def __init__(self):
        self.texts, self.tools = [], []

    def text(self, text):
        self.texts.append(text)

    def tool_start(self, tid, name, label, detail):
        self.tools.append((name, detail))


def _claude_reply(*blocks, stop="end_turn"):
    return SimpleNamespace(content=list(blocks), stop_reason=stop, model="m", usage={})


def _tool_calls(fake: FakeOllama) -> list[str]:
    return [t["function"]["name"] for t in fake.requests[-1].get("tools", [])]


# ---------------------------------------------------------------- Claude path (default)
def test_default_is_claude_unchanged():
    claude = SimpleNamespace(beta=SimpleNamespace(messages=SimpleNamespace(
        create=mock.Mock(return_value=_claude_reply(ollama.Block(type="text", text="hi"))))))
    with Config({"local": False}, claude) as c:
        assert models.route("chat") == models.Route("anthropic", "claude-opus-5-5")
        assert llm.ask("chat", f"about {SECRET}") == "hi"     # local turned off: Claude, as before
        kw = c.create.call_args.kwargs
        assert kw["model"] == "claude-opus-5-5" and kw["betas"] == llm.BETAS and kw["fallbacks"] == "default"
        models.set_model("calendar", "haiku")
        llm.ask("calendar", "x")
        assert "betas" not in c.create.call_args.kwargs
        models.set_model("chat", "opus")               # picking Claude sends the same request as before
        llm.ask("chat", "x")
        assert c.create.call_args.kwargs["model"] == "claude-opus-5-5"
        try:
            models.set_model("chat", "local")
            raise AssertionError("local accepted while turned off")
        except ValueError:
            pass
    print("claude path (local off / chosen) ok")


def test_defaults_local():
    with Config(None):                                  # nothing in private.yaml
        assert models.route("chat") == models.Route("local", models.DEFAULT_LOCAL_MODEL)
        assert models.route("writing").backend == "local"
        assert models.route("jobs") == models.Route("anthropic", "claude-opus-5-5")   # needs web search
        models.set_model("chat", "opus")
        assert models.route("chat") == models.Route("anthropic", "claude-opus-5-5")
        models.set_model("chat", "local:llama3.1:8b")
        assert models.route("chat") == models.Route("local", "llama3.1:8b")
        for bad in ("gpt-9", "local:", "local:a b"):
            try:
                models.set_model("chat", bad)
                raise AssertionError(f"accepted {bad}")
            except ValueError:
                pass
        assert models.pretty("qwen3:4b-instruct-2507-q4_K_M") == "Qwen3 4B"
        assert models.pretty("llama3.1:8b", {"parameter_size": "8.0B"}) == "Llama3.1 8B"
    print("local default + picker values ok")


def test_choices():
    tags = {"models": [{"name": "qwen3:4b-instruct-2507-q4_K_M", "details": {"parameter_size": "4.0B"}},
                       {"name": "llama3.1:8b", "details": {"parameter_size": "8.0B", "family": "llama"}},
                       {"name": "nomic-embed-text:latest", "details": {"family": "nomic-bert"}}]}
    with Config({"local": {}}), \
            mock.patch.object(models, "_cache", {"at": 0.0, "models": None}), \
            mock.patch("urllib.request.urlopen") as op:
        op.return_value.__enter__.return_value.read.return_value = json.dumps(tags).encode()
        ch = models.choices()
        assert ch["local"]["label"] == "Qwen3 4B" and ch["local"]["ok"] and ch["local"]["group"] == "main"
        assert ch["local:llama3.1:8b"]["label"] == "Llama3.1 8B"
        assert not any("embed" in k for k in ch)
        assert ch["opus"]["group"] == "main" and ch["fable"]["group"] == "more"
    with Config({"local": {"url": "http://127.0.0.1:9"}}), \
            mock.patch.object(models, "_cache", {"at": 0.0, "models": None}):
        assert models.choices()["local"]["ok"] is False
    with Config({"local": False}):
        assert "local" not in models.choices()
    print("model choices ok")


def test_routing():
    with Config({"local": {"model": "qwen3:4b"},
                 "tasks": {"writing": {"backend": "local", "model": "lulu-style"},
                           "chat": {"backend": "local"}, "jobs": "sonnet"}}):
        assert models.route("writing") == models.Route("local", "lulu-style")
        assert models.route("chat") == models.Route("local", "qwen3:4b")
        assert models.route("jobs") == models.Route("anthropic", "claude-sonnet-5-5")
        assert models.route("research") == models.Route("local", "qwen3:4b")
        models.set_model("research", "haiku")
        assert models.route("research") == models.Route("anthropic", "claude-haiku-5-5")
        assert models.local_route("writing").model == "lulu-style"
        assert models.local_route("jobs").model == "qwen3:4b"
        assert models.local_settings()["url"] == "http://127.0.0.1:11434"
        assert "lulu-style" in models.describe()
    print("routing ok")


# ---------------------------------------------------------------- conversion (no server)
def test_conversion():
    tools, dropped = ollama.convert_tools(chat.TOOLS)
    assert dropped and all(t["type"] == "function" for t in tools)
    assert "web_search" not in [t["function"]["name"] for t in tools]
    assert {t["function"]["name"] for t in tools} == {t["name"] for t in chat.TOOLS if "input_schema" in t}
    msgs = [
        {"role": "user", "content": [{"type": "document", "title": "a.tex",
                                      "source": {"type": "text", "media_type": "text/plain", "data": TEX}},
                                     {"type": "image", "source": {"type": "base64", "media_type": "image/png", "data": "AAAA"}},
                                     {"type": "text", "text": "What is the title?"}]},
        {"role": "assistant", "content": [ollama.Block(type="text", text="Let me check."),
                                          ollama.Block(type="tool_use", id="t1", name="get_resume", input={})]},
        {"role": "user", "content": [{"type": "tool_result", "tool_use_id": "t1", "content": "RESUME"}]},
    ]
    out = ollama.convert_messages(msgs, [{"type": "text", "text": "SYS", "cache_control": {"type": "ephemeral"}}],
                                  {"url": "x"}, ollama.NO_WEB)
    assert out[0]["role"] == "system" and out[0]["content"].startswith("SYS") and "web" in out[0]["content"]
    assert "Sparse Voxel Odometry" in out[1]["content"] and 'name="a.tex"' in out[1]["content"]
    assert "no local vision model" in out[1]["content"]
    assert out[2]["tool_calls"] == [{"function": {"name": "get_resume", "arguments": {}}}]
    assert out[3] == {"role": "tool", "tool_name": "get_resume", "content": "RESUME"}
    print("conversion ok")


def test_pdf_text():
    try:
        from pypdf import PdfWriter
    except ImportError:
        print("pdf text skipped (no pypdf)")
        return
    import base64, io
    w = PdfWriter()
    w.add_blank_page(100, 100)
    buf = io.BytesIO()
    w.write(buf)
    b = {"type": "document", "source": {"type": "base64", "media_type": "application/pdf",
                                        "data": base64.standard_b64encode(buf.getvalue()).decode()}}
    assert ollama.document_text(b) == ""          # blank page: extracted locally, no crash
    print("pdf text ok")


# ---------------------------------------------------------------- local backend (fake server)
def test_local_chat_tool_call():
    fake = FakeOllama()
    try:
        with Config({"local": {"url": fake.url, "model": "fake"}, "tasks": {"chat": {"backend": "local"}}}) as c, \
                mock.patch.object(chat, "_run_tool", lambda n, a: f"3 applications ({n})"):
            fake.script = [{"content": "", "tool_calls": [{"function": {"name": "list_applications", "arguments": {}}}]},
                           {"content": "You have 3 applications."}]
            lulu, h = chat.Lulu(), Hooks()
            lulu.turn("How many applications do I have?", h)
            assert h.tools == [("list_applications", "")] and h.texts == ["You have 3 applications."]
            assert "list_applications" in _tool_calls(fake) and "web_search" not in _tool_calls(fake)
            second = fake.requests[1]["messages"]
            assert second[-1] == {"role": "tool", "tool_name": "list_applications",
                                  "content": "3 applications (list_applications)"}
            assert second[-2]["tool_calls"][0]["function"]["name"] == "list_applications"
            assert "cache_control" not in json.dumps(fake.requests)   # Claude-only fields dropped
            c.create.assert_not_called()
    finally:
        fake.close()
    print("local chat + tool call ok")


def test_local_tex_attachment():
    fake = FakeOllama()
    try:
        with Config({"local": {"url": fake.url, "model": "fake"}, "tasks": {"chat": {"backend": "local"}}}) as c:
            meta = uploads.save("paper.tex", TEX.encode())
            blocks, notes = uploads.blocks([meta["id"]], lambda what: False)
            assert not notes and blocks[0]["type"] == "document"
            chat.Lulu().turn("What's the title of my paper?", Hooks(), attachments=blocks)
            user = fake.requests[0]["messages"][-1]["content"]
            assert "Sparse Voxel Odometry" in user and "paper.tex" in user and "title of my paper" in user
            c.create.assert_not_called()
    finally:
        fake.close()
    print("local .tex attachment ok")


def test_local_image_and_vision():
    fake = FakeOllama()
    img = {"type": "image", "source": {"type": "base64", "media_type": "image/png", "data": "iVBORw0K"}}
    try:
        with Config({"local": {"url": fake.url, "model": "fake", "vision_model": "vision"},
                     "tasks": {"chat": {"backend": "local"}}}):
            fake.script = [{"content": "A plot of drift vs distance."}, {"content": "Nice plot."}]
            llm.ask("chat", [img, {"type": "text", "text": "What's this?"}])
            assert fake.requests[0]["model"] == "vision" and fake.requests[0]["messages"][0]["images"] == ["iVBORw0K"]
            assert "drift vs distance" in fake.requests[1]["messages"][-1]["content"]
            assert "What's this?" in fake.requests[0]["messages"][0]["content"], "the question goes with the image"
            assert fake.requests[0]["keep_alive"] == 0, "vision model unloads right away"
        with Config({"local": {"url": fake.url, "model": "fake", "vision_model": ""},
                     "tasks": {"chat": {"backend": "local"}}}):
            n = len(fake.requests)
            llm.ask("chat", [img, {"type": "text", "text": "What's this?"}])
            assert len(fake.requests) == n + 1 and "ollama pull qwen3-vl" in fake.requests[-1]["messages"][-1]["content"]
    finally:
        fake.close()
    # no vision_model set: use one Ollama says can see images, preferring known good ones
    tags = {"models": [{"name": "qwen3:4b-instruct-2507-q4_K_M"}, {"name": "llava:7b"}, {"name": "qwen3-vl:4b"},
                       {"name": "qwen3-vl:4b-instruct"}]}
    caps = {"qwen3:4b-instruct-2507-q4_K_M": ["completion", "tools"], "llava:7b": ["completion", "vision"],
            "qwen3-vl:4b": ["completion", "vision", "tools"], "qwen3-vl:4b-instruct": ["completion", "vision"]}
    ollama._found_vision.clear()
    with mock.patch.object(ollama, "_get", return_value=tags), \
         mock.patch.object(ollama, "_post", side_effect=lambda u, p, b, t: {"capabilities": caps[b["model"]]}):
        assert ollama.vision_model({"url": "http://x"}) == "qwen3-vl:4b-instruct"
    with mock.patch.object(ollama, "_get", side_effect=OSError("down")):
        assert ollama.vision_model({"url": "http://x"}) == "qwen3-vl:4b-instruct", "cached for 5 minutes"
        ollama._found_vision.clear()
        assert ollama.vision_model({"url": "http://x"}) == ""
    ollama._found_vision.clear()
    print("local image -> vision caption ok (question passed, auto-detected model, clear message without one)")


def test_strips_empty_tags():
    fake = FakeOllama()
    try:
        with Config({"local": {"url": fake.url, "model": "fake"}}):
            for raw in ("<tool_call>\n\n</tool_call>\n\nhi there", "<think>\n\n</think>\n\nhi there",
                        "</tool_call>\n\n<tool_call>\n\nhi there"):
                fake.script = [{"content": raw}]
                assert llm.ask("writing", "x") == "hi there", raw
            fake.script = [{"content": "use <think> tags like this"}]
            assert llm.ask("writing", "x") == "use <think> tags like this"
    finally:
        fake.close()
    print("empty think/tool_call tags stripped ok")


def test_local_json():
    from lulu.calendar_tool import Events
    fake = FakeOllama()
    try:
        with Config({"local": {"url": fake.url, "model": "fake"}, "tasks": {"calendar": "local"}}):
            fake.script = [{"content": json.dumps({"events": []})}]
            assert llm.ask_json("calendar", "nothing", Events).events == []
            assert fake.requests[0]["format"]["type"] == "object"
    finally:
        fake.close()
    print("local structured output ok")


# ---------------------------------------------------------------- privacy route
def test_confidential_never_reaches_claude():
    fake = FakeOllama()
    try:
        with Config({"local": {"url": fake.url, "model": "fake"}, "tasks": {"chat": "opus", "research": "opus", "writing": "opus"}}) as c:   # tasks set to Claude
            assert models.route("chat").backend == "anthropic"
            # 1. a protected prompt goes local
            h = Hooks()
            chat.Lulu().turn(f"Summarize my {SECRET.upper()} notes", h)
            c.create.assert_not_called()
            assert SECRET.upper() in fake.requests[-1]["messages"][-1]["content"]
            # 2. an attached protected file goes local
            meta = uploads.save("notes.tex", f"\\section{{{SECRET} plan}}".encode())
            blocks, _ = uploads.blocks([meta["id"]], lambda what: True)   # owner allowed it twice
            llm.ask("research", [*blocks, {"type": "text", "text": "summarize"}])
            c.create.assert_not_called()
            # 3. the style corpus (private=True) goes local
            llm.ask("writing", "examples of how they write...", private=True)
            c.create.assert_not_called()
            assert len(fake.requests) == 3
    finally:
        fake.close()
    print("protected prompt / file / style corpus never reached Claude ok")


def test_mid_conversation_switch():
    """Claude asks for a tool; its result is protected; the next call goes local, not to Claude."""
    fake = FakeOllama()
    claude = SimpleNamespace(beta=SimpleNamespace(messages=SimpleNamespace(create=mock.Mock(side_effect=[
        _claude_reply(ollama.Block(type="tool_use", id="toolu_1", name="get_resume", input={}), stop="tool_use"),
        AssertionError("the protected tool result reached the Anthropic client")]))))
    try:
        with Config({"local": {"url": fake.url, "model": "fake"}, "tasks": {"chat": "opus", "research": "opus", "writing": "opus"}}, claude) as c, \
                mock.patch.object(chat, "_run_tool", lambda n, a: f"Resume: led the {SECRET} project"):
            fake.script = [{"content": "Done."}]
            h = Hooks()
            chat.Lulu().turn("Read my resume", h)
            assert c.create.call_count == 1          # only the first, clean call
            assert h.texts == ["Done."] and len(fake.requests) == 1
            assert SECRET in fake.requests[0]["messages"][-1]["content"]
    finally:
        fake.close()
    print("protected tool result switches to local ok")


def test_local_down_fails_closed():
    with Config({"local": {"url": "http://127.0.0.1:9", "model": "fake"}, "tasks": {"chat": "opus", "research": "opus", "writing": "opus"}}) as c:
        try:
            llm.ask("chat", f"{SECRET} details")
            raise AssertionError("should have failed")
        except ollama.LocalError:
            pass
        c.create.assert_not_called()
    print("local server down: fails closed ok")


# ---------------------------------------------------------------- live Ollama
def _live() -> bool:
    try:
        names = ollama.ping(LIVE_URL)
    except ollama.LocalError:
        print(f"live tests skipped: no Ollama at {LIVE_URL}")
        return False
    if LIVE_MODEL not in names:
        print(f"live tests skipped: {LIVE_MODEL} not pulled (have: {', '.join(names) or 'none'})")
        return False
    return True


def test_live():
    if not _live():
        return
    cfg = {"local": {"url": LIVE_URL, "model": LIVE_MODEL, "num_ctx": 8192, "temperature": 0},
           "tasks": {"chat": {"backend": "local"}}}
    rows = '[{"Company": "Acme Robotics", "Role": "SLAM Engineer", "Status": "Submitted"}, ' \
           '{"Company": "Beta Labs", "Role": "Perception Intern", "Status": "Submitted"}]'
    with Config(cfg) as c, mock.patch.object(chat, "_run_tool", lambda n, a: rows):
        h = Hooks()
        chat.Lulu().turn("Which companies have I applied to? Check my tracker.", h)
        print("  live tool turn:", h.tools, "->", " ".join(h.texts)[:160])
        assert ("list_applications", "") in h.tools and "Acme" in " ".join(h.texts)
        meta = uploads.save("paper.tex", TEX.encode())
        blocks, _ = uploads.blocks([meta["id"]], lambda what: False)
        h = Hooks()
        chat.Lulu().turn("What is the exact title of the attached paper, and what drift does it report?",
                         h, attachments=blocks)
        reply = " ".join(h.texts)
        print("  live .tex turn:", reply[:160])
        assert "Sparse Voxel Odometry" in reply and "0.42" in reply
        c.create.assert_not_called()
    with Config({"local": {"url": LIVE_URL, "model": LIVE_MODEL, "temperature": 0}, "tasks": {"chat": "opus", "research": "opus", "writing": "opus"}}) as c:
        out = llm.ask("chat", f"In one sentence: what could the {SECRET} project be?", max_tokens=200)
        print("  live protected prompt (task on Claude, routed local):", out[:120])
        assert out
        c.create.assert_not_called()
    print("live ollama ok")


def test_runaway_answer_is_asked_again():
    """A small model can repeat itself until it runs out of room: ask again, but not forever."""
    from pydantic import BaseModel
    class A(BaseModel):
        a: str
    R = lambda stop, text: ollama.Response(content=[ollama.Block(type="text", text=text)], stop_reason=stop, model="m", usage={})
    for replies, tries, good in (([R("max_tokens", '{"a": "x x x'), R("end_turn", '{"a": "fine"}')], 3, True), ([R("max_tokens", "{")] * 3, 3, False), ([R("max_tokens", "{")], 1, False)):
        with mock.patch.object(llm, "_create", side_effect=replies) as c:
            try:
                assert llm.ask_json("apply", "q", A, tries=tries, max_tokens=50).a == "fine" and good
            except RuntimeError:
                assert not good
            assert c.call_count == len(replies)


if __name__ == "__main__":
    test_default_is_claude_unchanged(); test_defaults_local(); test_choices(); test_routing(); test_conversion(); test_pdf_text()
    test_local_chat_tool_call(); test_local_tex_attachment(); test_local_image_and_vision(); test_strips_empty_tags(); test_local_json()
    test_confidential_never_reaches_claude(); test_mid_conversation_switch(); test_local_down_fails_closed(); test_runaway_answer_is_asked_again()
    test_live()
    print("ALL BACKEND TESTS PASSED")
# Cups_Y1106
