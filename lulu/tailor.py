"""A resume for one job: the owner's own resume, put in the order and words that posting uses.

Company hiring systems (Workday, Greenhouse, iCIMS, ...) read the file into text, and recruiters search or
rank by the posting's words. Nobody outside a company sees its filter, so the posting itself is the guide. So:
  1. read the posting: which skills it asks for, and how much (title > required > preferred);
  2. compare with what is true: on the resume, shown by it (PyTorch shows deep learning), in the profile,
     in finished coursework, or confirmed by the owner (`lulu resume skills`);
  3. write: a two-line summary, asked-for skills first and in the posting's spelling, the most relevant projects on top;
  4. read the PDF back the way a hiring system does (check()).
Nothing is ever made up, in code (_honest): a skill the owner doesn't have is reported to them, not added; no
bullet, date or number changes; no hidden or white text. Protected work is left out before any of this starts.
Some rejections have nothing to do with the resume (no visa sponsorship, years, degree): knockouts() says so first.
"""
from __future__ import annotations

import hashlib
import html as H
import re
import shutil
from dataclasses import dataclass, field
from pathlib import Path

from pypdf import PdfReader

from . import confidential, printing, resume, store
from .config import RESUME_DIR
from .skillwords import SKILLS, Skill

OUT = RESUME_DIR / "tailored"
MAX_ADDED, MIN_PROJECTS, KEEP = 8, 3, 300

_REQUIRED = re.compile(r"\b(requirements?|(?:basic|minimum|required|key)? ?qualifications?|must.haves?|what (?:you(?:'ll| will)?|we) (?:need|bring|have|look)|who you are|you have|skills)\b", re.I)
_PREFERRED = re.compile(r"\b(preferred|nice.to.haves?|bonus|desired|a plus|pluses|stand out|extra credit)\b", re.I)
_DUTIES = re.compile(r"\b(responsibilit\w+|what you(?:'ll| will) (?:do|be doing|work on)|the role|about the (?:role|job|position)|duties|day.to.day|job description|overview)\b", re.I)
_NOISE = re.compile(r"\b(benefits|perks|equal (?:employment )?opportunity|eeo|about (?:us|the company)|who we are|compensation|pay (?:range|transparency)|privacy|similar jobs|voluntary self|accommodations?)\b", re.I)


# ---------------------------------------------------------------- the posting
def wanted(posting: str, role: str = "") -> dict[str, tuple[Skill, int, str]]:
    """What the posting asks for: skill name -> (skill, weight, the posting's own spelling)."""
    weight: dict[str, int] = {}
    words: dict[str, list[str]] = {}
    mode = 1
    for line in [None, *posting.splitlines()]:
        text = role if line is None else line.strip()
        if line is not None and len(text) < 70 and not text.endswith((".", ",", ";")):       # a heading
            for rx, m in ((_NOISE, 0), (_PREFERRED, 1), (_REQUIRED, 3), (_DUTIES, 2)):
                if rx.search(text):
                    mode = m
                    break
        w = 4 if line is None else min(mode, 1) if _PREFERRED.search(text) else mode
        if not w:
            continue
        for s in SKILLS:
            if (hits := s.found(text)):
                weight[s.name] = max(weight.get(s.name, 0), w)
                words.setdefault(s.name, []).extend(hits)
    by_name = {s.name: s for s in SKILLS}
    return {n: (by_name[n], w, max(words[n], key=words[n].count)) for n, w in sorted(weight.items(), key=lambda x: -x[1])}


