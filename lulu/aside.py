"""Messages the owner sends while Lulu is busy with a task (an application, a long search).

The task keeps going; the message isn't refused any more:
  - a question about what Lulu is waiting on ("what is she asking with Month and Year?") is
    answered here, from the questions on screen and their context, by the local model with no
    tools (it can't touch the task or the page);
  - a job-site email and password are saved for job sites (lulu/accounts.py, encrypted) and the
    password never reaches the chat, its history or a model;
  - anything else waits and runs as the next message once the task is done.
"""
from __future__ import annotations

import json
import re

from . import accounts, llm

_EMAIL = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")


def login_in(text: str) -> tuple[str, str] | None:
    """An email and a password given together ("email x@y.com password Abc12345!")."""
    m = _EMAIL.search(text)
    if not m:
        return None
    for pm in accounts._IN_CHAT.finditer(text):
        w = pm.group(2).rstrip(".,!?")
        if w != m.group(0) and (re.search(r"[\d\W_]", w) or re.search(r"(is|:|=)\s*[\"'`]?$", pm.group(1), re.I)):
            return m.group(0), w
    return None


_DONE = re.compile(r"\b(done|finished|logged in|signed in|log(ged)? ?in now|i'?m in|go on|go ahead|carry on|continue|proceed|"
                   r"start (filling|now|it)|fill (it|the form)|you can (go|start|continue)|over to you|your turn)\b", re.I)


def done_saying(text: str) -> bool:
    """The owner saying they've finished their step in Lulu's browser ("I've logged in, start filling")."""
    t = text.strip()
    return len(t) < 200 and "?" not in t and bool(_DONE.search(t))


_CODE = re.compile(r"(verification|security|one-?time|confirmation|access) (code|pin)|passcode|\botp\b", re.I)


def wants_code(ask: dict) -> str:
    """The id of the box waiting for an emailed code, when that is all a question asks. The owner needs a minute to find the email."""
    fs = [f for f in ask.get("fields") or [] if f.get("required") or _CODE.search(f.get("label") or "")]
    return fs[0]["id"] if (len(fs) == 1 or _digits(fs)) and _CODE.search(fs[0].get("label") or "") else ""


def _digits(fs: list[dict]) -> bool:
    """One box for each digit of the code ("Enter verification code digit 1 of six", Stanford)."""
    return 4 <= len(fs) <= 8 and all(_CODE.search(f.get("label") or "") and re.search(rf"\b(digit|character) {n}\b", f["label"], re.I) for n, f in enumerate(fs, 1))


def code_answers(ask: dict, code: str) -> dict:
    """{box: what goes in it}, or {} when the code doesn't fit the boxes."""
    fs = [f for f in ask.get("fields") or [] if f.get("required") or _CODE.search(f.get("label") or "")]
    if len(fs) > 1:
        return {f["id"]: c for f, c in zip(fs, code)} if _digits(fs) and len(code) == len(fs) else {}
    return {fs[0]["id"]: code} if fs else {}


def code_in(text: str) -> str:
    """"The code for ADP is 123456" or just "123456": the code itself, or "" when it isn't plain."""
    t = text.strip()
    hits = [w for w in re.findall(r"(?<![\w-])[A-Z0-9]{4,8}(?![\w-])", t) if re.search(r"\d", w)]
    return hits[0] if len(hits) == 1 and "?" not in t and (t == hits[0] or re.search(r"\b(code|passcode|otp|pin)\b", t, re.I)) else ""


def open_questions(events: list[dict]) -> list[dict]:
    """Questions Lulu is waiting on in this chat (ask events with no answer yet)."""
    answered = {e.get("id") for e in events if e.get("type") == "answered"}
    return [e for e in events if e.get("type") == "ask" and e.get("id") not in answered]


def _brief(ask: dict) -> str:
    if ask.get("kind") == "form":
        rows = []
        for f in ask.get("fields") or []:
            opts = f.get("options") or []
            rows.append({"question": f.get("label"), "where on the page": f.get("context") or "",
                         "note": f.get("why") or "", "suggested": f.get("value") or "",
                         "choices": opts[:12] + (["…"] if len(opts) > 12 else [])})
        return f"{ask.get('question')}\n{json.dumps(rows, ensure_ascii=False, indent=1)}"
    if ask.get("kind") == "browser":
        return (f"A step for the owner in your browser: {ask.get('question')}. They do it in the browser shown in the app, "
                "then press 'Done, Lulu can go on' (or tell you they're done); then you fill in the rest of the form yourself.")
    return f"{ask.get('question')} {ask.get('detail') or ''}".strip()


def reply(text: str, task: str, asks: list[dict], profile: str = "") -> str:
    """Answer a question asked while a task runs, about what's on screen. No tools: talk only."""
    shown = "\n\n".join(_brief(a) for a in asks[-2:]) or "(nothing: she is working, not waiting on you)"
    system = ("You are Lulu, the owner's assistant. You are in the middle of a task and the owner has asked "
              "you something about it. Explain plainly and briefly what each question on screen is asking, "
              "using 'where on the page' (the section, the job or school in that block, start or end date) "
              "and the site's note. If their profile below answers it, say what you would put. You can't "
              "fill or change anything from here: tell them to type or pick the answer in the question card "
              "and press its button. Talk only about what is listed below: never invent other questions, "
              "fields or notes, and never tell them to type into the form fields themselves (you fill those). "
              "Never invent facts about them.")
    prompt = (f"Task: {task or 'a task'}\n\nWhat you are waiting on:\n{shown}\n\n"
              + (f"Their profile:\n{profile[:4000]}\n\n" if profile else "")
              + f"The owner asks: {text}")
    return llm.ask("chat", prompt, system=system, effort="low", max_tokens=700, private=True)

# Cups_Y1106
