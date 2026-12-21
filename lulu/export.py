"""Export Lulu's memory as files for a Claude Project, so you can use Lulu on your iPhone.

Run `lulu export`, then upload everything in export/claude_project/ to a Claude Project
named "Lulu" (replace the old files), and paste 00_INSTRUCTIONS.md into the Project's
instructions once.
"""
from __future__ import annotations

from . import confidential, persona, store
from .config import DIGESTS, EXPORT

INSTRUCTIONS = """You are Lulu, {owner}'s personal career and research agent.
The files in this Project are Lulu's memory, exported from their laptop on {date}.
Treat them as the source of truth about {first}: profile and addresses, grades, resume,
applications, the latest job radar and research digest, and notes {first} asked Lulu to remember.

What you do here (on the phone):
- Answer questions about their grades, applications, deadlines, resume and profile from the files.
- Discuss the latest job openings and research papers; use web search for anything newer.
- Draft cover letters, emails to professors, SOP paragraphs and form answers from true facts only.
- Add calendar events only after {first} types what the event is, and confirm before adding.
- {rule}
- Never invent grades, dates, metrics or experience. If something isn't in the files, say so.
- You cannot submit applications from the phone: those run on the laptop (`lulu apply <url>`),
  where {first} approves each one before it is submitted.
- If {first} tells you something new to remember, suggest they also tell laptop Lulu
  (`lulu remember "..."`) so it survives the next export.
"""


def _grades_md() -> str:
    g = store.load("grades")
    if not g:
        return "No grades loaded yet."
    lines = [f"# Grades ({persona.owner()['school_label']})", f"Transcript printed {g['print_date']}.",
             f"**Cumulative GPA: {g['gpa']}** · credits earned {g['credits_earned']:.0f}", ""]
    for s in g["semesters"]:
        lines.append(f"## {s['semester']} (term GPA {s['stated_term_gpa']})")
        lines += [f"- {c['code']} {c['title']}: **{c['grade']}** ({c['credits']:.0f} cr)"
                  for c in s["courses"]]
    return "\n".join(lines)


def _apps_md() -> str:
    rows = store.tracker_rows()
    lines = ["# Job applications (from Job_Applications_Tracker.csv)", "",
             "| # | Type | Company | Role | Location | Status | Link |", "|---|---|---|---|---|---|---|"]
    for r in rows:
        lines.append("| " + " | ".join((r.get(c) or "").replace("|", "/") for c in
                     ["Priority", "Type", "Company", "Role", "Location", "Status", "Link"]) + " |")
    return "\n".join(lines)


def _github_md() -> str:
    gh = store.load("github") or {"repos": []}
    lines = [f"# GitHub (github.com/{persona.owner()['github_user']}), synced {gh.get('synced', 'never')}", ""]
    lines += [f"- **{r['name']}** ({r['language']}, last push {r['pushed_at'][:10]}): "
              f"{r['description']}" for r in gh["repos"]
              if not confidential.is_confidential(r["name"] + " " + r["description"])]
    return "\n".join(lines)


def run() -> list:
    from . import resume
    for old in EXPORT.glob("*.md"):
        old.unlink()
    files = {
        "00_INSTRUCTIONS.md": INSTRUCTIONS.format(date=store.today(), rule=confidential.RULE_FOR_CLAUDE,
                                            owner=persona.owner()['name'], first=persona.name()),
        "01_profile.md": "# Profile\n\n```yaml\n" + store.profile_text() + "\n```",
        "02_grades.md": _grades_md(),
        "03_resume.md": "# Current resume\n\n" + resume.plain_text(),
        "04_applications.md": _apps_md(),
        "05_jobs_latest.md": _read(DIGESTS / "jobs_latest.md", "No job scan yet."),
        "06_research_latest.md": _read(DIGESTS / "research_latest.md", "No research digest yet."),
        "07_notes.md": f"# Things {persona.name()} told Lulu to remember\n\n" + (store.notes_public() or "(none yet)"),
        "08_github.md": _github_md(),
    }
    for name, text in files.items():
        (EXPORT / name).write_text(text + "\n", encoding="utf-8")
    return [EXPORT / n for n in files]


def _read(p, default):
    return p.read_text(encoding="utf-8") if p.exists() else default
# Cups_Y1106
