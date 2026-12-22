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
     ("scan_jobs", "apply_to", "list_applications"), True),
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
_NOT_APPLY = re.compile(r"\b(don'?t|do not|draft|cover letter|summar\w+|should i|worth|what|which|explain|tell me|e-?mail|rewrite)\b", re.I)
_RETRY = re.compile(r"^\W*(?:(?:ok(?:ay)?|please|lulu|now|just|can you|could you|so)\W+)*(?:retry|(?:try|apply|do it|do that|start|run it|go)(?: \w+){0,3} again|try again|(?:continue|resume|finish|redo)(?: with)? (?:the|my|that|this) (?:application|form)|"
                    r"(?:you )?(?:upload|attach|submit) (?:it|(?:the|my) (?:resume|cv|documents?|files?))\b(?!.*\b(?:here|chat)\b))", re.I)
_URL = re.compile(r"https?://[^\s<>\"')\]]+", re.I)


def application(user: str, last: dict | None = None, has_attachments: bool = False) -> tuple[str, dict] | None:
    """"apply to <link>", or "try again" / "upload my resume" after an application: always the real
    tool. Left to itself the small model said it had filled the form, and asked the owner to upload."""
    urls = [u.rstrip(".,;") for u in _URL.findall(user)]
    text = _URL.sub(" ", user)
    if len(set(urls)) == 1 and _APPLY.search(text) and not _NOT_APPLY.search(text):
        return "apply_to", {"url": urls[0]}
    if not urls and last and last.get("url") and _RETRY.search(text) and not has_attachments:
        return "apply_to", dict(last)
    return None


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
