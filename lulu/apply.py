"""Apply to a job or PhD posting, with one approval from you before anything is submitted.

Flow:
  1. Open the posting in Edge (your own browser profile for Lulu, so logins persist).
  2. Lulu reads it and writes a plan: fit, concerns, cover letter, answers.
  3. Lulu finds the form, fills every field it can from your profile, uploads files.
  4. Lulu shows you WHERE it is applying and EVERY value it filled, plus anything it
     could not answer. You fill those in the browser window yourself.
  5. Only after you type "yes" does Lulu press Submit. Then it logs the tracker.

Lulu never enters passwords, never pays application fees, and never solves CAPTCHAs:
it stops and lets you do those in the browser window.
"""
from __future__ import annotations

import json
import tempfile
from pathlib import Path

from pydantic import BaseModel

from . import confidential, llm, store, ui
from .config import BROWSER_PROFILE, EDGE, PLAYWRIGHT_CHANNEL, RESUMES

FIELDS_JS = """
() => {
  const out = [];
  const els = document.querySelectorAll('input, select, textarea');
  let n = 0;
  for (const el of els) {
    const type = (el.type || el.tagName).toLowerCase();
    if (['hidden','submit','button','image','reset'].includes(type)) continue;
    if (el.offsetParent === null && type !== 'file') continue;
    const id = 'lulu-' + (n++);
    el.setAttribute('data-lulu', id);
    let label = '';
    if (el.id) { const l = document.querySelector(`label[for="${CSS.escape(el.id)}"]`); if (l) label = l.innerText; }
    if (!label) { const l = el.closest('label'); if (l) label = l.innerText; }
    if (!label) { const f = el.closest('fieldset, .field, .application-question, div');
                  if (f) label = f.innerText.slice(0, 300); }
    const opts = el.tagName === 'SELECT' ? [...el.options].map(o => o.text.trim()).filter(Boolean) : [];
    out.push({id, type, name: el.name || '', label: label.trim().slice(0, 300),
              placeholder: el.placeholder || '', required: el.required, options: opts.slice(0, 60),
              value: type === 'checkbox' || type === 'radio' ? String(el.checked) : (el.value || '')});
  }
  return out;
}
"""


class Plan(BaseModel):
    company: str
    role: str
    kind: str                 # Full-time / Internship / PhD / RA
    fit_summary: str
    concerns: list[str]       # e.g. citizenship required, fee, deadline passed
    cover_letter: str         # plain text, signed with the owner's name
    should_apply: bool


class FieldValue(BaseModel):
    id: str                   # the lulu-N id of the field
    action: str               # "fill" | "select" | "check" | "uncheck" | "upload_resume" | "upload_cover_letter"
    value: str                # text to type, or option text to select ("" for checks/uploads)
    label: str                # short human label for the summary


class Question(BaseModel):
    id: str
    label: str
    why: str                  # why Lulu can't answer it from your profile


class FillPlan(BaseModel):
    values: list[FieldValue]
    ask_user: list[Question]
    is_application_form: bool


def _page_text(page, limit=15000) -> str:
    return page.inner_text("body")[:limit]


def make_plan(posting: str, url: str) -> Plan:
    plan = llm.ask_json("apply",
        f"""The owner wants to apply to this posting ({url}). Today is {store.today()}.
{confidential.RULE_FOR_CLAUDE}

<profile>
{store.profile_text()}
</profile>
<resume>
{_resume_text()}
</resume>
<cover_letter_template>
{_read(Path(store.profile()['documents']['cover_letter_template']).expanduser())}
</cover_letter_template>
<facts_from_owner>
{store.notes_public()}
</facts_from_owner>
<current_grades>
Cumulative GPA {(store.load('grades') or {}).get('gpa')} (from the latest transcript;
this overrides any GPA written in the resume, which may be out of date)
</current_grades>
<posting>
{posting}
</posting>

Write the application plan. The cover letter must be specific to this posting, use only
true facts from his profile and resume, quote the GPA from current_grades if it mentions
one, and stay under 300 words. List real concerns
(citizenship/clearance required, application fee, deadline passed, degree mismatch).
Set should_apply false only if a concern rules him out.""", Plan, effort="high")
    confidential.assert_clean(plan.cover_letter + " " + plan.fit_summary, "The cover letter")
    return plan