def knockouts(posting: str, profile: dict | None = None) -> list[str]:
    """Things that get this owner rejected whatever the resume says. Only what the posting states."""
    p = profile or store.profile()
    wa, degree = p.get("work_authorization") or {}, str(((p.get("education") or [{}])[0]).get("degree", ""))
    out = []
    asked = re.sub(r"\bif you (?:do not|don't|do)\b[^.\n]{0,80}\bsponsor\w*|\bopt[- ](?:out|in)\b", " ", posting, flags=re.I)      # a form's hint, and cookie notices
    if str(wa.get("requires_sponsorship_now_or_future", "")).strip().lower()[:1] in ("y", "t") and re.search(
            r"(?:not|unable to|cannot|can't|won't|no)\b[^.\n]{0,60}\b(?:sponsor\w*)|without\b[^.\n]{0,50}\bsponsorship|sponsorship\b[^.\n]{0,30}\b(?:not|unavailable)\b|\bno (?:h-?1b|visas?)\b|\bnot\b[^.\n]{0,40}\b(?:opt|cpt|h-?1b)\b", asked, re.I):
        out.append("The posting says they don't sponsor visas, and you answer that you'll need it: most companies reject on that answer alone")
    years = [int(a) for a in re.findall(r"\b(\d{1,2})\s*(?:\+|(?:-|–|to)\s*\d{1,2})?\s*\+?\s*years?\b[^.\n]{0,60}\bexperience", posting, re.I) if int(a) <= 20]      # "a group with 90 years' experience" is the company
    if years and min(years) >= 3:
        out.append(f"The posting asks for {min(years)}+ years of experience")
    must = re.sub(r"\b(?:preferred|desired|nice to have|bonus)\b(?: \w+)?\s*:?[ \t]*\n[\s\S]{0,2500}", " ", posting, flags=re.I)      # what they'd like is not what they demand
    titled = re.search(r"^[^\n]{8,120}\(ph\.?d\.?\)[ \t]*$", posting, re.I | re.M)      # "Research Scientist Intern, Robotics (PhD)" as the page's own title
    if (re.search(r"\b(?:currently (?:has|have),? or (?:is|are) in the process of obtaining|currently (?:pursuing|enrolled in)|pursuing|must (?:have|hold)|requires?) an? (?:ph\.?\s?d|doctorate)\b(?!\.?\s*(?:or\b|/|,|and\b|\(preferred))", must, re.I) or titled) and not re.search(r"ph\.?d", degree, re.I):
        out.append("The posting asks for a PhD or PhD students only")
    return out


# ---------------------------------------------------------------- what is true
def _bank() -> dict:
    return store.load("skills") or {"yes": [], "no": []}


def confirm(have: list[str] | None = None, not_have: list[str] | None = None) -> str:
    """The owner said they have (or don't have) these skills. Only their own word gets in here."""
    b = _bank()
    for add, key, other in ((have or [], "yes", "no"), (not_have or [], "no", "yes")):
        for s in (x.strip() for x in add):
            if s and len(s) < 60 and not confidential.is_confidential(s):
                b[other] = [x for x in b[other] if x.lower() != s.lower()]
                b[key] = sorted({*b[key], s}, key=str.lower)
    store.save("skills", b)
    return "Skills you confirmed: " + (", ".join(b["yes"]) or "none") + "\nSkills you said you don't have: " + (", ".join(b["no"]) or "none")


def _elsewhere() -> str:
    """True things that aren't on the resume: profile skills, finished courses, the owner's own word."""
    items = [str(x) for x in store.profile().get("skills") or []] + store.more_skills() + list(_bank()["yes"])
    for sem in (store.load("grades") or {}).get("semesters") or []:
        items += [str(c.get("title", "")) for c in sem.get("courses") or [] if str(c.get("grade", ""))[:1].upper() in ("A", "B", "P")]
    return "\n".join(x for x in items if not confidential.is_confidential(x))


@dataclass
class Match:
    on: list[str] = field(default_factory=list)            # on the resume already
    can: list[str] = field(default_factory=list)           # true, but not written there
    missing: list[str] = field(default_factory=list)       # not known to be true: never written


def compare(want: dict, text: str, more: str) -> Match:
    m, no = Match(), " , ".join(_bank()["no"])
    for name, (s, _, _) in want.items():
        if s.found(text):
            m.on.append(name)
        elif s.found(no):
            m.missing.append(name)
        elif s.found(more) or any(rx.search(text) or rx.search(more) for rx in s.shown):
            m.can.append(name)
        else:
            m.missing.append(name)
    return m


def score(want: dict, have) -> int:
    total = sum(w for _, w, _ in want.values())
    return round(100 * sum(want[n][1] for n in have) / total) if total else 0


# ---------------------------------------------------------------- writing
def _plain(s: str) -> str:
    s = re.sub(r"<style.*?</style>|<head.*?</head>", "", s, flags=re.S)
    return H.unescape(re.sub(r"<[^>]+>", " ", re.sub(r"</?(?:b|i|a|em|strong)\b[^>]*>", "", s)))


def _same_word(a: str, b: str) -> bool:
    return re.sub(r"[\W_]", "", a).lower() == re.sub(r"[\W_]", "", b).lower()


