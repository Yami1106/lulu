"""Tools the chat must use, chosen in code, for requests the small local chat model kept
answering by itself (and getting wrong): handing over a document, and academic questions.

  - document(): the owner asked for the file itself ("give me my undergraduate transcript",
    "send my degree certificate") -> send_document. Uses the same rule as the chat's own check
    (library.asked_for) and the same search (library.find); the reply is written in code.
  - academics(): a question about grades, GPA, subjects, semesters, school marks, certificates or
    letters -> academic_records first; the chat model then answers from what it returned, so it
    can't make numbers or dates up.
  - needs(): which tools, and whether the owner's profile, a message calls for. The small model was
    shown every tool and the whole profile each time, so it recited the profile or used a tool for
    plain questions ("how are you"). Now a general question gets neither.
Emails and documents to write are lulu/compose.py.
"""
from __future__ import annotations

import re

from . import library

_ACADEMIC = re.compile(r"\b(c?gpa|sgpa|grades?|marks?|marksheets?|transcripts?|semesters?|sem ?\d|subjects?|"
                       r"courses?|coursework|credits?|undergrad\w*|b\.? ?tech|bachelor'?s?|degree|masters?|"
                       r"ms\b|wpi|srm|10th|12th|tenth|twelfth|school|cbse|intermediate|certificates?|"
                       r"certifications?|lors?|recommendation letters?|letters? of recommendation|academics?|"
                       r"studies|studied|graduat\w+|class rank|distinction)\b", re.I)
_NOT_ACADEMIC = re.compile(r"\b(write|draft|compose|rewrite|e-?mail|mail|calendar|apply|application|job|"
                           r"resume|cover letter|cv)\b", re.I)


# Questions about the world, not about the owner's own records, even when they say "course" or "degree".
_GENERAL = re.compile(r"^\W*(?:(?:hey|hi|ok|okay|so|and|please|lulu|can you|could you)\W+)*(?:explain|define|translate|what(?:'s| is| are| does| do) (?:an?|the difference|the best|masters?|most)\b|"
                      r"how (?:do|does|can|could|should|would|to|is|are)\b|is it\b|are there\b|should i\b|why\b|give me (?:some |a few |\w+ )?(?:ideas|tips|advice|examples)|"
                      r"(?:share|suggest|recommend) (?:some|a few|tips)|tips\b)", re.I)
_OWN = re.compile(r"\b(my|mine|me|i|i've|i'm|myself)\b", re.I)
_HARD = re.compile(r"\b(s?c?gpa|sgpa|semester ?\d|sem ?\d|lors?|10th|12th|marks?|transcripts?|grade card)\b", re.I)


def document(user: str, has_attachments: bool = False) -> tuple[str, dict] | None:
    if has_attachments or not library.asked_for([user]):
        return None
    query = user if library.find(user) else re.sub(r"\b(\w{3,}?)s\b", r"\1", user)   # "grade cards"
    found = library.find(query)
    if not found or not _names_it(query, found[0]):
        return None
    every = bool(re.search(r"\b(all|every|each)\b", user, re.I))
    return "send_document", {"query": query, "all": every}


def _names_it(query: str, doc: dict) -> bool:
    """Most of what they asked for must be in the document's name: one shared word isn't a request."""
    words = {w for w in library._words(query) if len(w) > 2 and w not in _FILLER}
    if not words:
        return False
    have = set(library._words(f"{doc['title']} {doc['kind']} {doc.get('also', '')}"))
    hit = sum(any(w == h or len(w) > 3 and h.startswith(w) or len(h) > 3 and w.startswith(h) for h in have) for w in words)
    return hit / len(words) > 0.5


_FILLER = set("lulu hey could would will may have provide export fetch hand pull just now here again back also only overall full complete latest "
              "current official real original it that this those these one ones from for with thank thanks quick send give email mail".split())