def make_fill_plan(fields: list[dict], plan: Plan) -> FillPlan:
    fill = llm.ask_json("apply",
        f"""Fill this application form for the owner.
{confidential.RULE_FOR_CLAUDE}

<profile>
{store.profile_text()}
</profile>
<grades>GPA {(store.load('grades') or {}).get('gpa')}</grades>
<plan>{plan.model_dump_json()}</plan>
<fields>
{json.dumps(fields, ensure_ascii=False)}
</fields>

Rules:
- Use only facts in the profile, plan, or grades. Never guess personal data.
- Profile values that are null (date of birth, gender, race, disability, pronouns, TOEFL)
  go in ask_user, not values. So does anything else you cannot answer truthfully.
- For select fields, `value` must be one of that field's options, copied exactly.
- Resume file inputs -> action upload_resume. Cover letter file inputs -> upload_cover_letter.
  A cover-letter textarea -> fill with the plan's cover letter.
- Skip fields that are already correctly filled, and search boxes or newsletter opt-ins.
- Never put passwords or payment details anywhere.
- Set is_application_form false if these fields are not an application (e.g. a login page).""",
        FillPlan, effort="medium")
    confidential.assert_clean(" ".join(v.value for v in fill.values), "A form answer")
    return fill


def _read(p: Path) -> str:
    if confidential.is_confidential(str(p)) and not confidential.allow_read(str(p)):
        return ""
    try:
        return p.read_text(encoding="utf-8")
    except Exception:
        return ""


def _resume_text() -> str:
    from . import resume
    try:
        return resume.plain_text()
    except Exception:
        return ""


def _cover_letter_pdf(text: str, plan: Plan) -> Path:
    import html
    import subprocess
    tmp = Path(tempfile.mkdtemp())
    src = tmp / "cover.html"
    body = "".join(f"<p>{html.escape(p)}</p>" for p in text.split("\n\n"))
    src.write_text(f"<html><body style='font-family:Calibri,Arial;font-size:11pt;"
                   f"margin:0.8in'>{body}</body></html>", encoding="utf-8")
    safe = "".join(c for c in f"{plan.company}_{plan.role}" if c.isalnum() or c in "_-")[:60]
    out = RESUMES / f"{store.today()}_Cover_Letter_{safe}.pdf"
    subprocess.run([str(EDGE), "--headless=new", "--disable-gpu", "--no-pdf-header-footer",
                    f"--print-to-pdf={out}", src.as_uri()], check=True, capture_output=True,
                   timeout=120)
    return out


def _fill(page, plan: FillPlan, resume_pdf: Path, cover_pdf: Path) -> list[str]:
    done = []
    for v in plan.values:
        loc = page.locator(f'[data-lulu="{v.id}"]')
        try:
            if v.action == "fill":
                loc.fill(v.value)
            elif v.action == "select":
                loc.select_option(label=v.value)
            elif v.action == "check":
                loc.check()
            elif v.action == "uncheck":
                loc.uncheck()
            elif v.action == "upload_resume":
                loc.set_input_files(str(resume_pdf))
            elif v.action == "upload_cover_letter":
                loc.set_input_files(str(cover_pdf))
            done.append(f"  ✓ {v.label}: {v.value or v.action}")
        except Exception as e:
            done.append(f"  ✗ {v.label}: could not fill ({type(e).__name__}) - please do it")
    return done


def _click_apply(page) -> bool:
    for name in ("Apply for this job", "Apply now", "Apply Now", "Apply"):
        btn = page.get_by_role("link", name=name).or_(page.get_by_role("button", name=name))
        if btn.count():
            btn.first.click()
            page.wait_for_load_state("domcontentloaded")
            return True
    return False


def _submit(page) -> bool:
    for name in ("Submit application", "Submit Application", "Submit", "Send application"):
        btn = page.get_by_role("button", name=name)
        if btn.count():
            btn.first.click()
            page.wait_for_load_state("domcontentloaded")
            return True
    return False


