"""The owner's standing answers to legal questions on job forms (profile.yaml `declarations`).

They are the owner's own statements, given once so that Lulu doesn't stop for them every time. The
answers live in the profile only (encrypted vault), never here. A wrong answer here is a false
statement in the owner's name, so this file answers only when both are clear:
  - what is asked about: every subject in the question is one the owner has answered;
  - which way it is asked: "Have you ever been convicted?" and "I confirm I have never been
    convicted" need opposite answers.
Anything else returns "" and the owner is asked, as before. Lulu never says no AI was used.

declarations:            allowed values (anything else, or missing = ask)
  record: none           never convicted, fired, dismissed, disciplined or debarred
  checks: agree          background checks and drug tests
  noncompete: none       no agreement that limits a new job
  conflicts: none        no conflict of interest, no government ties (self or close family)
  arbitration: agree
  export: none           no citizenship/residence in CLEARED, not on a restricted list
  ai_help: say so        says AI helped with the application
  ai_interview: promise  no AI in interviews and tests where it's forbidden
"""
from __future__ import annotations

import re

_ = re.I
NEEDS = {"record": "none", "checks": "agree", "noncompete": "none", "conflicts": "none", "arbitration": "agree", "export": "none", "ai_help": "say so", "ai_interview": "promise"}
CLEARED = r"cuba|iran|north korea|syria|russia"                      # the ones the owner was asked about by name
AI_TEXT = "Yes. I used an AI assistant to help prepare this application, and I reviewed it myself."

TOPICS = {
    "record": re.compile(r"\bconvict(ed|ion)|\bfelon(y|ies)|\bmisdemeanou?r|criminal (record|history|offen[cs]e)|\b(fired|terminated|dismissed|discharged)\b|\bdisciplin(ed|ary)|\bdebarred\b|declared ineligible", _),
    "checks": re.compile(r"background (check|screen|investigation|verification)|drug (test|screen)", _),
    "noncompete": re.compile(r"non-?\s?compet|non-?\s?solicit|restrictive covenant|post-employment restriction|agreements?\b.{0,80}\b(restrict|limit|prevent|impact|prohibit)", _),
    "conflicts": re.compile(r"conflicts? of interest|government (official|employee|employment|entity|agency)|(official|employee) of (a|any|the) .{0,30}government|public official|post-?government", _),
    "arbitration": re.compile(r"\barbitrat", _),
    "export": re.compile(r"\bu\.?s\.? person\b|export (control|administration|licen[cs]e)|\bitar\b|\bear\b|(sanction|restricted|denied|embargo)\w*[ -](part(y|ies)|persons?|entit|list|countr)|specially designated|"
                         r"\b(citizens?|nationals?|residents?)\b.{0,80}\b(cuba|iran|north korea|syria)\b", _),
    "ai": re.compile(r"\bai\b|artificial intelligence|chatgpt|\bllms?\b|generative", _),
}
# subjects next to these that the owner has NOT answered: one of them in the question and it is theirs
OPEN = re.compile(r"\barrest|\bcharged\b|\bcharges\b|\bpending\b|indict|investigat(ed|ions? (by|into|of) you)|\bresign|deferred|no contest|nolo|probation|parole|lawsuit|litigation|\bsued\b|bankrupt|"
                  r"revoked|suspended|offender|harass|misconduct|allegation|accused|complaint|\bfriends?\b|personal relationship|close relation|outside (employment|business|activit)|second job|financial interest|"
                  r"board (member|of)|\bown(ership)?\b.{0,20}(stock|shares|interest)|confidential|non-?disclosure|\bnda\b|invention|intellectual property|patent|opt(ing)?[ -]?out|bribe|clearance|credit (check|report|history)|"
                  r"polygraph|medical exam|physical exam|vaccin|\brecord(ed|ing)\b|transcri(be|pt)|essential functions|unauthori[sz]ed (aid|resource|tool|help)", _)
# the question only mentions the subject: "experience with export control", "willing to sign a non-compete", "eligible for rehire"
MENTIONS = re.compile(r"\b(experience\w*|familiar\w*|knowledge|knowledgeable|train(ed|ing)|comfortable|manag(ed|ing)|handl(ed|ing)|work(ed|ing)? with|eligib\w+|rehire\w*|polic(y|ies)|read|review(ed)?|"
                      r"disclosed|reported|listed|willing|able|ready|prepared|agree|required|aware|understand|consider|reveal|interested)\b|^(will|would|can|could)\b", _)
NEGATED = re.compile(r"\b(not|never|no|none|without|nor|neither|free (of|from)|other than|except|unless|fail(ed)?|refus\w+|declin\w+|object\w*|un(able|willing))\b|n['’]t\b", _)
ASKS = re.compile(r"^(have|has|are|is|do|does|did|were|was|will|would|can|could)\b", _)
STATES = re.compile(r"^(by [\w ,]{3,60}, )?(i|we)\b", _)
AGREE = re.compile(r"\b(agree|consent|authori[sz]e|willing|acknowledge|accept|understand|submit to|undergo|comply|able to pass|confirm|certify)\b", _)
FOLLOW = re.compile(r"\(?\b(if (yes|so|you answered)|please (explain|provide|describe|specify|note)|(a|answering) [\"“']?yes[\"”']?|(this|a) (conviction|answer|response)|answer(ing)? )\b.*$", _ | re.S)


def _core(label: str) -> str:
    """The question itself, without "If yes, please explain" after it or a heading before it."""
    s = re.sub(r"\s+", " ", re.sub(r"[*✱]|\((required|optional)\)", " ", label or "", flags=_)).strip()
    s = re.sub(r"^[^.?!:]{3,60}: (?=(have|are|do|does|did|i|is|will|would|has)\b)", "", s, flags=_)
    return FOLLOW.sub("", s).strip(" (-:")