def academics(user: str, has_attachments: bool = False) -> tuple[str, dict] | None:
    if has_attachments or not _ACADEMIC.search(user) or _NOT_ACADEMIC.search(user):
        return None
    short_lookup = len(user.split()) <= 5 and _HARD.search(user)          # "cgpa?", "sem 5 grades"
    if _GENERAL.search(user) or not (_OWN.search(user) or short_lookup):
        return None
    low = user.lower()
    section = ("letters" if re.search(r"\b(lors?|recommendation|letters?)\b", low) else
               "certificates" if re.search(r"\bcertifi\w+", low) and not re.search(r"\bdegree certificate", low) else
               "masters" if re.search(r"\b(masters?|ms|wpi|graduate school)\b", low) else
               "school" if re.search(r"\b(10th|12th|tenth|twelfth|school|cbse|intermediate)\b", low) else
               "undergraduate" if re.search(r"\b(undergrad\w*|b\.? ?tech|bachelor'?s?|srm|semesters?|sem ?\d|"
                                            r"sgpa|subjects?|courses?)\b", low) else "summary")
    return "academic_records", {"section": section, "query": user}


_GROUPS = [   # (pattern on the message, tools it may need, does it need the profile?)
    (r"\b(rewrite|reword|rephrase|draft|compose|write|proofread|polish|make (this|it|that) sound|e-?mails?|mail|cover letter|statement of purpose|sop)\b",
     ("rewrite_in_my_style", "draft_in_my_style"), True),
    (r"\b(calendar|schedule|meeting|appointments?|events?|remind|reschedule|free (on|at|this|next)|busy (on|this|next)|(what'?s|what do i have) (on|today|tomorrow))\b",
     ("add_calendar_events", "calendar_events", "calendar_change", "calendar_delete"), False),
    (r"\b(jobs?|internships?|openings?|positions?|vacanc\w+|appl(y|ied|ying|ications?)|recruiters?|tracker|https?://\S+)\b",
     ("scan_jobs", "job_links", "apply_to", "list_applications", "application_replies", "tailor_resume"), True),
    (r"\b(last (time|week|chat)|earlier|previous(ly)?|before|we (decided|discussed|talked|agreed)|you (said|told|wrote)|remember when|other chat|yesterday)\b", ("recall_past_chats",), False),
    (r"\b(remember|don'?t forget|note that|keep in mind|save this)\b", ("remember",), False)]
_GROUPS = [(re.compile(p, re.I), t, prof) for p, t, prof in _GROUPS]
_ABOUT_OWNER = re.compile(r"\b(about me|who am i|my (name|profile|background|experience|projects?|skills?|research|publications?|papers?|resume|cv|visa|status|address|phone|e-?mail|"
                          r"links?|portfolio|github|linkedin|interests?|work|university|school|degrees?|major|goals?|strengths?|weakness\w*|qualifications?|education)|"
                          r"(do|did|am|have|should|can|would) i\b.{0,60}\b(qualif\w+|fit|eligible|experience|good enough|publish\w*|work(ed)?|stud(y|ied)|graduate)|introduce (me|myself))\b", re.I)
_FOLLOW = re.compile(r"^\W*(yes|yeah|yep|no|ok(ay)?|sure|do it|go ahead|the (first|second|third|last|other)|that one|this one|both|all|again|and\b|also\b|what about|how about|"
                     r"make it|change it|shorter|longer|it\b|e\d+\b)", re.I)


def needs(user: str, before: str = "", has_attachments: bool = False) -> tuple[set[str], bool]:
    """(tool names, wants the profile) for this message. A short follow-up ("yes", "the second one")
    also keeps what the message before it needed."""
    tools: set[str] = set()
    profile = bool(_ABOUT_OWNER.search(user))
    general = bool(_GENERAL.search(user)) and not re.search(r"\b(my|mine)\b", user, re.I)
    if not general:
        for rx, names, prof in _GROUPS:
            if rx.search(user):
                tools |= set(names)
                profile = profile or prof
    if academics(user, has_attachments):
        tools.add("academic_records")
    if library.asked_for([user]):
        tools |= {"send_document", "academic_records"}
    if before and not general and (_FOLLOW.search(user) or len(user.split()) <= 3):
        t, p = needs(before)
        tools, profile = tools | t, profile or p
    return tools, profile


