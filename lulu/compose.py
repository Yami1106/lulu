"""Send email and document writing to Lulu's "in your voice" writer, decided in code.

The small local chat model often answered "write a mail with over 50 words" or "slightly more
professional" by itself, in its own generic voice, and when it did call the writer it retyped the
result (putting back em dashes the writer had taken out, dropping the check line). So:
  - detect() recognises a writing request from the owner's message with plain rules and says
    which writer tool to run, with what (no model involved in the decision);
  - the chat (lulu/chat.py) then runs it and shows the writer's text exactly as it came out,
    via reply(), whether the router or the model chose the tool.

What counts as a writing request:
  - pasted text + an instruction like "rewrite this (in my style)", "make this sound like me",
    "polish this", "more formal" -> rewrite_in_my_style(pasted text, how=instruction);
  - a follow-up on the last draft in this chat ("again", "longer", "over 50 words", "slightly more
    professional", "rewrite the email to Luke") -> rewrite_in_my_style(last draft, how=message);
  - "write/draft/compose an email/letter/document ..." -> draft_in_my_style(the message).
Questions about mail ("did I get an email", "summarize this email"), calendar, jobs and attached
files are left to the model.
"""
from __future__ import annotations

import re

WRITER_TOOLS = ("rewrite_in_my_style", "draft_in_my_style")

_DOC = r"(e-?mail|mail|letter|cover letter|message|note|reply|response|document|essay|report|" \
       r"statement|bio|paragraph|post|text)"
_DOC_KIND = re.compile(r"\b(document|essay|report|statement( of purpose)?|bio|paragraph|sop)\b")
_REWRITE = re.compile(r"\b(re-?write|re-?do|re-?word|re-?phrase|revise|polish|tweak|edit|improve|"
                      r"shorten|lengthen|expand|tighten|in my (style|voice|tone)|sound(s)? (more )?like me|"
                      r"my (style|voice|tone)|fix (this|it|that|the)|make (it|this|that)|"
                      r"(more|less|slightly|bit|little) (professional|formal|casual|friendly|polite|"
                      r"concise|natural|conversational|warm|direct|detailed|human)\w*|"
                      r"(longer|shorter)|(over|at least|under|about|around|max(imum)?) \d+ words|"
                      r"once (again|more)|again|another version|try again)\b")
_NEW = re.compile(rf"\b(write|draft|compose|prepare|create|make|put together|type up|help me write)\b"
                  rf"[^.?!\n]{{0,40}}?\b{_DOC}s?\b")
_NOT_WRITING = re.compile(r"\b(summari[sz]e|summary|translate|what does|what is|explain|read (me|this)|"
                          r"did i (get|receive)|any (new )?(e-?mails?|mail)|check (my )?(e-?mail|mail|inbox)|"
                          r"calendar|meeting invite|add (this|it|that) to|apply|job|resume|cv\b|grades?|"
                          r"gpa|cgpa|transcript|certificate|send me)\b")
_TONE = re.compile(r"\b(professional|formal|casual|friendly|polite|concise|natural|conversational|warm|"
                   r"direct|detailed|human|polished|cheerful|serious|confident|humble|enthusiastic)\w*\b")
_REPLY = re.compile(r"\b(reply|respond|answer)\b")
_FOLLOW_UP_MAX_WORDS = 30


def _split(user: str) -> tuple[str, str]:
    """(instruction, pasted text): the pasted part is the longest block of 12+ words; the
    instruction is what's left (the owner's own words around it)."""
    blocks = [b for b in re.split(r"\n\s*\n", user.strip()) if b.strip()]
    if len(blocks) < 2:
        lines = user.strip().splitlines()
        if len(lines) >= 3 and len(lines[-1].split()) <= 15:       # text, then one instruction line
            return lines[-1].strip(), "\n".join(lines[:-1]).strip()
        if len(lines) >= 3 and len(lines[0].split()) <= 15 and lines[0].rstrip().endswith(":"):
            return lines[0].strip(), "\n".join(lines[1:]).strip()
        return user.strip(), ""
    # The instruction is a short first or last block; everything else is the pasted text.
    for idx in (len(blocks) - 1, 0):
        b = blocks[idx]
        if len(b.split()) <= 25 and (_REWRITE.search(b.lower()) or _NEW.search(b.lower())
                                     or _REPLY.search(b.lower())):
            rest = blocks[:idx] + blocks[idx + 1:]
            if sum(len(x.split()) for x in rest) >= 12:
                return b.strip(), "\n\n".join(rest).strip()
    return user.strip(), ""


def _kind(s: str) -> str:
    return "document" if _DOC_KIND.search(s.lower()) else "email"