def run(url: str) -> str:
    """Returns a one-line outcome for the chat."""
    import os
    from playwright.sync_api import sync_playwright
    if os.name != "nt" and not (os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY")):
        return ("This machine has no screen for the application browser (it's the always-on server). "
                "Prepare the cover letter and answers here, then submit from Lulu on the laptop.")

    resume_pdf = Path(store.profile()["documents"]["resume_pdf"]).expanduser()
    with sync_playwright() as p:
        ctx = p.chromium.launch_persistent_context(
            str(BROWSER_PROFILE), channel=PLAYWRIGHT_CHANNEL, headless=False, viewport=None)
        try:
            return _run(ctx, url, resume_pdf)
        finally:
            ctx.close()


def _run(ctx, url: str, resume_pdf: Path) -> str:
    page = ctx.pages[0] if ctx.pages else ctx.new_page()
    page.goto(url, wait_until="domcontentloaded")
    page.wait_for_timeout(2500)

    ui.say("Reading the posting...")
    plan = make_plan(_page_text(page), url)
    concerns = "\n".join(f"- ⚠ {c}" for c in plan.concerns)
    ui.say(f"**{plan.role} @ {plan.company}** ({plan.kind})\n\n{plan.fit_summary}"
           + (f"\n\n{concerns}" if concerns else "")
           + ("\n\n**Lulu recommends NOT applying** (see concerns)." if not plan.should_apply else ""))
    if not ui.confirm(f"Go ahead and prepare the application to {plan.company}?",
                      yes="Prepare it", no="Skip"):
        return f"Skipped {plan.company} - {plan.role} before filling anything."

    fields = page.evaluate(FIELDS_JS)
    if len([f for f in fields if f["type"] != "search"]) < 3 and _click_apply(page):
        page.wait_for_timeout(2500)
        fields = page.evaluate(FIELDS_JS)

    for _ in range(5):
        fill = make_fill_plan(fields, plan) if fields else None
        if fill and fill.is_application_form:
            break
        ui.wait_for_you("Lulu can't see the application form yet. It may need a login, an "
                        "account, or an 'Apply' click: do that in the Edge window Lulu opened.",
                        button="I've done it")
        fields = page.evaluate(FIELDS_JS)
    else:
        return "Stopped: Lulu never found the application form."

    cover_pdf = _cover_letter_pdf(plan.cover_letter, plan)
    report = _fill(page, fill, resume_pdf, cover_pdf)
    unanswered = "".join(f"\n  ? {q.label} ({q.why})" for q in fill.ask_user)
    if fill.ask_user:
        ui.wait_for_you("Lulu did NOT answer these. Please fill them in the Edge window:"
                        + unanswered, button="Filled them")
    summary = (f"Where: {plan.company} - {plan.role}\nURL: {page.url}\n"
               f"Resume: {resume_pdf.name}\nCover letter: {cover_pdf.name}\n\n"
               + "\n".join(report)
               + "\n\nAlso check the Edge window (CAPTCHA, extra pages, anything that looks off).")
    if not ui.confirm(f"Submit this application to {plan.company}?", detail=summary,
                      yes="Submit application", no="Don't submit"):
        store.tracker_add({"Type": plan.kind, "Company": plan.company, "Role": plan.role,
                           "Status": f"Not submitted {store.today()} (declined in Lulu)",
                           "Link": url})
        ui.wait_for_you("Not submitted (logged in the tracker). The Edge window stays open "
                        "until you're done with it.", button="Close the browser")
        return f"Not submitted: {plan.company} - {plan.role} (you declined)."
    if not _submit(page):
        ui.wait_for_you("Lulu couldn't find the Submit button. Press it yourself in Edge.",
                        button="I submitted it")
    page.wait_for_timeout(3000)
    store.tracker_add({"Type": plan.kind, "Company": plan.company, "Role": plan.role,
                       "Status": f"Submitted {store.today()}", "Link": url,
                       "Notes": f"Applied via Lulu; cover letter {cover_pdf.name}"})
    ui.wait_for_you("Submitted and logged in your tracker. Check Edge for the confirmation "
                    "page.", button="Close the browser")
    return f"Submitted: {plan.company} - {plan.role}; logged in the tracker."
# Cups_Y1106
