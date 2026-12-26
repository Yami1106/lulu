"""Keep an email about what it was asked to be about.

The small writing model describes the owner well, then forgets why it was writing: an email "about
PhD openings, mention my profile in brief" came back as a profile and nothing else, addressed to
someone copied from an old email. So the purpose is worked out here, in code, and used twice:
  - plan():    the writer's instructions: the purpose, the order to write in, the owner's real facts;
  - missing(): what a finished draft still lacks (purpose up front, the request, a sign-off, names or
               numbers that came from nowhere). The writer gets one more try with that list, then
  - patch():   adds the missing sentence itself, so a draft never goes out without its purpose.
No model is involved in any of these decisions.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

_END = (r"(?=\s*(?:[.;!?\n]|,|\bhowever\b|\bbut\b|\balso\b|\bplease\b|\bin a (?:\w+ )?(?:tone|way)\b|"
        r"\b(?:and|while|with)\s+(?:also\s+)?(?:mention\w*|includ\w+|add\w*|introduc\w+|describ\w+|tell\w*|mak\w+|keep\w*|"
        r"explain\w*|say\w*|a brief|my (?:profile|background|experience)|the (?:e-?mail|mail)|it (?:must|should|has))|$))")
_TOPIC = [re.compile(p + r"\s+(.{3,160}?)" + _END, re.I | re.S) for p in (
    r"\b(?:regarding|concerning|in regards? (?:to|with)|with regards? to|about|enquiring about|inquiring about)",
    r"\b(?:ask(?:ing)?|request(?:ing)?)(?: (?:him|her|them|for|about|if|whether|to))*",
    r"\b(?:telling|informing|letting) \w+(?: know)?(?: that)?", r"\b(?:for|on)")]
_INQUIRY = re.compile(r"\b(openings?|positions?|opportunit\w+|vacanc\w+|ask\w*|enquir\w+|inquir\w+|request\w*|whether|"
                      r"extension|permission|admissions?|availab\w+|feedback|meet(?:ing)? with|internships?|"
                      r"recommendation|to meet)\b", re.I)
_ABOUT_ME = re.compile(r"\b(my (?:profile|background|experience|skills?|qualifications?|education|work|projects?|studies)|"
                       r"about (?:me|myself)|introduc\w+ (?:me|myself)|who i am|ph\.?d|research|internships?|"
                       r"openings?|positions?|job|recruiter|admissions?|application)\b", re.I)
_ASK = re.compile(r"\?|\b(could you|would you|can you|let me know|please (?:share|confirm|advise|tell|send|consider|let|guide|inform)|"
                  r"(?:would|i'd|i’d) (?:also )?(?:appreciate|be (?:very |really )?grateful|be happy to (?:discuss|share|meet))|"
                  r"grateful if|appreciate (?:it if|any|your)|kindly|i (?:would like to|want to|wanted to) (?:ask|know|request|inquire|enquire|learn))\b", re.I)
_SIGN = re.compile(r"^\s*(best|best regards|regards|kind regards|warm regards|thanks|thank you|thanks again|many thanks|"
                   r"sincerely|yours sincerely|yours faithfully|yours truly|respectfully|cheers)\b[^\n]{0,20}$", re.I | re.M)
_GREET = re.compile(r"^\s*(dear|hi|hello|hey|respected)\b([^\n,:]{0,60})[,:]?\s*$", re.I | re.M)
_TITLES = {"professor", "prof", "dr", "sir", "madam", "maam", "ma'am", "mr", "ms", "mrs", "team", "all", "everyone", "there",
           "admissions", "admission", "committee", "graduate", "hiring", "manager", "recruiter", "recruiting", "faculty",
           "the", "and", "or", "of", "department", "office", "members", "coordinator", "program", "programme", "director"}
# Claiming a master's that isn't finished: "recent graduate", "have earned an M.S.", "hold a master's"
_MS = r"(?:an? |my |the )?(?:m\.?\s?s\b\.?|master)"
_GRADUATED = re.compile(rf"\brecent(?:ly)? graduated?\b|\b(?:earned|received|completed|obtained|hold|holding|finished) {_MS}|"
                        rf"\bgraduated? (?:from|with) {_MS}", re.I)
_STOP = {"the", "a", "an", "any", "my", "your", "their", "his", "her", "our", "for", "and", "with", "about", "that", "this",
         "from", "there", "are", "was", "were", "have", "has", "his", "him", "them", "you", "next", "some", "will", "can"}


@dataclass
class Brief:
    request: str
    topic: str = ""              # "the PhD openings"
    form: str = "about"          # how the topic reads: "about X", "to X" (meet next week), "if X" (you could ...)
    inquiry: bool = False        # the reader is meant to answer or do something
    facts: str = ""              # the owner's real facts, only when the email needs them
    examples: list = field(default_factory=list)


def _tidy(s: str) -> str:
    s = re.sub(r"\bph\.?\s?d\b\.?", "PhD", s, flags=re.I)
    s = re.sub(r"\bhis\b", "your", s) if re.search(r"\basking (him|her|them)\b", s) else s
    return re.sub(r"\s+", " ", s).strip(" .,;:-")


def topic_of(request: str) -> tuple[str, str]:
    for rx in _TOPIC:
        for m in rx.finditer(request):
            t = _tidy(m.group(1))
            if t and not re.match(r"(?:me|myself|my (?:profile|background))\b", t, re.I):
                lead = re.search(r"\b(to|if|whether)\s*$", m.group(0)[:m.start(1) - m.start()], re.I)
                form = "about" if not lead or rx is not _TOPIC[1] else "to" if lead.group(1).lower() == "to" else "if"
                return (re.sub(r"^(he|she|they)\b", "you", t, flags=re.I) if form == "if" else t), form
    return "", "about"


def brief(request: str, examples: list | None = None) -> Brief:
    topic, form = topic_of(request)
    return Brief(request, topic, form, bool(_INQUIRY.search(request)),
                 owner_facts() if _ABOUT_ME.search(request) else "", examples or [])


def owner_facts() -> str:
    """A short, true profile: studies, interests, publications, experience. Protected work is left out."""
    from . import confidential, resume, store
    out = []
    try:
        p = store.profile()
        gpa = (store.load("grades") or {}).get("gpa")
        for e in p.get("education") or []:
            g = f"GPA {gpa}/4.0" if "grades.json" in str(e.get("gpa")) and gpa else \
                "" if "grades.json" in str(e.get("gpa")) else e.get("gpa")
            if "expected" in str(e.get("end")):
                e = {**e, "end": "current student, NOT graduated yet, finishing " + re.sub(r"\s*\(expected\)", "", str(e["end"]))}
            out.append(", ".join(str(x) for x in (re.sub(r"\s*\([^)]*\)", "", str(e.get("degree") or "")), e.get("school"), e.get("end"), g) if x))
        if p.get("research_interests"):
            out.append("Research interests: " + " ".join(str(p["research_interests"]).split()))
        out += ["Publication: " + re.sub(r"\s*\([^)]*to add[^)]*\)", "", str(x)) for x in p.get("publications") or []]
        out += ["In the owner's words: " + " ".join(str(x).split()) for x in (p.get("stories") or [])[:8]]
    except Exception:
        pass
    try:
        text = resume.plain_text(redact=True)
        part = re.search(r"\bExperience\b(.*?)(?=\bSkills\b|\bCertifications\b|\Z)", text, re.S)
        glued = re.compile(r"(?<=[A-Za-z])(?=(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]* \d{4})")
        lines = [glued.sub(", ", " ".join(l.split())) for l in (part.group(1) if part else "").splitlines()]
        out += [l for l in lines if len(l.split()) >= 4][:12]
    except Exception:
        pass
    return "\n".join("- " + (l if len(l) <= (n := 700 if l.startswith("In the owner's words") else 260) else l[:n].rsplit(" ", 1)[0]) for l in out if l and not confidential.is_confidential(l))[:6500]


def plan(b: Brief, name: str) -> str:
    """How to write it, for the writing model."""
    purpose = f"The reason for this email is: {b.topic}. " if b.topic else ""
    steps = ["a greeting. Use a name only if the request gives one; otherwise greet the role (for example the "
             "admissions committee or \"Dear Professor\")",
             "why you are writing, in the first two sentences" + (f": {b.topic}" if b.topic else "")]
    if b.facts:
        steps.append("two or three sentences about yourself, only the facts that matter for this reader")
    if b.inquiry:
        steps.append("what you are asking the reader for" + (f" about {b.topic}" if b.topic else "") + ", as a clear, polite question")
    steps.append(f"a sign-off with your name, {name}")
    return (f"{purpose}Everything in the email serves that reason; don't let it turn into something else. "
            "If a detail wasn't given, leave it out; never make up background, dates or reasons.\n"
            "Write it in this order, as normal paragraphs without headings or numbers:\n"
            + "\n".join(f"{n}. {s}" for n, s in enumerate(steps, 1))
            + (f"\n\nTrue facts about you (use only these, pick a few):\n{b.facts}" if b.facts else ""))


# ---------------------------------------------------------------- checking a draft
def _stems(s: str) -> set[str]:
    return {w.rstrip("s") for w in re.findall(r"[a-z0-9]+", s.lower()) if len(w) > 2 and w not in _STOP}


def _body(text: str) -> str:
    t = re.sub(r"^\s*subject:[^\n]*\n", "", text, flags=re.I)
    if (g := _GREET.search(t[:200])):
        t = t[g.end():]
    signs = list(_SIGN.finditer(t))
    return (t[:signs[-1].start()] if signs else t).strip()


def _names(text: str) -> set[str]:
    """Capitalised words that aren't at the start of a sentence."""
    return {w for w in re.findall(r"(?<=[a-z,;] )[A-Z][A-Za-z’'-]{2,}", text)}