def _covers(ours: str, theirs: str) -> bool:
    """Kalman filtering / Kalman filter: a reader and a search both take one for the other."""
    a, b = (re.sub(r"[\W_]", "", x).lower().removesuffix("s") for x in (ours, theirs))
    return a.startswith(b) or b.startswith(a) and len(b) - len(a) <= 3


def _split(items: str) -> list[str]:
    """"a, b (c, d); e" -> [a, b (c, d), e]"""
    out, depth, cur = [], 0, ""
    for ch in items:
        depth += (ch == "(") - (ch == ")")
        if ch in ",;" and depth == 0:
            out.append(cur.strip())
            cur = ""
        else:
            cur += ch
    return [x for x in [*out, cur.strip()] if x]


def _respell(src: str, want: dict) -> str:
    """ROS2 -> ROS 2 where the posting writes it so (only spacing and hyphens; never inside a tag)."""
    for s, _, theirs in want.values():
        for ours in {w for w in s.found(_plain(src)) if w.lower() != theirs.lower() and _same_word(w, theirs)}:
            if ours.lower() == ours and len(ours) > 6:
                continue                                     # "path-planning": an adjective may need its hyphen
            src = re.sub(rf"(>[^<]*)", lambda m: re.sub(rf"(?<![\w.+/#]){re.escape(ours)}(?![\w+#])", theirs, m.group(1)), src)
    return src


def _skills(src: str, want: dict, add: list[str]) -> str:
    """Asked-for skills first within each line, the most asked-for line on top, true missing words added."""
    m = re.search(r'(<div class="skills">\s*)(.*?)(\s*</div>)', src, re.S)
    if not m:
        return src
    lines = []
    for p in re.findall(r"<p>.*?</p>", m.group(2), re.S):
        k = re.match(r"<p><b>(.*?):</b>\s*(.*?)((?:\s*(?:&middot;|·)\s*<b>.*)?)</p>$", p, re.S)
        if not k or "<" in k.group(2):
            lines.append([p, None, "", ""])
            continue
        lines.append([H.unescape(k.group(1)), _split(H.unescape(k.group(2))), k.group(3), ""])
    def of(group: str):
        key = group.split(" ")[0].lower()
        return next((x for x in lines if x[1] is not None and x[0].lower().startswith(key)), None) or next((x for x in lines if x[1] is not None), None)
    for name in add:
        s, _, theirs = want[name]
        if (line := of(s.group)):
            line[1].append(theirs if theirs[:1].isupper() or " " in theirs or theirs.islower() else s.name)
    def asked(item: str) -> int:
        return max((w for s, w, _ in want.values() if s.found(item)), default=0)
    out = []
    for name, items, tail, _ in lines:
        if items is None:
            out.append((0, name))
            continue
        items = sorted(items, key=lambda x: not asked(x))     # stable: the owner's order otherwise
        out.append((99 if name.lower().startswith("lang") else sum(map(asked, items)),
                    f"<p><b>{H.escape(name, quote=False)}:</b> {H.escape(', '.join(items), quote=False)}{tail}</p>"))
    out.sort(key=lambda x: -x[0])
    return src[:m.start(2)] + "\n".join(x for _, x in out) + src[m.end(2):]


_PROJ = re.compile(r'<div class="proj">.*?</div>\s*', re.S)


def _projects(src: str, want: dict, keep: int = 99) -> tuple[str, list[str], int]:
    """The most relevant projects first; only `keep` of them. Returns also the names of those left out."""
    blocks = list(_PROJ.finditer(src))
    if len(blocks) < 2 or any(a.end() != b.start() for a, b in zip(blocks, blocks[1:])):
        return src, [], len(blocks)
    ranked = sorted((b.group(0) for b in blocks), key=lambda x: -sum(w for s, w, _ in want.values() if s.found(_plain(x))))
    name = lambda x: " ".join(_plain((re.search(r"<b>(.*?)</b>", x, re.S) or [x, x])[1]).split())
    return src[:blocks[0].start()] + "".join(ranked[:keep]) + src[blocks[-1].end():], [name(x) for x in ranked[keep:]], len(blocks)


def _title(role: str) -> str:
    t = re.sub(r"\s*[\(\[][^)\]]*[\)\]]|\s*[-–|,]\s*(?:req|job|id|r)?[ #:-]*\d[\w-]*\s*$|[<>{}]", "", role or "")
    return " ".join(t.split())[:80].strip(" -–|,")