_APPLY = re.compile(r"\b(apply|applying|application|fill|submit)\b", re.I)
_LEAD = r"^\W*(?:(?:ok(?:ay)?|please|hey|hi|lulu|now|just|so|and|but|then|can you|could you|will you|would you|you|i want you to|i need you to|go ahead and)\W+)*"
# a question about the job, or a text to write: not an order to apply
_NOT_APPLY = re.compile(_LEAD + r"(?:don'?t|do not|never|what|which|why|how|who|when|where|should|is|are|am|do i|does|did|explain|tell me|summar\w+|review|compare|research|check|read|save|track|draft|write|rewrite|help me write)\b"
                        r"|\b(?:draft|write|rewrite)\b|\bcover letter\b(?=.*\bfor\b)|\bshould i\b|\bworth\b|\b(?:don'?t|do not) (?:apply|fill|start)\b", re.I)
# "open your browser", "let me do the captcha": her browser, in the owner's hands
_OPEN = re.compile(_LEAD + r"(?:(?:re)?open|start|launch|show|use|bring up|pull up|give)\b.{0,40}\b(?:browser|captcha|sign.?in|log.?in|security check|application|form|(?:job|nvidia|apply|application) (?:page|site|link))\b"
                   r"|\b(?:let me|lemme|i'?ll|i will|i can|i want to|i wanna|so (?:that )?i can)\b.{0,40}\b(?:captcha|security check|sign.?in|log.?in|verif\w+)\b"
                   r"|\b(?:in|with|using) (?:your|the|an?) (?:own |in.?built |built.?in )?browser\b", re.I)
_THAT_JOB = re.compile(_LEAD + r"(?:apply|fill|submit|finish|continue|do|complete)\b(?: (?:to|for|in|out|with))*(?: (?:it|that|this|the))\b(?: [\w-]+){0,2}? ?(?:jobs?|role|position|posting|internship|application|form|one|link)?(?:\W+(?:now|asap|please|again|for me|right now|and submit it))*\W*$", re.I)
_JOB_SITE = re.compile(r"myworkdayjobs|greenhouse\.io|lever\.co|ashbyhq|icims|smartrecruiters|workable|jobvite|/(?:jobs?|careers?|positions?|vacanc\w+)(?:/|\?|$)", re.I)
_RETRY = re.compile(r"^\W*(?:(?:ok(?:ay)?|please|lulu|now|just|can you|could you|so)\W+)*(?:retry|(?:try|apply|do it|do that|start|run it|go)(?: \w+){0,3} again|try again|(?:continue|resume|finish|redo)(?: with)? (?:the|my|that|this) (?:application|form)|"
                    r"(?:you )?(?:upload|attach|submit) (?:it|(?:the|my) (?:resume|cv|documents?|files?))\b(?!.*\b(?:here|chat)\b))", re.I)
_URL = re.compile(r"https?://[^\s<>\"')\]]+", re.I)


def application(user: str, last: dict | None = None, has_attachments: bool = False) -> tuple[str, dict] | None:
    """"apply to <link>", or "try again" / "upload my resume" after an application: always the real
    tool. Left to itself the small model said it had filled the form, and asked the owner to upload."""
    urls = {u.rstrip(".,;") for u in _URL.findall(user)}
    text = _URL.sub(" ", user).strip()
    if _NOT_APPLY.search(text):
        return None
    if len(urls) == 1:
        url = next(iter(urls))
        if _APPLY.search(text) or _OPEN.search(text) or len(text.split()) <= 3 and "?" not in text and _JOB_SITE.search(url):
            return "apply_to", {"url": url}      # a bare job link too: she always asks before preparing anything
    if not urls and last and last.get("url") and not has_attachments and any(rx.search(text) for rx in (_RETRY, _OPEN, _THAT_JOB)):
        return "apply_to", dict(last)
    return None


