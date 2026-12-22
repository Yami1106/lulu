"""Keep the resume current from GitHub and grades.

Lulu edits the HTML source of your resume with small find/replace edits, shows you
each one, and only writes after you approve. It then prints a PDF and checks
it is still one page. The previous PDF is kept as a dated backup.
"""
from __future__ import annotations

import re
import shutil
from pathlib import Path

from pydantic import BaseModel
from pypdf import PdfReader

from . import confidential, llm, persona, printing, store, ui
from .config import RESUME_DIR, RESUMES

WORKING = RESUME_DIR / "resume.html"
STEM = persona.owner()["resume_file_stem"]
OUT_PDF = RESUMES / f"{STEM}.pdf"


def working_copy() -> Path:
    if not WORKING.exists():
        sources = sorted(RESUMES.glob("*_Resume_source.html"))
        if not sources:
            raise FileNotFoundError("No *_Resume_source.html found in Downloads/Resumes")
        shutil.copy2(sources[-1], WORKING)
    return WORKING


def html() -> str:
    return working_copy().read_text(encoding="utf-8")


def protected_span(src: str) -> tuple[int, int] | None:
    """Where the protected entry sits in the resume HTML (its heading row and bullets)."""
    m = confidential.RESUME_MARKERS.search(src) if confidential.RESUME_MARKERS else None
    if not m:
        return None
    start = src.rfind('<div class="row">', 0, m.start())
    start = m.start() if start == -1 else start
    ends = [i for i in (src.find('<div class="row">', m.end()), src.find("<h2>", m.end()))
            if i != -1]
    return start, (min(ends) if ends else len(src))


def redacted_html(src: str | None = None) -> str:
    """The resume with the protected entry removed (what Claude is shown)."""
    src = src if src is not None else html()
    span = protected_span(src)
    return src if not span else src[:span[0]] + src[span[1]:]


def plain_text(redact: bool = True) -> str:
    t = re.sub(r"<style.*?</style>", "", redacted_html() if redact else html(), flags=re.S)
    t = re.sub(r"<(br|/p|/li|/div|/h\d)>", "\n", t)
    t = re.sub(r"<[^>]+>", "", t)
    t = t.replace("&amp;", "&").replace("&mdash;", "-").replace("&ndash;", "-") \
         .replace("&middot;", "·").replace("&nbsp;", " ").replace("&rarr;", "->")
    return re.sub(r"\n\s*\n+", "\n", t).strip()


class Edit(BaseModel):
    find: str      # exact text currently in the HTML (must appear once)
    replace: str   # new HTML text
    reason: str


class EditPlan(BaseModel):
    summary: str
    edits: list[Edit]


def gpa_edit(src: str) -> Edit | None:
    """Deterministic GPA fix from the transcript; no AI needed."""
    g = (store.load("grades") or {}).get("gpa")
    m = re.search(r"GPA (\d\.\d{2})/4\.00", src)
    if g and m and float(m.group(1)) != g:
        return Edit(find=m.group(0), replace=f"GPA {g:.2f}/4.00",
                    reason=f"Transcript cumulative GPA is now {g:.2f}")
    return None


def propose(github: dict | None = None) -> EditPlan:
    src = html()
    edits = [e for e in [gpa_edit(src)] if e]
    gh = github or store.load("github") or {"repos": []}
    public_repos = [r for r in gh["repos"] if not confidential.is_confidential(
        " ".join([r["name"], r.get("description", ""), r.get("readme", "")]))]
    repos = "\n\n".join(
        f"### {r['name']} ({r['language']}, pushed {r['pushed_at'][:10]}"
        f"{', private' if r['private'] else ''})\n{r['description']}\n{r.get('readme', '')[:2500]}"
        for r in public_repos[:25])
    plan = llm.ask_json("resume",
        f"""You maintain the owner's one-page resume. Today is {store.today()}.
{confidential.RULE_FOR_CLAUDE} (That entry has been removed from the copy below; leave it alone.)

Current resume HTML:
<resume>
{redacted_html(src)}
</resume>

His GitHub repositories (most recently pushed first; changed since last sync: {gh.get('changed', [])}):
<github>
{repos}
</github>

Grades: cumulative GPA {(store.load('grades') or {}).get('gpa')}.
Facts the owner told Lulu:
{store.notes_public() or '(none)'}

Propose the smallest set of edits that makes the resume current and stronger for
robotics perception / SLAM / planning roles: add a substantial new project only if the
repo shows real work (not coursework stubs or tutorials), replacing the weakest project so
it stays one page; refresh numbers and skills that the repos prove. Never invent metrics,
dates, employers or results that are not in the sources. Each edit's `find` must be an
exact substring of the HTML that appears exactly once. Return an empty list if nothing
needs to change.""",
        EditPlan, effort="high")
    # The GPA fix above is exact; drop any AI edit that also touches the GPA.
    ai_edits = [e for e in plan.edits if not (edits and "GPA" in e.find)]
    return EditPlan(summary=plan.summary, edits=edits + drop_protected_edits(src, ai_edits))


def drop_protected_edits(src: str, edits: list[Edit]) -> list[Edit]:
    """Hard rule, checked in code: no edit may touch the protected entry or mention that work."""
    span = protected_span(src)
    kept = []
    for e in edits:
        pos = src.find(e.find)
        inside = span and pos != -1 and pos < span[1] and pos + len(e.find) > span[0]
        if inside or confidential.is_confidential(e.find + " " + e.replace + " " + e.reason):
            ui.say("[confidential] Dropped a suggested edit that touched protected content.")
            continue
        kept.append(e)
    return kept


