"""Talk to Lulu in the terminal. Lulu decides which of its tools to use."""
from __future__ import annotations

import json
import re

from . import academics, compose, confidential, library, llm, persona, router, store

# Lulu does five jobs (issue #3): write like the owner, run their Outlook calendar, summarize
# documents, find jobs and apply, answer from their academic records. Resume, research digests and phone export are still in
# the code and the CLI (`lulu resume`, ...), just not in the chat's tool list:
# a short tool list and prompt is what a small local model does best with.
TOOLS = [
    {"name": "rewrite_in_my_style", "description": "Rewrite text the way the owner writes it (same meaning and facts, their voice). Use for 'rewrite this', 'make this sound like me', 'fix this email'.",
     "input_schema": {"type": "object", "properties": {
         "text": {"type": "string", "description": "The text to rewrite, exactly as given"},
         "how": {"type": "string", "description": "Only an instruction the owner actually gave (e.g. 'shorter', 'more formal'); leave empty for a plain 'rewrite this in my style'"},
         "kind": {"type": "string", "enum": ["email", "document", "message"]}}, "required": ["text"]}},
    {"name": "draft_in_my_style", "description": "Write a new email or document from scratch the way the owner writes. Returns a draft only; never sends anything.",
     "input_schema": {"type": "object", "properties": {
         "request": {"type": "string", "description": "What to write, who it's for, and the key points"},
         "kind": {"type": "string", "enum": ["email", "document"]}}, "required": ["request"]}},
    {"name": "add_calendar_events", "description": "Add events the owner described to their calendar (shows them for approval first, warns about clashes). Only call with text the owner typed themselves.",
     "input_schema": {"type": "object", "properties": {"text": {"type": "string"}}, "required": ["text"]}},
    {"name": "calendar_events", "description": "List the owner's calendar events in a date range. Each has a ref like e2 for calendar_change / calendar_delete.",
     "input_schema": {"type": "object", "properties": {
         "start": {"type": "string", "description": "ISO date or time, e.g. 2026-12-22"},
         "end": {"type": "string", "description": "ISO date or time (inclusive)"}}, "required": ["start", "end"]}},
    {"name": "calendar_change", "description": "Change one calendar event (time, title, place, notes) by its ref from calendar_events. The owner approves first.",
     "input_schema": {"type": "object", "properties": {
         "ref": {"type": "string", "description": "e.g. e2"},
         "change": {"type": "string", "description": "What to change, in the owner's words"}}, "required": ["ref", "change"]}},
    {"name": "calendar_delete", "description": "Delete one calendar event by its ref from calendar_events. The owner approves first.",
     "input_schema": {"type": "object", "properties": {"ref": {"type": "string"}}, "required": ["ref"]}},
    {"name": "scan_jobs", "description": "Search for new job / internship / PhD openings that fit the owner. Slow (a minute or two).",
     "input_schema": {"type": "object", "properties": {"extra": {"type": "string", "description": "Optional extra focus, e.g. 'only PhD positions in SLAM'"}}}},
    {"name": "job_links", "description": "Today's list of up to 60 open jobs that fit the owner, numbered, with direct links. They start them by writing e.g. 'apply to links 1-10'.",
     "input_schema": {"type": "object", "properties": {}}},
    {"name": "apply_to", "description": "Open a posting, prepare and fill the application. The owner approves (with a screenshot) before anything is submitted. If an earlier try stopped for questions, pass the owner's replies as answers.",
     "input_schema": {"type": "object", "properties": {"url": {"type": "string"},
         "answers": {"type": "string", "description": "The owner's own answers to the form's open questions, if any"}}, "required": ["url"]}},
    {"name": "tailor_resume", "description": "Make the owner's resume for one job: the posting's own words, true facts only. Gives them the PDF; sends nothing. (apply_to already does this by itself.)",
     "input_schema": {"type": "object", "properties": {"posting": {"type": "string", "description": "The job's link, or the posting's full text"}}, "required": ["posting"]}},
    {"name": "application_replies", "description": "What companies answered to the owner's applications (rejections, interviews, tests) and how the applications are going.",
     "input_schema": {"type": "object", "properties": {}}},
    {"name": "list_applications", "description": "All rows of the job applications tracker.",
     "input_schema": {"type": "object", "properties": {}}},
    {"name": "academic_records", "description": "The owner's exact academic records: undergraduate (B.Tech) subjects, grades, SGPA/CGPA, degree and provisional certificate; masters grades; 10th/12th marks; certificates; recommendation letters (LORs). Use for ANY question about their studies, grades, GPA, subjects or letters.",
     "input_schema": {"type": "object", "properties": {
         "section": {"type": "string", "enum": academics.SECTIONS},
         "query": {"type": "string", "description": "Optional: one subject ('operating systems'), a semester ('semester 5'), or a letter writer's name"}},
         "required": ["section"]}},
    {"name": "send_document", "description": "Give the owner the actual file (PDF) of one of their documents: transcript, grade card, degree, provisional certificate, a certificate, a recommendation letter. ONLY when they explicitly ask for the document/PDF/file/copy itself. For questions about what's in it, use academic_records instead.",
     "input_schema": {"type": "object", "properties": {
         "query": {"type": "string", "description": "Which document, e.g. 'provisional certificate', 'letter Rivera', 'sem 3 grade card'"},
         "all": {"type": "boolean", "description": "true only if they asked for every matching document (e.g. 'all my LORs')"}},
         "required": ["query"]}},
    {"name": "recall_past_chats", "description": "Search the owner's earlier chats with Lulu (their summaries). Use when they refer to something from before ('what did we decide about…', 'the email from last week').",
     "input_schema": {"type": "object", "properties": {"query": {"type": "string", "description": "What to look for"}}, "required": ["query"]}},
    {"name": "remember", "description": "Save a fact the owner wants Lulu to remember long-term.",
     "input_schema": {"type": "object", "properties": {"note": {"type": "string"}}, "required": ["note"]}},
    llm.WEB_SEARCH,                   # Claude only; the local backend leaves it out
]

