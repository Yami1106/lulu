"""Talk to Lulu in the terminal. Lulu decides which of its tools to use."""
from __future__ import annotations

import json

from . import confidential, llm, persona, store

TOOLS = [
    {"name": "get_grades", "description": "The owner's current grades and GPA, re-read from the newest transcript PDF.",
     "input_schema": {"type": "object", "properties": {}}},
    {"name": "get_resume", "description": "Plain text of the owner's current resume.",
     "input_schema": {"type": "object", "properties": {}}},
    {"name": "list_applications", "description": "All rows of the job applications tracker.",
     "input_schema": {"type": "object", "properties": {}}},
    {"name": "scan_jobs", "description": "Search the web for new job / internship / PhD openings that fit the owner. Slow (a minute or two).",
     "input_schema": {"type": "object", "properties": {"extra": {"type": "string", "description": "Optional extra focus, e.g. 'only PhD positions in SLAM'"}}}},
    {"name": "research_digest", "description": "Fetch the newest arXiv papers in CV/robotics/ML and rank them for the owner, with research ideas.",
     "input_schema": {"type": "object", "properties": {"focus": {"type": "string"}}}},
    {"name": "latest_digests", "description": "Read the most recent job radar and research digest without re-running them.",
     "input_schema": {"type": "object", "properties": {}}},
    {"name": "update_resume", "description": "Sync GitHub and propose resume edits. The owner picks which edits to apply in Lulu's window.",
     "input_schema": {"type": "object", "properties": {}}},
    {"name": "apply_to", "description": "Open a posting, prepare and fill the application. The owner approves in Lulu's window before anything is filled or submitted.",
     "input_schema": {"type": "object", "properties": {"url": {"type": "string"}}, "required": ["url"]}},
    {"name": "add_calendar_events", "description": "Add events the owner described to Google Calendar and Outlook. Only call with text the owner typed themselves.",
     "input_schema": {"type": "object", "properties": {"text": {"type": "string"}}, "required": ["text"]}},
    {"name": "draft_in_my_style", "description": "Write an email or document the way the owner writes, using their past writing as examples. Returns a draft only; never sends anything.",
     "input_schema": {"type": "object", "properties": {
         "request": {"type": "string", "description": "What to write, who it's for, and the key points"},
         "kind": {"type": "string", "enum": ["email", "document"]}}, "required": ["request"]}},
    {"name": "remember", "description": "Save a fact the owner wants Lulu to remember long-term.",
     "input_schema": {"type": "object", "properties": {"note": {"type": "string"}}, "required": ["note"]}},
    {"name": "export_for_phone", "description": "Refresh the Claude Project files used on the owner's phone.",
     "input_schema": {"type": "object", "properties": {}}},
    llm.WEB_SEARCH,
]

SYSTEM = """You are Lulu, {owner}'s personal career and research agent, running on their laptop.
You help with job and PhD applications, keep their resume and grades current, find openings,
and scout new research in CV, robotics, deep learning and ML.

Rules:
- Use tools for facts (grades, resume, applications); never guess them.
- Never submit anything, add calendar events, or change files unless {first} asked; the
  tools themselves show approval buttons before acting. When {first} declines, say so plainly; don't mention terminals or prompts.
- Only add calendar events from text {first} typed themselves.
- {confidential}
- Be concise. {first} is {summary}; speak to them as a capable peer.

Writing LaTeX and anything {first} will copy:
- Put LaTeX source in a fenced ```latex block (a whole document, a section, a table, a TikZ figure,
  BibTeX in ```bibtex). Each block must compile as given: include needed \\usepackage lines in a full
  document, or list the packages a snippet needs right above it. One block per file.
- Other text meant to be pasted elsewhere (an email body, a cover-letter paragraph, a form answer,
  code, a command) also goes in its own fenced block, so {first} can copy it with one tap.
- Inside a ```latex block write ordinary LaTeX ($x$, \\(x\\), equation environments): it is source
  to compile, not something the app renders.
- Only in your chat text outside code blocks, write math as $$...$$ (inline too, e.g. $$\\alpha = 0.1$$)
  so the app renders it; there single $ signs show as plain text (so prices like $5 stay readable).
- Attached files arrive as documents or images in the message; read them fully before answering.

{first}'s profile:
{profile}
"""