def _summary(role: str, want: dict, on: list[str], text: str) -> str:
    ed = (store.profile().get("education") or [{}])[0]
    degree = re.sub(r"\s*\(.*?\)", "", str(ed.get("degree", ""))).strip()
    school = re.sub(r"\s*\(.*?\)", "", str(ed.get("school", ""))).strip()
    end = str(ed.get("end", ""))
    title = _title(role)
    if not degree or not school or not title:
        return ""
    when = re.sub(r"\s*\(.*?\)", "", end).strip()
    top: list[str] = []
    for n in on:                                            # no two that share a word: "Kalman filter and extended Kalman filter"
        big = lambda x: {w for w in re.findall(r"[a-z]{4,}", x.lower())}
        if n not in ("sensors", "GitHub", "Git", "simulation", "perception") and not any(big(want[n][2]) & big(t) for t in top):
            top.append(next((w for w in want[n][0].found(text) if _covers(w, want[n][2]) and not _same_word(w, want[n][2])), want[n][2]))
    top = top[:5]
    student = f"{degree} student at {school}" + (f" (graduating {when})" if when else "") if "expected" in end.lower() else f"{degree}, {school}"
    line = f"{student}, applying for {title}." + (f" Hands-on with {', '.join(top[:-1])} and {top[-1]}." if len(top) > 2 else "")
    return f'<h2>Summary</h2>\n<p class="summary">{H.escape(line, quote=False)}</p>\n\n'


def _honest(base: str, new: str, true: str, want: dict, role: str) -> None:
    """The promise, checked in code on the finished text: no skill, number or link the owner's own facts don't have."""
    for s in SKILLS:
        if s.found(new) and not s.found(base) and not s.found(role):
            if not (s.found(true) or any(rx.search(base) or rx.search(true) for rx in s.shown)):
                raise ValueError(f"the tailored resume would claim {s.name}")
    extra = set(re.findall(r"\d[\d.,]*", new)) - set(re.findall(r"\d[\d.,]*", base + " " + true + " " + role + " " + " ".join(t for _, _, t in want.values())
                                                               + " " + " ".join(str(e.get("end", "")) for e in store.profile().get("education") or [])))
    extra = {x for x in extra if x.strip(".,") not in {y.strip(".,") for y in re.findall(r"\d[\d.,]*", base + " " + role + " " + str(store.profile().get("education")))}
             and not re.search(rf"ROS {x}|MoveIt {x}", new)}
    if extra:
        raise ValueError("the tailored resume has a number that isn't yours")
    confidential.assert_clean(new, "The tailored resume")


def true_letter(text: str, owner: str, job: str) -> tuple[str, str]:
    """A cover letter without the sentences that name a skill or number the owner's own facts don't have.
    Returns it, and why it still can't go out unread ("" when it can). job: the posting and the role."""
    nums = set(re.findall(r"\d+(?:\.\d+)?", owner + " " + job + " " + store.today()))
    def untrue(s: str) -> bool:
        return any(n not in nums for n in re.findall(r"\d+(?:\.\d+)?", s)) or any(
            k.found(s) and not k.found(owner) and not any(rx.search(owner) for rx in k.shown) for k in SKILLS)
    out = "\n\n".join(p for p in ("\n".join(" ".join(s for s in re.split(r"(?<=[.!?])\s+", ln) if not untrue(s)) for ln in para.split("\n")).strip()
                                  for para in text.split("\n\n")) if p)
    if len(out.split()) < 60 <= len(text.split()):            # too little left to be a letter
        return text, "the cover letter says things your profile and resume don't"
    if re.search(r"\[[^\]]{2,40}\]|\{\{|\blorem ipsum\b", out):
        return out, "the cover letter has unfinished text"
    return out, ""


# ---------------------------------------------------------------- reading it back
def pdf_text(p: Path) -> tuple[str, int]:
    r = PdfReader(p)
    return "\n".join((x.extract_text() or "") for x in r.pages), len(r.pages)


