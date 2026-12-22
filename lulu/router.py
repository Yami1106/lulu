"""Tools the chat must use, chosen in code, for requests the small local chat model kept
answering by itself (and getting wrong): handing over a document, and academic questions.

  - document(): the owner asked for the file itself ("give me my undergraduate transcript",
    "send my degree certificate") -> send_document. Uses the same rule as the chat's own check
    (library.asked_for) and the same search (library.find); the reply is written in code.
  - academics(): a question about grades, GPA, subjects, semesters, school marks, certificates or
    letters -> academic_records first; the chat model then answers from what it returned, so it
    can't make numbers or dates up.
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


def document(user: str, has_attachments: bool = False) -> tuple[str, dict] | None:
    if has_attachments or not library.asked_for([user]):
        return None
    query = user if library.find(user) else re.sub(r"\b(\w{3,}?)s\b", r"\1", user)   # "grade cards"
    if not library.find(query):
        return None
    every = bool(re.search(r"\b(all|every|each)\b", user, re.I))
    return "send_document", {"query": query, "all": every}


def academics(user: str, has_attachments: bool = False) -> tuple[str, dict] | None:
    if has_attachments or not _ACADEMIC.search(user) or _NOT_ACADEMIC.search(user):
        return None
    low = user.lower()
    section = ("letters" if re.search(r"\b(lors?|recommendation|letters?)\b", low) else
               "certificates" if re.search(r"\bcertifi\w+", low) and not re.search(r"\bdegree certificate", low) else
               "masters" if re.search(r"\b(masters?|ms|wpi|graduate school)\b", low) else
               "school" if re.search(r"\b(10th|12th|tenth|twelfth|school|cbse|intermediate)\b", low) else
               "undergraduate" if re.search(r"\b(undergrad\w*|b\.? ?tech|bachelor'?s?|srm|semesters?|sem ?\d|"
                                            r"sgpa|subjects?|courses?)\b", low) else "summary")
    return "academic_records", {"section": section, "query": user}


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