_RESUME = re.compile(_LEAD + r"(?:tailor|optimi[sz]e|customi[sz]e|adapt|adjust|make|create|design|build|generate|prepare|give me|get me|i (?:need|want))\b.{0,50}\b(?:resume|cv|r[ée]sum[ée])\b", re.I)
_REPLIES = re.compile(r"\b(?:any|check|show|what|are there|did|has|have|see)\b.{0,40}\b(?:repl(?:y|ies|ied)|respon(?:ses?|ded)|hear(?:d)? back|heard|news|answer(?:s|ed)?|got back)\b.{0,60}\b(?:appl\w+|jobs?|compan\w+|recruiters?|employers?|to me)\b"
                      r"|\b(?:repl(?:y|ies)|responses?|news|rejections?|interviews?)\b.{0,30}\b(?:my|from)\b.{0,20}\b(?:applications?|compan\w+|recruiters?|employers?)\b|\bhow (?:are|is) my (?:job )?applications? (?:doing|going)\b"
                      r"|\bwhy (?:am i|do i|are they|have i)\b.{0,30}\breject\w*", re.I)
_WRITE = re.compile(r"\b(?:write|draft|rewrite|compose|e-?mail (?:to|them|her|him)|cover letter|how (?:do|should|can) i)\b", re.I)
_HEARD = [("rejected", re.compile(r"^\W*(?P<c>.{2,60}?) (?:has |have |just |already )*(?:rejected (?:me|my application)|said no|turned me down)\b|\b(?:got |was |been )(?:a )?reject\w*(?: letter| mail| email)? (?:by|from|at) (?P<d>.{2,60})", re.I)),
          ("interview", re.compile(r"\b(?:got|have|landed|received) (?:an? |my )?(?:\w+ )?interview (?:invite |invitation |call )?(?:with|at|from) (?P<c>.{2,60})", re.I)),
          ("offer", re.compile(r"\b(?:got|have|received) (?:an? )?(?:job )?offer (?:from|at) (?P<c>.{2,60})", re.I))]
_KNOW = re.compile(r"^\W*(?:(?:yes|yeah|actually|ok(?:ay)?|lulu)\W+)*i (?:do |also |really |have |do not |don'?t |never |haven'?t |have not |have never )*(?:know|used?|worked with|experience (?:with|in))\b(?P<x>.{2,160})$", re.I)


def resume_job(user: str) -> dict | None:
    """"make a resume for this job": {"posting": link or the pasted text}, or {} when it isn't there yet."""
    urls, text = _URL.findall(user), _URL.sub(" ", user).strip()
    if not _RESUME.search(text[:300]) or re.search(r"\bcover letter|update my (?:resume|cv)\b", text[:300], re.I):
        return None
    if urls:
        return {"posting": urls[0].rstrip(".,;")}
    return {"posting": user} if len(text.split()) > 60 else {} if re.search(r"\b(?:for|job|role|position|ats|compan\w+|posting)\b", text, re.I) else None


_LINKS = re.compile(r"\b(?:job|application|today'?s|daily)\b(?: \w+){0,2} links?\b|\blinks? (?:to|for) (?:apply|jobs?|applications?)\b", re.I)
_APPLY_LINKS = re.compile(_LEAD + r"(?:apply|start|do|prepare)\b(?: (?:to|for|with|on))?(?: (?:the|my|today'?s|job))*(?P<w>(?: (?:links?|jobs?|numbers?|top|first|all|every)\b(?: of)?(?: (?:the|them|those|today'?s|job))*)+[\s\d,&–-]*(?:(?:to|and|through|links?|jobs?|openings?|ones?)[\s\d,&–-]*)*)[.! ]*$", re.I)


def job_links(user: str) -> tuple[str, dict] | None:
    """"today's job links" shows them; "apply to links 1-10", "apply to the top 5", "apply to all the links" starts them."""
    if _URL.search(user) or len(user) > 160:
        return None
    if (m := _APPLY_LINKS.search(user)) and not _NOT_APPLY.search(user) and (re.search(r"\d", m["w"]) or re.search(r"\b(?:all|every)\b.*\blinks?\b", m["w"], re.I)):
        return "apply_to_links", {"which": m["w"].strip()}
    return ("job_links", {}) if _LINKS.search(user) and not _WRITE.search(user) else None


