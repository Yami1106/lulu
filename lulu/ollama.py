"""Local backend: an Ollama server on this machine (native /api/chat, no cloud calls).

Takes the same request llm.py builds for Claude (Anthropic message format) and returns an
object shaped like Claude's response (`.content` blocks with `.type`, `.stop_reason`), so
chat.py and the ask() helpers work unchanged. What Claude-only content becomes here:

- text documents (Word, PowerPoint, LaTeX, code...): their text, with the file name
- PDF documents: text extracted locally with uploads.text_of (no figures)
- images: read by a local vision model (`llm.local.vision_model`, else any vision model installed
  in Ollama), given the owner's question with the image; its answer goes to the chat model
- web_search / web_fetch (server tools): left out; the model is told it can't browse
- server-side `fallbacks`, betas, prompt caching, effort: not applicable, dropped
- client tools: mapped to Ollama's function-calling format; tool_result -> role "tool"
- structured output (output_config.format json_schema): Ollama's `format` with the schema
"""
from __future__ import annotations

import base64
import hashlib
import json
import re
import secrets
import tempfile
import urllib.error
import urllib.request
from functools import lru_cache
from pathlib import Path

# A fine-tuned model can open its answer with empty <think></think> (or, after conversion, the
# neighbouring <tool_call></tool_call>) tags; tags with only whitespace around them are dropped.
_EMPTY_TAGS = re.compile(r"^\s*(?:</?(?:think|tool_call)>\s*)+")

NO_WEB = ("You are running as a local model on the owner's own machine: you cannot search or "
          "browse the web here. If an answer needs fresh web results, say so instead of guessing.")


def _written_call(text: str, tools: set[str]) -> tuple[str, dict] | None:
    """A tool call the model typed out as its answer instead of making it: {"name": ..., "arguments": {...}}</tool_call>.
    Only when that is the whole answer, and only a tool it was given."""
    m = re.fullmatch(r"\s*(?:<tool_call>)?\s*(\{.*\})\s*(?:</tool_call>)?\s*", text, re.S)
    try:
        d = json.loads(m[1]) if m else {}
    except ValueError:
        return None
    return (d["name"], d["arguments"]) if set(d) == {"name", "arguments"} and d["name"] in tools and isinstance(d["arguments"], dict) else None


class LocalError(RuntimeError):
    pass


def training_now() -> bool:
    """Is ml/style/retrain.py training on the GPU right now? (its lock file, with a live pid)"""
    from .config import DATA
    lock = DATA / "style" / "models" / ".training"
    try:
        pid = json.loads(lock.read_text())["pid"]
        import os
        os.kill(pid, 0)
        return True
    except (OSError, ValueError, KeyError, TypeError):
        return False


class Block(dict):
    """A response block that reads like the SDK's (b.type, b.text, b.input) and is a plain
    dict, so it can go back into the message history for either backend."""
    __getattr__ = dict.get


class Response:
    def __init__(self, content: list[Block], stop_reason: str, model: str, usage: dict):
        self.content, self.stop_reason, self.model, self.usage = content, stop_reason, model, usage
        self.type, self.role = "message", "assistant"


def _g(b, key, default=None):
    """Read a field from a dict block or an SDK object block."""
    if isinstance(b, dict):
        return b.get(key, default)
    return getattr(b, key, default)


