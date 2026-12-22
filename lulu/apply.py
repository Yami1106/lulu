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

On the always-on server (no screen) the browser runs headless (issue #8): you review a
screenshot of the filled form and every value in Lulu's app before it submits. Anything it
can't do there (a login, an account, a CAPTCHA, questions it can't answer from your profile)
stops it with the link and the open questions; answer them in the chat and it tries again
with your answers (apply_to's `answers`), or finish that one yourself.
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


def make_fill_plan(fields: list[dict], plan: Plan, answers: str = "") -> FillPlan:
    fill = llm.ask_json("apply",
        f"""Fill this application form for the owner.
{confidential.RULE_FOR_CLAUDE}

<profile>
{store.profile_text()}
</profile>
<grades>GPA {(store.load('grades') or {}).get('gpa')}</grades>
<plan>{plan.model_dump_json()}</plan>
<owner_answers>{answers or "(none)"}</owner_answers>
<fields>
{json.dumps(fields, ensure_ascii=False)}
</fields>

Rules:
- Use only facts in the profile, plan, grades, or owner_answers (the owner's own answers to
  this form's questions: use them for the matching fields). Never guess personal data.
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


CAPTCHA = ("iframe[src*='recaptcha']", "iframe[src*='hcaptcha']", "iframe[src*='challenges.cloudflare']",
           "[class*='g-recaptcha']", "[class*='h-captcha']", "[class*='cf-turnstile']")


def _has_captcha(page) -> bool:
    if any(page.locator(sel).count() for sel in CAPTCHA):
        return True
    return any(t in page.inner_text("body").lower()[:5000] for t in ("verify you are human", "i'm not a robot"))


def _screenshot(page) -> str:
    """The page as a data: URL for the approval card (whole page if it isn't huge)."""
    import base64
    shot = page.screenshot(full_page=True, type="jpeg", quality=45)
    if len(shot) > 700_000:
        shot = page.screenshot(type="jpeg", quality=45)
    return "data:image/jpeg;base64," + base64.b64encode(shot).decode()


def has_screen() -> bool:
    import os
    return os.name == "nt" or bool(os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY"))


def run(url: str, answers: str = "") -> str:
    """Returns a one-line outcome for the chat. answers: the owner's replies to questions an
    earlier attempt couldn't answer."""
    from playwright.sync_api import sync_playwright
    headless = not has_screen()
    resume_pdf = Path(store.profile()["documents"]["resume_pdf"]).expanduser()
    if not resume_pdf.exists():
        return f"Stopped: your resume PDF isn't at {resume_pdf} on this machine (profile: documents.resume_pdf)."
    with sync_playwright() as p:
        ctx = p.chromium.launch_persistent_context(
            str(BROWSER_PROFILE), channel=None if headless else PLAYWRIGHT_CHANNEL, headless=headless,
            viewport={"width": 1280, "height": 900} if headless else None)
        try:
            return _run(ctx, url, resume_pdf, headless, answers)
        finally:
            ctx.close()


def _needs_you(plan_or_none, url: str, why: str, questions: str = "") -> str:
    if plan_or_none is not None:
        store.tracker_add({"Type": plan_or_none.kind, "Company": plan_or_none.company, "Role": plan_or_none.role,
                           "Status": f"Not submitted {store.today()} (needs you: {why})", "Link": url})
    return (f"Stopped before submitting: {why}. Lulu runs this browser on the server, so it can't do "
            f"that part. Open {url} and finish it yourself"
            + (f", or reply with answers and ask Lulu to apply again:{questions}" if questions else ".")
            + " Nothing was submitted.")


def _run(ctx, url: str, resume_pdf: Path, headless: bool = False, answers: str = "") -> str:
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
        fill = make_fill_plan(fields, plan, answers) if fields else None
        if fill and fill.is_application_form:
            break
        if headless:
            return _needs_you(plan, url, "the form needs a login, an account or a CAPTCHA first"
                              if _has_captcha(page) or "password" in json.dumps(fields).lower()
                              else "Lulu couldn't find the application form")
        ui.wait_for_you("Lulu can't see the application form yet. It may need a login, an "
                        "account, or an 'Apply' click: do that in the Edge window Lulu opened.",
                        button="I've done it")
        fields = page.evaluate(FIELDS_JS)
    else:
        return "Stopped: Lulu never found the application form."

    cover_pdf = _cover_letter_pdf(plan.cover_letter, plan)
    report = _fill(page, fill, resume_pdf, cover_pdf)
    unanswered = "".join(f"\n  ? {q.label} ({q.why})" for q in fill.ask_user)
    if headless and fill.ask_user:
        return _needs_you(plan, url, "some questions need your answers", unanswered)
    if headless and _has_captcha(page):
        return _needs_you(plan, url, "the form has a CAPTCHA, which only you can do")
    if fill.ask_user:
        ui.wait_for_you("Lulu did NOT answer these. Please fill them in the Edge window:"
                        + unanswered, button="Filled them")
    summary = (f"Where: {plan.company} - {plan.role}\nURL: {page.url}\n"
               f"Resume: {resume_pdf.name}\nCover letter: {cover_pdf.name}\n\n"
               + "\n".join(report)
               + ("\n\nThe screenshot shows the form as Lulu filled it." if headless else
                  "\n\nAlso check the Edge window (CAPTCHA, extra pages, anything that looks off)."))
    if not ui.confirm(f"Submit this application to {plan.company}?", detail=summary,
                      yes="Submit application", no="Don't submit", image=_screenshot(page) if headless else ""):
        store.tracker_add({"Type": plan.kind, "Company": plan.company, "Role": plan.role,
                           "Status": f"Not submitted {store.today()} (declined in Lulu)",
                           "Link": url})
        if not headless:
            ui.wait_for_you("Not submitted (logged in the tracker). The Edge window stays open "
                            "until you're done with it.", button="Close the browser")
        return f"Not submitted: {plan.company} - {plan.role} (you declined)."
    if not _submit(page):
        if headless:
            return _needs_you(plan, url, "Lulu couldn't find the Submit button")
        ui.wait_for_you("Lulu couldn't find the Submit button. Press it yourself in Edge.",
                        button="I submitted it")
    page.wait_for_timeout(3000)
    if headless:
        after = page.inner_text("body")[:3000].lower()
        if page.evaluate(FIELDS_JS) and not any(w in after for w in ("thank", "received", "submitted", "success")):
            ui.confirm("The page didn't confirm the application. Here's what it shows now.",
                       detail=page.inner_text("body")[:1500], yes="OK", no="Close", image=_screenshot(page))
            return _needs_you(plan, url, "the site didn't confirm it (maybe a missing field)")
        store.tracker_add({"Type": plan.kind, "Company": plan.company, "Role": plan.role,
                           "Status": f"Submitted {store.today()}", "Link": url,
                           "Notes": f"Applied via Lulu; cover letter {cover_pdf.name}"})
        return f"Submitted: {plan.company} - {plan.role}; the site confirmed it, logged in the tracker."
    store.tracker_add({"Type": plan.kind, "Company": plan.company, "Role": plan.role,
                       "Status": f"Submitted {store.today()}", "Link": url,
                       "Notes": f"Applied via Lulu; cover letter {cover_pdf.name}"})
    ui.wait_for_you("Submitted and logged in your tracker. Check Edge for the confirmation "
                    "page.", button="Close the browser")
    return f"Submitted: {plan.company} - {plan.role}; logged in the tracker."
# Cups_Y1106
