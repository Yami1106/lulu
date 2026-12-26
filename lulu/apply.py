"""Apply to a job or PhD posting: fill the whole form, page after page, and submit it once you say yes.

Flow (decisions about facts: lulu/answers.py; working the page: lulu/forms.py; login: lulu/accounts.py):
  1. Open the posting, read it, show you the plan. You say "Prepare it".
  2. Find the form: press Apply, sign in or create an account with your saved job-site login (asked
     once per site), go through every page with Next / Continue.
  3. Known facts are filled by rule. Files are uploaded. Everything else on that page comes to you as
     ONE card: questions only you can answer, and drafts for open questions, for you to edit. Lulu
     remembers your answers and offers them next time.
  4. At the last page you see WHERE it is going and EVERY answer. Only "Submit application" sends it.

Never: guess a personal fact, sign a declaration for you, pay a fee, solve a CAPTCHA, or press a
submit button without that yes. A CAPTCHA, a rejected login or a dead end stops it with the link.
"""
from __future__ import annotations

import re
import secrets
import tempfile
import threading
import time
from contextlib import nullcontext
from pathlib import Path

from pydantic import BaseModel

from . import accounts, answers as facts, confidential, crew, display, doors, forms, llm, printing, store, takeover, ui, ways
from .config import BROWSER_PROFILE, DATA, PLAYWRIGHT_CHANNEL, RESUMES, find

MAX_PAGES = 25
DONE = re.compile(r"thank(s| you) for (applying|your (application|interest|submission))|application (has been |was |is )?(successfully )?(received|submitted|sent|complete)|"
                  r"successfully (submitted|applied)|we('ve| have) received your|your application was", re.I)
CLOSED = re.compile(r"no longer (accepting|available|open)|(?<!until the )(?<!when the )(?<!once the )(?<!until this )(?<!until )position (has been|is) (filled|closed)|job (is )?(closed|expired)|posting has (closed|expired)", re.I)
GUARD = re.compile(r"access is temporarily restricted|detected unusual activity|security check|support id\b|incident id|access denied|request (unsuccessful|blocked)|checking (your|the) browser|just a moment|pardon our interruption|are you a (robot|human)", re.I)
BLOCKED = ("the site shows a security check instead of the job, and Lulu doesn't get around those. Open the Lulu app and send her the link there: "
           "she shows you the page and you do the check yourself")
PEOPLE_ONLY = re.compile(r"\brobots? only|do not (enter|fill)\b.{0,60}\bhuman", re.I)      # a trap field: this step is meant for a person
EXISTS = re.compile(r"already (exists?|registered|in use|have an account|been used)", re.I)


class Plan(BaseModel):
    company: str
    role: str
    kind: str                 # Full-time / Internship / PhD / RA
    fit_summary: str
    concerns: list[str]       # e.g. citizenship required, fee, deadline passed
    cover_letter: str         # plain text, signed with the owner's name
    should_apply: bool


class Draft(BaseModel):
    answer: str


RESUME_AGAIN = "Try my resume for this job again"
_ONE = threading.Lock()          # one browser profile: one application at a time, whichever chat asks


class YourHands(BaseException):
    """The owner used the page while Lulu was working on it: she looks at it afresh. Not an Exception, so no
    "try the next thing" on the way up swallows it and carries on with a page that isn't there any more."""


class Stop(Exception):
    """Something only the owner can do; carries what to tell them."""


def _page_text(page, limit=15000) -> str:
    return page.inner_text("body")[:limit]


def make_plan(posting: str, url: str, title: str = "") -> Plan:
    plan = llm.ask_json("apply",
        f"""The owner wants to apply to this posting ({url}). Today is {store.today()}.
{f"The job is: {title}. Use that role, not another one the page mentions." if title else ""}
Never write that some work is confidential, restricted or left out.

<profile>
{store.profile_text()}
</profile>
<resume>
{_resume_text()}
</resume>
<cover_letter_template>
{_read(find(store.profile()['documents']['cover_letter_template']))}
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
`concerns` holds only real problems the posting states, each in one short sentence; never list something that is
fine or not mentioned. If there are none, return an empty list. `kind` is Full-time, Internship, PhD or RA.
Set should_apply false only if a concern rules him out.""", Plan, effort="high", max_tokens=2000, tries=3)
    from .jobs import CLEARANCE
    if title:                                            # the list knows what the job is called; a small model may rename it
        plan.role = title
        if re.search(r"\bintern(ship)?\b|co-?op\b", title, re.I):
            plan.kind = "Internship"
    plan.concerns = real_concerns(plan.concerns)
    if CLEARANCE.search(posting) and not re.search(r"citizen|clearance", " ".join(plan.concerns), re.I):
        plan.concerns.append("The posting asks for US citizenship or a security clearance")
    plan.should_apply = plan.should_apply or not plan.concerns
    if not re.search(r"full|part|intern|phd|ra\b|assistant|contract|co-?op", plan.kind, re.I) or "_" in plan.kind:
        plan.kind = "Internship" if re.search(r"\bintern|co-?op", plan.role, re.I) else "PhD" if re.search(r"ph\.?d", plan.role, re.I) else "Full-time"
    confidential.assert_clean(plan.cover_letter + " " + plan.fit_summary, "The cover letter")
    return plan


_FINE = re.compile(r"\bno\s+(\w+\s+){0,2}(fees?|clearance|citizenship|deadline)\b[^.;:,]{0,25}\b(required|needed|mentioned|passed|stated|listed)\b|\bno (application )?fees?$|\bdeadline\b.{0,15}\bnot (yet )?passed|"
                   r"\b(match(es|ed)?|aligns?|aligned|meets?|resolved|eligib\w+|valid|satisf\w+)\b", re.I)
_NOT_FINE = re.compile(r"(\bnot|n't|\bnever|\bno longer|\bunlikely to be)\s+(\w+\s+){0,2}(match|align|meet|eligib|valid|satisf|resolv)|\bineligible|\b(only|must|requires?)\b", re.I)


_MAY_WORK = re.compile(r"\b(authori[sz]\w*|eligib\w*|right|permitted)\b.{0,30}\bwork\b.{0,20}(united states|\bu\.?s\b)|\bu\.?s\.? work (authori[sz]ation|eligibility)", re.I)
_MORE_THAN = re.compile(r"sponsor|visa|citizen|permanent|green card|clearance|without|unrestricted|any employer|u\.?s\.? persons?\b|indefinite|future", re.I)


def real_concerns(concerns: list[str]) -> list[str]:
    """The small model also listed what was fine ("no application fee") under a warning sign, and "must be authorized to
    work in the U.S." though the owner's facts say they are (First Solar). Anything about sponsorship stays a concern."""
    may = str(facts.facts().get("authorized") or "").lower().startswith("yes")
    return [c for c in concerns if c.strip() and (_NOT_FINE.search(c) or not _FINE.search(c))
            and not (may and _MAY_WORK.search(c) and not _MORE_THAN.search(c))]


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
    body = "".join(f"<p>{html.escape(p)}</p>" for p in text.split("\n\n"))
    page = (f"<html><body style='font-family:Calibri,Arial;font-size:11pt;"
                   f"margin:0.8in'>{body}</body></html>")
    safe = "".join(c for c in f"{plan.company}_{plan.role}" if c.isalnum() or c in "_-")[:60]
    out = RESUMES / f"{store.today()}_Cover_Letter_{safe}.pdf"
    return printing.pdf(page, out)


# ---------------------------------------------------------------- open questions and suggestions
def draft_answer(question: str, plan: Plan, posting: str, limit: int = 0) -> str:
    """Mel's first draft for "Why us?" / "Describe a project", from true facts only. The owner edits it,
    and Mel starts from that wording the next time something similar is asked."""
    from . import purpose
    before = crew.essay_like(question)
    mine = f"\n<owner_earlier_answer note=\"to a similar question, maybe for another company: keep the voice, don't carry over names or claims about that company\">\n{before}\n</owner_earlier_answer>" if before else ""
    try:
        text = llm.ask_json("apply", f"""Answer this job application question for the owner, in first person.
<question>{question}</question>
<job>{plan.role} at {plan.company}</job>
<posting>{posting[:3000]}</posting>
<true_facts>
{purpose.owner_facts()}
</true_facts>{mine}
Answer the question directly in 60 to 120 words, plain and specific. Use only the true facts: never invent
experience, numbers, or feelings about products not in the posting. If the facts don't cover what is asked,
return an empty answer.""", Draft, effort="medium", private=True, max_tokens=1500).answer.strip()
    except Exception:
        return ""
    if confidential.is_confidential(text):
        return ""
    known = set(re.findall(r"\d+(?:\.\d+)?", purpose.owner_facts() + question + posting + before))
    if any(n not in known for n in re.findall(r"\d+(?:\.\d+)?", text)):
        text = " ".join(s for s in re.split(r"(?<=[.!?])\s+", text) if all(n in known for n in re.findall(r"\d+(?:\.\d+)?", s)))
    if limit and len(text) > limit:
        text = text[:limit].rsplit(".", 1)[0] + "."
    return text


class Proof(BaseModel):                                          # no free text: the small model runs on until it is cut off
    supported: bool


PROOFS = """Facts: Lee Park. BA in History, Hill College. Cook at Blue Cafe (2023): made a stock list in Excel, cut waste by 9%. Project: a bird feeder with a Raspberry Pi. Posting: Corner Bakery makes bread for schools.
Sentence: At Blue Cafe I made a stock list in Excel. -> supported: true (made a stock list in Excel at Blue Cafe)
Sentence: I ran the kitchen at Blue Cafe. -> supported: false (ran the kitchen at Blue Cafe (the facts only say cook))
Sentence: Making bread for schools appeals to me. -> supported: true (nothing about Lee, and the posting says bread for schools)
Sentence: My bird feeder was shown at a fair. -> supported: false (feeder shown at a fair (not in the facts))
Sentence: At Blue Cafe I built a bird feeder with a Raspberry Pi. -> supported: false (built the feeder at Blue Cafe (it was a project, not at the cafe))
Sentence: My work with stock lists fits what you need. -> supported: true (worked with stock lists)
Sentence: I speak fluent French. -> supported: false (speaks French (not in the facts))
Sentence: Corner Bakery won awards for its bread. -> supported: false (the bakery won awards (not in the posting))
Sentence: I hope to learn how bread is made at scale. -> supported: true (only a hope)"""


def proven(sentence: str, known: str, posting: str) -> bool:
    """One sentence of an answer against the owner's facts and the posting. One at a time: a small model given the whole
    answer calls everything unsupported. Measure any change to the wording: scripts/claim_bench.py."""
    same = {"temperature": 0} if llm.local_configured() else {}
    return llm.ask_json("apply", f"""Sentences from job applications, checked against the facts. A sentence is supported when everything it says the person did, has or knows, and where, is in the facts, and everything it says about the company is in the posting. Examples:
{PROOFS}

Now this one.
Facts: {known}
Posting: {posting[:2000]}
Sentence: {sentence}
supported: true or false.""", Proof, effort="low", private=True, max_tokens=60, **same).supported


SITE_ERROR = re.compile(r"\b(an? )?(unexpected )?error (has )?occurred\b|\bsession (has )?(expired|timed out)|\btry your request again\b", re.I)
WHERE_CODE = re.compile(r"\b(where|how)\b.{0,30}\b(receive|get|send)\b.{0,30}\b(verification|security|one-?time|access) (code|passcode)", re.I)
SEND_CODE = re.compile(r"^\s*send( (me )?(the |a )?(verification )?code)?\s*$", re.I)
NOT_ESSAY = re.compile(r"\b(salary|compensation|visa|citizen|sponsor|authori[sz]|convict|criminal|disabilit|accommodat|medical|references?|signature|passcode|code|social security|date of birth)\b", re.I)


def is_essay(f: dict) -> bool:
    """A question for the owner's own words ("Why us?"), and nothing legal, private or factual that only sounds like one."""
    from . import declare
    lab = facts.norm(f["label"])
    if f.get("options") or f["kind"] not in ("text", "textarea") or (facts.key_of(f) or "open") != "open" or NOT_ESSAY.search(lab) or declare.OPEN.search(lab):
        return False
    if any(rx.search(lab) for n, rx in declare.TOPICS.items() if n != "ai") or re.search(r"\b(ai|chatgpt|llms?)\b.{0,60}\b(this|your) (application|answer|response|form)", lab, re.I):
        return False
    return bool(re.search(r"\b(why|what (interests|excites|motivates|draws)|describe|tell us|share|explain|how (are|do|did|would|have) you|(coolest|proud|impressive|interesting)|interested in)\b", lab, re.I))


def checked_answer(question: str, plan: Plan, posting: str, limit: int = 0) -> str:
    """Mel's draft when it may go out without the owner reading it, else "". Every number and skill in it is in the owner's
    own facts (code), and a second read finds no claim about them that the facts don't support (model). A check
    that couldn't run is a no: the owner then gets the draft to read, as before."""
    from . import purpose, tailor
    text = draft_answer(question, plan, posting, limit)
    if len(text.split()) < 15:
        return ""
    text, doubt = tailor.true_letter(text, _owner_text(), f"{posting} {question} {plan.role} {plan.company}")
    if doubt or len(text.split()) < 15 or limit and len(text) > limit:
        return ""
    try:
        known = purpose.owner_facts()
        said = [x for x in re.split(r"(?<=[.!?])\s+", text) if x.strip()]
        kept = [x for x in said if proven(x, known, posting)]
        if len(kept) == len(said):
            return text
        # one or two unproven sentences are left out, as in a cover letter; the rest must still be an answer from its first sentence on
        return " ".join(kept) if len(said) - len(kept) <= 2 and kept[:1] == said[:1] and sum(len(x.split()) for x in kept) >= 35 else ""
    except Exception:
        return ""