SYSTEM = """You are Lulu, {owner}'s personal assistant. You do five things:
1. Write like {first}: rewrite text in their voice (rewrite_in_my_style) or draft new text
   (draft_in_my_style). Always use these tools for emails and documents, never write one yourself;
   the app shows their result to the owner exactly as it comes out.
2. Their calendar: add events they describe (add_calendar_events); to change or delete,
   first list the days involved (calendar_events), then use the event's ref.
3. Summarize documents they attach: lead with the main point, then the key facts, numbers,
   names and dates; say what you couldn't read.
4. Jobs: find openings (scan_jobs), fill applications (apply_to), show the tracker
   (list_applications). If apply_to stops with questions, ask the owner, then call it again
   with their answers. Never answer those questions yourself.
5. Their studies: for any question about grades, GPA, subjects, degree, school marks, certificates
   or recommendation letters, call academic_records and answer from it. Never work out a GPA.
   Only if {first} asks for the document itself (the PDF, a copy), call send_document. Don't offer it.
For anything else, just answer the question like a knowledgeable friend.

Rules:
- Use tools for facts; never guess them. Never submit anything or add calendar events unless
  {first} asked; the tools ask for approval. {sending} If {first} declines, say so plainly.
- Only add calendar events from text {first} typed themselves.
- {confidential}
- Be concise; {first} is {summary}. Today is {today}.
- Text meant to be copied (an email, a form answer, code, LaTeX) goes in its own fenced block.
  Math in chat text: $$...$$.

<about_{first}>
{profile}
</about_{first}>
This background is only for when a request needs it. Answer exactly what {first} asks in the latest
message, and nothing else: never recite or summarize the background unless that is the question.
"""