def _how(instruction: str) -> str:
    """The instruction minus a plain 'rewrite this in my style' (which adds nothing)."""
    h = re.sub(r"(?i)\b(please|can you|could you|now|i want you to|for me)\b", " ", instruction)
    h = re.sub(r"(?i)\b(re-?write|redo|reword|rephrase)\b( (this|it|that|the (e-?mail|mail|message|text|"
               r"letter|document)))?( (in|to) my (style|voice|tone))?( as well)?", " ", h)
    h = re.sub(r"\s+", " ", h).strip(" .,:;!-")
    return h


_TYPOS = re.compile(r"\b(?:(w(?:i|ri|r|rti|irt)te|wrie|rite|wriet)|(darft|drfat|dratf)|(emial|e-?mial|mial|eamil|maill?))\b", re.I)


def _untypo(s: str) -> str:
    """"wite a mial" is still a request to write an email."""
    return _TYPOS.sub(lambda m: "write" if m.group(1) else "draft" if m.group(2) else "mail", s)


def with_own_words(args: dict, typed: str) -> dict:
    """The chat model rephrases what it passes to the writer and can lose the point: put the owner's
    own message first."""
    req = str(args.get("request", ""))
    if not typed or typed.strip().lower() in req.lower():
        return args
    return {**args, "request": f"{typed.strip()}\n(Details from the chat: {req})" if req else typed.strip()}


def detect(user: str, last_draft: str | None, has_attachments: bool = False) -> tuple[str, dict] | None:
    """Which writer to run for this message, or None to let the chat model decide."""
    if has_attachments or not user.strip():
        return None
    instruction, pasted = _split(user)
    low = _untypo(instruction.lower())
    if _NOT_WRITING.search(low):
        return None
    if pasted:
        if _REPLY.search(low):                                     # a reply to a pasted email: new text
            return "draft_in_my_style", {"request": user.strip(), "kind": "email"}
        if _REWRITE.search(low) or _NEW.search(low):
            return "rewrite_in_my_style", {"text": pasted, "how": _how(instruction),
                                           "kind": _kind(instruction + " " + pasted[:200])}
        return None
    words = len(user.split())
    # a short follow-up naming only a tone ("slight mire professionally") counts too
    rewrite_word = bool(_REWRITE.search(low)) or (words <= 12 and bool(_TONE.search(low)))
    new_doc = bool(_NEW.search(low))
    if last_draft and words <= _FOLLOW_UP_MAX_WORDS and rewrite_word:
        # "rewrite the email to Luke again", "over 50 words", "slightly more professional"
        return "rewrite_in_my_style", {"text": last_draft, "how": _how(instruction) or instruction.strip(),
                                       "kind": _kind(low)}
    if last_draft and new_doc and words <= _FOLLOW_UP_MAX_WORDS and \
            not re.search(r"\b(to|for|about|regarding|asking|telling|inviting|thanking)\b", low):
        # "write a mail which has over 50 words total": no new recipient or topic -> the same mail
        return "rewrite_in_my_style", {"text": last_draft, "how": instruction.strip(), "kind": _kind(low)}
    if new_doc:
        return "draft_in_my_style", {"request": user.strip(), "kind": _kind(low)}
    return None


_NOTE = re.compile(r"\n\n\((Spelling and grammar check|Remaining style flags):.*\Z", re.S)


def strip_notes(tool_output: str) -> str:
    """A writer tool's output without the check/flag lines under it: the draft itself."""
    return _NOTE.sub("", tool_output).strip()


def last_draft(messages: list) -> str | None:
    """The most recent draft a writer tool produced in this chat (its text only)."""
    ids = {}
    for m in messages:
        if m.get("role") == "assistant" and isinstance(m.get("content"), list):
            for b in m["content"]:
                t = b.get("type") if isinstance(b, dict) else getattr(b, "type", "")
                name = b.get("name") if isinstance(b, dict) else getattr(b, "name", "")
                if t == "tool_use" and name in WRITER_TOOLS:
                    ids[b.get("id") if isinstance(b, dict) else getattr(b, "id", "")] = True
    for m in reversed(messages):
        if m.get("role") == "user" and isinstance(m.get("content"), list):
            for b in m["content"]:
                if isinstance(b, dict) and b.get("type") == "tool_result" and b.get("tool_use_id") in ids \
                        and not b.get("is_error"):
                    return strip_notes(str(b.get("content", ""))) or None
    return None


def reply(tool_output: str) -> str:
    """What the chat shows: the draft exactly as the writer made it, in a copyable block, then
    the check line and any style flags."""
    draft = strip_notes(tool_output)
    notes = tool_output[len(_NOTE.sub("", tool_output)):].strip()
    fence = "````" if "```" in draft else "```"
    return f"{fence}text\n{draft}\n{fence}" + (f"\n\n{notes}" if notes else "")

# Cups_Y1106