# ---------------------------------------------------------------- sending without asking (the owner's rule, 2026-12-25)
CHECKED = "Mel's draft, checked against your details"      # may go out unread (the owner's yes, 2026-12-26): see checked_answer
MIN_RIGHT = 98                   # percent
OWNERS = {"profile", "you", "remembered", "your standing answer", "consent", "you chose this before", "cover letter", CHECKED}      # where an answer of the owner's comes from
SENT = DATA / "applications"     # what went out that way: private, stays on this machine


def auto_submit(on: bool | None = None) -> bool:
    """The owner's switch in Settings. Only code reads it; nothing said on a website or by a model turns it on."""
    if on is not None:
        store.save("auto_submit", {"on": bool(on)})
    return bool((store.load("auto_submit", {"on": True}) or {}).get("on"))


def sending_rule() -> str:
    return (f"If all six of the crew accept and at least {MIN_RIGHT}% checks out against your details, Lulu submits it without asking again. Otherwise she shows you the finished form first."
            if auto_submit() else "Nothing is submitted until you approve the finished form.")


def _owner_text() -> str:
    from . import purpose
    return f"{store.profile_text()} {_resume_text()} {purpose.owner_facts()} {(store.load('grades') or {}).get('gpa')}"


# ---------------------------------------------------------------- one application
class Application:
    def __init__(self, ctx, url: str, headless: bool, said: str = ""):
        self.ctx, self.url, self.headless, self.said = ctx, url, headless, said
        self.page = ctx.pages[0] if ctx.pages else ctx.new_page()
        self.plan: Plan | None = None
        self.posting, self.filled, self.left = "", {}, []
        self.agreed: list[str] = []                              # notices she said yes to on the way in
        self.resume: Path | None = None
        self.cover: Path | None = None
        self.tailor, self.tailored = False, None         # make a resume for this job (not when the owner attached one)
        self.walls: list[str] = []                       # why this job would say no whatever is sent
        self.company = ""                                # what the list of links calls the company
        self.title = ""                                  # what the list of links calls this job
        self.prepare = False                             # True: preparing was already approved, from a list of links
        self.wandered = False                           # a button she worked out herself was pressed on the way to the form
        self.guessed: set[tuple] = set()                # boxes the site filled itself while it read the resume
        self.letter_doubt = ""                           # why the cover letter needs the owner's eyes
        self.unlooked = False                            # Lulu's own model couldn't go over the answers
        self.alone = ""                                  # set when the crew sent it without asking: what they checked
        self.answered: dict[str, object] = {}          # this form's owner answers, by question
        self.placed: dict[str, tuple] = {}              # this page's answers, for Lac's re-read
        self.kept: dict[tuple, tuple] = {}              # box -> (answer, why, what the page showed right after), for Lac
        self.lac = {"read": {}, "fixed": [], "doubt": {}, "said": set()}
        self.asked_lulu: dict[tuple, str] = {}          # answers already gone over with Lulu
        self.login_tried: set[str] = set()
        self.logged_in: set[str] = set()
        self.added: dict[str, int] = {}
        self.phone_ways: set[tuple[str, str]] = set()
        self.pid, self.shot_at = secrets.token_hex(8), 0.0
        self.helped = False                             # the owner did a step in this browser
        self.coded = False                              # this page has its own country-code box
        self.ways_tried: dict[str, set] = {}            # page -> buttons tried by find_way
        self.live = takeover.Takeover(self.pid, self.newest)  # "Show browser" in the app, any time during the run
        self.live.before, self.live.after = self.look_first, self.note_box
        self.walking = False                            # in the form: only there does a taken-over page mean starting it afresh
        self.held_before: dict[tuple, object] = {}      # box -> what it held when the owner took over
        self.yours: set[tuple] = set()                  # boxes the owner changed by hand: she leaves them alone
        self.by_hand: list[str] = []                    # and their names, for the review

    live, yours, by_hand = None, frozenset(), ()                 # until __init__ (tests make bare ones)

    # -- showing the owner what is happening
    def show(self, status: str = "", f: dict | None = None, row: dict | None = None, picture: bool = True, **more) -> None:
        """Update the live preview: what is being done, the answer just put in, the page with that field outlined."""
        if ui.stopped():
            raise Stop("you stopped it. Nothing was submitted")
        pic = b""
        if picture and (f is None or time.time() - self.shot_at > 0.4):
            try:
                pic = forms.picture(self.page, f)
                self.shot_at = time.time()
            except Exception:                                     # mid-navigation: the next one will do
                pass
        ui.preview({"id": self.pid, **({"status": status} if status else {}), **({"row": row} if row else {}), **more}, pic)
        self.watch()

    def watch(self) -> None:
        """Keep the app's "Show browser" view current (only takes pictures while someone looks)."""
        try:
            self.live.tick()
        except Exception:
            pass
        if self.live and self.live.touched and not self.live.hands:
            self.step_aside()
            if self.walking:
                raise YourHands

    def look_first(self) -> None:
        try:
            self.held_before = {**{self.box(f): f["value"] for f in forms.read(self.newest())}, **self.held_before}
        except Exception:                                         # mid-navigation
            pass

    def note_box(self) -> None:
        """Mark the box the owner is in: a site that fills another one meanwhile (Lever, from the resume) isn't them."""
        for _, fr in forms._frames(self.newest()):
            try:
                fr.evaluate("() => { let e = document.activeElement; while (e && e.shadowRoot && e.shadowRoot.activeElement) e = e.shadowRoot.activeElement; if (e && e !== document.body) e.setAttribute('data-lulu-yours', ''); }")
            except Exception:
                pass

    def was_theirs(self, f: dict) -> bool:
        """Typed boxes: only one they were in. Lists, ticks and the like change without holding the cursor."""
        if f["kind"] not in ("text", "url", "tel", "email", "number", "textarea", "date"):
            return True
        try:
            return forms._loc(self.page, f).get_attribute("data-lulu-yours", timeout=1000) is not None
        except Exception:
            return True

    def step_aside(self) -> None:
        """The owner clicked or typed while it was Lulu's turn: theirs comes first. She waits until they let go,
        then takes over what they changed as their answer, and never puts her own back."""
        live = self.live
        if live.taken():
            ui.preview({"id": self.pid, "status": "You have the browser. Lulu waits"}, b"")
            for fr in self.newest().frames:
                try:
                    fr.evaluate("() => { for (const i of ['lulu-hand', 'lulu-ring']) document.getElementById(i)?.remove() }")
                except Exception:
                    pass
        while live.taken():
            if ui.stopped():
                raise Stop("you stopped it. Nothing was submitted")
            live.tick()
        live.touched = live.begun = False
        self.page = self.newest()
        try:
            self.page.wait_for_timeout(400)                       # not settle(): that one listens for the owner too
        except Exception:
            self.page = self.newest()
        if any(re.search(r"\b(submit|send|finish)\b|^apply$", t, re.I) for t in live.clicks):
            self.helped = True                                    # a thank-you page now is from their own Submit
        live.clicks.clear()
        try:
            now = forms.read(self.page)
        except Exception:
            now = []
        for f in now:
            k = self.box(f)
            if f["value"] == self.held_before.get(k, f["value"]) or f["kind"] in ("password", "search", "file") or f.get("unseen") or not self.was_theirs(f):
                continue
            self.yours.add(k)
            self.guessed.discard(k)
            self.kept.pop(k, None)
            label = facts.norm(f["label"])[:140] or f["name"] or "Answer"
            key = f"{f['section']}|{f['label']}|{f['id'] if not f['label'] else ''}"
            self.filled.pop(key, None)
            self.by_hand = [*dict.fromkeys([*self.by_hand, label])]
            if f["value"] and facts.key_of(f) != "code":
                self.kept[k] = (f["value"], "you", f["value"])
                self.filled[key] = (label, "ticked" if f["kind"] == "check" else " | ".join(f["value"]) if isinstance(f["value"], list) else str(f["value"]), "you")
        self.held_before = {}
        ui.preview({"id": self.pid, "status": "Going on from here"}, b"")

    def thinking(self, think, *a, **k):
        """Ask a model without the browser standing still: the owner's clicks are played meanwhile."""
        if not self.live:
            return think(*a, **k)
        out: dict = {}
        def work():
            try:
                out["is"] = think(*a, **k)
            except BaseException as e:
                out["no"] = e
        t = threading.Thread(target=ui.carried(work), daemon=True, name="lulu-thinking")
        t.start()
        while t.is_alive():
            try:
                self.live.tick()
            except Exception:
                pass
            t.join(0.02)
        if "no" in out:
            raise out["no"]
        return out["is"]

    # -- looking at the page
    def settle(self, was: str = "", seconds: float = 8) -> None:
        """Wait until the page has changed from `was` and stopped changing."""
        end, last, still = time.time() + seconds, None, 0
        while time.time() < end:
            if self.ctx.pages and self.ctx.pages[-1] is not self.page and not self.paper(self.ctx.pages[-1]):       # Apply opened a new tab
                self.page = self.ctx.pages[-1]
            try:
                now = self.mark()
            except Exception:
                now = None
            if now is not None and self.loading():               # a spinner: the next page isn't drawn yet
                now = None
            still = still + 1 if now is not None and now == last else 0
            if still >= 2 and now != was:
                return
            if still >= 6 and was and self.page.evaluate("document.readyState") == "complete" and (forms.problems(self.page) or time.time() > end - seconds / 2):
                return
            last = now
            if self.watching():                                   # the next page arriving, live
                self.watch()
            try:
                self.page.wait_for_timeout(160)
            except Exception:                                     # this tab closed itself as the next one opened (First Solar)
                if not (left := [p for p in self.ctx.pages if not p.is_closed()]):
                    raise
                self.page = left[-1]

    def paper(self, tab) -> bool:
        """A new tab that only shows a PDF (ADP's AI notice): closed again, the form is in the tab before it."""
        try:
            end = time.time() + 3
            while tab.url in ("", "about:blank") and time.time() < end:      # not there yet
                tab.wait_for_timeout(100)
            if not re.search(r"\.pdf($|[?#])", tab.url, re.I) and tab.evaluate("document.contentType") != "application/pdf":
                return False
            tab.close()
            return True
        except Exception:                                         # still opening: looked at again in a moment
            return tab.is_closed()

    def drawn(self, seconds: float = 10) -> None:
        """Wait until the page has finished drawing: its fields and buttons stop changing. Workday shows
        Save and Continue a second after a click and the form's fields three seconds later; acting in
        between means pressing Save on an empty form, or finding "nothing" and giving up."""
        end, last, same = time.time() + seconds, None, 0
        while time.time() < end:
            try:
                bs = [b["does"] for b in forms.buttons(self.page) if b["does"]]
                now = (len(forms.read(self.page)), tuple(bs))
            except Exception:                                     # mid-navigation
                now = None
            same = same + 1 if now is not None and now == last and not self.loading() else 0
            if same >= 2 and (now[0] or not any(d in ("next", "submit") for d in now[1]) or time.time() > end - seconds / 2):
                return                                            # steady; a Save button with no fields gets longer
            last = now
            if self.watching():
                self.watch()
            self.page.wait_for_timeout(450)

    def loading(self) -> bool:
        try:
            return bool(self.page.evaluate("""() => [...document.querySelectorAll('[data-automation-id*=loadingSpinner],[data-automation-id*=Spinner],[role=progressbar],[aria-busy=true]')]
              .some(e => e.getClientRects().length && getComputedStyle(e).visibility !== 'hidden')"""))
        except Exception:
            return False

    def mark(self) -> str:
        text = self.page.evaluate("() => document.body ? document.body.innerText.slice(0, 4000) : ''")
        return self.page.url + "|" + "|".join(f["label"][:60] for f in forms.read(self.page)) + "|" + text[:1500]

    def text(self) -> str:
        return "\n".join(fr.evaluate("() => document.body ? document.body.innerText : ''") for _, fr in forms._frames(self.page))

    def captcha(self) -> bool:
        """A challenge a person must do. The invisible badge many forms carry isn't one."""
        js = r"""() => [...document.querySelectorAll("iframe[src*='recaptcha'],iframe[src*='hcaptcha'],iframe[src*='challenges.cloudflare'],.g-recaptcha,.h-captcha,.cf-turnstile")]
          .some(e => { const r = e.getBoundingClientRect(), s = getComputedStyle(e);
            if (e.closest('.grecaptcha-badge') || e.dataset.size === 'invisible' || /size=invisible/.test(e.src || '')) return false;
            return s.visibility !== 'hidden' && s.display !== 'none' && (r.width > 60 && r.height > 40 || (e.classList.length && !e.children.length && e.isConnected && r.width > 0)); })"""
        for _, fr in forms._frames(self.page):
            try:
                if fr.evaluate(js):
                    return True
            except Exception:
                pass
        return bool(re.search(r"verify (that )?you are (a )?human|i'm not a robot|unusual traffic", self.text()[:5000], re.I))

    def guarded(self) -> bool:
        """The site's bot check is standing where the page should be."""
        text = self.text().strip()
        return len(text) < 900 and bool(GUARD.search(text)) and not forms.read(self.page)

    def arrive(self, seconds: float = 20) -> None:
        """Wait until there is something to work with: career sites draw the job seconds after the page "loads"."""
        end, guard = time.time() + seconds, 0
        while time.time() < end:
            try:
                if forms.read(self.page) or any(b["does"] in ("apply", "next", "submit") for b in forms.buttons(self.page)) or CLOSED.search(self.text()[:6000]):
                    return self.settle(seconds=3)
                guard = guard + 1 if self.guarded() else 0        # some checks pass by themselves after a moment
                if guard > 12:
                    return
            except Exception:                                     # mid-navigation
                pass
            self.page.wait_for_timeout(400)

    def names_job(self, text: str) -> bool:
        """Does this page name the job the list sent her to? Half of its longer words is enough."""
        words = [w for w in dict.fromkeys(re.findall(r"[a-z+#]{4,}", self.title.lower())) if w not in ("intern", "internship", "engineer", "with", "and")]
        low = text.lower()
        return sum(w in low for w in words) * 2 >= len(words) if words else bool(self.title) and self.title.lower() in low

    def read_posting(self, seconds: float = 20) -> str:
        """The job description itself. Some sites (Oracle) show a chat box and a footer seconds before the job:
        reading that, she once made up the job, its resume and its letter (2026-12-26)."""
        end, was, since = time.time() + seconds, "", time.time()
        while True:
            try:
                now = self.text()[:15000]
                if now != was:
                    since = time.time()
                elif now.strip() and not self.title and time.time() - since > 8:      # short, and it stays so: that is the page
                    return now
                real = [f for f in forms.read(self.page) if f["kind"] not in ("search", "file")]
                size, named = len(now.strip()), self.names_job(now)
                there = CLOSED.search(now[:6000]) or len(real) >= 3 or size > 1200 and (named or not self.title) or (
                    (named if self.title else True) and any(b["does"] in ("apply", "submit") for b in forms.buttons(self.page)))
                if there and now == was and (size > 2500 or time.time() - since > 3) or self.guarded():      # a short one may be only its first half (IBM)
                    return now
                was = now
            except Exception:                                     # mid-navigation
                pass
            if time.time() > end:
                break
            self.page.wait_for_timeout(500)
        if len(was.strip()) < 100 or self.title and not self.names_job(was) and len(was.strip()) < 1200:
            raise Stop("the job description never appeared on the page, so Lulu can't check it or write for it")
        return was

    def past_guard(self) -> None:
        if self.guarded():
            self.show("The site is showing a security check")
            if self.nobody_can_help() and not ui.can_show_browser():
                raise Stop(BLOCKED)
            self.person("the site shows a security check, which only you can do")
            self.arrive(10)
            if self.guarded():
                raise Stop("the site still shows its security check, so it isn't letting this browser in. Apply to this one in your own browser")

    def newest(self):
        """The page to look at: a sign-in may open its own window and close it again."""
        return self.ctx.pages[-1] if self.ctx.pages else self.page

    def nobody_can_help(self) -> bool:
        """Outside the app, can the owner do a step in this browser window? Not when it's hidden, and
        not when nobody is at a terminal to say they've done it: on the server the window is on a
        virtual screen nobody sees, and wait_for_you would return at once (she'd carry on past it)."""
        return self.headless or not ui.interactive()

    def person(self, why: str) -> None:
        """Hand one step to the owner (possible only where they can see the browser)."""
        if ui.can_show_browser():                                  # in the app: her browser, in the owner's hands
            self.show("Your turn")
            self.live.hands = True
            login, checked = "sign in" in why or "account" in why, [time.time() + 2]
            def tick():                                            # a sign-in is done once its page has gone
                self.live.tick()
                if login and time.time() - checked[0] > 2:
                    checked[0] = time.time()
                    try:
                        fs = forms.read(self.newest())
                        return bool(fs) and not self.login_page(fs) and not any(PEOPLE_ONLY.search(f["label"]) for f in fs)
                    except Exception:
                        return None
            url, was = self.page.url, self.mark()
            self.live.clicks.clear()
            try:
                ok = ui.your_turn(f"{why[0].upper()}{why[1:]}", self.pid, tick,
                                  detail="This is Lulu's browser. Click and type in it as usual, then hand it back. What you type goes only to this page.")
            finally:
                self.live.hands = False
            if not ok:
                raise Stop(why if ui.unanswered() else f"{why}. You chose to stop here")
            self.helped = True
            self.page = self.newest()
            self.settle(seconds=3)
            if not login and self.live.clicks and self.mark() != was and ways.host(self.page.url) == ways.host(url):   # the owner's way on: learned
                ways.learn(url, self.live.clicks[-1], "you")
            return self.show("Going on from here")
        if self.nobody_can_help():
            raise Stop(why)
        was = self.mark()
        ui.wait_for_you(f"{why[0].upper()}{why[1:]}. Please do that in the browser window Lulu opened.", button="I've done it")
        self.settle("" if self.mark() != was else "", 3)

    # -- filling one page
    def context(self) -> dict:
        return {"company": self.plan.company, "country": "", "role": f"{self.plan.role} {self.plan.kind}", "posting": self.posting, "cover_letter": self.plan.cover_letter,
                "files": {"resume": [str(self.resume)], "cover_letter": [str(self.cover)] if self.cover else []}}

    def put(self, f: dict, value, why: str) -> str:
        """Fill, note what was put where, return what went wrong."""
        shown = ", ".join(Path(v).name for v in value) if f["kind"] == "file" else " | ".join(value) if isinstance(value, list) else str(value)
        if f["kind"] != "file":
            confidential.assert_clean(shown, "A form answer")
        label = facts.norm(f["label"])[:140] or f["name"] or ("File" if f["kind"] == "file" else "Answer")
        self.aim(f["frame"], f'[data-lulu="{f["id"]}"],[data-lulu="{f["id"]}-0"]', f"{self.who(f)} {'uploads' if f['kind'] == 'file' else 'fills'}: {label}")
        bad = self.fill(f, value)
        if bad.startswith("nothing in the list matches") and facts.key_of(f) == "major":      # a list seen only by searching it (Waymo): the owner's own stand-ins, in their order
            for other in next((e.get("major_also") or [] for e in facts.facts()["education"] if e["major"] == value), []):
                if not self.fill(f, other):
                    bad, value, shown = "", other, str(other)
                    break
        self.watch()                                              # the value appearing
        if not bad:
            self.filled[f"{f['section']}|{f['label']}|{f['id'] if not f['label'] else ''}"] = (facts.norm(f["label"])[:140] or f["name"], "ticked" if f["kind"] == "check" else "the code you gave" if facts.key_of(f) == "code" else shown, why)
            if f["kind"] != "file":
                self.kept[self.box(f)] = (value, why, self.shown(f))
            label = facts.norm(f["label"])[:140] or f["name"] or ("File" if f["kind"] == "file" else "Answer")
            self.show(f"{'Uploading' if f['kind'] == 'file' else 'Filling'}: {label[:80]}", f,
                      {"key": f"{f['section']}|{label}", "label": label, "value": ("ticked" if value else "left empty") if f["kind"] == "check" else "the code you gave" if facts.key_of(f) == "code" else shown[:1500],
                       "why": why, "file": f["kind"] == "file"})
        return bad

    def fill(self, f: dict, value) -> str:
        """forms.fill, and once more when the page redrew the box under her hand (reading a resume does that)."""
        street = f["kind"] == "combo" and facts.key_of(f) == "street"
        how = facts.own_street(facts.facts()) if street else facts.choose
        where = facts.facts()
        f = {**f, "free": True, "also": [" ".join(str(x) for x in (value, where.get("city"), where.get("state")) if isinstance(x, str) and x)]} if street else f                  # no suggestion is the owner's address: it stays as typed
        bad = forms.fill(self.page, f, value, how)
        if not re.match(r"\w*Error$|the list closed", bad or ""):
            return bad
        self.page.wait_for_timeout(700)
        try:
            same = [g for g in forms.read(self.page) if self.box(g) == self.box(f)]
        except Exception:
            return bad
        if not same and f["kind"] == "file" and isinstance(value, list) and all(Path(v).name in self.text() for v in value):
            return ""                                             # the box is gone and the page shows the file: it's attached (Stanford)
        if len(same) != 1:
            return bad
        g = same[0]
        if g["value"] and isinstance(value, str) and not street and facts.same_answer(value, g["value"]):
            return ""                                             # it did take it, only late
        if g["kind"] == "file" and g["value"]:
            return ""
        return forms.fill(self.page, {**g, **({"free": True, "also": f["also"]} if street else {})}, value, how)

    @staticmethod
    def who(f: dict) -> str:
        """Whose job this box is."""
        return "Mel" if f["kind"] == "textarea" else "Haba" if f["options"] or f["kind"] in ("combo", "check") else "Cupsy"

    @staticmethod
    def box(f: dict) -> tuple:
        """The same box on a later look (its id may have changed)."""
        return (f.get("section") or "", f["label"], f["name"], f["kind"], tuple(f.get("block") or ()))

    def shown(self, f: dict):
        """What the page shows in this box now, or None when it can't be told which box it is."""
        try:
            same = [g for g in forms.read(self.page) if self.box(g) == self.box(f)]
        except Exception:
            return None
        return same[0]["value"] if len(same) == 1 else None

    def recheck(self) -> int:
        """Lac reads every box back: sites that parse the resume, or reload a list, rewrite boxes after they
        were filled. Puts back what changed (twice at most) and notes what looks wrong. Returns how many it put back."""
        put = 0
        for _ in range(2):
            now, again = forms.read(self.page), 0
            count: dict[tuple, int] = {}
            for f in now:
                count[self.box(f)] = count.get(self.box(f), 0) + 1
            for f in now:
                k = self.box(f)
                if f.get("unseen") or f["kind"] in ("password", "search", "file") or count[k] > 1:
                    continue
                label = facts.norm(f["label"])[:100] or f["name"]
                if k in self.kept and not f["error"]:
                    value, why, was = self.kept[k]
                    ticked = f["kind"] == "check"
                    if was is not None and (ticked or was) and f["value"] != was and (ticked or not facts.same_answer(value, f["value"]) and forms._bare(f["value"]) != forms._bare(was)):
                        self.show(f"Lac: '{label[:40]}' changed on the page, putting it back")
                        if not self.put(f, value, why):
                            again += 1
                            self.lac["fixed"].append(label)
                        continue
                if f["value"] and isinstance(f["value"], str):
                    self.lac["read"][k] = (label, f["value"], self.kept[k][1] if k in self.kept else "already on the page")
                no = f["error"] or (crew.misfit(f, f["value"]) if f["value"] else "")
                self.lac["doubt"].pop(k, None)
                (self.lac["said"].add if f["error"] else self.lac["said"].discard)(k)
                if no:
                    self.lac["doubt"][k] = f"{label}: {no}"
            for k in [k for k in self.lac["said"] if k not in count]:      # the site complained, it was put right, and it let the page through
                self.lac["said"].discard(k)
                self.lac["doubt"].pop(k, None)
            put += again
            if not again:
                break
            self.page.wait_for_timeout(350)                      # does it stay put?
        self.placed.clear()
        return put

    def go_over(self, every: bool = False) -> list[str]:
        """Lac and Lulu go over the answers together before the owner is asked. Your own words, plain facts
        from the profile and declarations aren't questioned; what is odd is shown to the owner, never changed.
        every: before sending without asking, those are read too: a true fact can sit in the wrong box."""
        rows = [(k, q, v) for k, (q, v, why) in self.lac["read"].items() if why not in (("you", "consent") if every else ("you", "consent", "profile", "your standing answer", "your documents"))
                and k[3] != "check" and (k, v) not in self.asked_lulu]
        if rows:
            self.show("Lac and Lulu are going over the answers", picture=False)
            try:
                odd, self.unlooked = {}, False
                for at in range(0, len(rows), 20):               # a small model reads a short list better
                    odd |= {at + i: x for i, x in self.thinking(crew.second_look, [(q, v) for _, q, v in rows[at:at + 20]], f"{self.plan.role} at {self.plan.company}", sure=True)}
            except Exception:                                    # her model is away: not looked at, and not noted as fine
                rows, odd, self.unlooked = [], {}, True
            for i, (k, q, v) in enumerate(rows):
                self.asked_lulu[(k, v)] = f"{q}: {odd[i]}" if i in odd else ""
        return list(dict.fromkeys([*self.lac["doubt"].values(), *(x for (k, v), x in self.asked_lulu.items() if x and (self.lac["read"].get(k) or ("", ""))[1] == v)]))

    def fill_page(self) -> None:
        F, asks, tried = facts.facts(), [], set()
        self.placed.clear()
        forms.no_cookies(self.page)                              # a notice over the boxes: declined, never accepted
        self.unfold()
        fields = forms.read(self.page)
        up = [f for f in fields if f["kind"] == "file" and facts.key_of(f) == "resume" and not f["value"]]
        up = [f for f in up if f["required"] or not re.search(r"\bauto-?\s?fill\b", f["label"], re.I)] or up      # the real Resume box, not the site's "Autofill from resume" (Ashby)
        empty = {self.box(g) for g in fields if not g["value"]}
        if not up and len(files := [f for f in fields if f["kind"] == "file"]) == 1 and facts.key_of(files[0]) == "file" and files[0]["required"]:
            up = files                                           # a single unnamed required file is the resume
        for f in up[:1]:                                         # first: many sites fill the form from it
            had, put_at = {self.box(g) for g in fields if g["value"]}, time.time()
            self.was_empty, self.put_at = empty, put_at          # noted first: the owner may take over right after
            self.put(f, [str(self.resume)], "your documents")
            self.page.wait_for_timeout(1200)
            self.settle(seconds=5)
            self.guessed |= {self.box(g) for g in forms.read(self.page) if g["value"]} - had
        self.add_blocks(F)
        for _ in range(4):                                       # answers can reveal more questions
            every = forms.read(self.page)
            self.coded = any(facts.key_of(g) == "phone_code" for g in every)   # a country-code box of its own
            fields = [f for f in every if self.name(f) not in tried and f["kind"] != "password"]
            if not fields:
                break
            for f in fields:
                tried.add(self.name(f))
                self.one(f, F, asks)
            self.page.wait_for_timeout(250)
        self.late_guesses(F, asks)
        if asks:
            self.recheck()                                       # a resume the site read, or a chosen address, rewrites boxes: right again before anyone is asked
            now = {self.name(f): f for f in forms.read(self.page)}
            like: dict[tuple, list] = {}
            for g in now.values():
                like.setdefault((g["section"], g["label"], g["kind"]), []).append(g)
            alone = lambda f: next(iter(same), None) if len(same := like.get((f["section"], f["label"], f["kind"]), [])) == 1 else None
            asks = [(now.get(self.name(f)) or alone(f) or f, why) for f, why in asks]                  # their ids may be new, and on Workable their names too
            asks = list({f["id"]: (f, why) for f, why in asks}.values())                               # the same box once
            asks = [(f, why) for f, why in asks if not (why and f["value"] and not f["error"] and isinstance(a := facts.answer(f, F, self.context()), facts.Answer)
                                                        and isinstance(a.value, str) and facts.same_answer(a.value, str(f["value"])))]
        if asks:
            self.ask_owner(asks)
            fresh = []                                           # and the owner's answers can too
            for f in forms.read(self.page):
                if self.name(f) not in tried and f["kind"] != "password":
                    self.one(f, F, fresh)
            if fresh:
                self.ask_owner(fresh)
        self.page.wait_for_timeout(200)
        self.recheck()                                           # last look: is anything required still empty?
        F = facts.facts()
        empty = [f for f in forms.read(self.page) if f["required"] and not f["value"] and f["kind"] not in ("password",) and not f.get("unseen")
                 and not any(facts.norm(f["label"])[:100] in x for x in self.left) and not facts.still_there(f, F)]
        if empty:
            self.ask_owner([(f, f"still empty on the page{': ' + f['error'] if f['error'] else ''}") for f in empty])

    @staticmethod
    def name(f: dict) -> str:
        return f"{f['section']}|{f['label']}|{f['name'] or f['id']}|{f['kind']}"

    def unfold(self) -> None:
        """SAP folds its form into sections: opened, so every question can be seen (Teleflex)."""
        b = next((b for b in forms.buttons(self.page) if re.fullmatch(r"\W*(expand|show|open) all( sections)?\W*", b["text"], re.I) and not b["disabled"]), None)
        here = self.page.url.split("#")[0]
        if b and here not in (done := self.__dict__.setdefault("unfolded", set())):
            done.add(here)
            try:
                forms.press(self.page, b)
                self.page.wait_for_timeout(1000)
            except Exception:                                     # it stays folded: what can't be seen is asked for
                pass

    def late_guesses(self, F: dict, asks: list) -> None:
        """Lever types its guesses four seconds or more after the upload: looked at when the page is filled, and again before it is reviewed."""
        if not (empty := getattr(self, "was_empty", None)):
            return
        for g in forms.read(self.page):
            if g["value"] and not g["required"] and self.box(g) in empty - self.guessed and self.box(g) not in self.kept and g["kind"] in ("text", "url", "textarea"):
                self.guessed.add(self.box(g))
                self.one(g, F, asks)

    def unguess(self, f: dict) -> None:
        """An optional box Lulu leaves empty, but the site put something in while it read the resume (Lever: the portfolio under
        the company's name): emptied again. Never what was there before, nor what Lulu or the owner put."""
        if f["value"] and f["kind"] in ("text", "url", "tel", "email", "number", "textarea") and self.box(f) in self.guessed and self.box(f) not in self.kept:
            try:
                forms._loc(self.page, f).fill("", timeout=2000)
                self.lac["read"].pop(self.box(f), None)
            except Exception:                                    # still there: the last check counts it as the site's
                pass

    def one(self, f: dict, F: dict, asks: list) -> None:
        if self.box(f) in self.yours and not f["error"]:         # the owner put this in, or took it out, by hand
            return
        said = self.answered.get(facts.norm(f["label"]))
        if said and not f["error"]:
            if not f["value"]:
                self.put(f, said, "you")
            return
        if f.get("unseen"):                                      # no person can see it: left empty (Lac)
            return
        if not f["required"] and facts.norm(f["label"]) and facts.norm(f["label"]).lower() in {facts.norm(c or "").lower() for c in (getattr(self, "company", ""), getattr(getattr(self, "plan", None), "company", ""))}:
            return self.unguess(f)                               # an optional box labelled only with the company's name asks nothing: no guessing (Humble Robotics)
        a = facts.answer(f, F, self.context())
        if (a is None or a is facts.ASK) and f["required"] and not f["value"] and f["kind"] != "textarea" and not facts.key_of(f):
            k, for_it = self.thinking(crew.huddle, f, F)                        # no rule, and the six only lean: Lulu reads it too
            if k:
                b = facts.answer({**f, "_key": k}, F, self.context())
                if isinstance(b, facts.Answer):
                    a = facts.Answer(b.value, f"{b.why}; {', '.join(for_it)} and Lulu agreed what it asks", b.key)
        if isinstance(a, facts.Answer) and (no := crew.misfit(f, a.value)):
            asks.append((f, f"Lac stopped an answer: {no}"))
            return
        if a is facts.SKIP:
            if not f["required"]:
                self.unguess(f)
            if f["required"] and not f["value"] and not facts.still_there(f, F):
                asks.append((f, "the form requires it"))
            return
        if isinstance(a, facts.Answer):
            if a.key == "phone" and self.coded and len(d := re.sub(r"\D", "", str(a.value))) > 10:
                a = facts.Answer(d[-10:], a.why, a.key)          # the +1 is in its own box: not again in the number
            if f["error"] and f["value"] and a.key == "phone":    # same number, the way this site wants it written
                d = re.sub(r"\D", "", str(a.value))[-10:]
                ways = [d, f"({d[:3]}) {d[3:6]}-{d[6:]}", f"+1{d}", f"{d[:3]}-{d[3:6]}-{d[6:]}"]
                way = next((w for w in ways if (f["label"], w) not in self.phone_ways and w != f["value"]), None)
                if way:
                    self.phone_ways.add((f["label"], way))
                    self.put(f, way, a.why)
                    return
            if f["error"] and f["value"]:
                asks.append((f, f"the site didn't accept '{f['value'][:40]}': {f['error']}"))
                return
            if f["kind"] == "file" and f["value"]:
                return
            if f["value"] and not f["error"] and facts.same_answer(a.value, f["value"]):   # already right (a saved draft)
                self.filled.setdefault(f"{f['section']}|{f['label']}|", (facts.norm(f["label"])[:140], f["value"][:200], "already on the page"))
                self.kept.setdefault(self.box(f), (a.value, a.why, f["value"]))      # the owner's own fact, so it counts as one
                return
            bad = self.put(f, a.value, a.why)
            if bad and f["kind"] == "combo" and (opts := forms.options_of(self.page, f)):      # Haba: now that the list is open to read, answer from it
                again = facts.answer({**f, "options": opts}, F, self.context())
                if isinstance(again, facts.Answer):
                    a, bad = again, self.put(f, again.value, again.why)
            if not bad and isinstance(a.value, str) and f["kind"] in ("text", "email", "tel", "url", "number", "select"):
                self.placed[self.name(f)] = (a.value, a.why)
            if bad and f["required"]:
                asks.append((f, bad))
            elif bad:
                self.left.append(facts.norm(f["label"])[:100])
            return
        if f["value"] and not f["error"]:                        # already filled by the site or an earlier try
            self.filled.setdefault(f"{f['section']}|{f['label']}|", (facts.norm(f["label"])[:140], f["value"][:200], "already on the page"))
            return
        if a is None and f["kind"] in ("text", "textarea") and not f["required"] and not facts.norm(f["label"]):
            return
        if a is None and not f["value"] and is_essay(f):
            self.show("Mel is writing an answer and checking it against your details", picture=False)
            if (text := checked_answer(facts.norm(f["label"])[:500], self.plan, self.posting, f["max"])) and not self.put(f, text, CHECKED):
                return
        asks.append((f, "only you can answer this" if a is facts.ASK else ""))

    def add_blocks(self, F: dict) -> None:
        """Workday-style "Work Experience [Add]": open a block for each job and degree."""
        for word, items in (("experience|employment", F["history"]), ("education", F["education"])):
            for _ in range(min(8, len(items))):
                here = [f for f in forms.read(self.page) if re.search(word, f["section"], re.I)]
                first = r"company|employer|organi[sz]ation" if word.startswith("exp") else r"school|university|institution|college"
                secs = {f["section"] for f in here}
                if len(secs) <= 1:                               # blocks all called "Employment": count their first boxes instead
                    secs = {f["id"] for f in here if re.search(first, f["label"], re.I) and f["kind"] in ("text", "combo")
                            and not re.search(r"present|current|contact|may we|\?", f["label"], re.I)} or secs
                if not secs:                                     # under some other heading (Waymo): by the School / Job title boxes
                    what = "history" if word.startswith("exp") else "education"
                    secs = {f["block"][1] for f in forms.read(self.page) if (f.get("block") or [""])[0] == what}
                b = next((b for b in forms.buttons(self.page) if b["does"] == "add" and re.search(word, b["section"] + b["text"], re.I)), None)
                if not b or len(secs) >= len(items) or self.added.get(self.page.url + word, 0) >= len(items):
                    break
                n = self.added.get(self.page.url + word, 0)
                self.added[self.page.url + word] = n + 1
                forms.press(self.page, b)
                self.page.wait_for_timeout(400)
                if self.in_popup():                              # SmartRecruiters: each job is typed into a pop-up and saved
                    if not self.fill_popup(F, "Work Experience" if word.startswith("exp") else "Education", n):
                        break

    DIALOG = "[role=dialog][aria-modal=true],[role=dialog]:not([aria-hidden=true]),dialog[open]"

    def in_popup(self) -> bool:
        try:
            return bool(self.page.evaluate(f"""() => [...document.querySelectorAll('{self.DIALOG}')].some(d => d.getClientRects().length)"""))
        except Exception:
            return False

    def fill_popup(self, F: dict, what: str, n: int) -> bool:
        """Fill the pop-up for entry n (0 = newest job), press its Save, and check it closed. False if it
        wouldn't close: then Cancel, and the owner is told what was left."""
        page = forms.read(self.page)                             # reading tags the boxes, so first
        inside = set(self.page.evaluate(f"""() => [...document.querySelectorAll('{self.DIALOG}')].flatMap(d => [...d.querySelectorAll('[data-lulu]')]).map(e => e.getAttribute('data-lulu'))"""))
        asks: list = []
        for f in page:
            if f["id"] in inside or f["id"].rsplit("-", 1)[0] in inside:
                self.one({**f, "section": f"{what} {n + 1}", "block": None}, F, asks)
                self.page.wait_for_timeout(60)
        if asks:
            self.ask_owner([(f, why) for f, why in asks])
        save = [b for b in forms.buttons(self.page) if self.page.evaluate(
            f"""() => !!document.querySelector('[data-lulu-btn="{"{id}"}"]')?.closest('{self.DIALOG}')""".replace("{id}", "%s") % b["id"])
            and re.fullmatch(r"\s*(save|done|ok|add|apply|confirm|save (and|&) close)\s*", b["text"], re.I)]
        if save:
            forms.press(self.page, save[-1])
            self.page.wait_for_timeout(400)
        if not self.in_popup():
            return True
        left = [b for b in forms.buttons(self.page) if re.fullmatch(r"\s*(cancel|close|discard)\s*", b["text"] or "", re.I)]
        if left:
            forms.press(self.page, left[0])
        self.left.append(f"{what} {n + 1}: the pop-up wouldn't save")
        return False

    def where(self, f: dict, page: list[dict]) -> str:
        """Where a question sits, so "Month" reads as "Work Experience 1 (Robotics Intern, Kodacy) · start
        date": the section, the job or school filled in that block, which end of a date range, the
        site's own help text."""
        sec = (f.get("section") or "").strip()
        same = [g for g in page if g.get("section") == sec and g["id"] != f["id"] and g.get("value")
                and re.search(r"title|position|role|company|employer|school|university|institution|degree", g["label"], re.I)]
        what = ", ".join(dict.fromkeys(str(g["value"])[:60] for g in same[:2]))
        bits = [f"{sec} ({what})" if sec and what else sec or what,
                {"start": "start date", "end": "end date"}.get(f.get("range") or "", ""),
                (f.get("help") or "").strip()[:200]]
        out = " · ".join(b for b in bits if b and b.lower() != facts.norm(f["label"]).lower())
        return out[:300]

    def ask_owner(self, asks: list) -> None:
        from . import library
        cards, by_id = [], {}
        try:
            page = forms.read(self.page)
        except Exception:
            page = []
        for n, (f, why) in enumerate(asks):
            opts, kind = f["options"] or forms.options_of(self.page, f), f["kind"]
            k = facts.key_of(f)
            q = {"id": f"q{n}", "label": facts.norm(f["label"])[:500] or f["placeholder"] or f["name"], "why": why, "required": f["required"], "options": opts[:400],
                 "kind": "multi" if kind == "checks" else "select" if opts else "long" if kind == "textarea" else "text", "value": facts.suggestion({**f, "options": opts}, f"{self.plan.role} {self.plan.kind}"),
                 "context": self.where(f, page), "spot": f["id"], "frame": f["frame"]}
            if kind == "check":
                q |= {"kind": "select", "options": ["Yes, tick it", "No, leave it empty"]}
            elif kind == "file":
                docs = [d["title"] for d in library.listing() if library.get(d["id"])]
                if k == "resume":                                # the resume made for this job, never a certificate in its place
                    q |= {"kind": "select", "options": [RESUME_AGAIN, "Leave it empty"], "value": RESUME_AGAIN, "why": f"it didn't attach ({why or 'the page refused it'})"}
                    cards.append(q)
                    by_id[q["id"]] = (f, k)
                    continue
                want = {"transcript": "transcript", "lor": "recommendation", "degree_file": "degree certificate"}.get(k, "")
                under = re.search(r"undergrad|bachelor", f["label"], re.I)
                hit = [d for d in docs if want and want in d.lower() and (k != "transcript" or bool(under) == ("b.tech" in d.lower()))]
                q |= {"kind": "select", "options": docs + ["Leave it empty"], "value": (next((d for d in hit if "latest" in d), hit[0]) if hit and k != "lor" else ""),
                      "why": "attached to this application only if you pick it"}
            elif not opts and (kind == "textarea" or q["kind"] == "text" and re.search(r"\?|\b(why|describe|tell us|explain)\b", f["label"], re.I)) and not why and not q["value"]:
                q["value"] = self.thinking(draft_answer, q["label"], self.plan, self.posting, f["max"])
                q["kind"], q["why"] = "long", "Lulu's draft: check it, edit it" if q["value"] else "your own words needed"
            elif not why:
                q["why"] = "not in your profile"
            cards.append(q)
            by_id[q["id"]] = (f, k)
        self.show(f"Waiting for your answer{'s' if len(cards) > 1 else ''}")
        got = ui.form(f"{self.plan.company}: {len(cards)} question{'s' if len(cards) != 1 else ''} for you", cards,
                      detail="Lulu filled the rest of this page. She remembers these answers and offers them next time. "
                             "Not sure what one means? Press Show on page, or ask her in the chat.",
                      browser=self.pid, tick=self.live.tick, about={"site": accounts.host(self.page.url), "company": self.plan.company, "job": self.plan.role})
        if got is None:
            raise Stop(f"{len(cards)} question{'s need' if len(cards) != 1 else ' needs'} your answer: " + "; ".join(c["label"][:60] for c in cards[:3]) + "".join(f"\n  ? {c['label'][:160]}" for c in cards))
        blank = []
        for c in cards:                                          # kept first: the owner may take the browser while these go in
            f, k = by_id[c["id"]]
            if (v := got.get(c["id"])) and f["kind"] not in ("file", "check") and k != "code":
                self.answered[facts.norm(f["label"])] = v
        for c in cards:
            f, k = by_id[c["id"]]
            v = got.get(c["id"]) or ""
            if f["kind"] == "check":
                v = "yes" if v == "Yes, tick it" else ""
            if f["kind"] == "file" and v == RESUME_AGAIN:
                v = [str(self.resume)]
            elif f["kind"] == "file":
                d = next((d for d in library.listing() if d["title"] == v), None)
                v = [str(self.named_copy(d))] if d else ""
            if not v:
                if f["required"] and not f["value"]:
                    blank.append(c["label"][:120])
                continue
            bad = self.put(f, v, "you")
            if bad:
                blank.append(f"{c['label'][:120]} ({bad})")
                self.answered.pop(facts.norm(f["label"]), None)
                continue
            if f["kind"] not in ("file",) and k != "code":        # a code works once: never typed again when the site refuses it
                self.answered[facts.norm(f["label"])] = v
                if isinstance(v, str):
                    facts.remember(f, v)
                    try:
                        crew.heard({**f, "options": c["options"] or f["options"]}, k, v, facts.facts(), essay=c["kind"] == "long")
                    except Exception:                            # a lesson lost, never the application
                        pass
        self.left += blank

    @staticmethod
    def named_copy(d: dict) -> Path:
        """Library files are stored under ids; sites should get a readable name."""
        import shutil
        from . import library
        out = Path(tempfile.mkdtemp()) / d["name"]
        shutil.copy2(library.get(d["id"])[1], out)
        return out

    # -- accounts
    def login_page(self, fields: list[dict]) -> bool:
        return any(f["kind"] == "password" for f in fields)

    def account(self, fields: list[dict], kind: str = "password") -> None:
        """Spirit gets her in, in the owner's order: sign in with the saved job-site login; if the site has no
        such account, make it; if it says the password is wrong, tell the owner, who may have an older one.
        A refused password is never typed again unasked (that locks accounts)."""
        url, h = self.page.url, accounts.host(self.page.url)
        if (no := accounts.refuse(url)):
            return self.person(f"this page needs you to sign in ({no})")
        try:
            login = accounts.load(url)
        except Exception:
            return self.person(f"{h} needs you to sign in: the saved job-site login can't be opened. Save it again in Settings → Job-site login")
        btns = [{**b, "does": doors.meaning(b)} for b in forms.buttons(self.page) if not b["disabled"]]
        if not login:
            if kind == "choice" and (b := next((b for b in btns if doors.GUEST.search(b["text"])), None)):
                self.show("Spirit: applying as a guest")
                return self.go(b)
            return self.person(f"{h} needs an account, and no job-site login is saved (Settings → Job-site login)")
        if self.prepare and not accounts.allowed(url) and accounts.standing(url):
            accounts.allow(url)
            ui.say(f"{self.plan.company} takes applications on {h}. You said your job-site login may be used on SAP's sites, so I'm using it there.")
        if not accounts.allowed(url):
            if ui.is_alone():
                raise Stop(f"it needs an account on {h}, and you haven't said yet that your job-site login may be used there")
            if not ui.confirm(f"Use your job-site login on {h}?", yes="Use it here", no="Don't",
                              detail=f"{self.plan.company} takes applications on this site. Lulu will sign in there as {login['email']}. "
                                     "If the site has no such account, she creates it with that email and your saved job-site password. She asks once per site."):
                raise Stop(f"{h} needs an account and you chose not to use your login there")
            accounts.allow(url)
        missing = f"{h}:missing" in self.login_tried              # the site says there's no account
        link = lambda does: next((b for b in sorted(btns, key=lambda b: b["submit"]) if b["does"] == does), None)
        if kind == "choice":                                      # only buttons: sign in, create an account, Google...
            order = ("create", "sign_in") if missing else ("sign_in", "create")
            b = next((b for d in order if f"{h}:{d}-door" not in self.login_tried and (b := link(d))), None)
            if not b:
                return self.person(f"{h} keeps asking how to sign in")
            self.login_tried.add(f"{h}:{b['does']}-door")
            self.show(f"Spirit: {b['text'][:40]}", picture=False)
            return self.go(b)
        making = kind == "password" and doors.creating(fields, btns)
        step = f"{h}:{'email' if kind == 'email' else 'create' if making else 'sign in'}"
        if making and not missing and not {f"{h}:sign in", f"{h}:email", f"{h}:sign-link"} & self.login_tried and (b := link("sign_in")):
            self.login_tried.add(f"{h}:sign-link")                # a new-account page, but there may be an account already
            return self.go(b)
        if not making and accounts.was_wrong(url) and f"{h}:again" not in self.login_tried:      # it said so last time: not typed again unasked
            return self.wrong_password(h, url)
        if step in self.login_tried:
            return self.person(f"{h} didn't accept the login: " + ("; ".join(forms.problems(self.page))[:200] or "it asked for it again"))
        self.login_tried.add(step)
        self.show(f"Spirit: {'creating your account' if making else 'signing in'} on {h}")
        F, asks = facts.facts(), []
        for f in fields:
            if f.get("unseen"):
                continue
            if f["kind"] == "password":
                bad = self.fill(f, login["password"])
            elif facts.key_of(f) == "email" or re.search(r"e-?mail|user ?(name|id)\b", f["label"], re.I) and f["kind"] in ("text", "email"):
                bad = self.fill(f, login["email"])
                if making and self.known_here(login, h, url):
                    return
            elif making:
                a, bad = self.visible_to(f) or facts.answer(f, F, self.context()), ""
                if isinstance(a, facts.Answer):
                    bad = self.put(f, a.value, a.why)
                elif f["required"] and not f["value"]:            # a security question, say: the owner's
                    asks.append((f, "the site asks this for the new account"))
            else:
                bad = ""
            if bad and f["required"]:
                return self.person(f"Lulu couldn't fill '{f['label'][:60]}' on the sign-in page")
        if asks:
            self.ask_owner(asks)
        if making:
            self.statement(h)
        want = ("create", "next", "submit") if making else ("sign_in", "next", "submit")
        now = [{**b, "does": doors.meaning(b)} for b in forms.buttons(self.page)]
        now = [b for b in now if not b["disabled"] and not b["link"] and b["does"] != "social"]
        b = next((b for w in want for b in sorted(now, key=lambda b: not b["submit"]) if b["does"] == w), None)
        b = b or (one[0] if len(one := [b for b in now if b["submit"] and not b["does"]]) == 1 else None)      # the form's only button, worded like nothing known
        if not b:
            return self.person(f"Lulu couldn't find the button to {'create the account' if making else 'sign in'}")
        self.go(b)
        errs = " ".join(forms.problems(self.page))
        still = self.login_page(forms.read(self.page))
        plain = lambda x: (not re.search(r"\baccount\b|\bprofile\b|register|sign ?up", x["text"], re.I), forms.does(x["text"]) != doors.meaning(x))      # "Opens in a new tab." is learned, "Create an account" is said (SAP)
        there = lambda does: next(iter(sorted((x for x in forms.buttons(self.page) if not x["disabled"] and doors.meaning(x) == does and not re.search(r"talent community|new (tab|window)", x["text"], re.I)), key=plain)), None)
        if kind == "email":
            return                                                # the password is on the next page
        if making and EXISTS.search(errs):
            accounts.created(url)
            if f"{h}:sign in" in self.login_tried:                # it has the account and refused the login: so the password is wrong
                return self.wrong_password(h, url)
            if (b := there("sign_in")):
                self.go(b)
        elif not making and still and errs:
            unsure = doors.EITHER.search(errs) and not accounts.has_account(url)      # "invalid email or password": which? making the account tells
            if (doors.NOT_FOUND.search(errs) or unsure) and f"{h}:create" not in self.login_tried:
                self.login_tried.add(f"{h}:missing")
                if not (b := there("create")):
                    return self.wrong_password(h, url) if unsure else self.person(f"{h} has no account for your job-site email, and Lulu couldn't find where to create one")
                self.show("Spirit: no account here yet, making one", picture=False)
                self.go(b)
            elif doors.WRONG.search(errs) or doors.EITHER.search(errs):
                self.wrong_password(h, url)
            else:
                self.person(f"{h} didn't let Lulu sign in: {errs[:200]}")
        elif making and still and errs:
            self.person(f"{h} didn't accept the new account: {errs[:200]}")
        elif not still or making:
            accounts.created(url)
            accounts.mark_wrong(url, False)
            if making:                                            # some sites want the new account signed in to
                self.login_tried -= {f"{h}:sign in", f"{h}:sign_in-door"}
            self.logged_in.add(h)
            doors.learned(b["text"], "create" if making else "sign_in")
            if making:
                ui.say(f"Created your account on {h}.")

    # more than a privacy notice: rights given up, or a statement made in the owner's name (Yazaki's limits the time to go to court)
    BINDING = re.compile(r"\b(certif(y|ies)|waiv\w+|arbitrat\w+|lawsuit|litigation|claims?\b.{0,80}\b(months|days|years)|statute of limitation|at[- ]will|misrepresent\w*|background (check|investigation)|drug (test|screen)\w*|"
                         r"release\b.{0,60}\bliabilit\w+|under penalty|indemnif\w+|jury)\b", re.I | re.S)

    def visible_to(self, f: dict):
        """SAP asks who may see the new profile. The owner's standing choice (2026-12-26, "Yes, always"): only the recruiters of
        the jobs they apply to. On SAP's sites only, and only when exactly one choice says that; else they are asked."""
        if not accounts.standing(self.page.url) or not re.search(r"\bprofile\b.{0,20}\bvisib|\bvisib\w*\b.{0,20}\bprofile\b", f["label"], re.I):
            return None
        hits = [o for o in f.get("options") or [] if re.match(r"\s*only\b.{0,20}\brecruiters?\b.{0,30}\bjobs?\b.{0,20}\bappl(y|ied)\b", o, re.I)]
        return facts.Answer(hits[0], "your standing answer", "visible") if len(hits) == 1 else None

    def known_here(self, login: dict, h: str, url: str) -> bool:
        """SAP looks the address up while the new-account form is being filled, and opens a small "Sign In" window when there is an
        account already (CRH): signed in there. True when that window was there."""
        win = self.page.locator("[role=dialog],[class*=dialogBoxWrapper],.sfDialogBox").filter(has=self.page.locator("input[type=password]")).filter(visible=True)
        end = time.time() + 1.5
        while not win.count() and time.time() < end:
            self.page.wait_for_timeout(150)
        if not win.count():
            return False
        win = win.last
        go = win.locator("button,input[type=submit],input[type=button],a,[role=button]").filter(visible=True).filter(has_text=re.compile(r"^\s*(sign|log) ?in\s*$", re.I))
        name = win.locator("input:not([type=password]):not([type=hidden]):not([type=button]):not([type=submit]):not([type=checkbox])").filter(visible=True)
        if go.count() != 1 or name.count() != 1 or f"{h}:sign in" in self.login_tried or accounts.was_wrong(url) and f"{h}:again" not in self.login_tried:
            self.person(f"{h} says you have an account there already, and needs you to sign in")
            return True
        self.login_tried.add(f"{h}:sign in")
        self.show(f"Spirit: you have an account on {h} already, signing in")
        was = self.mark()
        name.fill(login["email"], timeout=4000)
        if forms.secret(self.page, win.locator("input[type=password]").first, login["password"]):
            self.person(f"{h} needs you to sign in")
            return True
        lines = set(win.inner_text(timeout=3000).splitlines())      # what it said before ("enter your email and password") is no answer
        go.click(timeout=5000)
        said, end = "", time.time() + 12
        while time.time() < end:                                  # the answer takes a few seconds, and stands in the window itself, often scrolled out of sight (Hubbell)
            self.page.wait_for_timeout(250)
            try:
                if not win.count():
                    break
                said = "\n".join(x for x in win.inner_text(timeout=1500).splitlines() if x not in lines)
            except Exception:                                     # the page is changing: signed in, or drawn anew
                continue
            if doors.WRONG.search(said) or doors.EITHER.search(said):
                break
        self.settle(was, seconds=4)
        if doors.WRONG.search(said) or doors.EITHER.search(said):
            self.wrong_password(h, url)
        elif win.count():
            self.person(f"{h} says you have an account there already, but its sign-in window didn't answer")
        elif not self.page.locator("input[type=password]").filter(visible=True).count():
            accounts.created(url)
        return True

    def statement(self, h: str) -> None:
        """SAP's sign-up page has a link "Read and accept the data privacy statement" that opens a window. On the
        SAP sites a plain privacy text is accepted (the owner's yes, 2026-12-26: "plain ones only"). One that says more, one she
        can't read, or any other site's is the owner's."""
        link = self.page.locator("a,button,[role=button]").filter(has_text=re.compile(r"\bread and (accept|acknowledge)\b", re.I)).filter(has_text=re.compile(r"privacy|data protection", re.I))
        if link.count() != 1 or not link.is_visible():
            return
        forms.no_cookies(self.page)
        link.click(timeout=5000)
        js = "() => { const d = [...document.querySelectorAll('[role=dialog],.sfDialogBox,[class*=dialogBoxWrapper]')].filter(e => e.getClientRects().length && e.innerText.trim().length > 40)[0]; return d ? d.innerText : ''; }"
        text, end = "", time.time() + 8
        while not text and time.time() < end:
            self.page.wait_for_timeout(400)
            text = self.page.evaluate(js)
        if not accounts.standing(self.page.url) or not text or self.BINDING.search(text) or not re.search(r"privacy|personal (data|information)|data protection", text, re.I):
            return self.person(f"{h} asks you to accept a statement before it makes the account" + (", and it says more than a privacy notice: read it, then accept or leave" if text and self.BINDING.search(text) else ""))
        yes = [x for x in forms.buttons(self.page) if re.fullmatch(r"(i )?(accept|agree|acknowledge)|continue", x["text"].strip(), re.I) and not x["disabled"]]
        if len(yes) != 1:
            return self.person(f"{h} asks you to accept its privacy statement, and Lulu isn't sure which button does that")
        # not forms.press: it declines cookie notices first, and this text often names cookies above its own Decline (New York Power Authority)
        self.page.frames[yes[0]["frame"]].locator(f'[data-lulu-btn="{yes[0]["id"]}"]').click(timeout=8000)
        self.page.wait_for_timeout(800)
        self.agreed.append(f"the privacy statement of {h}, for the new account")

    def privacy_notice(self) -> bool:
        """ADP asks for a yes to its privacy notice before it shows the form. The owner's standing yes covers plain ones on
        SAP's and ADP's sites (accounts.notice_ok); anywhere else, or when it says more, they are shown the words and asked. Named in the report under "You agree to"."""
        was, h = self.mark(), accounts.host(self.page.url)
        if not (said := forms.privacy_notice(self.page)):
            return False
        if (not accounts.notice_ok(self.page.url) or self.BINDING.search(said)) and not ui.confirm(f"Accept the privacy notice of {h}?", yes="Accept it", no="Don't", detail=f"The site asks this before it shows the form: {said[:600]}"):
            raise Stop(f"{h} shows its form only after its privacy notice is accepted, and you haven't said yes to it")
        self.page.locator("[data-lulu-notice]").first.click(timeout=5000)
        self.agreed.append(f"the privacy notice of {h}: {said[:160]}")
        self.show("Spirit: accepting the site's privacy notice", picture=False)
        self.settle(was)
        return True

    def wrong_password(self, h: str, url: str) -> None:
        """The site has the account but not this password. Tell the owner's phone; an older password goes in
        Settings (never in the chat), and is tried when they say so. Three tries at most: sites lock accounts."""
        from . import vault
        accounts.mark_wrong(url)
        n = sum(k.startswith(f"{h}:refused") for k in self.login_tried) + 1
        self.login_tried.add(f"{h}:refused{n}")
        self.show(f"{h} says the password is wrong")
        try:
            vault.notify(f"{h} says your job-site password is wrong. If you have an older one for it, save it in Lulu: Settings → Job-site login.", "Lulu can't sign in", "high")
        except Exception:                                         # no phone reached: the card below still asks
            pass
        if n >= 3 or not ui.confirm(f"{h} says the password is wrong" + (" again" if n > 1 else ""), yes="Try again", no="Stop here", browser=self.pid, tick=self.live.tick,
                                    detail="You may have an older account there. Save that password in Settings → Job-site login, under “A different password for one site”, "
                                           "then press Try again. Or reset it on the site to your usual job-site password. Don't type it in the chat."):
            raise Stop(f"{h} says the password is wrong. Save the right one in Settings → Job-site login, then ask Lulu to apply again")
        self.login_tried.add(f"{h}:again")
        self.login_tried -= {f"{h}:sign in", f"{h}:sign_in-door", f"{h}:sign-link", f"{h}:missing"}
        if (b := next((b for b in forms.buttons(self.page) if doors.meaning(b) == "sign_in" and not b["submit"]), None)) and doors.creating(forms.read(self.page), forms.buttons(self.page)):
            self.go(b)

    def site_error(self) -> bool:
        """The site's bare error page instead of its form (SAP, after another company's sign-in in the same browser: Komatsu).
        Once: that site's cookies are dropped, and the job is opened again from its link. Never after anything was filled."""
        h = accounts.host(self.page.url)
        text = self.text().strip()
        if self.filled or len(text) > 400 or not SITE_ERROR.search(text) or "site-error" in self.login_tried:
            return False
        self.login_tried.add("site-error")
        self.show(f"{h} showed an error, so I'm opening the job again")
        try:
            self.ctx.clear_cookies(domain=re.compile(rf"^\.?{re.escape(h)}$"))
            self.page.goto(self.url, wait_until="domcontentloaded", timeout=45000)
        except Exception:                                         # the next look at the page decides
            pass
        self.arrive()
        return True

    def send_code(self) -> bool:
        """"Where would you like to receive a verification code?" (ADP, before its form): the owner's own email, once per site.
        The code itself is theirs to read and type (the Codes page)."""
        h, mail = accounts.host(self.page.url), str(facts.facts().get("email") or "")
        if not mail or f"{h}:code" in self.login_tried:
            return False
        try:
            for fr in self.page.frames:
                if not any(q.is_visible() for q in fr.get_by_text(WHERE_CODE).all()):
                    continue
                pick = [r for r in fr.get_by_role("radio", name=mail, exact=True).all() if r.is_visible()] or [t for t in fr.get_by_text(mail, exact=True).all() if t.is_visible()]
                send = [s for s in fr.get_by_role("button", name=SEND_CODE).all() if s.is_visible()]
                if len(pick) != 1 or len(send) != 1:
                    return False
                pick[0].click(timeout=3000)
                self.login_tried.add(f"{h}:code")
                self.show("Asking the site to email you a code")
                was = self.mark()
                send[0].click(timeout=3000)
                self.settle(was)
                return True
        except Exception:                                         # covered or redrawn: the owner's turn, as before
            pass
        return False

    def mail_check(self, fields: list[dict]) -> None:
        """The site mailed a link or code: only the owner reads their mail."""
        h = accounts.host(self.page.url)
        if any(k.startswith(f"{h}:") for k in self.login_tried) and doors.MAIL_CHECK.search(self.text()[:3000]) and not any(f["kind"] == "file" for f in fields) \
                and len([f for f in fields if f["required"]]) <= 1 and f"{h}:mail" not in self.login_tried:
            self.login_tried.add(f"{h}:mail")
            self.person(f"{h} sent you an email to sign in or verify your account. Open its link, or type its code here")

    # -- moving on
    def watching(self) -> bool:
        return time.time() - self.live.seen < 15

    def aim(self, frame: int, selector: str, say: str = "", click: bool = False) -> None:
        """While the owner watches: glide the drawn cursor there and let them see it arrive (~0.5 s)."""
        if not self.watching():
            return
        if forms.point(self.page, frame, selector, say, click):
            end = time.time() + (0.9 if click else 0.5)
            while time.time() < end:
                self.watch()

    def go(self, b: dict) -> None:
        was = self.mark()
        self.aim(b["frame"], f'[data-lulu-btn="{b["id"]}"]', f"Clicking {b['text'][:40]}", click=True)
        try:
            forms.press(self.page, b)
        except Exception as e:                                    # something lies over it (ADP, 2026-12-26): the page is looked at again,
            if type(e).__name__ != "TimeoutError":                # and one that keeps coming back is the owner's. Submit never comes through here
                raise
            self.show(f"{b['text'][:40]} can't be clicked yet", picture=False)
        self.settle(was)

    def find_way(self, fields: list[dict], here: str) -> dict | None:
        """What worked on this site before, else her model's reading of the page (lulu/ways.py).
        Each button is tried once per page, so a wrong guess can't loop."""
        tried = self.ways_tried.setdefault(here, set())
        btns = forms.buttons(self.page)
        w = ways.recall(self.page.url, btns, tried)
        w = w or ways.elsewhere(self.page.url, btns, tried)      # Spirit: what worked at other companies
        if not w:
            self.show("Spirit is working out how to go on")
            w = self.thinking(ways.guess, self.page.url, self.text(), btns, fields, tried)
        if w:
            tried.add(ways._n(w["text"]))
        return w

    def go_learning(self, w: dict) -> None:
        was, url = self.mark(), self.page.url
        self.wandered = True
        self.show(f"Going on: {w['text'][:40]} ({ {'remembered': 'learned on this site', 'elsewhere': 'Spirit saw it work at other companies'}.get(w['way'], 'worked out from the page') })", picture=False)
        self.go(w)
        if self.mark() != was and ways.host(self.page.url) == ways.host(url):   # moved on, still on the site: learned
            ways.learn(url, w["text"], "Lulu")

    def next_button(self, fields: list[dict]) -> dict | None:
        real = [f for f in fields if f["kind"] != "search"]
        here = self.page.url.split("#")[0]
        def leaves(b: dict) -> bool:                             # a link to another page; "#" is a button drawn as a link
            return b["link"] and bool(b["href"]) and not re.match(r"javascript:", b["href"], re.I) and not (b["href"].endswith("#") and b["href"].split("#")[0] == here)
        bs = [{**b, "does": b["does"] or (doors.meaning(b) if self.filled and not b.get("field") else ""), "known": bool(b["does"])} for b in forms.buttons(self.page)]     # learned wordings: only once in the form
        bs.sort(key=lambda b: b["does"] == "next" and not b["known"])                    # "Save and Continue" before one she only thinks goes on
        bs = [b for b in bs if b["does"] in ("next", "submit", "apply", "sign_in") and not b["disabled"]]
        for w, known in (("next", True), ("submit", True), ("next", False), ("submit", False)):      # a Submit in plain words beats a "Next" she only believes in
            hit = [b for b in bs if b["does"] == w and b["known"] == known and (not leaves(b) or w == "next" and not real)]
            if hit:
                return hit[-1] if w == "submit" else hit[0]
        hit = [b for b in bs if b["does"] == "apply"]
        if hit and len(real) >= 3:                                # a form whose send button just says "Apply"
            inside = [b for b in hit if b["submit"] and not b["link"]]
            if inside:
                return {**inside[-1], "does": "submit"}
            if not self.filled:
                return None
        if hit and real and self.filled and (last := [b for b in hit if not b["link"]]):      # a short last page after others were filled
            return {**last[-1], "does": "submit"}
        if hit:
            order = ("manual", "apply for", "apply now", "apply")
            menu = lambda b: bool(re.search(r"/(job-?)?search(-?(jobs|results))?/?(\?|$)|/(jobs|careers|openings)/?$", b["href"], re.I))      # a menu's "Apply Now" opens the job search, not this job (SPX)
            return sorted(hit, key=lambda b: (bool(b.get("opened")) or bool(re.search(r"\bhelp\b", b["text"], re.I)), menu(b), next((i for i, w in enumerate(order) if w in b["text"].lower()), 9)))[0]
        if not real and (b := next((b for b in bs if b["does"] == "sign_in" and re.search(r"e-?mail", b["text"], re.I)), None)):
            return b                                              # "Sign in with Google / LinkedIn / email": email opens the form
        return next((b for b in bs if b["does"] == "sign_in" and len(real) == 1), None)       # email first, password next

    def wake_submit(self) -> dict | None:
        """A grey last button: some sites light it up once the end of the page has been seen. Lac reads down to it."""
        grey = lambda: next((b for b in forms.buttons(self.page) if not b.get("field") and (doors.meaning(b) or ("submit" if doors.FINAL.search(b["text"]) else "")) in ("submit", "next") and b["disabled"]), None)
        b = grey()
        if not b:
            return None
        for _, fr in forms._frames(self.page):
            try:
                fr.evaluate("""async () => { for (const e of [document.scrollingElement, ...document.querySelectorAll('*')]) if (e && e.scrollHeight > e.clientHeight + 40 && /auto|scroll/.test(getComputedStyle(e).overflowY + (e === document.scrollingElement ? 'auto' : ''))) { e.scrollTop = 0; await new Promise(r => setTimeout(r, 120)); e.scrollTop = e.scrollHeight; } }""")
            except Exception:
                pass
        self.page.wait_for_timeout(500)
        return next((x for x in forms.buttons(self.page) if x["text"] == b["text"] and not x["disabled"]), None)

    def report(self) -> str:
        rows = [f"  {'✎' if why == 'you' else '✓'} {label}: {v[:300]}" for label, v, why in self.filled.values()]
        n, fixed, odd = len(self.lac["read"]), len(self.lac["fixed"]), self.go_over()
        lac = (f"Lac read {n} box{'es' if n != 1 else ''} back from the page" + (f" and put {fixed} right that the site had changed" if fixed else "") + "."
               + ("\n\nPlease look at:\n" + "\n".join(f"  ⚠ {x}" for x in odd) if odd else ""))
        consent = self.agreed + [label for label, _, why in self.filled.values() if why == "consent"]
        made = f"{self.tailored.report()}\n\n" if self.tailored else ""
        return (f"Where: {self.plan.company} - {self.plan.role}\nSite: {self.page.url}\n{lac}\n\n{made}" + "\n".join(rows)
                + ("\n\nYou agree to: " + "; ".join(consent) if consent else "")
                + ("\n\nLeft empty: " + "; ".join(dict.fromkeys(self.left)) if self.left else ""))

    def review(self, b: dict, captcha: bool) -> tuple[bool, str]:
        """May this go out without asking? The owner's rule (2026-12-25): the whole crew accepts, and 98-100% checks
        out against what the owner gave. Counted in code: a box is right when its answer comes from the owner
        and the page still shows it. Anything unclear, or not checked, is a no, and the owner is asked."""
        read, right, off, no = self.lac["read"], 0, [], {n: [] for n in (*crew.JOBS, "Lulu")}
        odd = self.go_over(every=True)
        for k, (value, why, was) in self.kept.items():
            label = facts.norm(k[1])[:70] or k[2] or "a box"
            now = "ticked" if k[3] in ("check", "checks") else (read.get(k) or ("", ""))[1]
            if not (why in OWNERS or all(n in why for n in crew.JOBS) and why.startswith("profile")):
                no["Cupsy"].append(f"'{label}' isn't from your details ({why})")
            elif was is None or was in ("", [], False) or not now or now != "ticked" and forms._bare(now) != forms._bare(str(was)) and not facts.same_answer(value, now):
                no["Haba" if k[3] in ("select", "combo", "radio", "choice", "check", "checks") else "Lac"].append(f"'{label}' couldn't be read back for sure")
            else:
                right += 1
        for k, (label, v, _) in read.items():                    # the site filled these itself, from the resume or an older draft
            if k not in self.kept:
                off.append(label[:70])
                if facts.key_of({"label": k[1], "name": k[2], "kind": k[3], "section": k[0], "options": []}) in facts.LEGAL | facts.OWNER_ONCE | facts.VARIES:
                    no["Cupsy"].append(f"'{label[:70]}' was filled in by the site, not from your details")
        files = [v for _, v, why in self.filled.values() if why == "your documents"]
        right += len(files)
        total = len(self.kept) + len(files) + len(off)
        now = forms.read(self.page)
        if self.left:
            no["Doomking"].append("left empty: " + "; ".join(dict.fromkeys(self.left))[:200])
        if any(f["required"] and not f["value"] and not f.get("unseen") for f in now) or forms.problems(self.page):
            no["Doomking"].append("the page still wants something")
        if not files:
            no["Cupsy"].append("no resume was uploaded")
        if b.get("guess"):
            no["Spirit"].append(f"nobody is sure what the button '{b['text'][:40]}' does")
        if getattr(self, "wandered", False) and facts.norm(self.plan.role).lower() not in " ".join(self.text().split()).lower():
            no["Spirit"].append("Lulu found her own way to this form, and it doesn't name the job")
        if captcha:
            no["Spirit"].append("the form has a CAPTCHA, which only you can do")
        if self.by_hand:
            no["Lulu"].append(f"you changed {', '.join(self.by_hand[:4]) } by hand, so have the last look")
        if self.letter_doubt and (self.cover and self.cover.name in files or any(why == "cover letter" for _, _, why in self.filled.values())):
            no["Mel"].append(self.letter_doubt)
        no["Lac"] += odd
        if self.unlooked:
            no["Lulu"].append("her own model was away, so nobody read the answers over")
        if not self.plan.should_apply or self.walls:
            no["Lulu"].append((self.walls or self.plan.concerns or ["this job may not be a match"])[0])
        pct = 100 * right / total if total else 0
        if pct < MIN_RIGHT and not any(no.values()):
            no["Lulu"].append(f"only {right} of {total} answers come from you; the site filled in: {', '.join(off[:4])}")
        why = [f"{n}: {x}" for n, xs in no.items() for x in dict.fromkeys(xs)]
        score = f"{right} of {total} answers checked against your details ({int(pct)}%)"      # rounded down: 97.9 is not 98
        return not why, f"All six agreed. {score}." if not why else f"{score}. Lulu asks you because:\n" + "\n".join(f"  - {x}" for x in why[:8])

    def keep_record(self, picture: str) -> None:
        """What went out without the owner looking: the answers and the page, on this machine, to read afterwards."""
        import base64
        d = SENT / f"{store.today()}_{re.sub(r'[^A-Za-z0-9]+', '_', f'{self.plan.company}_{self.plan.role}')[:60]}_{self.pid[:4]}"
        d.mkdir(parents=True, exist_ok=True)
        (d / "answers.txt").write_text(f"{self.alone}\n\n{self.report()}\n", encoding="utf-8")
        (d / "form.jpg").write_bytes(base64.b64decode(picture.split(",", 1)[1]))

    def receipts(self) -> set[str]:
        """The lines that thank for, or confirm, an application. Only one that wasn't there before Submit is a receipt:
        GrayMatter's empty form says "Thanks for your interest in applying to this role!" (2026-12-26)."""
        return {" ".join(x.split()) for x in self.text()[:20000].splitlines() if DONE.search(x)}

    def submit(self, b: dict) -> str | None:
        """Ask, then press. Returns the outcome, or None if the page wants something fixed."""
        p = self.plan
        had = self.captcha()
        if had and not ui.can_show_browser():
            self.person("the form has a CAPTCHA, which only you can do")
        if (left := getattr(self, "put_at", 0) + 7 - time.time()) > 0:      # the site may still be reading the resume
            self.page.wait_for_timeout(int(left * 1000))
        self.late_guesses(facts.facts(), [])
        self.recheck()
        may, found, picture = False, "", _screenshot(self.page)
        if auto_submit():
            self.show("The crew is checking every answer before it goes out", picture=False)
            may, found = self.review(b, bool(had))
            if may and self.recheck():                            # the page moved while they were reading: not what they agreed to
                may, found, picture = False, "Lulu asks you because the page changed an answer after the crew had checked it.", _screenshot(self.page)
        self.alone = found if may else ""
        if may:
            if ui.stopped():
                raise Stop("you stopped it. Nothing was submitted")
            self.keep_record(picture)                             # first the record, then the sending
        elif ui.is_alone():                                       # nobody to ask (daily_apply.py): left to the owner, not declined
            raise Stop("it's ready but needs your look. " + " ".join(found.split())[:400])
        else:
            self.show("Ready to submit: check it, then decide")
        thanked = self.receipts()
        yes = may or ui.confirm(f"Submit this application to {p.company}?", detail=(found + "\n\n" if found else "") + self.report(), yes="Submit application", no="Don't submit",
                          image=picture, browser=self.pid, tick=self.live.tick)
        if self.live.touched and not may:                         # they used the page while the card was up
            self.step_aside()
            if self.receipts() - thanked and not forms.read(self.page):
                return self.sent()                                # and sent it themselves
            if yes and (not any(x["text"] == b["text"] and not x["disabled"] for x in forms.buttons(self.page)) or any(f["required"] and not f["value"] for f in forms.read(self.page))):
                return None                                       # it isn't the page they said yes to
        if not yes:
            if ui.unanswered():
                raise Stop("it's filled and ready, and waits for your yes")
            track(p, self.url, f"Not submitted {store.today()} (declined in Lulu)")
            return f"Not submitted: {p.company} - {p.role} (you declined)."
        if had and ui.can_show_browser():                         # after the yes: a solved CAPTCHA expires in two minutes
            thanked = self.receipts()
            self.person("the form has a CAPTCHA, which only you can do. Solve it, leave the Submit button to Lulu")
            if self.receipts() - thanked and not forms.read(self.page):
                return self.sent()                                # the owner pressed Submit after all
            if any(f["required"] and not f["value"] for f in forms.read(self.page)):
                return None                                       # reloaded meanwhile: fill it again and ask again
            b = next((x for x in forms.buttons(self.page) if x["text"] == b["text"]), b)
        self.late_guesses(facts.facts(), [])
        if self.recheck():                                        # what goes out is what the owner said yes to
            self.page.wait_for_timeout(300)
            if self.recheck():
                raise Stop("the page keeps changing answers you approved, so Lac didn't press Submit")
        b = next((x for x in forms.buttons(self.page) if x["text"] == b["text"] and not x["disabled"]), b)
        thanked = self.receipts()
        before, sure = {self.name(f) for f in forms.read(self.page)}, False
        old = set(forms.problems(self.page))                      # said about the last try (a CAPTCHA not solved in time): no answer to this one
        self.show("Lac is pressing Submit", picture=False)
        self.aim(b["frame"], f'[data-lulu-btn="{b["id"]}"]', f"Clicking {b['text'][:40]}", click=True)
        forms.press(self.page, b)
        for n in range(60):                                       # up to 15 s for the site to answer
            self.page.wait_for_timeout(250)
            try:
                if self.receipts() - thanked and not any(f["required"] and not f["value"] for f in forms.read(self.page)):
                    doors.learned(b["text"], "submit")
                    return self.sent()
                if not sure and (yes := self.sure_box(b)):        # "Submit your application? Yes / No": the owner has said yes
                    sure = True
                    forms.press(self.page, yes)
                    continue
                if self.captcha() and not had:
                    had = True
                    self.person("the site asked for a CAPTCHA after Submit, which only you can do")
                if any(x not in old or n > 24 for x in forms.problems(self.page)) or b["text"] in [x["text"] for x in forms.buttons(self.page)] and any(f["required"] and not f["value"] for f in forms.read(self.page)):
                    return None
                now = forms.read(self.page)
                if n > 5 and now and not {self.name(f) for f in now} & before and any(x["does"] in ("next", "submit") for x in forms.buttons(self.page)):
                    doors.learned(b["text"], "next")              # it was one more page, not the end: go on, and ask again there
                    return None
            except Stop:
                raise
            except Exception:                                     # mid-navigation
                continue
        if self.alone:
            self.tell(f"{p.company}: Submit was pressed, but the site didn't confirm it. Please check your email or the site.")
        raise Stop("Submit was pressed but the site didn't confirm it. Check your email or the site before trying again")

    @staticmethod
    def tell(text: str) -> None:
        """A notification on the owner's phone; not getting one changes nothing about the application."""
        try:
            from . import vault
            vault.notify(text)
        except Exception:
            pass

    def sure_box(self, b: dict) -> dict | None:
        """The Yes in a pop-up that only asks "submit?" again. A pop-up with boxes to fill, or that asks to
        declare or accept something, is not a formality: that goes to the owner."""
        if not self.in_popup():
            return None
        forms.buttons(self.page)                                  # tags them
        text, ids, boxes = self.page.evaluate(f"""() => {{ const d = [...document.querySelectorAll('{self.DIALOG}')].filter(d => d.getClientRects().length).pop();
            return d ? [d.innerText.slice(0, 1500), [...d.querySelectorAll('[data-lulu-btn]')].map(e => e.getAttribute('data-lulu-btn')), d.querySelectorAll('input:not([type=hidden]),select,textarea').length] : ['', [], 0]; }}""")
        if boxes or re.search(r"\b(certif|declar|agree|consent|accept|terms|acknowledg|perjury|authori[sz]e)", text, re.I):
            self.person("the site asks one more thing before it sends the application. Read it, and press its button if it's right")
            return None
        if not re.search(r"\b(submit|send|sure|ready|finish|complete)\b", text, re.I):
            return None
        return next((x for x in forms.buttons(self.page) if x["id"] in ids and (x["does"] == "submit" or re.fullmatch(r"\s*(yes\b.{0,30}|ok|confirm|i'm sure)\s*", x["text"], re.I))), None)

    def sent(self) -> str:
        p = self.plan
        track(p, self.url, f"Submitted {store.today()}", f"Applied via Lulu; {f'resume made for this job ({self.tailored.after}% of its skills)' if self.tailored else 'usual resume'}; cover letter {self.cover.name if self.cover else 'none'}" + (f". Sent without asking: {self.alone}" if self.alone else ""))
        self.show(f"{p.company} confirmed your application", state="sent")
        if self.alone:
            ui.say(f"**Sent to {p.company} without asking you.** {self.alone}\n\n{self.report()}")
            self.tell(f"Applied to {p.company}: {p.role}. {self.alone}")
        return f"Submitted: {p.company} - {p.role}; the site confirmed it, logged in the tracker." + (" The crew sent it without asking you." if self.alone else "")

    def run(self) -> str:
        page = self.page
        page.goto(self.url, wait_until="domcontentloaded", timeout=45000)
        self.arrive()
        self.past_guard()
        self.posting = self.read_posting()
        if CLOSED.search(self.posting[:6000]) and not forms.read(page):
            return f"That posting is closed: {self.url}"
        self.show("Reading the posting…", url=self.url)
        self.plan = p = self.thinking(make_plan, self.posting, self.url, self.title)
        from . import jobs, tailor
        self.walls = tailor.knockouts(self.posting)
        flags, cap = jobs.checks({"role": p.role, "text": self.posting}, p.kind)
        self.walls += flags if cap < 5 else []
        p.cover_letter, self.letter_doubt = self.thinking(tailor.true_letter, p.cover_letter, _owner_text(), f"{self.posting} {p.role} {p.company}")
        if self.tailor:
            walls = self.walls
            p.concerns = [*walls, *p.concerns]      # first: these reject before anyone reads a resume
            if self.prepare:                                 # from a list: a sure no isn't worth the owner's time
                if walls or not p.should_apply:
                    return f"Skipped {p.company} - {p.role}: {[*walls, *p.concerns, 'not a good match'][0]}"
        self.show("Waiting for your go-ahead", company=p.company, role=p.role)
        concerns = "\n".join(f"- ⚠ {c}" for c in p.concerns)
        ui.say(f"**{p.role} @ {p.company}** ({p.kind})\n\n{p.fit_summary}" + (f"\n\n{concerns}" if concerns else "")
               + ("\n\n**Lulu recommends NOT applying** (see concerns)." if not p.should_apply else ""))
        if not self.prepare and not ui.confirm(f"Go ahead and prepare the application to {p.company}?", yes="Prepare it", no="Skip",
                          detail="Lulu fills the form and uploads your resume and cover letter. Some sites save each page as a draft. " + sending_rule()):
            return f"Skipped {p.company} - {p.role} before filling anything."
        if self.tailor:
            self.show("Making your resume for this job…", picture=False)
            short = self.company if self.company and p.company.lower().startswith(self.company.lower()) else p.company      # "Oceaneering", not "Oceaneering International"
            if (t := self.thinking(tailor.for_job, self.posting, short, p.role, self.url)):
                self.resume, self.tailored = t.pdf, t
                tailor.show(t)
            else:
                self.resume = tailor.called(self.resume, short)
        try:
            self.cover = _cover_letter_pdf(p.cover_letter, p)
        except Exception as e:
            ui.say(f"(No cover letter file: {type(e).__name__})")
        try:
            return self.walk()
        except Stop as e:
            track(p, self.url, f"Not submitted {store.today()} (needs you: {str(e).splitlines()[0][:200]})")
            return (f"Stopped before finishing: {e}\nYou can finish it at {self.page.url if self.page.url.startswith('http') else self.url}, "
                    "or tell Lulu to apply again.")

    def walk(self) -> str:
        """Page by page to the end; whenever the owner took the browser meanwhile, on from what it shows now."""
        self.walking = True
        try:
            while True:
                try:
                    return self.pages()
                except YourHands:
                    if ui.stopped():
                        raise Stop("you stopped it. Nothing was submitted")
        finally:
            self.walking = False

    def pages(self) -> str:
        seen: dict[str, int] = {}
        waited: set[str] = set()
        for n in range(MAX_PAGES):
            self.drawn()
            self.past_guard()
            if self.captcha() and not forms.read(self.page):
                self.person("the site shows a CAPTCHA, which only you can do")
            fields = forms.read(self.page)
            if any(PEOPLE_ONLY.search(f["label"]) and (not f.get("unseen") or self.login_page(fields)) for f in fields):   # not hers to fill, and not to be dodged either
                login = self.login_page(fields)
                what = ("sign in or create your account. Its sign-in form has a box marked 'for robots only', so it is meant to be "
                        "filled by a person and Lulu doesn't type into it. Sign in once here: this browser stays signed in, so her next "
                        "applications to this company skip it") if login else "fill in this page and go on"
                self.person(f"{accounts.host(self.page.url)} wants a person to do this step: {what}"
                            + (", and Lulu fills in the rest" if not self.nobody_can_help() or ui.can_show_browser() else ". Open the Lulu app and send her the link there: she shows you that page, you do the step, and she fills in the rest"))
                continue
            if not self.filled and self.privacy_notice():
                continue
            if not fields and self.site_error():
                continue
            if self.send_code():
                continue
            self.mail_check(fields)
            if (door := doors.gate(fields, forms.buttons(self.page), self.text())):      # Spirit's part
                self.account(fields, door)
                continue
            receipt = bool(DONE.search(self.text()[:4000])) and not fields and not any(x["does"] == "apply" for x in forms.buttons(self.page))      # "Thank you for your interest in SLAC" above an Apply button is the job
            if receipt and self.helped:
                return self.sent()                                # the owner pressed Submit while they had the browser
            if receipt:
                raise Stop("the site says an application was already received")
            here = self.page.url + "|" + "|".join(sorted(self.name(f) for f in fields))
            seen[here] = seen.get(here, 0) + 1
            if seen[here] > 6 or seen[here] > 3 and not self.phone_ways:
                stuck_on_answers = forms.problems(self.page) or any(f["required"] and not f["value"] for f in fields)
                if not stuck_on_answers and (w := self.find_way(fields, here)) and not (self.filled and doors.might_send(w)):   # answers missing isn't a way problem           # learned or worked out, before asking the owner
                    self.go_learning(w)
                    continue
                self.person("this page keeps coming back: " + ("; ".join(forms.problems(self.page))[:300] or "Lulu can't get past it"))
            b = self.next_button(fields)
            if fields and (not b or b["does"] != "apply"):
                self.show(f"Filling page {len(seen)}…", page=fields[0]["section"] or "")
                self.fill_page()
                b = self.next_button(forms.read(self.page))
            b = b or self.wake_submit() or (doors.likely_last(forms.buttons(self.page)) if self.filled else None)      # Lac's part
            if b and not b["does"]:
                b = {**b, "does": doors.meaning(b) or "submit", "guess": True}
            if not b and here not in waited:                     # still drawing? give it time once per page
                waited.add(here)                                 # (Workday keeps one address for every page)
                self.arrive(12)
                continue
            if not b and (w := self.find_way(fields, here)):    # no rule fits this site's wording: learn it
                if not self.filled or not doors.might_send(w):
                    self.go_learning(w)
                    continue
                b = {**w, "does": "submit", "guess": True}                      # it may be the last button: the owner is asked first
            if not b:
                self.person("Lulu couldn't find the application form or the button to go on")
                continue
            if b["does"] == "submit":
                if (out := self.submit(b)):
                    return out
                continue                                         # the site pointed out problems: fix, ask again
            self.show(f"Going on: {b['text'][:40]}", picture=False)
            self.go(b)
        raise Stop("the form has more pages than Lulu expected")