def _greeting_strangers(text: str, known: str) -> list[str]:
    g = _GREET.search(text[:300])
    words = re.findall(r"[A-Za-z][\w’'-]+", g.group(2)) if g else []
    return [w for w in words if w.lower() not in _TITLES and w.lower() not in known.lower()]


def missing(text: str, b: Brief, name: str = "") -> dict[str, str]:
    """What the draft lacks: code -> what to tell the writer."""
    out, body = {}, _body(text)
    known = " ".join([b.request, b.facts, name])
    sents = re.split(r"(?<=[.!?])\s+", body)
    if b.topic and (want := _stems(b.topic)):
        have = _stems(" ".join(sents[:3]))
        if len(want & have) * 2 < len(want):
            out["purpose"] = f"The first two sentences must say why you are writing: {b.topic}."
    if b.inquiry and not _ASK.search(" ".join(sents[-3:])):
        out["ask"] = "It never asks for anything. End with a clear, polite question" + (f" about {b.topic}." if b.topic else ".")
    if not _SIGN.search(text):
        out["signoff"] = f"It has no sign-off. End with a closing line and your name, {name}."
    if (who := _greeting_strangers(text, known)):
        out["name"] = f"Nobody called {' '.join(who)} was mentioned. Greet the role instead of a name."
    old = set().union(*[_names(e.get("text", "")) for e in b.examples]) if b.examples else set()
    leaked = sorted(w for w in old & _names(body) if w.lower() not in known.lower())
    if leaked:
        out["leak"] = f"Leave out {', '.join(leaked[:5])}: that belongs to an older email."
    nums = sorted({n for n in re.findall(r"\d+(?:\.\d+)?", body) if n not in known})
    if nums:
        out["numbers"] = f"These numbers or dates were made up, take them out: {', '.join(nums[:5])}."
    if "NOT graduated yet" in b.facts and _GRADUATED.search(body):
        out["student"] = "You have not graduated from your master's yet: say you are a current student."
    return out