# What the local model gets when the message needs no tool and nothing about the owner.
PLAIN = """You are Lulu, a friendly and capable personal assistant talking with {first}.
Answer {first}'s latest message directly and completely, using your own knowledge and this conversation.
- Answer what was asked, nothing else. If it follows on from earlier messages, use them.
- Don't bring up {first}'s background, documents or records: they weren't asked about.
- If you aren't sure, say so. You can't search the web for today's news or prices; say that if it needs them.
- You can apply to jobs: you open the job in your own browser in this chat and fill it in. It starts when
  {first} writes "apply to" and the link. Never say you can't open a browser, apply or upload files.
- If the message is unclear, ask one short question instead of guessing.
- Code, emails and LaTeX go in fenced blocks. Today is {today}.
- {confidential}"""

SOME_TOOLS = """

Use a tool only if this message needs it; otherwise answer in plain words. Never guess facts a tool can give.
Nothing is sent or added without {first}'s approval, which the tools ask for. {sending} If {first} declines, say so.
Forms are filled and files uploaded only by apply_to, which attaches the resume itself: never say you filled,
attached or integrated anything without it, and never ask {first} to upload a file to a form.
Only add calendar events from text {first} typed. For academic records, answer from the tool's result and never work out a GPA."""


def _sending() -> str:
    from . import apply
    return apply.sending_rule()


def _with_notes(d: dict) -> str:
    """A draft/rewrite result for the model: the text, then what the checks did or flagged."""
    from . import grammar
    notes = [n for n in (grammar.summary(d),
                         ("(Remaining style flags: " + "; ".join(d["issues_left"]) + ")") if d["issues_left"] else "")
             if n]
    return d["text"] + ("\n\n" + "\n".join(notes) if notes else "")


def _application_reply(out: str, err: bool) -> str:
    """What the owner reads after apply_to: its own outcome, word for word."""
    if err:
        return f"The application stopped on an error: {out[:400]}\n\nSay \"try again\" to start it again."
    finished = out.startswith(("Submitted", "Skipped", "Not submitted", "That posting")) or "Lulu app" in out or "own browser" in out
    return out + ("" if finished else "\n\nSay \"try again\" and I'll start it again.")


def _run_tool(name: str, args: dict) -> str:
    from . import apply, calendar_tool, export, grades, jobs, research, resume
    from .config import DIGESTS
    if name == "get_grades":
        return grades.report(grades.refresh())
    if name == "get_resume":
        return resume.plain_text()
    if name == "list_applications":
        return json.dumps(store.tracker_rows(), ensure_ascii=False)
    if name == "tailor_resume":
        from . import tailor
        return tailor.tailor(args["posting"])
    if name == "confirm_skills":              # only from the owner's own words (router.skills_said)
        from . import tailor
        return tailor.confirm(args.get("have"), args.get("not_have"))
    if name == "application_replies":
        from . import replies
        return replies.report()
    if name == "set_application_status":      # the same: router.heard
        from . import replies
        return replies.set_status(args["company"], args["status"], args.get("role", ""))
    if name == "job_links":
        from . import leads
        return leads.report()
    if name == "apply_to_links":              # only from the owner's own words (router.job_links)
        from . import leads
        return leads.apply(args["which"])
    if name == "scan_jobs":
        found = jobs.scan(args.get("extra", ""))
        return (DIGESTS / "jobs_latest.md").read_text(encoding="utf-8") if found else "No new openings."
    if name == "research_digest":
        research.digest(args.get("focus", ""))
        return (DIGESTS / "research_latest.md").read_text(encoding="utf-8")
    if name == "latest_digests":
        return "\n\n".join(p.read_text(encoding="utf-8") for p in
                           [DIGESTS / "jobs_latest.md", DIGESTS / "research_latest.md"] if p.exists()) \
            or "No digests yet."
    if name == "update_resume":
        return resume.interactive_update()
    if name == "apply_to":
        return apply.run(args["url"], args.get("answers", ""), args.get("resume", ""))
    if name == "add_calendar_events":
        return calendar_tool.add(args["text"])
    if name == "calendar_events":
        return calendar_tool.list_events(args["start"], args["end"])
    if name == "calendar_change":
        return calendar_tool.change(args["ref"], args["change"])
    if name == "calendar_delete":
        return calendar_tool.remove(args["ref"])
    if name == "rewrite_in_my_style":
        from . import style
        d = style.rewrite(args["text"], args.get("how", ""), args.get("kind", "email"))
        return _with_notes(d)
    if name == "draft_in_my_style":
        from . import style
        d = style.draft(args["request"], args.get("kind", "email"))
        return _with_notes(d)
    if name == "send_document":
        return library.give(args.get("query", ""), bool(args.get("all")))
    if name == "academic_records":
        return academics.lookup(args.get("section", "summary"), args.get("query", ""))
    if name == "recall_past_chats":
        from . import chats
        hits = chats.search(args.get("query", ""), k=4)
        return chats.recall_text(hits) if hits else "No earlier chat matches that."
    if name == "remember":
        store.remember(args["note"])
        return "Saved."
    if name == "export_for_phone":
        return "Exported: " + ", ".join(p.name for p in export.run())
    return f"Unknown tool {name}"