def asks_replies(user: str) -> bool:
    return len(user) < 250 and bool(_REPLIES.search(user)) and not _WRITE.search(user)


def heard(user: str, companies: list[str]) -> dict | None:
    """"Acme rejected me": only for a company that is in the application list."""
    from .replies import short
    if len(user) > 160 or "?" in user or _WRITE.search(user):
        return None
    for what, rx in _HEARD:
        if (m := rx.search(user)):
            said = f" {short(next(g for g in m.groups() if g))} "
            if (c := next((c for c in companies if short(c) and f" {short(c)} " in said), None)):
                return {"company": c, "status": what, "role": user}
    return None


def skills_said(user: str) -> dict | None:
    """"I know Kubernetes and GTSAM", "I don't know Nav2": the owner's own word about their skills."""
    from .skillwords import SKILLS
    m = _KNOW.match(user.strip())
    if not m or "?" in user or re.search(r"\b(?:but|how|why|what|that|if|because)\b", user, re.I):
        return None
    names = [s.name for s in SKILLS if s.found(m["x"])]
    no = bool(re.search(r"\b(?:don'?t|do not|never|haven'?t|have not)\b", user, re.I))
    return {"not_have" if no else "have": names} if names else None


def wants_browser(user: str) -> bool:
    """Asked to open her browser, with no job known in this chat yet."""
    text = _URL.sub(" ", user).strip()
    return bool(re.search(r"\bbrowser\b", text, re.I) and _OPEN.search(text)) and not _NOT_APPLY.search(text)


# "I cannot open a browser or interact with websites": the small model, about the thing she does (2026-12-22)
_DENIES = re.compile(r"\bI(?:'m| am)?(?: \w+)? ?(?:can(?:no|')t|can not|unable to|not able to|don't have (?:the ability|a way|access)(?: to)?|do not have (?:the ability|a way|access)(?: to)?)\b.{0,60}"
                     r"\b(?:browsers?|web ?sites?|(?:job )?applications?|fill (?:in|out)|apply|submit|upload)\b", re.I)
CAN_APPLY = ("I can do that: I open the job in my own browser, right here in the chat. You do any security check or sign-in, and I fill in the rest "
             "and ask you before submitting.\n\nSend me **apply to** and the job's link to start.")


def denies(text: str) -> bool:
    return bool(_DENIES.search(text[:600]))


_SAYS_DONE = re.compile(r"\b(?:events?|appointments?|meetings?|reminders?)\b[^.?!\n]{0,40}\b(?:added|created|scheduled|deleted|removed|moved|updated)\b"
                        r"|\b(?:added|created|scheduled|deleted|removed|moved|updated)\b[^.?!\n]{0,60}\b(?:calendar|events?|appointments?|meetings?)\b", re.I)
_NOT_DONE = re.compile(r"\b(?:not|never|n't|nothing|no|can|could|will|would|if|once|before|to be|want|unable|failed)\b|n't\b|\?", re.I)


def says_calendar_done(text: str) -> bool:
    """She says a calendar event was added, moved or deleted (checked in code: only a tool can do that)."""
    return any(_SAYS_DONE.search(s) and not _NOT_DONE.search(s) for s in re.split(r"(?<=[.!?])\s+|\n", text))


def document_reply(out: str) -> str:
    """What the chat says after send_document ran (no model): the file card shows the file."""
    if out.startswith("Shown to the owner"):
        names = out.split(": ", 1)[1].split("\n")[0]
        msg = f"Here it is: **{names}**. Tap the card to open or save it."
        if "Not on this machine yet:" in out:
            msg += "\n\nNot on the server yet (lock it into the vault from the laptop): " + out.split("Not on this machine yet: ", 1)[1]
        return msg
    if out.startswith("Not on this machine yet:"):
        return "That one isn't on the server yet: " + out.split(": ", 1)[1] + ". Lock it into the vault from the laptop."
    if out.startswith("Several match"):
        items = out.split(": ", 1)[1].split("; ")
        return "A few documents match. Which one do you want?\n\n" + "\n".join(f"- {t}" for t in items)
    return out

# Cups_Y1106