def lost(new: str, old: str) -> list[str]:
    """What a rewrite dropped from the original email: its question to the reader, its sign-off."""
    def asks(t):
        return bool(_ASK.search(" ".join(re.split(r"(?<=[.!?])\s+", _body(t))[-4:])))
    return (["the question to the reader"] if asks(old) and not asks(new) else []) + \
           (["the sign-off"] if _SIGN.search(old) and not _SIGN.search(new) else [])


def patch(text: str, b: Brief, name: str) -> str:
    """Last resort, in code: put in what the writer still left out."""
    gaps = missing(text, b, name)
    if "name" in gaps and (g := _GREET.search(text[:300])):
        strangers = {w.lower() for w in _greeting_strangers(text, " ".join([b.request, b.facts, name]))}
        kept = " ".join(w for w in g.group(2).split() if w.strip(".,").lower() not in strangers)
        text = text[:g.start()] + f"{g.group(1)} {kept or 'Sir or Madam'}," + text[g.end():]
    if "purpose" in gaps:
        line = {"to": f"I am writing to ask if we could {b.topic}.", "if": f"I am writing to ask if {b.topic}."}.get(
            b.form, f"I am writing to {'ask about' if b.inquiry else 'you about'} {b.topic}.")
        g = _GREET.search(text[:300])
        text = text[:g.end()] + "\n\n" + line + " " + text[g.end():].lstrip() if g else line + " " + text
    signs = list(_SIGN.finditer(text))
    end = signs[-1].start() if signs else len(text)
    head, tail = text[:end].rstrip(), text[end:].strip()
    if "ask" in gaps and b.topic:
        head += (f"\n\nCould we {b.topic}?" if b.form == "to" else f"\n\nCould you please let me know if {b.topic}?" if b.form == "if"
                 else f"\n\nCould you please let me know about {b.topic} and how I can apply?" if re.search(r"\b(opening|position|opportunit|vacanc|internship)", b.topic, re.I) else f"\n\nCould you please let me know about {b.topic}?")
    return head + "\n\n" + (tail or f"Best regards,\n{name}")
# Cups_Y1106