def track(p: Plan, url: str, status: str, notes: str = "") -> None:
    store.tracker_add({"Type": p.kind, "Company": p.company, "Role": p.role, "Status": status, "Link": url, **({"Notes": notes} if notes else {})})


def _screenshot(page) -> str:
    """The page as a data: URL for the approval card (whole page if it isn't huge)."""
    import base64
    shot = page.screenshot(full_page=True, type="jpeg", quality=60)
    if len(shot) > 700_000:
        shot = page.screenshot(type="jpeg", quality=60)
    return "data:image/jpeg;base64," + base64.b64encode(shot).decode()


def has_screen() -> bool:
    import os
    return os.name == "nt" or bool(os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY"))


def run(url: str, answers: str = "", resume: str = "", prepare: bool = False, title: str = "", company: str = "") -> str:
    """Returns the outcome for the chat. answers: anything the owner already said about this form.
    resume: a resume attached in the chat (a name in resume.ATTACHED), used if it may be sent.
    prepare: the owner already said yes to preparing this one (a list, lulu/leads.py). Submitting still asks."""
    if not re.match(r"https?://", url or ""):
        return "Stopped: that isn't a web address."
    if not _ONE.acquire(blocking=False):
        return "Stopped: another chat is already filling an application. Finish or stop that one first, then ask again."
    try:
        return _run(url, answers, resume, prepare, title, company)
    finally:
        _ONE.release()


def applied_on(url: str) -> str:
    """The day the tracker says this very posting was applied to, or ""."""
    from . import leads
    k = leads._same(url)
    return next((d for r in store.tracker_rows() if r.get("Link") and leads._same(posting_url(r["Link"])) == k and (d := store.tracker_dates(r)["Sent"])), "")


def posting_url(url: str) -> str:
    """Workday: the job itself, not a page inside its application (that one is only a sign-in form)."""
    url = re.sub(r"(jobs\.(?:eu\.)?lever\.co/[^/?]+/[\w-]+)/apply/?(?=\?|$)", r"\1", url, flags=re.I)      # the form alone doesn't say what the job is, or whether they sponsor
    url = re.sub(r"(jobs\.ashbyhq\.com/[^/?]+/[\w-]+)/application/?(?=\?|$)", r"\1", url, flags=re.I)
    url = re.sub(r"(apply\.workable\.com/[^/?]+/j/\w+)/apply/?(?=\?|$)", r"\1/", url, flags=re.I)              # its form asks "Pursuing a PhD?": read as a requirement (2026-12-26)
    return re.sub(r"(myworkdayjobs\.com/.+?)/apply(?:/\w+)?/?(?=\?|$)", r"\1", url, flags=re.I)


def _run(url: str, answers: str, attached: str, prepare: bool = False, title: str = "", company: str = "") -> str:
    from playwright.sync_api import sync_playwright
    from . import resume
    url = posting_url(url)
    if prepare and (day := applied_on(url)):                     # from a list: nobody chose this one by hand
        return f"Skipped {company or 'this job'} - {title or url}: you already applied to it on {day}"
    headless = not has_screen()
    try:
        own = resume.attached(attached)
        pdf = own or resume.for_applications()
    except Exception as e:
        return f"Stopped before opening the form: your resume file couldn't be prepared ({e}). Nothing was filled or sent."
    import os
    from . import freebrowser
    freebrowser.close()                                           # the globe's browser shares the profile
    with display.screen() if headless else nullcontext() as shown, sync_playwright() as p:
        def browser(hidden: bool):
            return p.chromium.launch_persistent_context(
                str(BROWSER_PROFILE), channel=PLAYWRIGHT_CHANNEL if has_screen() else None, headless=hidden,
                viewport={"width": 1280, "height": 900} if hidden or shown else None,
                device_scale_factor=1.5 if hidden or shown else None,       # sharp text in the app's live view
                **({"env": {**os.environ, "DISPLAY": shown}} if shown else {}))
        headless = headless and not shown
        try:
            ctx = browser(headless)
        except Exception:
            if not shown:
                raise
            headless, ctx = True, browser(True)                   # no window on the server's own screen: hidden, as before
        a = Application(ctx, url, headless, answers)
        a.resume, a.tailor = pdf, not own
        a.prepare, a.title, a.company = prepare, title, company
        out = ""
        try:
            a.live.__enter__()
            out = a.run()
            return out
        except Stop as e:                                         # stopped before the form was reached
            out = f"Stopped before finishing: {e}"
            return out
        finally:
            state = "sent" if out.startswith("Submitted") else "stopped"
            a.live.__exit__()
            ui.preview({"id": a.pid, "state": state, **({} if state == "sent" else {"status": "Not submitted"})})
            ctx.close()
# Cups_Y1106