def check(p: Path, words: list[str] = ()) -> list[str]:
    """What a hiring system could trip over in this PDF; empty when it reads cleanly."""
    text, pages = pdf_text(p)
    flat, bad = " ".join(text.split()), []
    if len(flat) < 300:
        return ["its text can't be read (a scan or picture)"]
    if pages > 1:
        bad.append(f"it is {pages} pages")
    me = store.profile().get("personal") or {}
    if (name := str(me.get("full_name") or me.get("name") or "")) and name.lower() not in flat[:200].lower():
        bad.append("your name isn't the first thing in it")
    if not re.search(r"[\w.+-]+@[\w-]+\.\w+", flat):
        bad.append("no email address can be read")
    if not re.search(r"\(?\d{3}\)?[ .-]?\d{3}[ .-]?\d{4}", flat):
        bad.append("no phone number can be read")
    for h in ("Education", "Skills", "Experience"):
        if not re.search(rf"^\W*(?:technical |work |professional )?{h}\b", text, re.I | re.M):
            bad.append(f"no “{h}” heading")
    squeezed = re.sub(r"\s", "", flat).lower()
    if (lost := [w for w in words if re.sub(r"\s", "", w).lower() not in squeezed]):
        bad.append("words lost in the PDF: " + ", ".join(lost[:6]))
    if re.search(r"[\ufb00-\ufb06\ufffd]", text):
        bad.append("some letters don't read as letters")
    return bad


# ---------------------------------------------------------------- the whole job
@dataclass
class Tailored:
    pdf: Path
    before: int
    after: int
    on: list[str]
    added: list[str]
    missing: list[str]
    dropped: list[str]
    problems: list[str]
    id: str = ""

    def report(self) -> str:
        rows = [f"Resume for this job: covers {self.after}% of the skills the posting names (your usual one: {self.before}%)"]
        if self.added:
            rows.append("Added, because they're true: " + ", ".join(self.added))
        if self.dropped:
            rows.append("Left out to stay on one page: " + ", ".join(self.dropped))
        if self.missing:
            rows.append("They ask for these and I don't know that you have them, so they're not on it: " + ", ".join(self.missing[:8]))
        rows.append("Read back like a hiring system: " + ("; ".join(self.problems) if self.problems else "everything reads correctly"))
        return "\n".join(rows)


def file_name(company: str) -> str:
    """What the company sees the resume called: Firstname_Company.pdf (owner, 2026-12-26). No spaces, no "Inc."."""
    from . import persona
    who = re.sub(r"\W+", "", (persona.owner().get("name") or "").split(" ")[0]) or "Resume"
    co = re.sub(r"[,\s]+(inc|llc|ltd|corp|corporation|co|gmbh|plc|l\.?p)\.?\s*$", "", (company or "").strip(), flags=re.I)
    co = "".join(w[:1].upper() + w[1:] for w in re.findall(r"\w+", co.replace("'", "").replace("’", "")))[:60]
    return f"{who}_{co or 'Company'}.pdf"


def called(pdf: Path, company: str) -> Path:
    """The usual resume, for when none could be made for this job: the same file under this company's name."""
    out = OUT / "usual" / file_name(company)
    out.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(pdf, out)
    return out


def make(posting: str, company: str, role: str, url: str = "") -> Tailored | None:
    """The resume for this posting, or None when there's nothing to go on (the usual one is used then)."""
    want = wanted(posting, role)
    if len(want) < 3:
        return None
    base = resume.redacted_html()
    if (g := resume.gpa_edit(base)):                         # the transcript is newer than the resume
        base = base.replace(g.find, g.replace)
    confidential.assert_clean(base, "The resume")
    text, true = _plain(base), _elsewhere()
    m = compare(want, text, true)
    spell = lambda names: [want[n][2] for n in names]
    # true words to add, the most asked for first; also the posting's word where the resume only has a synonym
    add = [n for n in want if n in m.can or n in m.on and not any(_covers(w, want[n][2]) for w in want[n][0].found(text))][:MAX_ADDED]
    slug = lambda s, n: re.sub(r"\W+", "_", s).strip("_")[:n] or "job"
    out = OUT / f"{slug(company, 30)}_{slug(role, 50)}" / file_name(company)
    out.parent.mkdir(parents=True, exist_ok=True)
    n_proj = len(_PROJ.findall(base))
    tries = [(True, k, add) for k in range(n_proj, min(MIN_PROJECTS, n_proj) - 1, -1)] + [(False, min(MIN_PROJECTS, n_proj), add[:3])]
    for with_summary, keep, adding in tries:
        src = _skills(_respell(base, want), want, adding)
        src, dropped, _ = _projects(src, want, keep)
        if with_summary and (s := _summary(role, want, m.on, text)) and (at := src.find("<h2>")) != -1:
            src = src[:at] + s + src[at:]
        _honest(text, _plain(src), true, want, role)
        printing.pdf(src, out)
        if pdf_text(out)[1] == 1:
            break
    else:
        return None
    if (no := resume.why_not(out)):
        out.unlink()
        raise confidential.ConfidentialLeak(f"The tailored resume wasn't used: {no}")
    final = pdf_text(out)[0]
    if (title := _title(role)):                              # "applying for Reinforcement Learning Engineer" isn't a skill
        final = re.sub(r"\s+".join(map(re.escape, title.split())), " ", final, count=1)
    now = compare(want, final, "").on
    t = Tailored(out, score(want, m.on), score(want, now), spell(m.on), [w for n, w in zip(adding, spell(adding)) if n in m.can],
                 spell(m.missing), dropped, check(out, spell(adding)), "tailored-" + hashlib.sha256(str(out).encode()).hexdigest()[:16])
    _keep({"id": t.id, "url": url, "company": company, "role": role, "date": store.today(), "before": t.before, "after": t.after, "missing": t.missing[:12]})
    return t


