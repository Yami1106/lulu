"""Does Lulu have the owner's own answer for the questions job forms usually ask?

  python -m lulu check              what's ready, what's missing (names of items only)
  python -m lulu check --nightly    the same, quietly: tells the phone only when the list has changed

The form gym (formgym.py) teaches Lulu to read forms, with a made-up applicant. This is the other half:
the owner's real profile, asked the common questions through the same rules as a real application
(answers.answer). No browser, no website, no model.

Private by construction: every finding is a fixed text from this file. An answer is looked at and
dropped; it is never printed, saved or sent, and an error is reported by its type alone, because its
message could quote the profile. Kept on disk: data/profile_check.json, the date and those fixed texts.
It runs in a process of its own, so the practice forms never share memory with the real profile.
"""
from __future__ import annotations

import json
import re
import subprocess
import sys

from .config import DATA, ROOT

STATE = DATA / "profile_check.json"
YN = ["Yes", "No"]
US = ["Canada", "India", "United Kingdom", "United States of America"]


def _q(label: str, kind: str = "text", options: list[str] | None = None, section: str = "") -> dict:
    return {"label": label, "kind": kind, "options": options or [], "required": True, "section": section, "name": "", "placeholder": "", "help": ""}


# what it is called in the report -> the ways forms ask for it. All of them must get an answer.
ASKS: dict[str, list[dict]] = {
    "first name": [_q("First name")],
    "last name": [_q("Last name")],
    "email": [_q("Email address", "email")],
    "phone number": [_q("Phone number", "tel")],
    "phone type": [_q("Phone device type", "select", ["Home", "Mobile", "Work"])],
    "street address": [_q("Address line 1")],
    "city": [_q("City")],
    "state": [_q("State", "select", ["California", "Massachusetts", "New York", "Texas"]), _q("State")],
    "zip code": [_q("Zip code")],
    "country": [_q("Country", "select", US)],
    "LinkedIn link": [_q("LinkedIn profile")],
    "GitHub link": [_q("GitHub profile")],
    "website or portfolio": [_q("Portfolio")],
    "work authorization": [_q("Are you legally authorized to work in the United States?", "radio", YN)],
    "visa sponsorship": [_q("Will you now or in the future require sponsorship for employment visa status?", "radio", YN)],
    "visa type": [_q("What is your current visa status?")],
    "citizenship": [_q("Country of citizenship")],
    "willing to relocate": [_q("Are you willing to relocate?", "radio", YN)],
    "school": [_q("School")],
    "degree": [_q("Degree", "select", ["Associate's Degree", "Bachelor's Degree", "Master's Degree", "Doctorate"]), _q("Degree")],
    "major": [_q("Field of study")],
    "GPA": [_q("GPA")],
    "graduation date": [_q("Expected graduation date"), _q("Expected graduation date", "month")],
    "most recent employer": [_q("Most recent employer")],
    "most recent job title": [_q("Most recent job title")],
    "languages": [_q("What languages do you speak?")],
    "skills": [_q("Skills")],
    "GRE": [_q("GRE score")],
    "veteran status": [_q("Veteran status", "select", ["I am not a protected veteran", "I identify as one or more of the classifications of a protected veteran", "I don't wish to answer"])],
    "how you heard about the job": [_q("How did you hear about us?")],
    "relatives at the company": [_q("Do you have any relatives working here?", "radio", YN)],
}
# personal ones: not a gap. Lulu asks the first time a form wants them, then remembers.
ONCE: dict[str, list[dict]] = {
    "date of birth": [_q("Date of birth")],
    "pronouns": [_q("Pronouns")],
    "gender": [_q("Gender", "select", ["Male", "Female", "Non-binary", "Decline to self-identify"])],
    "race or ethnicity": [_q("Race", "select", ["Asian (Not Hispanic or Latino)", "Black or African American (Not Hispanic or Latino)", "Hispanic or Latino",
                                               "White (Not Hispanic or Latino)", "Two or More Races (Not Hispanic or Latino)", "Decline to self-identify"])],
    "Hispanic or Latino": [_q("Are you Hispanic or Latino?", "select", [*YN, "Decline to self-identify"])],
    "disability": [_q("Disability status", "select", ["Yes, I have a disability, or have had one in the past", "No, I do not have a disability and have not had one in the past", "I do not want to answer"])],
}
YOURS = "legal and conduct questions, and promises about yourself"     # always asked, by design


def _dated(when: str) -> bool:
    return bool(re.search(r"[A-Z][a-z]{2}[a-z]*\.?\s+\d{4}|^\d{4}-\d\d", when or ""))