# ---------------------------------------------------------------- HTTP
def _post(url: str, path: str, body: dict, timeout: float) -> dict:
    req = urllib.request.Request(url.rstrip("/") + path, data=json.dumps(body).encode(),
                                 headers={"Content-Type": "application/json"}, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return json.loads(r.read().decode())
    except urllib.error.HTTPError as e:
        detail = e.read().decode(errors="replace")[:500]
        raise LocalError(f"Ollama returned {e.code}: {detail}") from None
    except (urllib.error.URLError, TimeoutError, ConnectionError) as e:
        raise LocalError(f"Can't reach the local model server at {url} ({e}). "
                         "Is Ollama running? `systemctl status ollama`") from None


# ---------------------------------------------------------------- content -> text
@lru_cache(maxsize=64)
def _pdf_text(digest: str, data_b64: str) -> str:
    from . import uploads
    with tempfile.TemporaryDirectory() as d:
        p = Path(d) / "doc.pdf"
        p.write_bytes(base64.standard_b64decode(data_b64))
        return uploads.text_of({"kind": "pdf"}, p)


def document_text(block) -> str:
    """Plain text of a Claude document block (text or base64 PDF source)."""
    src = _g(block, "source") or {}
    kind, data = _g(src, "type"), _g(src, "data") or ""
    if kind == "text":
        return data
    if kind == "base64" and _g(src, "media_type") == "application/pdf":
        return _pdf_text(hashlib.sha256(data.encode()).hexdigest(), data)
    if kind == "content":                  # document made of content blocks
        return "\n".join(_g(c, "text", "") for c in (_g(src, "content") or []) if _g(c, "type") == "text")
    return ""


_captions: dict[str, str] = {}
_found_vision: dict[str, tuple[float, str]] = {}     # Ollama url -> (checked at, model or "")
PREFERRED_VISION = ("qwen3-vl", "qwen2.5vl", "gemma3", "llava", "minicpm-v", "llama3.2-vision")
NO_VISION = ("[An image was attached here, but no local vision model is installed, so it can't be "
             "seen. Tell the owner, and that `ollama pull qwen3-vl:4b` on the server turns image "
             "reading on. Don't ask them to describe it unless they want to.]")


def _get(url: str, path: str, timeout: float = 10) -> dict:
    with urllib.request.urlopen(url.rstrip("/") + path, timeout=timeout) as r:
        return json.loads(r.read().decode())


def vision_model(settings: dict) -> str:
    """The vision model to use: the one set in settings, else one installed in Ollama that says
    it can see images (checked at most every 5 minutes), else ""."""
    if settings.get("vision_model") is not None:
        return settings["vision_model"] or ""          # "" or null in settings turns it off
    import time
    url = settings["url"]
    at, name = _found_vision.get(url, (0.0, ""))
    if time.time() - at < 300:
        return name
    name = ""
    try:
        tags = [m["name"] for m in _get(url, "/api/tags").get("models", [])]
        tags.sort(key=lambda t: (next((i for i, p in enumerate(PREFERRED_VISION) if t.startswith(p)), 99),
                                 "instruct" not in t))      # non-thinking variants answer in seconds
        for t in tags:
            if "vision" in (_post(url, "/api/show", {"model": t}, 10).get("capabilities") or []):
                name = t
                break
    except Exception:
        pass
    _found_vision[url] = (time.time(), name)
    return name


def _image_text(block, settings: dict, question: str = "") -> str:
    src = _g(block, "source") or {}
    data = _g(src, "data") or ""
    vision = vision_model(settings) if _g(src, "type") == "base64" else ""
    if not vision:
        return NO_VISION
    q = question.strip()[:1500]
    key = hashlib.sha256((data + "\0" + q).encode()).hexdigest()
    if key not in _captions:
        ask = ("Look at this image carefully. First transcribe every piece of text in it exactly "
               "(headings, labels, numbers, dates, times, names, code, equations, table cells). "
               "Then describe what it shows: layout, objects, people, diagrams, charts and what they say.")
        if q:
            ask += ("\n\nThe owner attached it with this message, so make sure everything needed for it "
                    f"is covered (but don't do the task itself, just report what's in the image):\n{q}")
        options = {"num_ctx": 8192, "temperature": 0}
        if training_now():
            options["num_gpu"] = 0
        body = {"model": vision, "stream": False, "keep_alive": 0,      # free the GPU for the chat model
                "messages": [{"role": "user", "images": [data], "content": ask}],
                "options": options, "think": False}   # qwen3-vl thinks by default: minutes per image
        try:
            r = _post(settings["url"], "/api/chat", body, float(settings.get("timeout", 600)))
        except LocalError as e:
            if "think" not in str(e).lower():
                raise
            body.pop("think")                          # a vision model without a thinking switch
            r = _post(settings["url"], "/api/chat", body, float(settings.get("timeout", 600)))
        _captions[key] = _EMPTY_TAGS.sub("", (r.get("message") or {}).get("content", "")).strip()
    return (f"[Attached image. You can't see it yourself; a local vision model looked at it and "
            f"reported this. Use it as if you saw the image:]\n{_captions[key]}")


def _content_to_text(content, settings: dict) -> str:
    if isinstance(content, str):
        return content
    parts = []
    texts = [_g(b, "text", "") for b in content or [] if _g(b, "type") == "text"]
    question = texts[-1] if texts else ""              # what the owner typed comes last
    for b in content or []:
        t = _g(b, "type")
        if t == "text":
            parts.append(_g(b, "text", ""))
        elif t == "document":
            title = _g(b, "title") or "attached document"
            parts.append(f"<document name=\"{title}\">\n{document_text(b)}\n</document>")
        elif t == "image":
            parts.append(_image_text(b, settings, question))
        elif t == "web_search_tool_result":
            res = _g(b, "content")
            if isinstance(res, list):
                parts.append("[Earlier web search results:]\n" + "\n".join(
                    f"- {_g(x, 'title', '')} {_g(x, 'url', '')}" for x in res[:10]))
        # thinking, server_tool_use, citations etc. carry nothing the local model needs
    return "\n\n".join(p for p in parts if p)


# ---------------------------------------------------------------- request conversion
def _is_server_tool(t: dict) -> bool:
    return "input_schema" not in t and str(t.get("type", "")).startswith(("web_search", "web_fetch"))


def convert_tools(tools: list | None) -> tuple[list[dict], bool]:
    """Client tools -> Ollama function tools. Returns (tools, a server tool was dropped)."""
    out, dropped = [], False
    for t in tools or []:
        if _is_server_tool(t) or "input_schema" not in t:
            dropped = True
            continue
        out.append({"type": "function", "function": {
            "name": t["name"], "description": t.get("description", ""),
            "parameters": t.get("input_schema") or {"type": "object", "properties": {}}}})
    return out, dropped


def convert_messages(messages: list, system, settings: dict, extra_system: str = "") -> list[dict]:
    out: list[dict] = []
    sys_text = _content_to_text(system, settings) if system else ""
    sys_text = "\n\n".join(x for x in (sys_text, extra_system) if x)
    if sys_text:
        out.append({"role": "system", "content": sys_text})
    names: dict[str, str] = {}             # tool_use id -> tool name, for role "tool" messages
    for m in messages:
        role, content = _g(m, "role"), _g(m, "content")
        if role == "assistant":
            blocks = [] if isinstance(content, str) else list(content or [])
            text = content if isinstance(content, str) else \
                "\n".join(_g(b, "text", "") for b in blocks if _g(b, "type") == "text")
            msg: dict = {"role": "assistant", "content": text}
            calls = []
            for b in blocks:
                if _g(b, "type") == "tool_use":
                    names[_g(b, "id")] = _g(b, "name")
                    calls.append({"function": {"name": _g(b, "name"), "arguments": _g(b, "input") or {}}})
            if calls:
                msg["tool_calls"] = calls
            out.append(msg)
            continue
        # user turn: tool results become "tool" messages; everything else one user message
        if isinstance(content, str):
            out.append({"role": "user", "content": content})
            continue
        rest = []
        for b in content or []:
            if _g(b, "type") == "tool_result":
                res = _g(b, "content")
                text = res if isinstance(res, str) else _content_to_text(res, settings)
                if _g(b, "is_error"):
                    text = f"(error) {text}"
                out.append({"role": "tool", "tool_name": names.get(_g(b, "tool_use_id"), ""),
                            "content": text})
            else:
                rest.append(b)
        if rest:
            out.append({"role": "user", "content": _content_to_text(rest, settings)})
    return out


# Models that think out loud first unless told not to (their "instruct" builds don't have the switch)
_THINKS = re.compile(r"(^|/)(qwen3(\.\d+)?|qwen35)(:(?!.*(instruct|coder))|$)", re.I)


# ---------------------------------------------------------------- the backend
class OllamaBackend:
    name = "local"

    def __init__(self, settings: dict):
        self.settings = settings

    def create(self, *, model: str, messages: list, system=None, tools=None,
               max_tokens: int = 4096, output_config: dict | None = None, temperature: float | None = None,
               **_ignored) -> Response:
        """Same keywords as Claude's messages.create; Claude-only ones are ignored."""
        s = self.settings
        otools, dropped = convert_tools(tools)
        body = {"model": model, "stream": False,
                "messages": convert_messages(messages, system, s, NO_WEB if dropped else ""),
                "options": {"num_ctx": int(s.get("num_ctx", 16384)),
                            "num_predict": int(min(max_tokens, s.get("max_tokens", max_tokens)))},
                "keep_alive": s.get("keep_alive", "10m")}
        if temperature is not None or "temperature" in s:
            body["options"]["temperature"] = float(s["temperature"] if temperature is None else temperature)
        if training_now():                 # the GPU is busy training the style model: use the CPU
            body["options"]["num_gpu"] = 0
        if "think" in s:
            body["think"] = bool(s["think"])
        elif _THINKS.search(model):        # answers in seconds, not after a page of hidden reasoning
            body["think"] = False
        if otools:
            body["tools"] = otools
        fmt = (output_config or {}).get("format") or {}
        if fmt.get("type") == "json_schema":
            body["format"] = fmt["schema"]
        r = _post(s["url"], "/api/chat", body, float(s.get("timeout", 600)))
        msg = r.get("message") or {}
        content: list[Block] = []
        text = _EMPTY_TAGS.sub("", msg.get("content") or "")
        if not msg.get("tool_calls") and (call := _written_call(text, {t["function"]["name"] for t in otools or []})):
            msg, text = {**msg, "tool_calls": [{"function": {"name": call[0], "arguments": call[1]}}]}, ""
        if text:
            content.append(Block(type="text", text=text))
        for c in msg.get("tool_calls") or []:
            fn = c.get("function") or {}
            args = fn.get("arguments") or {}
            if isinstance(args, str):           # some models return a JSON string
                try:
                    args = json.loads(args)
                except ValueError:
                    args = {"_raw": args}
            content.append(Block(type="tool_use", id=c.get("id") or f"toolu_local_{secrets.token_hex(8)}",
                                 name=fn.get("name", ""), input=args))
        if any(b.type == "tool_use" for b in content):
            stop = "tool_use"
        elif r.get("done_reason") == "length":
            stop = "max_tokens"
        else:
            stop = "end_turn"
        usage = {"input_tokens": r.get("prompt_eval_count", 0), "output_tokens": r.get("eval_count", 0)}
        return Response(content, stop, model, usage)


def ping(url: str, timeout: float = 3) -> list[str]:
    """Names of the models the Ollama server has, or raise LocalError."""
    try:
        with urllib.request.urlopen(url.rstrip("/") + "/api/tags", timeout=timeout) as r:
            return [m["name"] for m in json.loads(r.read().decode()).get("models", [])]
    except (urllib.error.URLError, TimeoutError, ConnectionError, ValueError) as e:
        raise LocalError(f"Can't reach Ollama at {url}: {e}") from None
# Cups_Y1106