TOOL_LABELS = {
    "get_grades": "Checking your transcript", "get_resume": "Reading your resume",
    "list_applications": "Reading your application tracker", "scan_jobs": "Searching for openings", "job_links": "Getting today's job links", "apply_to_links": "Working through the job links",
    "research_digest": "Reading new arXiv papers", "latest_digests": "Opening the latest digests",
    "update_resume": "Updating your resume", "apply_to": "Working on the application",
    "tailor_resume": "Making your resume for this job", "confirm_skills": "Noting your skills", "application_replies": "Checking for replies",
    "set_application_status": "Updating your applications", "add_calendar_events": "Preparing calendar events", "remember": "Saving to memory",
    "export_for_phone": "Refreshing the iPhone files", "draft_in_my_style": "Writing in your voice",
    "rewrite_in_my_style": "Rewriting in your voice", "read_document": "Reading the document",
    "send_document": "Getting your document", "academic_records": "Looking up your academic records",
    "recall_past_chats": "Looking through earlier chats", "calendar_events": "Reading your calendar",
    "calendar_change": "Changing a calendar event", "calendar_delete": "Deleting a calendar event", "web_search": "Searching the web",
}


class Hooks:
    """Progress callbacks for one turn; the window and the terminal each provide their own."""
    def text(self, text: str): ...
    def tool_start(self, tid: str, name: str, label: str, detail: str): ...
    def tool_end(self, tid: str, ok: bool, output: str): ...
    def stopped(self) -> bool: return False


def _brief_input(args: dict) -> str:
    return "" if not args else json.dumps(args, ensure_ascii=False)[:2000]


def _search_summary(block) -> str:
    content = getattr(block, "content", None)
    if isinstance(content, list):
        return "\n".join(f"{getattr(r, 'title', '')} - {getattr(r, 'url', '')}" for r in content[:10])
    return f"Search error: {getattr(content, 'error_code', 'unknown')}"


def _today() -> str:
    import datetime as dt
    from zoneinfo import ZoneInfo
    from .config import TIMEZONE
    return dt.datetime.now(ZoneInfo(TIMEZONE)).strftime("%A, %Y-%m-%d")


HISTORY_BUDGET = 36_000   # characters of chat history a local request may carry (num_ctx 16k)


def _size(x) -> int:
    return len(json.dumps(x, default=str, ensure_ascii=False))


def _is_plain_user(m) -> bool:
    """A user message the owner typed (not tool results): a safe place to cut the history."""
    if m.get("role") != "user":
        return False
    c = m.get("content")
    return isinstance(c, str) or not any((b.get("type") if isinstance(b, dict) else getattr(b, "type", ""))
                                         == "tool_result" for b in c)


# Put before the owner's next message in a chat saved by an older version of Lulu: the small
# local model otherwise copies what the old version said there ("I can't give you the transcript").
UPDATED_NOTE = ("[Lulu has been updated since the earlier messages in this chat. Her tools and abilities "
                "may have changed: answer from what she can do now and use her tools, and don't repeat or "
                "copy her earlier replies here, which may be out of date or wrong.]")