def _export(q: str, F: dict) -> str:
    if re.match(r"are you (currently )?an? [\"“']?u\.?s\.? person", q, _):
        return "no" if F.get("export_person") == "No" else ""
    if re.search(r"licen[cs]e|u\.?s\.? person", q, _) or not ASKS.match(q) or NEGATED.search(q) or MENTIONS.search(q):
        return ""
    lists = re.search(r"(sanction|restricted|denied)\w*[ -](part(y|ies)|persons?|entit\w+)?\s?(list)?|specially designated", q, _)
    m = re.search(r"\b(?:citizens?|nationals?|(?:permanent )?residents?)\b.{0,60}?\bof\b(.*?)(,? for (export|purposes|the purpose)\b.*)?$", q, _)
    if not m:
        return "no" if lists else ""
    left = re.sub(rf"\b({CLEARED}|crimea|the|region|regions|of|or|and|any|following|countries|country|these|one|more)\b|[^a-z ]", " ", m.group(1).lower()).split()
    return "no" if not left and re.search(CLEARED, m.group(1), _) else ""   # a country the owner wasn't asked about: theirs


def _ai(q: str, D: dict) -> str:
    if re.search(r"\b(we|our|company|employer|recruiters?)\b.{0,40}\b(use|uses|using|may use|utili[sz]e)\b", q, _):
        return ""                                                    # the employer's own use of AI
    test = re.search(r"\b(interviews?|assessments?|tests?|coding (challenge|exercise)|exams?)\b", q, _)
    mine = re.search(r"\b(application|resume|résumé|cv|cover letter|responses?|answers?|materials?|submission|form)\b", q, _)
    if mine and not test:
        used = re.match(r"(did|have) you\b.{0,40}\b(use|used|using|utili[sz]ed?|rel(y|ied))\b|(was|were|has|is) .{0,60}\b(ai|artificial intelligence|chatgpt|generative)\b", q, _)
        return "yes" if used and not NEGATED.search(q) and D.get("ai_help") == NEEDS["ai_help"] else ""
    if test and not mine and D.get("ai_interview") == NEEDS["ai_interview"]:
        if re.search(r"\b(did|have|has|was|were)\b", q, _):          # about the past: not a promise
            return ""
        forbids = re.search(r"\b(not|never|without|refrain|prohibited|forbidden|not (allowed|permitted))\b", q, _)
        promise = re.match(r"(i|do you|will you)\b.{0,30}\b(agree|confirm|acknowledge|understand|commit|certify|promise|will not|won't)\b", q, _)
        if forbids and promise and not re.search(r"\b(unless|except|other than|disagree)\b", q, _):
            return "yes"
    return ""


def say(f: dict, F: dict, D: dict) -> str:
    """"yes" (agree, tick it) | "no" | "" (the owner must). f: the form box; D: the owner's declarations."""
    if not isinstance(D, dict) or not D:
        return ""
    q = _core(f.get("label", ""))
    about = [t for t, rx in TOPICS.items() if rx.search(q)]
    if not about or OPEN.search(q) or len(q.split()) > 110 or q.count("?") > 1:
        return ""
    if re.search(r"\b(relatives?|family|spouse|related to)\b", q, _) and about != ["conflicts"]:
        return ""
    out = set()
    for t in about:
        if t == "ai":
            out.add(_ai(q, D))
        elif D.get(t) != NEEDS[t]:
            out.add("")
        elif t == "export":
            out.add(_export(q, F))
        elif NEEDS[t] == "agree":
            ok = AGREE.search(q) and (ASKS.match(q) or STATES.match(q)) and not NEGATED.search(q) and not re.match(r"(have|has|did|were|was)\b", q, _)
            out.add("yes" if ok else "")
        elif ASKS.match(q):                                          # "Have you ever ...?" "Are you subject to ...?"
            out.add("" if NEGATED.search(q) or MENTIONS.search(q) or re.search(r"\b(confirm|certify|acknowledge)\b", q, _) else "no")
        elif STATES.match(q):                                        # "I certify that I have never ...": one plain negative
            plain = re.search(r"\bi (have|am|do) (never|not|no)\b", q, _) and len(NEGATED.findall(q)) == 1
            out.add("yes" if plain else "")
        else:
            out.add("")
    if len(out) != 1:
        return ""
    v = out.pop()
    # a tick box is a statement: ticking says yes to it, and "no" can't be said by leaving a required one empty
    return "" if f.get("kind") in ("check", "checks") and (v != "yes" or not STATES.match(q)) else v


def pick(v: str, f: dict) -> str | None:
    """What to put in the box for "yes" or "no", or None when the options don't say it plainly."""
    opts = f.get("options") or []
    if f.get("kind") == "check":
        return "yes"
    if not opts:
        ai = v == "yes" and TOPICS["ai"].search(f.get("label", "")) and f.get("kind") in ("text", "textarea") and not re.search(r"interview|assessment|\btest", f.get("label", ""), _)
        return AI_TEXT if ai else v.capitalize()
    rx = r"^\W*(yes\b|true$|i (do )?(agree|consent|acknowledge|accept|authori[sz]e|understand|confirm|certify)|agree|acknowledge|accept)" if v == "yes" else r"^\W*(no\b|false$|none( of the above)?$|i (have|am|do) not\b|not applicable$)"
    hits = [o for o in opts if re.search(rx, o, _) and not (v == "yes" and NEGATED.search(o) and not TOPICS["ai"].search(o))]
    return hits[0] if len(hits) == 1 else None
# Cups_Y1106