def _run_tool(name: str, args: dict) -> str:
    from . import apply, calendar_tool, export, grades, jobs, research, resume
    from .config import DIGESTS
    if name == "get_grades":
        return grades.report(grades.refresh())
    if name == "get_resume":
        return resume.plain_text()
    if name == "list_applications":
        return json.dumps(store.tracker_rows(), ensure_ascii=False)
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
        return apply.run(args["url"])
    if name == "add_calendar_events":
        return calendar_tool.add(args["text"])
    if name == "draft_in_my_style":
        from . import style
        d = style.draft(args["request"], args.get("kind", "email"))
        note = ("\n\n(Remaining style flags: " + "; ".join(d["issues_left"]) + ")") if d["issues_left"] else ""
        return d["text"] + note
    if name == "remember":
        store.remember(args["note"])
        return "Saved."
    if name == "export_for_phone":
        return "Exported: " + ", ".join(p.name for p in export.run())
    return f"Unknown tool {name}"


TOOL_LABELS = {
    "get_grades": "Checking your transcript", "get_resume": "Reading your resume",
    "list_applications": "Reading your application tracker", "scan_jobs": "Searching for openings",
    "research_digest": "Reading new arXiv papers", "latest_digests": "Opening the latest digests",
    "update_resume": "Updating your resume", "apply_to": "Working on the application",
    "add_calendar_events": "Preparing calendar events", "remember": "Saving to memory",
    "export_for_phone": "Refreshing the iPhone files", "draft_in_my_style": "Writing in your voice", "web_search": "Searching the web",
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


class Lulu:
    """One conversation with Lulu."""

    def __init__(self):
        self.messages: list = []
        self.system = [{"type": "text",
                        "text": SYSTEM.format(profile=store.profile_text(), owner=persona.owner()['name'],
                                              first=persona.name(), summary=persona.owner()['summary'],
                                              confidential=confidential.RULE_FOR_CLAUDE)
                        + f"\nThings {persona.name()} asked you to remember:\n"
                        + (store.notes_public() or "(none)"),
                        "cache_control": {"type": "ephemeral"}}]

    def turn(self, user: str, hooks: Hooks, attachments: list[dict] | None = None) -> None:
        content = [*attachments, {"type": "text", "text": user}] if attachments else user
        self.messages.append({"role": "user", "content": content})
        while not hooks.stopped():
            # Top-level cache_control caches the conversation up to its last block, so attached
            # documents aren't paid for in full again on every later turn.
            r = llm._create("chat", max_tokens=16000, system=self.system, tools=TOOLS,
                            messages=self.messages, output_config={"effort": "medium"},
                            cache_control={"type": "ephemeral"})
            self.messages.append({"role": "assistant", "content": r.content})
            for b in r.content:   # server-side web searches already ran; report them
                if b.type == "server_tool_use":
                    hooks.tool_start(b.id, b.name, TOOL_LABELS.get(b.name, b.name),
                                     (b.input or {}).get("query", "") if isinstance(b.input, dict) else "")
                elif b.type == "web_search_tool_result":
                    hooks.tool_end(b.tool_use_id, True, _search_summary(b))
            if r.stop_reason == "pause_turn":
                continue
            if r.stop_reason == "refusal":
                hooks.text("(Lulu declined that request.)")
                return
            text = llm.text_of(r)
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
                    out, err = str(_run_tool(c.name, c.input or {})), False
                except Exception as e:
                    out, err = f"{type(e).__name__}: {e}", True
                hooks.tool_end(c.id, not err, out[:4000])
                results.append({"type": "tool_result", "tool_use_id": c.id,
                                "content": out[:60000], "is_error": err})
            self.messages.append({"role": "user", "content": results})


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