def look() -> dict[str, list[str]]:
    """{"missing", "unclear", "once"}: names of items, never what they hold."""
    from . import answers, store
    F, p = answers.facts(), store.profile()
    out: dict[str, list[str]] = {"missing": [], "unclear": [], "once": []}

    def got(q: dict) -> bool:
        a = answers.answer(q, F, {"company": "", "country": "United States"})
        return isinstance(a, answers.Answer) and bool(str(a.value or "").strip())

    known = {"phone type": "phone_type", "state": "state", "country": "country", "veteran status": "veteran", "work authorization": "authorized", "visa sponsorship": "sponsor",
             "gender": "gender", "race or ethnicity": "race", "disability": "disability", "relatives at the company": "relatives"}
    for table, empty in ((ASKS, "missing"), (ONCE, "once")):
        for name, qs in table.items():
            if not all(got(q) for q in qs):
                has = any(got(q) for q in qs) or bool(F.get(known.get(name, "")))
                out["unclear" if has else empty].append(name)

    # what one question can't show
    me, ad = p.get("personal") or {}, (p.get("personal") or {}).get("current_address") or {}
    shape = [("email", me.get("email"), r"[^@\s]+@[^@\s]+\.\w+"), ("phone number", re.sub(r"\D", "", str(me.get("phone") or "")), r"\d{10,15}"),
             ("zip code", str(ad.get("zip") or "").zfill(5), r"\d{5}(-\d{4})?"), ("LinkedIn link", F.get("linkedin"), r"https?://\S+/\S+"),
             ("GitHub link", F.get("github"), r"(https?://)?(www\.)?github\.com/\S+")]
    for name, v, rx in shape:
        if name not in out["missing"] and not re.fullmatch(rx, str(v or "").strip()):
            out["unclear"].append(name)
    if not (p.get("tests") or {}).get("toefl_ielts"):
        out["missing"].append("TOEFL or IELTS score (or \"not taken\")")
    for e in F["education"]:
        which = {"PhD": "PhD", "Master's": "master's", "Bachelor's": "bachelor's"}.get(e["level"], "other degree")
        out["missing"] += [f"{which}: {side} month" for side in ("start", "end") if not _dated(e[side])]
        out["missing"] += [f"{which}: {what}" for what in ("school", "major", "gpa") if not e[what]]
    for n, h in enumerate(F["history"][:9], 1):
        out["missing"] += [f"job {n}: {what}" for what in ("title", "place", "text") if not h[what]]
        out["missing"] += [f"job {n}: {side} month" for side in ("start", "end") if h[side] != "Present" and not _dated(h[side])]
    a, b = (re.search(r"\d{4}", str(x or "")) for x in ((p.get("job_search") or {}).get("graduation_date"), F["education"][0]["end"] if F["education"] else ""))
    if a and b and a.group() != b.group():
        out["unclear"].append("graduation year (two different ones in the profile)")
    return {k: list(dict.fromkeys(v)) for k, v in out.items()}


def report(r: dict[str, list[str]]) -> str:
    lines = ["Missing: " + ", ".join(r["missing"]) if r["missing"] else "Nothing is missing."]
    if r["unclear"]:
        lines.append("In your profile, but not in a form Lulu can use everywhere: " + ", ".join(r["unclear"]))
    if r["once"]:
        lines.append("She'll ask the first time a form needs it, then remember: " + ", ".join(r["once"]))
    from . import store
    jobs = store.profile().get("job_search") or {}
    ask = [w for w, ok in (("salary", jobs.get("pay")), ("start date", jobs.get("start_date_ok"))) if not ok]
    legal = "legal questions in unusual wordings" if store.profile().get("declarations") else YOURS
    return "\n".join(lines + [f"Always your call on each application: {', '.join(ask + [legal])}."])


def _news(r: dict[str, list[str]]) -> str:
    gaps = r["missing"] + r["unclear"]
    return (f"Your profile has {len(gaps)} thing{'s' * (len(gaps) != 1)} to fill in or fix for job forms: {', '.join(gaps)}."
            if gaps else "Your profile now has an answer for every common job form question.")


def nightly() -> None:
    from . import store, vault
    r = look()
    try:
        old = json.loads(STATE.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        old = {}
    before = (old.get("missing") or []) + (old.get("unclear") or [])
    if sorted(before) != sorted(r["missing"] + r["unclear"]):        # the same list isn't news twice
        vault.notify(_news(r), "Lulu checked your profile", "low")
    STATE.parent.mkdir(parents=True, exist_ok=True)
    STATE.write_text(json.dumps({"day": store.today(), **r}), encoding="utf-8")


def in_own_process() -> None:
    """For the form gym's night: the real profile is never loaded where the practice runs."""
    subprocess.run([sys.executable, "-m", "lulu", "check", "--nightly"], cwd=ROOT, timeout=180, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def main(args: list[str]) -> None:
    try:
        nightly() if "--nightly" in args else print(report(look()))
    except Exception as e:                                             # its message could quote the profile
        sys.exit(f"The profile check failed ({type(e).__name__}).")
# Cups_Y1106