def _keep(row: dict) -> None:
    rows = [r for r in store.load("tailored") or [] if r.get("id") != row["id"]]
    store.save("tailored", [*rows, row][-KEEP:])


def file(doc_id: str) -> tuple[dict, Path] | None:
    """For the app: a tailored resume by its id. Only ever a file in OUT."""
    for p in OUT.glob("*/*.pdf"):
        if "tailored-" + hashlib.sha256(str(p).encode()).hexdigest()[:16] == doc_id:
            return card(doc_id, p), p
    return None


def card(doc_id: str, p: Path) -> dict:
    return {"id": doc_id, "title": f"Resume for {p.parent.name.replace('_', ' ')}", "name": p.name, "mime": "application/pdf", "size": p.stat().st_size}


def show(t: Tailored) -> None:
    from . import ui
    ui.document(card(t.id, t.pdf), t.pdf)


def for_job(posting: str, company: str, role: str, url: str = "") -> Tailored | None:
    """For an application: never a reason to stop. If anything is off, the usual resume goes."""
    try:
        return make(posting, company, role, url)
    except Exception as e:
        from . import ui
        ui.say(f"(Using your usual resume: the one for this job couldn't be made. {type(e).__name__}: {str(e)[:120]})")
        return None


# ---------------------------------------------------------------- from the chat or the terminal
def read_posting(url: str) -> str:
    """The posting's text, opened in a hidden browser of its own: no logins, nothing filled."""
    from playwright.sync_api import sync_playwright
    from .config import PLAYWRIGHT_CHANNEL
    with sync_playwright() as p:
        b = p.chromium.launch(channel=PLAYWRIGHT_CHANNEL, headless=True)
        try:
            page = b.new_page()
            page.goto(url, wait_until="domcontentloaded", timeout=45000)
            text = ""
            for _ in range(20):                       # job sites draw the posting after the page loads
                page.wait_for_timeout(500)
                now = page.inner_text("body")[:20000]
                if len(now) > 800 and now == text:
                    break
                text = now
            return text
        finally:
            b.close()


def tailor(posting: str, company: str = "", role: str = "") -> str:
    """posting: a link or the posting's text. Makes the resume and hands it over; sends nothing."""
    from . import llm
    from pydantic import BaseModel
    url, text = "", posting.strip()
    if re.fullmatch(r"https?://\S+", text):
        url = text
        text = read_posting(url)
    if len(text) < 200:
        return "I couldn't read that posting (some sites only show it after a security check). Paste its text here instead."
    if not company or not role:
        class Job(BaseModel):
            company: str
            role: str
        try:
            j = llm.ask_json("apply", f"Which company and job title is this posting for? Use its exact words.\n<posting>\n{text[:5000]}\n</posting>", Job, max_tokens=300)
            company, role = company or j.company, role or j.role
        except Exception:
            role = role or text.splitlines()[0][:80]
        if role.lower() not in " ".join(text.split()).lower():
            role = text.splitlines()[0][:80]
    t = make(text, company or "Company", role, url)
    if not t:
        return "That posting names too few skills to tailor to, so your usual resume is the right one for it."
    show(t)
    stop = knockouts(text)
    return (("Before you spend time on this one:\n" + "\n".join(f"- {x}" for x in stop) + "\n\n") if stop else "") + t.report() \
        + ('\n\nIf you do have any of those, tell me "I know ..." and I\'ll use it from now on.' if t.missing else "")
# Cups_Y1106