def apply(plan: EditPlan, approved: list[int]) -> str:
    src = html()
    chosen = [plan.edits[i] for i in approved]
    if len(drop_protected_edits(src, chosen)) != len(chosen):
        raise confidential.ConfidentialLeak("An approved edit touches protected content; nothing applied.")
    for i in approved:
        e = plan.edits[i]
        if src.count(e.find) != 1:
            raise ValueError(f"Edit {i + 1} no longer matches the resume exactly; skipped all.")
        src = src.replace(e.find, e.replace)
    WORKING.write_text(src, encoding="utf-8")
    dated = RESUMES / f"{store.today()}_{STEM}_source.html"
    dated.write_text(src, encoding="utf-8")
    return src


ATTACHED = RESUME_DIR / "attached"


def why_not(p: Path) -> str:
    """Why this PDF may not be sent to an employer, or ""."""
    try:
        text = " ".join((x.extract_text() or "") for x in PdfReader(p).pages)
    except Exception:
        text = ""
    if len(text.strip()) < 100:
        return "its text can't be read, so it can't be checked"
    return "it mentions protected work" if confidential.is_confidential(text) else ""


def attach(name: str, data: bytes) -> tuple[str, str]:
    """Keep a resume attached in the chat for this application: (its name, "") or ("", why not)."""
    name = re.sub(r"[^\w.\- ()]+", "_", Path(name).name) or "Resume.pdf"
    ATTACHED.mkdir(parents=True, exist_ok=True)
    p = ATTACHED / name
    p.write_bytes(data)
    if (no := why_not(p)):
        p.unlink()
        return "", no
    return name, ""


def attached(name: str) -> Path | None:
    """Only ever a file attach() accepted, checked again: never another path."""
    p = ATTACHED / Path(name or "").name
    return p if name and p.suffix.lower() == ".pdf" and p.is_file() and not why_not(p) else None


def for_applications() -> Path:
    """The resume file that may be uploaded. If the owner's PDF mentions protected work, a version
    without that entry is made and used instead; if that isn't possible, nothing is uploaded."""
    pdf = Path(store.profile()["documents"]["resume_pdf"]).expanduser()
    def clean(p: Path) -> bool:
        return not confidential.is_confidential(" ".join((x.extract_text() or "") for x in PdfReader(p).pages))
    if pdf.exists() and clean(pdf):
        return pdf
    src = redacted_html()
    if confidential.is_confidential(src):
        raise confidential.ConfidentialLeak("The resume still mentions protected work, so it wasn't uploaded.")
    out = RESUME_DIR / "for_applications" / f"{STEM}.pdf"
    out.parent.mkdir(parents=True, exist_ok=True)
    if not out.exists() or out.stat().st_mtime < WORKING.stat().st_mtime:
        printing.pdf(src, out)
    if not clean(out):
        out.unlink()
        raise confidential.ConfidentialLeak("The resume still mentions protected work, so it wasn't uploaded.")
    return out


def ready(log=print) -> None:
    """On the always-on server, at start: make the resume to upload now, and tell the owner's phone if
    that fails, so it isn't discovered in the middle of an application."""
    import os
    if not os.environ.get("CREDENTIALS_DIRECTORY"):
        return
    try:
        log(f"resume ready to upload: {for_applications().name}")
    except Exception as e:
        log(f"resume can't be prepared: {type(e).__name__}: {e}")
        from . import vault
        vault.notify("Lulu can't prepare your resume file, so she can't apply to jobs yet. Details are in the server log.", priority="high")


def render_pdf() -> tuple[Path, int]:
    """Print the working HTML to PDF; back up the old PDF first."""
    if OUT_PDF.exists():
        shutil.copy2(OUT_PDF, RESUMES / f"{store.today()}_{STEM}_backup.pdf")
    printing.pdf(html(), OUT_PDF)
    pages = len(PdfReader(OUT_PDF).pages)
    return OUT_PDF, pages


def interactive_update(sync_github: bool = True) -> str:
    from . import github_sync
    gh = github_sync.sync() if sync_github else None
    if gh:
        ui.say(f"GitHub: {len(gh['repos'])} repos synced; changed since last time: "
               f"{', '.join(gh['changed']) or 'none'}")
    plan = propose(gh)
    if not plan.edits:
        ui.say("Your resume is already current. Nothing to change.")
        return "No changes needed."
    options = [f"{e.reason}\n  − {_brief(e.find)}\n  + {_brief(e.replace)}" for e in plan.edits]
    idx = ui.choose("Which edits should Lulu apply?", options, detail=plan.summary)
    if not idx:
        ui.say("No changes made.")
        return "No resume changes (none approved)."
    apply(plan, idx)
    pdf, pages = render_pdf()
    ui.say(f"Saved **{pdf.name}** in {RESUMES} ({pages} page{'s' if pages != 1 else ''}). "
           "The previous PDF was kept as a dated backup.")
    if pages > 1:
        ui.say("⚠ The resume is now longer than one page. Ask Lulu to trim it.")
    return f"Applied {len(idx)} edit(s); new PDF has {pages} page(s)."


def _brief(html_text: str, n: int = 260) -> str:
    t = re.sub(r"<[^>]+>", "", html_text)
    t = t.replace("&amp;", "&").replace("&mdash;", "—").replace("&ndash;", "–") \
         .replace("&middot;", "·").replace("&nbsp;", " ").replace("&rarr;", "→")
    t = " ".join(t.split())
    return t if len(t) <= n else t[:n] + "…"


# Cups_Y1106