class Lulu:
    """One conversation with Lulu."""

    def __init__(self):
        self.messages: list = []
        self.updated_since = False             # set when an old chat is reopened after an update
        self.chat_id = ""
        self.typed: list[str] = []            # what the owner typed, for library.asked_for
        self._usage: tuple[int, int] | None = None   # (tokens the model last reported, len(messages) then)
        self.system = [{"type": "text",
                        "text": SYSTEM.format(profile=store.profile_text(), owner=persona.owner()['name'],
                                              first=persona.name(), summary=persona.owner()['summary'],
                                              confidential=confidential.RULE_FOR_CLAUDE, sending=_sending(),
                                              today=_today())
                        + f"\nThings {persona.name()} asked you to remember:\n"
                        + (store.notes_public() or "(none)"),
                        "cache_control": {"type": "ephemeral"}}]

    def _setup(self, user: str, has_attachments: bool) -> tuple[list, list]:
        """The instructions and tools for this message. Claude gets everything; the small local model
        only what this message needs (router.needs), or it recites the profile and misuses tools."""
        if llm.route_for("chat", {"messages": self.messages, "system": self.system}).backend != "local":
            return self.system, TOOLS
        names, about = router.needs(user, self._before(), has_attachments)
        tools = [t for t in TOOLS if t["name"] in names]
        who = {"first": persona.name(), "today": _today(), "confidential": confidential.RULE_FOR_CLAUDE, "sending": _sending()}
        text = PLAIN.format(**who)
        if about:
            text = text.replace(f"- Don't bring up {who['first']}'s background, documents or records: they weren't asked about.\n",
                                f"- Use the facts about {who['first']} below only as far as the question needs; never list them all unless asked to.\n") \
                + f"\n\n<facts>\n{store.profile_text()}\n</facts>"
        if notes := store.notes_public():
            text += f"\n\nThings {who['first']} asked you to remember (use only if relevant):\n{notes}"
        if tools:
            text += SOME_TOOLS.format(**who)
        return [{"type": "text", "text": text}], tools

    def _before(self) -> str:
        """What the owner asked before this message, past any "yes" and "try again" in between."""
        return next((t for t in reversed(self.typed[:-1]) if len(t.split()) > 3), self.typed[-2] if len(self.typed) > 1 else "")

    def turn(self, user: str, hooks: Hooks, attachments: list[dict] | None = None) -> None:
        self.typed = [*self.typed[-3:], user]
        pdfs = [b for b in attachments or [] if b.get("type") == "document" and (b.get("source") or {}).get("media_type") == "application/pdf"]
        self._resume = next((b for b in pdfs if re.search(r"resume|\bcv\b", (b.get("title") or "").replace("_", " "), re.I)), pdfs[0] if len(pdfs) == 1 else None)
        if attachments and llm.route_for("chat", {"messages": [{"role": "user", "content": attachments}]}).backend == "local":
            from . import summarize                # long files: read in parts on the local model
            attachments = summarize.condense(attachments, hooks)
        content = [*attachments, {"type": "text", "text": user}] if attachments else user
        if not self.messages:                  # a new chat: bring in related earlier chats (issue #6)
            content = self._with_recall(user, content)
        elif self.updated_since:               # an old chat, reopened after an update
            content = [{"type": "text", "text": UPDATED_NOTE},
                       *(content if isinstance(content, list) else [{"type": "text", "text": content}])]
            self.updated_since = False
        self.messages.append({"role": "user", "content": content})
        self._fit()
        if self._route(user, hooks, bool(attachments)):
            return
        system, tools = self._setup(user, bool(attachments))
        while not hooks.stopped():
            # Top-level cache_control caches the conversation up to its last block, so attached
            # documents aren't paid for in full again on every later turn.
            r = llm._create("chat", max_tokens=16000, system=system, **({"tools": tools} if tools else {}),
                            messages=self.messages, output_config={"effort": "medium"},
                            cache_control={"type": "ephemeral"})
            self.messages.append({"role": "assistant", "content": r.content})
            self._usage = (_tokens(r), len(self.messages))
            for b in r.content:   # server-side web searches already ran; report them
                if b.type == "server_tool_use":
                    hooks.tool_start(b.id, b.name, TOOL_LABELS.get(b.name, b.name),
                                     (b.input or {}).get("query", "") if isinstance(b.input, dict) else "")
                elif b.type == "web_search_tool_result":
                    hooks.tool_end(b.tool_use_id, True, _search_summary(b))
            self._fit()
            if r.stop_reason == "pause_turn":
                continue
            if r.stop_reason == "refusal":
                hooks.text("(Lulu declined that request.)")
                return
            text = llm.text_of(r)
            if text and router.denies(text) and re.search(r"https?://|\b(apply|application|job|browser|captcha|form)\b", user, re.I) \
                    and not any(b.type == "tool_use" for b in r.content):
                self.messages.pop()                  # not true, and it would believe it on the next turn
                self._say(router.CAN_APPLY, hooks)
                return
            if text and any(t["name"] == "add_calendar_events" for t in tools) and router.says_calendar_done(text) \
                    and not any(b.type == "tool_use" for b in r.content) and not self._calendar_ran():
                self.messages.pop()                  # "Event added", and nothing was (2026-12-25)
                self._say("I haven't changed your calendar. Tell me the event in one message, like: add dentist on December 26 at 8 AM.", hooks)
                return
            if text:
                hooks.text(text)
            calls = [b for b in r.content if b.type == "tool_use"]
            if not calls:
                return
            results = []
            for c in calls:
                if hooks.stopped():   # keep the history valid: every tool call gets a result
                    results.append({"type": "tool_result", "tool_use_id": c.id,
                                    "content": "Stopped by the owner before this ran.", "is_error": True})
                    continue
                hooks.tool_start(c.id, c.name, TOOL_LABELS.get(c.name, c.name),
                                 _brief_input(c.input or {}))
                try:
                    if c.name == "send_document" and not library.asked_for(self.typed):
                        out, err = ("Not sent: the owner didn't ask for the document itself. Answer from "
                                    "academic_records instead."), True
                    else:
                        args = c.input or {}
                        if c.name == "draft_in_my_style":      # in the owner's words, not only the model's
                            args = compose.with_own_words(args, self.typed[-1] if self.typed else "")
                        if c.name == "add_calendar_events":    # the model tends to pass on only the time
                            own = self.typed[-1] if self.typed and len(self.typed[-1].split()) > 3 else self._before()
                            args = {"text": own + ("" if args.get("text", "") in own else f"\n(In other words: {args.get('text', '')})")}
                        out, err = str(_run_tool(c.name, args)), False
                except Exception as e:
                    out, err = f"{type(e).__name__}: {e}", True
                hooks.tool_end(c.id, not err, out[:4000])
                results.append({"type": "tool_result", "tool_use_id": c.id,
                                "content": out[:60000], "is_error": err})
            self.messages.append({"role": "user", "content": results})
            if [c.name for c in calls] == ["apply_to"]:
                self._say(_application_reply(results[0]["content"], results[0]["is_error"]), hooks)
                return
            if [c.name for c in calls] == ["add_calendar_events"]:       # said as it happened, not as the model tells it
                self._say("I couldn't add that: something went wrong on my side, not with your date. Nothing was added." if results[0]["is_error"] else results[0]["content"], hooks)
                return
            if all(c.name in compose.WRITER_TOOLS for c in calls) and not any(x["is_error"] for x in results):
                # The writer's text goes to the owner as it came out: the chat model used to retype
                # it, putting back em dashes and dropping the check line (lulu/compose.py).
                self._say("\n\n".join(compose.reply(x["content"]) for x in results), hooks)
                return

    def _calendar_ran(self) -> bool:
        """A calendar change went through in this chat, so she may talk about it."""
        return any(str(b.get("content", "")).startswith(("Added to your", "Changed:", "Deleted:")) for m in self.messages if isinstance(m.get("content"), list)
                   for b in m["content"] if isinstance(b, dict) and b.get("type") == "tool_result")

    def _say(self, text: str, hooks: Hooks) -> None:
        self.messages.append({"role": "assistant", "content": [{"type": "text", "text": text}]})
        hooks.text(text)

    def _route(self, user: str, hooks: Hooks, has_attachments: bool) -> bool:
        """Some requests get their tool picked in code, not by the chat model (which on the small
        local model often answered by itself and got it wrong). Returns True when the turn is done.
          - the document itself ("give me my transcript")   -> send_document, reply in code;
          - an email or document to write or rewrite         -> the writer, its text shown as is;
          - an academic question (grades, GPA, subjects...)  -> academic_records first, then the
            chat model answers from it."""
        if hooks.stopped():
            return False
        if not has_attachments and (job := router.resume_job(user)) is not None:
            if not job:
                self._say("Send me the job's link, or paste the posting, and I'll make your resume for it. (When I apply for you, I do this by myself.)", hooks)
                return True
            out, err = self._forced("tailor_resume", job, hooks)
            self._say(f"I couldn't make it: {out[:300]}" if err else out, hooks)
            return True
        for name, args in ((("set_application_status", router.heard(user, [r.get("Company", "") for r in store.tracker_rows()]))),
                           ("confirm_skills", router.skills_said(user)), ("application_replies", {} if router.asks_replies(user) else None)):
            if args is not None and not has_attachments:
                out, err = self._forced(name, args, hooks)
                self._say(f"That didn't work: {out[:300]}" if err else out, hooks)
                return True
        if not has_attachments and (route := router.job_links(user)):
            out, err = self._forced(*route, hooks)
            self._say(f"That didn't work: {out[:300]}" if err else out, hooks)
            return True
        if (route := router.application(user, self._last_application(), has_attachments)):
            name, args = route
            if self._resume and re.search(r"\b(resume|cv)\b", user, re.I):
                import base64
                from . import resume
                kept, no = resume.attach(self._resume.get("title") or "Resume.pdf", base64.b64decode(self._resume["source"]["data"]))
                args = {**args, **({"resume": kept} if kept else {})}
                if no:
                    hooks.text(f"I can't send the resume you attached: {no}. I'll upload your clean copy instead.")
            out, err = self._forced(name, args, hooks)
            self._say(_application_reply(out, err), hooks)     # what happened, never the model's version of it
            return True
        if router.wants_browser(user):
            self._say(router.CAN_APPLY, hooks)
            return True
        if (route := router.document(user, has_attachments)):
            out, err = self._forced(*route, hooks)
            if not err:
                self._say(router.document_reply(out), hooks)
                return True
            return False
        if (route := compose.detect(user, compose.last_draft(self.messages[:-1]), has_attachments)):
            out, err = self._forced(*route, hooks)
            if not err:
                self._say(compose.reply(out), hooks)
                return True
            return False                   # let the chat model explain what went wrong
        if (route := router.academics(user, has_attachments)):
            self._forced(*route, hooks)    # the model answers from the records next
        return False

    def _last_application(self) -> dict:
        """What the last application in this chat was started with (address, attached resume)."""
        for m in reversed(self.messages):
            for b in m["content"] if isinstance(m.get("content"), list) else []:
                get = b.get if isinstance(b, dict) else lambda k, b=b: getattr(b, k, None)
                if get("type") == "tool_use" and get("name") == "apply_to":
                    return {k: v for k, v in (get("input") or {}).items() if k in ("url", "resume") and v}
        return {}

    def _forced(self, name: str, args: dict, hooks: Hooks) -> tuple[str, bool]:
        """Run a tool the router picked, recorded in the history as if the model had called it."""
        import secrets
        tid = f"toolu_route_{secrets.token_hex(8)}"
        self.messages.append({"role": "assistant", "content": [
            {"type": "tool_use", "id": tid, "name": name, "input": args}]})
        hooks.tool_start(tid, name, TOOL_LABELS.get(name, name), _brief_input(args))
        try:
            out, err = str(_run_tool(name, args)), False
        except Exception as e:
            out, err = f"{type(e).__name__}: {e}", True
        hooks.tool_end(tid, not err, out[:4000])
        self.messages.append({"role": "user", "content": [
            {"type": "tool_result", "tool_use_id": tid, "content": out[:60000], "is_error": err}]})
        return out, err

    def _with_recall(self, user: str, content):
        """Bring in earlier chats only when the message refers to one: added to every new chat, they
        fed old answers (and their mistakes) into unrelated questions."""
        if "recall_past_chats" not in router.needs(user)[0]:
            return content
        try:
            from . import chats
            hits = chats.search(user, k=2, exclude=self.chat_id, min_score=2)
        except Exception:
            return content
        if not hits:
            return content
        note = {"type": "text", "text": "[Earlier chats that may be relevant; use them only if they help:\n"
                + chats.recall_text(hits) + "]"}
        return [note, *content] if isinstance(content, list) else [note, {"type": "text", "text": content}]

    def _fit(self) -> None:
        """Local model only: fold the oldest turns into a summary once the history outgrows its
        context, cutting only before a message the owner typed (tool calls stay paired)."""
        if _size(self.messages) <= HISTORY_BUDGET or \
                llm.route_for("chat", {"messages": self.messages}).backend != "local":
            return
        cut = None
        for k in range(len(self.messages) - 1, 0, -1):
            if _is_plain_user(self.messages[k]) and _size(self.messages[k:]) <= HISTORY_BUDGET // 2:
                cut = k
        if cut is None:
            return
        from . import chats
        old = [{"type": "user" if m["role"] == "user" else "assistant",
                "text": m["content"] if isinstance(m["content"], str) else " ".join(
                    (b.get("text") if isinstance(b, dict) else getattr(b, "text", "")) or ""
                    for b in m["content"])} for m in self.messages[:cut]]
        summary = llm.ask("chat", "Summarize the earlier part of this conversation so it can be "
                          "continued: what the owner asked, what was decided or produced (keep names, "
                          "dates, numbers, file names), open items. Short bullets.\n\n"
                          + chats.transcript(old, 24_000), effort="low", max_tokens=600,
                          private=True, temperature=0)
        self._usage = None
        self.messages = [{"role": "user", "content": f"[Summary of the earlier part of this chat:\n{summary}]"},
                         {"role": "assistant", "content": "Got it, I have the earlier context."},
                         *self.messages[cut:]]


    def context(self) -> dict:
        """How full this chat's context window is, for the bar in the chat box: the token count the
        model last reported, plus an estimate (~4 characters a token) for anything added since."""
        if self._usage and self._usage[1] <= len(self.messages):
            used = self._usage[0] + _size(self.messages[self._usage[1]:]) // 4
        else:
            used = (_size(self.system) + _size(self.messages)) // 4 if self.messages else 0
        r = llm.route_for("chat", {"messages": self.messages})
        if r.backend == "local":
            from . import models
            limit = int((models.local_settings() or {}).get("num_ctx", 16384))
        else:
            limit = 1_000_000                  # every current Claude model has a 1M-token window
        return {"used": used, "limit": limit, "model": r.model, "local": r.backend == "local"}


def _tokens(r) -> int:
    """Tokens a reply's request filled: prompt (cached or not) plus the reply itself."""
    u = getattr(r, "usage", None) or {}
    get = (lambda k: u.get(k) or 0) if isinstance(u, dict) else (lambda k: getattr(u, k, 0) or 0)
    return sum(get(k) for k in ("input_tokens", "cache_read_input_tokens",
                                "cache_creation_input_tokens", "output_tokens"))


class _TerminalHooks(Hooks):
    def text(self, text): print(f"\nlulu> {text}")
    def tool_start(self, tid, name, label, detail): print(f"  [{label}...]")


def repl() -> None:
    lulu = Lulu()
    print("Lulu here. What do you need? (type 'exit' to quit)")
    while True:
        try:
            user = input("\nyou> ").strip()
        except (EOFError, KeyboardInterrupt):
            break
        if user.lower() in ("exit", "quit", "bye"):
            break
        if user:
            try:                                  # Lulu learns from how the owner writes to her
                from . import style
                style.log_prompt(user, source="terminal")
            except Exception:
                pass
            lulu.turn(user, _TerminalHooks())


# Cups_Y1106
