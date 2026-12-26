"""What to answer on an application form, from the owner's real facts, in code.

Most questions on real forms are the same ~40 facts asked in hundreds of wordings, so they are
recognised here by rules (name, address, work authorization, sponsorship, education, links, ...)
and answered the same way every time, with no model that could guess. What's left goes to:
  - memory:    what the owner answered before (data/memory/answers.json). Every answer they give is
               kept, by meaning ("salary") where the question is a common one, else by its wording;
  - the model: open questions ("Why do you want to work here?"), from the profile only (apply.py);
  - the owner: anything personal the profile doesn't hold, and every promise or declaration about
               themselves (NEVER): AI-use statements, relatives, legal history, non-competes.
"""
from __future__ import annotations

import re
from dataclasses import dataclass

from . import confidential, store

ASK, SKIP = object(), object()


@dataclass
class Answer:
    value: object            # text, option text, or list of files
    why: str                 # "profile", "remembered", "consent", ...
    key: str = ""


# (key, pattern on "label", kinds it may be) - first match wins, so specific ones come first.
_T = ("text", "email", "tel", "url", "number", "textarea", "combo", "select", "date", "month")
_C = ("select", "combo", "radio", "choice", "checks", "check", "text", "textarea")
RULES: list[tuple[str, str]] = [
    # a plain "any relatives working here?"; mixed or reversed wordings fall through to "never"
    ("relatives", r"^(?!.*\b(friends?|acquaintances?|relationships?|conflicts?|government|officials?|vendors?|suppliers?|customers?|clients?|competitors?|confirm|certify|no|not|none|without)\b).*\b(relatives?|family members?|related to (any|an|a|someone|anyone|current))\b"),
    # a box that says to leave it empty (a visible one: hidden boxes aren't read at all, forms.py)
    ("blank_box", r"\bleave (this|it|the field)?\s*(field |box )?(blank|empty)\b|\bdo not (fill|complete|enter anything)\b(?!.*\bhuman)|\bbots? only\b|^if you are (a )?human\b"),
    # declarations only the owner can make
    ("never", r"\b(ai|artificial intelligence|chatgpt|llms?)\b.{0,80}\b(usage|use|used|using|tools?|attest|assist|generated)|attestation|without (the )?(use|help) of (ai|unauthorized)|unauthorized (resources|aids|tools)"),
    # the same the other way round ("I did not use AI to ..."): never a routine "I certify". Questions about experience aren't declarations
    ("never", r"^(?!.*\b(describe|tell us|experience|projects?|familiar\w*|proficien\w*|skills?)\b).*\b(use[ds]?|using|without|help of|assist\w*|relied|generated|written|created)\b.{0,60}\b(ai|artificial intelligence|chatgpt|llms?)\b"),
    # "I certify that I have never ..." is a statement about the owner, not a routine consent
    ("never", r"\bi (hereby )?(certify|confirm|attest|declare|affirm|acknowledge|represent)( that)? i (have never|have not|haven't|have no|am not|am an?|did not|didn't|do not|don't|was not|was never|will not|won't)\b"),
    ("never", r"\b(relative|family member|familial|related to|personal relationship|close relation|conflicts? of interest)"),
    ("never", r"\b(convicted|felony|criminal|misdemeanor|arrested|terminated|dismissed|disciplin|debarred|government official|bribery|sanction(ed|s))\b"),
    ("never", r"\barbitration\b|record (and|or) transcribe|post-?government|government employment|government (entity|employee|agency)|employee of the (united states|u\.?s\.?) government|background check|drug (test|screen)|essential functions|declared ineligible"),
    ("code", r"(verification|security|one-?time|confirmation|access) (code|pin)|passcode|\botp\b"),
    ("noncompete", r"post-employment restriction|employment agreements? and|non-?compete|non-?solicit|restrictive covenant|agreement.{0,60}(restrict|limit|impact).{0,40}(work|ability)"),
    ("export", r"export (license|licence|control)|\bear\b.*\bitar\b|\bu\.?s\.? person\b|\bitar\b"),
    # follow-ups that only matter for another answer
    ("followup", r"^(if (yes|so|no|other|you|applicable|not)\b|please (specify|explain|elaborate|describe|provide (details|additional))\b|other \(please|\(?if other)"),
    # who
    ("name_pronounce", r"pronounc|pronunc|phonetic|legal name \(if different"), ("pronouns", r"\bpronouns?\b"),
    ("preferred_name", r"\bpreferred (first )?name|\bnickname|goes by|name you (prefer|go by)|like to be called"),
    ("preferred_last", r"preferred last"),
    ("full_name", r"\bname\W{1,3}(first|given)\W{1,3}(and |& ?)?(last|family)\b|\b(first|given)( name)?\W{1,3}(and |& ?)?(last|family) name\b"),   # one box for both
    ("first_name", r"\b(legal )?(first|given)\b.{0,6}\bname|\bname\W{1,4}first\b|\bforename|^first$"), ("middle_name", r"\bmiddle\b.{0,10}(name|initial)"),
    ("last_name", r"\b(last|family)\b.{0,6}\bname|\bname\W{1,4}last\b|\bsurname|^last$"), ("suffix", r"^(suffix|prefix|title|salutation)\b"),
    ("email", r"\be-?mail\b(?!.*(updates|newsletter|subscribe|receive|opt|future|me about))"),
    ("phone_type", r"(phone|device).{0,12}type|type of (phone|device)"), ("phone_code", r"(country|phone|dial\w*) (phone )?code|country/region code"), ("phone_ext", r"\bext(ension)?\b"),
    ("sms", r"\b(sms|text messages?|whatsapp)\b"),
    ("phone", r"\b(phone|mobile|cell|telephone|contact number)\b"),
    # links
    ("linkedin", r"linked-? ?in"), ("github", r"git-?hub|gitlab|code (sample|repository)"), ("twitter", r"\btwitter\b|\bx profile|facebook|instagram|dribbble|behance"),
    ("scholar", r"google scholar|orcid|researchgate"),
    ("portfolio", r"\b(portfolio|personal (web)?site|website|web ?page|blog|other (url|link)|url\b)"),
    # permission to work
    ("citizen", r"\b(are you (currently )?an? (u\.?s\.?|united states|american) (citizen|national)|u\.?s\.? citizen(ship)?\b.{0,30}\?|citizen or (lawful |legal )?permanent resident|are you a citizen of the (united states|u\.?s\.?a?\b))"),
    ("clearance", r"clearance"),
    ("visa_type", r"^(what|which) (kind|type)( of)? (visa|sponsorship|work auth)|^which visa"),
    ("no_sponsor", r"authori[sz]ed to work.{0,60}without|not eligible for .{0,30}sponsorship|do you require work authorization"),
    ("sponsor", r"\b(require|need)\b.{0,80}sponsor|sponsor.{0,40}(require|need)"),
    ("visa_type", r"\b(visa|immigration|work authorization|citizenship) (status|type|category|class)|what (kind|type)( of)? (visa|sponsorship|work auth)|which visa|current (visa|immigration)"),
    ("sponsor", r"sponsor|h-?1b\b|require (a )?(work )?(visa|work authorization|work permit|immigration)|need (a )?(visa|work permit)|immigration (support|assistance)"),
    ("authorized", r"\b(authoriz|authoris|eligib|legal(ly)?( right)?|right to|permitted|lawful)\w*\b.{0,60}\bwork\b|work (authorization|eligibility|permit)\b|legally (work|employ)"),
    ("citizenship", r"\b(citizenship|nationality|country of (birth|citizenship))\b"),
    # about them (voluntary)
    ("veteran", r"veteran|military|armed forces"), ("disability", r"disabilit"), ("race", r"^race"), ("latino", r"hispanic|latin[oax]"),
    ("orientation", r"sexual orientation|lgbt|queer"), ("transgender", r"transgender|trans\b"), ("gender", r"\bgender\b|^sex$|\bsex\b(?!ual)"),
    ("race", r"\b(race|racial|ethnic\w*)\b"), ("birth", r"date of birth|birth ?date|\bdob\b"), ("age18", r"\b(18|eighteen)\b.{0,30}(years|age|older)|at least 18|legal(ly)? .{0,12}age"),
    ("first_gen", r"first.generation"),
    # studies
    ("languages", r"^(?!.*\b(programming|coding|scripting|computer)\b)(languages?$|.*\b(which|what|other|spoken|foreign) languages?\b|.*\blanguages? (you |do you |that you )?(speak|spoken|known)\b|.*\blanguages?\b.{0,20}(fluen|proficien))"),
    ("skills", r"^((your|technical|key|relevant|core|professional) )*skills?$|^(please )?(list|add|enter|type to add) .{0,25}\bskills\b|programming languages"),
    ("gpa", r"\bgpa\b|grade point|cgpa"), ("transcript", r"transcript"),
    ("grad_date", r"(graduat\w+|completion|degree) (date|year|month|term)|(expected|anticipated|when).{0,30}graduat|date of graduation|graduat\w+.{0,25}(date|year)"),
    ("school", r"which (university|school|college|institution)"),
    ("enrolled", r"(currently|presently|actively) (enrolled|pursuing|a student|studying|attending)|are you (a |an )?(current )?(student|enrolled)|returning to (school|your)"),
    ("grad_year", r"(what|which) year.{0,20}graduat|graduation year"), ("gre", r"\bgre\b"), ("sat", r"\b(sat|act)\b score"),
    ("degree", r"\b(degree|level of education|education level|highest.{0,20}education|qualification)\b"),
    ("major", r"\b(major|discipline|field of study|area of study|concentration|course of study|program of study)\b"),
    ("school", r"\b(school|university|college|institution|alma mater)\b"),
    # work
    ("worked_here", r"employment history$|been employed, or|\b(ever|previously|currently|before|former|past|current)\b.{0,70}\b(work(ed)?|employ(ed|ee)?|intern(ed)?|contractor)\b.{0,60}\b(for|at|with|by|of|here)\b|(former|previous|current or former).{0,30}employee|been employed by|worked (at|for|with)"),
    ("applied_before", r"(applied|interviewed) .{0,40}(before|previously|past|here|with us|at)|(previously|ever) (applied|interviewed)"),
    ("contact_employer", r"contact your (current|previous|present)"), ("employer", r"\b(employer|company)( name)?\b"), ("job_title", r"\b(job|current|position|recent|previous) (title|role)|^title$|^role$"),
    ("years", r"(how many )?years.{0,25}experience"),
    ("salary", r"salary|compensation|pay (rate|expect|range)|hourly rate|desired pay|expected pay"),
    ("start_date", r"\b(start|begin|join|end)\b.{0,20}\b(date|work|when)|when (can|could|would|are) you.{0,30}(start|begin|join|available)|availab\w+ (to start|date|from)|earliest.{0,20}(start|date|availab)|notice period"),
    ("term", r"(which|what|preferred|internship).{0,20}(term|season|semester|cohort|dates)"),
    ("work_address", r"address from which you plan"), ("relocate_help", r"relocation (assistance|support|package)|require relocation|plans? to relocate"),
    ("relocate", r"relocat|willing to move"), ("lives_in", r"do you (currently )?(live|reside) in|are you (currently )?(located|residing|based|living) (in|within)"),
    ("onsite", r"\b(on-?site|in-?office|in person|hybrid|commut|days (a|per) week)\b"), ("travel", r"\btravel\b"),
    ("work_from", r"where (do|will|would) you (intend|plan|want|like).{0,12}(on )?work|work(ing)? from which|preferred (office|location)"),
    ("referred", r"\breferr(ed|al)\b|who (told|recommended)"), ("source", r"how (did )?you (first )?(hear|heard|learn|find|found|discover|come across)|where did you (hear|find|see)|(application|candidate|referral) source|^source$"),
    # where
    ("permanent", r"permanent (legal |home |mailing )?address"),
    ("street2", r"(address|street).{0,8}(line )?(2|two)\b|\b(apt|suite|unit)\b"), ("street", r"\b(street|address( line)?( 1| one)?|mailing address|home address)\b(?!.*e-?mail)"),
    ("zip", r"\b(zip|postal)\b|\bpost ?code\b"), ("location", r"\bcity (and|&|,) (state|province)|city, state"),
    ("country", r"^country\b"), ("state", r"\b(state|province|region)\b(?!ment)"), ("county", r"\bcounty\b"),
    ("country", r"\bcountry\b"), ("city", r"^(city|town)\b|\bcity\b(?!.*(state|country))"), ("location", r"\b(location|where are you (based|located)|current(ly)? (reside|live|based|located)|city)\b"),
    # files and letters
    ("cover_letter", r"(cover(ing)?|motivation|application|introduction|introductory) letter|letter of (interest|motivation|introduction|application)"),
    ("resume", r"\bresume\b|\brésumé\b|\bcv\b|curriculum"), ("statement", r"statement of purpose|personal statement|research statement|\bsop\b"),
    ("lor", r"(letters?|statement)s? of recommendation|recommendation letter|reference letter"),
    ("degree_file", r"(diploma|degree|provisional) (certificate|scan|copy)|certificates?\b"),
    ("additional", r"^(additional (information|comments|documents?|files?)|anything else|comments|notes|other (information|documents?|attachments?))"),
    # agreements
    ("signature", r"signature|sign (here|below)|type your (full )?name"), ("today", r"^(today'?s? ?date|date( signed)?|signature date)$"),
    ("marketing", r"newsletter|marketing|talent (community|pool|network)|job alerts|future (openings|opportunities|roles)|keep me (informed|updated)|receive (updates|emails|communications)|stay in touch"),
    ("consent", r"\b(i|have you) (have )?(read|agree|accept|acknowledge|consent|understand|certify|confirm|authorize)|privacy (policy|notice|statement)|terms (and|&|of)|acknowledge|gdpr|data (processing|protection)|processing of personal data|consent (to|for)|application consent|receipt of"),
    ("full_name", r"\b(full|legal|your|candidate|applicant)( legal| full)? name\b|^name\b"),
]
RULES = [(k, re.compile(p, re.I)) for k, p in RULES]
FILES = {"resume", "cover_letter", "transcript", "statement", "lor", "degree_file"}
OWNER_ONCE = {"pronouns", "gender", "race", "latino", "disability", "orientation", "transgender", "first_gen", "sms", "birth"}   # asked once, then used everywhere
VARIES = {"salary", "start_date", "term", "onsite", "travel", "noncompete", "export", "years", "no_sponsor", "relocate_help", "work_address", "contact_employer",
          "work_from", "applied_before", "sat", "permanent"}                   # depends on the job: always the owner's call, last answer offered
AUTO = {"given-name": "first_name", "family-name": "last_name", "email": "email", "tel": "phone", "street-address": "street", "address-line1": "street",
        "address-line2": "street2", "address-level2": "city", "address-level1": "state", "postal-code": "zip", "country": "country", "country-name": "country", "name": "full_name"}
STATES = {"AL": "Alabama", "AK": "Alaska", "AZ": "Arizona", "AR": "Arkansas", "CA": "California", "CO": "Colorado", "CT": "Connecticut", "DE": "Delaware", "FL": "Florida", "GA": "Georgia", "HI": "Hawaii", "ID": "Idaho", "IL": "Illinois", "IN": "Indiana", "IA": "Iowa", "KS": "Kansas", "KY": "Kentucky", "LA": "Louisiana", "ME": "Maine", "MD": "Maryland", "MA": "Massachusetts", "MI": "Michigan", "MN": "Minnesota", "MS": "Mississippi", "MO": "Missouri", "MT": "Montana", "NE": "Nebraska", "NV": "Nevada", "NH": "New Hampshire", "NJ": "New Jersey", "NM": "New Mexico", "NY": "New York", "NC": "North Carolina", "ND": "North Dakota", "OH": "Ohio", "OK": "Oklahoma", "OR": "Oregon", "PA": "Pennsylvania", "RI": "Rhode Island", "SC": "South Carolina", "SD": "South Dakota", "TN": "Tennessee", "TX": "Texas", "UT": "Utah", "VT": "Vermont", "VA": "Virginia", "WA": "Washington", "WV": "West Virginia", "WI": "Wisconsin", "WY": "Wyoming", "DC": "District of Columbia"}
DECLINE = re.compile(r"\b(decline|prefer not|do(n'?t| not) (wish|want)|choose not|not to (say|answer|disclose|identify|self))", re.I)


def norm(s: str) -> str:
    s = re.sub(r"[*✱]|\((required|optional)\)", " ", s or "", flags=re.I)
    return re.sub(r"\s+", " ", s).strip(" :.-").strip()


def key_of(f: dict) -> str:
    """What a field is asking for, or "" when no rule knows."""
    if f.get("_key"):                                   # settled in the crew's huddle
        return f["_key"]
    label = norm(f.get("label", ""))
    if f.get("kind") == "file":
        order = [("cover_letter", RULES), ("transcript", RULES), ("statement", RULES), ("lor", RULES), ("resume", RULES), ("degree_file", RULES)]
        for k, _ in order:
            if any(rx.search(label) or rx.search(f.get("name", "")) for kk, rx in RULES if kk == k):
                return k
        return "file"
    if (k := AUTO.get((f.get("auto") or "").split(" ")[-1])) and len(label) < 60:
        return k
    if f.get("kind") == "email":
        return "email"
    if f.get("kind") == "tel" and not re.search(r"\bext", label, re.I):
        return "phone"
    first = next((k for k, rx in RULES if rx.search(label)), "")
    if first == "followup" and re.match(r"if (yes|so)\b", label, re.I) and re.search(r"\bvisa (status|type|category|do you)", label, re.I):
        first = "visa_type"
    if first in ("country", "state", "city", "location") and re.search(r"\b(citizens?(hip)?|passport|national(s|ity)?|born|birth)\b", label, re.I):
        # where they live is not what they are a citizen of (a practice form got "United States", 2026-12-26)
        if re.match(r"(are|do|have|is|were|did|will) ", label, re.I) or re.search(r"\b(born|birth)\b", label, re.I):
            return ""                                    # the owner says; what practice taught her would guess "country" too
        first = "citizenship"
    long_question = len(label.split()) > 14
    # Short-fact rules mustn't grab a long question that merely mentions the word ("...the company's location...").
    if long_question and first in {"employer", "city", "state", "country", "location", "phone", "email", "school", "degree", "major", "job_title", "portfolio",
                                   "resume", "cover_letter", "full_name", "first_name", "last_name", "street", "zip", "linkedin", "github", "years", "age18", "additional"} \
            and not re.match(r"(what|please (enter|provide|share|indicate|list)|enter|provide|if you have)", label, re.I):
        return ""
    if not first and len(label) < 4 and f.get("placeholder"):
        first = next((k for k, rx in RULES if rx.search(norm(f["placeholder"]))), "")
    if not first:                                       # a wording no rule knows: what practice and the owner taught the crew (lulu/crew.py)
        from . import crew
        first = crew.key(f)
    return first


# ---------------------------------------------------------------- the owner's facts
def _history() -> list[dict]:
    """Jobs: [{title, company, place, start, end, text}], newest first, protected work out. From profile.yaml
    `experience` when the owner has filled it in (exact dates and places), otherwise read off the resume."""
    from . import resume
    mine = [e for e in (store.profile().get("experience") or []) if isinstance(e, dict) and e.get("company")]
    if mine:
        return [{"company": str(e.get("company") or ""), "title": str(e.get("title") or ""), "place": str(e.get("location") or ""),
                 "start": str(e.get("start") or ""), "end": "Present" if e.get("current") else str(e.get("end") or ""),
                 "text": str(e.get("description") or "")}
                for e in mine if not confidential.is_confidential(" ".join(str(v) for v in e.values()))]
    try:
        src = resume.redacted_html()
    except Exception:
        return []
    m = re.search(r"<h2[^>]*>\s*Experience\s*</h2>(.*?)(?=<h2|\Z)", src, re.S | re.I)
    out = []
    for block in re.split(r'(?=<div class="row">)', m.group(1) if m else ""):
        txt = [" ".join(re.sub(r"<[^>]+>", " ", x).replace("&mdash;", "-").replace("&ndash;", "-").replace("&amp;", "&").replace("&nbsp;", " ").split())
               for x in re.split(r"</(?:span|div|li|p)>", block)]
        txt = [t for t in txt if t]
        d = re.search(r"([A-Z][a-z]{2}\w* \d{4})\s*-\s*([A-Z][a-z]{2}\w* \d{4}|Present)", " ".join(txt))
        if not d or " - " not in txt[0]:
            continue
        company, rest = txt[0].split(" - ", 1)
        title, _, place = rest.partition(" , ") if " , " in rest else rest.partition(", ")
        body = " ".join(t for t in txt[1:] if d.group(0) not in t)
        if not place.strip(" ,") and (pm := re.match(r"^,\s*(.+?,\s*[A-Z][A-Za-z]+)\s+(.*)", body, re.S)):
            place, body = pm.group(1), pm.group(2)              # ", Nichols College, MA Taught..." -> the place, then the text
        if confidential.is_confidential(" ".join(txt)):
            continue
        out.append({"company": company.strip(), "title": re.sub(r"\s*" + re.escape(d.group(0)), "", title).strip(" ,"),
                    "place": re.sub(r"\s*" + re.escape(d.group(0)), "", place).strip(" ,"), "start": d.group(1), "end": d.group(2), "text": body})
    return out


def facts() -> dict:
    p = store.profile()
    me, wa = p.get("personal") or {}, p.get("work_authorization") or {}
    ad, links, eeo = me.get("current_address") or {}, p.get("links") or {}, p.get("eeo") or {}
    jobs = p.get("job_search") or {}
    first, _, last = str(me.get("full_name") or "").partition(" ")
    edu = []
    for e in p.get("education") or []:
        g = str(e.get("gpa") or "")
        g = str((store.load("grades") or {}).get("gpa") or "") if "grades.json" in g else (re.match(r"[\d.]+", g) or [""])[0]
        deg = re.sub(r"\s*\([^)]*\)", "", str(e.get("degree") or ""))
        m = re.match(r"(Ph\.?D\.?|M\.?\s?S\.?|M\.?Eng|B\.?\s?Tech\.?|B\.?\s?S\.?|B\.?E\.?|M\.?A\.?|B\.?A\.?)\s*(?:in\s+)?(.*)", deg)
        lvl = m.group(1).replace(".", "").replace(" ", "").lower() if m else ""
        edu.append({"school": re.sub(r"\s*\([^)]*\)", "", str(e.get("school") or "")), "degree": deg, "gpa": g, "major": m.group(2) if m else deg, "major_also": [str(x) for x in e.get("major_also") or []],
                    "level": "PhD" if lvl == "phd" else "Master's" if lvl[:1] == "m" else "Bachelor's" if lvl[:1] == "b" else deg,
                    "start": str(e.get("start") or ""), "end": re.sub(r"\s*\(.*", "", str(e.get("end") or "")), "current": "expected" in str(e.get("end"))})
    yn = lambda s: "Yes" if str(s).strip().lower().startswith(("yes", "true")) else "No" if str(s).strip().lower().startswith(("no", "false")) else ""
    city, st = str(ad.get("city") or ""), str(ad.get("state") or "")
    street, _, street2 = str(ad.get("street") or "").partition(", ")
    return {"first_name": first, "last_name": last, "full_name": me.get("full_name"), "signature": me.get("full_name"), "middle_name": SKIP, "suffix": SKIP,
            "preferred_name": me.get("preferred_name") or first, "preferred_last": last, "name_pronounce": SKIP, "email": me.get("email"), "phone": me.get("phone"),
            "phone_type": me.get("phone_type") or "Mobile", "phone_code": me.get("phone_code") or "United States (+1)", "phone_ext": SKIP, "county": SKIP, "scholar": SKIP, "twitter": SKIP,
            "street": street, "street2": street2 or SKIP, "city": city, "state": STATES.get(st, st), "zip": str(ad.get("zip") or "").zfill(5) if ad.get("zip") else "",
            "country": ad.get("country"), "location": ", ".join(x for x in (city, STATES.get(st, st), ad.get("country")) if x),
            "linkedin": re.sub(r"^(https?://)?(www\.)?linkedin\.com", "https://www.linkedin.com", links.get("linkedin") or "") or None, "github": links.get("github"), "portfolio": links.get("portfolio"), "website": links.get("portfolio"),
            "authorized": yn(wa.get("authorized_to_work_in_us")), "sponsor": yn(wa.get("requires_sponsorship_now_or_future")),
            "visa_type": wa.get("us_visa"), "citizenship": me.get("citizenship"), "citizen": "No" if me.get("citizenship") and "United States" not in str(me["citizenship"]) else "",
            "clearance": "No" if yn(wa.get("us_person_itar_ear")) == "No" else "", "export_person": yn(wa.get("us_person_itar_ear")), "homes": _homes(me),
            "relocate": yn(wa.get("willing_to_relocate")), "veteran": eeo.get("veteran_status"), "gender": eeo.get("gender"), "race": eeo.get("race_ethnicity"),
            "disability": eeo.get("disability"), "pronouns": me.get("pronouns"), "birth": me.get("date_of_birth"), "relatives": me.get("relatives_at_employer"), "latino": eeo.get("hispanic_latino"), "age18": "Yes" if edu else "",
            "declarations": p.get("declarations") or {}, "told": p.get("standing_answers") or [], "education": edu, "history": _history(), "today": store.today(), "source": jobs.get("heard_about") or "Company website",
            "languages": [str(x) for x in me.get("languages") or []], "skills": [str(x) for x in p.get("skills") or []], "skills_more": store.more_skills(), "referred": "No", "marketing": "No", "sms": None}


# ---------------------------------------------------------------- memory of the owner's answers
def _mem() -> dict:
    m = store.load("answers") or {}
    return {"keys": m.get("keys") or {}, "labels": m.get("labels") or {}}


def _label_key(label: str) -> str:
    return re.sub(r"[^a-z0-9 ]", "", norm(label).lower())[:200]


def remember(f: dict, value: str) -> None:
    """Keep an answer the owner gave. Declarations (NEVER) aren't kept: they're asked every time."""
    k = key_of(f)
    if not value or k in ("never", "relatives", "followup", "code") or f.get("kind") in ("password", "file", "textarea"):
        return
    m = _mem()
    if k in OWNER_ONCE:
        m["keys"][k] = value
    else:
        m["labels"][_label_key(f["label"])] = value
        if k in ("salary", "start_date", "term", "travel"):
            m["keys"]["last:" + k] = value
    store.save("answers", m)


def _availability(f: dict, role: str) -> str:
    """When the owner can start, from the profile, for this kind of job. Only ever offered, never sent unasked."""
    if re.search(r"\bend\b", norm(f["label"]), re.I):
        return ""
    jobs = store.profile().get("job_search") or {}
    when = str(jobs.get("internship_start" if re.search(r"\bintern|co-?op", role, re.I) else "full_time_start") or "")
    if not when:
        return ""
    dated = f.get("kind") in ("date", "month") or re.search(r"mm|yyyy", f"{f['label']} {f.get('placeholder', '')}", re.I)
    if re.match(r"(now|immediately|any ?time)", when, re.I):
        return "Immediately" if not dated else store.today()[:7] if f.get("kind") == "month" else as_day(store.today(), {"kind": "", **f})
    return as_date(when, {"kind": "text", **f})


_INTERN = re.compile(r"\bintern(ship)?s?\b|\bco-?op\b", re.I)
_ACADEMIC = re.compile(r"\bph\.?\s?d\b(?!.{0,20}intern)|\bdoctoral\b|\bRA\b|research assistant|postdoc|fellowship", re.I)
_YES_NO = re.compile(r"^(are|can|could|do|does|will|would|is|have) ", re.I)


def _start(f: dict, role: str) -> str:
    """The start date, sent without asking once the owner has said so (job_search.start_date_ok). "" = ask."""
    jobs, lab = store.profile().get("job_search") or {}, norm(f["label"])
    if not jobs.get("start_date_ok") or not role or len(lab.split()) > 14 or _YES_NO.match(lab):
        return ""
    if _ACADEMIC.search(role) and not _INTERN.search(role):
        return ""
    v = _availability(f, role)
    s = re.search(r"\b(spring|summer|fall|autumn|winter)\s+(20\d\d)", role, re.I)
    if s and _INTERN.search(role) and v and v != "Immediately":            # a date box for a "Summer 2027" internship: that season, not today
        mo = {"spring": 1, "summer": 6, "winter": 1}.get(s.group(1).lower(), 9)
        if f"{s.group(2)}-{mo:02d}" > store.today()[:7]:
            v = as_date(f"{FULL[mo - 1]} {s.group(2)}", {"kind": "text", **f})
    return v


def _amounts(text: str) -> list[float]:
    return [float(n.replace(",", "")) * (1000 if k else 1) for n, k in re.findall(r"(\d[\d,]*(?:\.\d+)?)\s*(k\b)?", text or "", re.I) if n.strip(",")]


def posted_pay(posting: str, hourly: bool) -> tuple[float, float] | None:
    """The pay range the posting itself gives, for this kind of pay."""
    lo, hi = (12, 200) if hourly else (30_000, 600_000)
    found = []
    for m in re.finditer(r"\$\s?\d[\d,.]*\s?k?|\b\d[\d,.]*\s?k?\s?(?:USD\b|(?=(?:-|–|—|to)\s?\$?\d[\d,.]*\s?k?\s?USD\b))|\bUSD\s?\d[\d,.]*\s?k?", posting or "", re.I):
        around = posting[m.end():m.end() + 45].lower()
        if re.match(r"\s*(m|b|million|billion)\b", around):              # "we raised $150 million"
            continue
        if hourly and not re.search(r"hour|/ ?hr|\bhr\b", around) and not re.search(r"hourly|per hour", posting[max(0, m.start() - 60):m.start()], re.I):
            continue
        found += [a for a in _amounts(m.group(0)) if lo <= a <= hi]
    return (min(found), max(found)) if found else None


def _pay(f: dict, role: str, posting: str) -> str:
    """The pay to ask for: the owner's figure (job_search.pay), kept inside the range the posting gives. "" = ask."""
    pay, lab = (store.profile().get("job_search") or {}).get("pay") or {}, norm(f["label"])
    said = f"{lab} {f.get('placeholder', '')} {f.get('help', '')}"
    if not isinstance(pay, dict) or not role or len(lab.split()) > 14 or _YES_NO.match(lab) or f["kind"] in ("check", "checks") \
            or re.search(r"\b(current(ly)?|previous|past|history|last|present|bonus|equity|stock|minimum|lowest)\b", lab, re.I):
        return ""
    if m := re.search(r" - (currency|frequency|pay period|period|per|rate type)$", lab, re.I):      # one question in three boxes: the figure goes in the third
        want = (r"^us\s?d\b|^us dollar|^\$" if m.group(1).lower() == "currency" else r"^(hourly|per hour|hour)\b" if _INTERN.search(role) else r"^(yearly|annual(ly)?|per year|year)\b")
        amount = _pay({**f, "label": lab[:m.start()], "kind": "number", "options": []}, role, posting)
        hits = [o for o in f.get("options") or [] if re.search(want, o.strip(), re.I)]
        return hits[0] if amount and len(hits) == 1 else ""
    if re.search(r"[€£₹]|\b(CAD|EUR|GBP|INR|CHF|SGD|AUD)\b", said + " " + (posting or "")):
        return ""                                                          # the figures are US dollars
    intern = bool(_INTERN.search(role))
    if not intern and (_ACADEMIC.search(role) or not re.search(r"full.?time", role, re.I)):
        return ""                                                          # a PhD's stipend is set by the school; part-time or contract: the owner's call
    if re.search(r"\b(year|annual|yearly|annum|month)", said, re.I) if intern else re.search(r"\b(hour|month)", said, re.I):
        return ""
    want = pay.get("internship_hourly" if intern else "full_time_yearly")
    if not isinstance(want, (int, float)) or isinstance(want, bool):
        return ""
    if r := posted_pay(posting, intern):
        want = min(max(want, r[0]), r[1])
    n = f"{want:g}" if intern else f"{want:.0f}"
    if f.get("options"):                                                   # "$50 - $60": the one it falls in
        hits = [o for o in f["options"] if len(a := _amounts(o)) == 2 and a[0] <= want <= a[1]]
        return hits[-1] if hits and len(hits) <= 2 else ""
    if f["kind"] != "text" and f["kind"] != "textarea" or re.search(r"numbers? only|numeric|digits|\bUSD\b|\$", said, re.I):
        return n
    return f"${n} per hour, flexible" if intern else f"${want:,.0f} per year, flexible"


def suggestion(f: dict, role: str = "") -> str:
    """What the owner said last time to the same (or same kind of) question, to offer again.
    role: the job's title and kind, so a first start date can come from the profile."""
    k = key_of(f)
    if k in ("never", "relatives", "code"):
        return ""
    m = _mem()
    v = m["labels"].get(_label_key(f["label"])) or m["keys"].get("last:" + k if k in VARIES else k) or ""
    if k == "start_date" and (mine := _availability(f, role)):          # internships and full-time jobs differ: the profile knows, the last answer doesn't
        v = mine
    return "" if v and f.get("options") and choose(str(v), f["options"]) is None else v


# ---------------------------------------------------------------- deciding
_WHICH = re.compile(r"\b(\d)\b")


def _entry(f: dict, items: list[dict]) -> dict | None:
    """Which job/school a repeated block is about ("Education 2" -> the second)."""
    named = re.search(r"edu|school|degree|experience|employ|job|work|history", f"{f.get('section')} {f.get('name')}", re.I)      # "cf[1]" alone is only a box's number
    m = _WHICH.search(f.get("section") or "") if named else None
    m = m or (re.search(r"[-_\[](\d)(?:[-_\]]|$)", f.get("name") or "") if named else None)     # title-1, employer_0, jobs[2][title]
    i = (int(m.group(1)) - (1 if _WHICH.search(f.get("section") or "") else 0)) if m else 0
    return items[i] if 0 <= i < len(items) else None


MONTHS = "jan feb mar apr may jun jul aug sep oct nov dec".split()
FULL = "January February March April May June July August September October November December".split()


def as_date(when: str, f: dict) -> str:
    """ "May 2027" the way this field wants it."""
    m = re.search(r"([A-Z][a-z]{2})[a-z]*\.?\s+(\d{4})", when or "")
    if not m and re.fullmatch(r"\s*\d{4}\s*", when or ""):                 # only the year is known: never make up a month
        lab = norm(f["label"] + " " + f.get("placeholder", "")).lower()
        return "" if f["kind"] in ("date", "month") or re.search(r"\bmonth\b|mm", lab) else when.strip()
    if not m:
        return when
    mo, yr, lab = MONTHS.index(m.group(1).lower()) + 1, m.group(2), norm(f["label"] + " " + f.get("placeholder", "")).lower()
    if re.search(r"\bmonth\b", lab) and not re.search(r"\byear\b|yy", lab):
        return FULL[mo - 1] if f["kind"] in ("select", "combo") else f"{mo:02d}"
    if re.search(r"\byear\b", lab) and not re.search(r"\bmonth\b|mm", lab):
        return yr
    if f["kind"] == "date":
        return f"{yr}-{mo:02d}-15"
    if f["kind"] == "month":
        return f"{yr}-{mo:02d}"
    if "mm/dd" in lab:
        return f"{mo:02d}/15/{yr}"
    if re.search(r"mm ?/ ?yy", lab):
        return f"{mo:02d}/{yr}"
    return f"{FULL[mo - 1]} {yr}"


LEGAL = {"authorized", "sponsor", "no_sponsor", "citizen", "clearance", "export", "noncompete", "relatives", "consent", "signature", "never", "birth"}


def still_there(f: dict, F: dict) -> bool:
    """An end date in the block of a job the applicant still holds: empty is right, nothing to ask."""
    lab, sec = norm(f["label"]).lower(), (f.get("section") or "").lower()
    if not re.search(r"\b(end|to|until)\b", lab) or re.search(r"\?", lab):
        return False
    job = _entry(f, F["history"]) if re.search(r"experience|employment|work history", sec) else None
    b = f.get("block")
    if not job and b and b[0] == "history" and 0 <= b[1] < len(F["history"]):
        job = F["history"][b[1]]
    return bool(job) and job["end"] == "Present"


COUNTRIES = r"afghanistan|belarus|burma|myanmar|china|crimea|cuba|donetsk|iran|iraq|lebanon|libya|luhansk|north korea|pakistan|russian? ?(federation)?|sudan|syria|ukraine|venezuela|yemen|zimbabwe"
_US_STATUS = re.compile(r"u\.?s\.? citizen|united states citizen|citizen of the (u\.?s|united states)", re.I)


def _homes(me: dict) -> list[str]:
    """The countries the owner's saved details tie them to: citizenship and both addresses."""
    out = [str(me.get("citizenship") or "")]
    for k in ("current_address", "permanent_address"):
        a = me.get(k)
        out.append(str(a.get("country") or "") if isinstance(a, dict) else str(a or "").split(",")[-1])
    return [norm(x).lower().strip(" .") for x in out]


def _major(e: dict, opts: list[str]) -> str:
    """This degree's subject, or the first of the owner's own stand-ins (`major_also` in its education entry) a list offers."""
    return next((x for x in [e["major"], *(e.get("major_also") or [])] if opts and choose(x, opts) is not None), e["major"])


def _told(f: dict, F: dict, k: str, role: str = ""):
    """profile.yaml `standing_answers`: [{questions: [...], answer: ...}], the owner's own answers to questions that come back
    on many forms. Used only for the same question (every word, capitals and punctuation aside), and only when the
    form offers that answer. An answer may differ by kind of job: {internship: ..., full_time: ...}; a job that is
    clearly neither gets none. Agreements, signatures and criminal-record questions aren't answered from here."""
    if k in ("consent", "signature", "never", "code", "blank_box", "marketing") or f["kind"] in ("file", "check", "password"):
        return None
    plain = lambda s: " ".join(re.findall(r"[a-z0-9]+", norm(str(s)).lower()))
    lab = plain(f["label"])
    hit = next((x for x in F.get("told") or [] if isinstance(x, dict) and x.get("answer") not in (None, "") and lab and lab in [plain(q) for q in x.get("questions") or []]), None)
    if not hit:
        return None
    v = hit["answer"]
    if isinstance(v, dict):
        v = v.get("internship") if _INTERN.search(role) else v.get("full_time") if re.search(r"full.?time", role, re.I) and not _ACADEMIC.search(role) else None
        if v in (None, ""):
            return None
    v = {True: "Yes", False: "No"}[v] if isinstance(v, bool) else v
    opts = f.get("options") or []
    if isinstance(v, list):
        picks = [opts[i] for x in v if (i := choose(str(x), opts)) is not None]
        return picks if f["kind"] == "checks" and picks and len(picks) == len(v) else None
    if opts:
        return opts[i] if (i := choose(str(v), opts)) is not None else None
    return str(v)


def _status(f: dict, F: dict) -> str:
    """Plain facts about citizenship that need no signature: "Are you a U.S. citizen, permanent resident, refugee or
    asylee?" and "Are you a citizen or resident of Cuba, Iran, ...?". "" = not this, or not sure. Statements to
    acknowledge or sign, licences and "when did you obtain it" stay with the owner."""
    lab = " ".join(norm(f["label"]).split())
    if not f.get("options") or not re.match(r"(are|do) you\b", lab, re.I) or len(lab) > 420 or lab.count("?") > 1 \
            or re.search(r"\b(licen[cs]e|certif|acknowledg|agree|understand|not|except|other than|unless|sponsor|obtain|ever|dual)\b", lab, re.I):
        return ""
    if _US_STATUS.search(lab) and re.search(r"permanent resident|green card", lab, re.I) and re.search(r"refugee|asyl", lab, re.I):
        return "No" if F.get("export_person") == "No" else ""        # exactly what a U.S. person is
    m = re.match(r"are you (currently )?an? [\w ,/]*\b(citizen|national|resident)\b[\w ,/]* of (?P<where>.+)$", lab, re.I)
    if not m:
        return ""
    where, homes = m["where"], F.get("homes") or []
    left = re.sub(rf"\b({COUNTRIES})\b|\b(any of|the|following|countries|region|regions|of|or|and|in|so-called|people'?s republic|republic)\b|[^\w]", " ", where, flags=re.I)
    if left.strip() or not re.search(COUNTRIES, where, re.I) or len(homes) != 3 or not all(homes):
        return ""                                            # a country this doesn't know, or a fact that isn't saved
    if re.search(rf"\b{re.escape(homes[0])}\b", where, re.I):
        return "Yes"
    if any(re.search(rf"\b{re.escape(h)}\b", where, re.I) for h in homes[1:]):
        return ""                                            # lives or lived there: the owner says which status
    return "No"


def _repeated(f: dict, F: dict) -> object | None:
    """Fields inside a "Work experience" or "Education" block."""
    sec, lab = (f.get("section") or "").lower(), norm(f["label"]).lower()
    job = _entry(f, F["history"]) if re.search(r"experience|employment|work history", sec) else None
    edu = _entry(f, F["education"]) if re.search(r"education|school|academic", sec) else None
    b = f.get("block")
    if not (job or edu) and b and re.fullmatch(r"(month|year|from|to|(start|end) date( (month|year))?)", lab):   # by the box above it
        items = F.get(b[0]) or []
        e = items[b[1]] if 0 <= b[1] < len(items) else None
        job, edu = (e, None) if b[0] == "history" else (None, e)
    e = job or edu
    if not e:
        return None
    if lab.rstrip().endswith("?") or len(lab.split()) > 7:      # a question, not part of the block ("authorized to work?" is no "To" date)
        return None
    rng = f.get("range") if re.fullmatch(r"(month|year)", lab) else ""
    if rng == "start" or re.search(r"\b(from|start|begin)", lab) or (re.fullmatch(r"(month|year)", lab) and re.search(r"from|start", sec)):
        return as_date(e["start"], f) if e["start"] else SKIP
    if rng == "end" or re.search(r"\b(to|end|until|graduat|complet)", lab) or (re.fullmatch(r"(month|year)", lab) and re.search(r"\bto\b|end", sec)):
        return SKIP if e["end"] == "Present" else as_date(e["end"], f)
    if job:
        if re.search(r"currently work|still work|present|current(ly)? (job|role|position|employ)", lab):
            return "yes" if job["end"] == "Present" else SKIP
        for rx, k in ((r"descri(ption|be)|responsib|duties|summary|achievement|accomplishment|what you did", "text"), (r"company|employer|organi[sz]ation", "company"),
                      (r"title|position|role|job function|^function$", "title"), (r"location|city|\bwhere\b", "place")):
            if re.search(rx, lab):
                return job[k] or SKIP
    return None


def answer(f: dict, F: dict, ctx: dict | None = None) -> Answer | object | None:
    """Answer | ASK (the owner must) | SKIP (leave empty) | None (no rule: the model may try).
    ctx: company, country, files {key: [paths]}, cover_letter, role (title and kind), posting (its text)."""
    ctx, k, lab, kind = ctx or {}, key_of(f), norm(f["label"]), f["kind"]
    opts, req = f.get("options") or [], f.get("required")
    mem = _mem()
    if f.get("unseen"):
        return SKIP                                             # Lac: no person sees this box (the owner's decision, 2026-12-24)

    def give(v, why="profile"):
        if v is SKIP:
            return SKIP
        if v in (None, ""):
            return ASK if req else SKIP
        if opts and kind != "check" and choose(str(v), opts) is None:
            from . import crew
            if (o := crew.picked(k, F.get(k), opts)):            # Haba: what the owner chose for this before
                return Answer(o, "you chose this before", k)
            return None if k not in OWNER_ONCE and k not in ("authorized", "sponsor", "citizen", "clearance") else ASK
        return Answer(v, why, k)

    if kind == "file" and not req and re.search(r"\bauto-?\s?fill\b", lab, re.I):
        return SKIP                                      # the site would type its own reading of the resume, and empty the real Resume box (Primordiant, 2026-12-26)
    if kind == "file":
        files = (ctx.get("files") or {}).get(k) if k in ("resume", "cover_letter") else None    # anything else: the owner picks
        return Answer(files, "your documents", k) if files else (ASK if req else SKIP)
    if req and (D := F.get("declarations")):    # legal questions the owner answered once for all
        from . import declare
        if (v := declare.say(f, F, D)) and (put := declare.pick(v, f)):
            return Answer(put, "your standing answer", k)
    if (v := _told(f, F, k, ctx.get("role", ""))) is not None:                    # the owner answered this very question once for all jobs
        return Answer(v, "your standing answer", k)
    if (v := _status(f, F)):                             # citizenship, from the saved facts (the owner's yes, 2026-12-26)
        return give(v)
    if k == "blank_box":                                 # it says to leave it empty: a person would
        return SKIP
    if k in ("start_date", "grad_date", "end_date", "") and (v := _repeated(f, F)) is not None:
        return give(v)                                   # "Start date month" inside a job block is that job's, not "when can you start"
    if k in ("never", "code"):
        return ASK if req or k == "code" else SKIP
    if k == "relatives":
        if str(F.get("relatives") or "").lower() not in ("none", "no") or kind == "check":
            return ASK if req else SKIP
        return give("No" if opts or kind in ("choice", "combo", "radio") else "None")
    if k == "birth" and F.get("birth"):                          # private: only where the form insists
        return give(as_day(str(F["birth"]), f)) if req else SKIP
    if k in VARIES:
        if k == "export" and opts and F["export_person"] == "No":
            i = [n for n, o in enumerate(opts) if re.search(r"\bnot an? .{0,3}u\.?s\.? person", o, re.I)]
            if len(i) == 1:
                return Answer(opts[i[0]], "profile", k)
        mine = _start(f, ctx.get("role", "")) if k == "start_date" else _pay(f, ctx.get("role", ""), ctx.get("posting", "")) if k == "salary" else ""
        if mine and req and (not opts or choose(mine, opts) is not None):       # only where the form insists
            return Answer(mine, "your standing answer", k)
        return ASK if req else SKIP
    if k not in LEGAL and (v := _repeated(f, F)) is not None:
        return give(v)
    if k == "followup":
        return None if req else SKIP
    if k in mem["keys"]:
        return give(mem["keys"][k], "remembered")
    edu = F["education"]
    if k in ("school", "degree", "major", "gpa", "grad_date"):
        e = _entry(f, edu) or (edu[0] if edu else None)
        if re.search(r"undergrad|bachelor", lab, re.I):
            e = next((x for x in edu if x["level"] == "Bachelor's"), e)
        elif re.search(r"\b(expected|anticipated|will you|do you expect)\b", lab, re.I):
            e = next((x for x in edu if x["current"]), e)
        if not e:
            return ASK if req else SKIP
        if k == "grad_date":
            if opts and not re.search(r"\bmonth\b(?!.*year)|\byear\b(?<!month.year)(?!.*month)", lab, re.I):
                return give(as_date(e["end"], {**f, "kind": "text", "label": "", "placeholder": ""}))
            return give(as_date(e["end"], f))
        if k == "degree":
            return give(e["level"] if opts or kind == "combo" or re.search(r"\b(level|type)\b", lab, re.I) else e["degree"])
        return give(_major(e, opts) if k == "major" else e[k])
    if k == "grad_year":
        return give(re.sub(r"\D+", "", edu[0]["end"])) if edu else ASK
    if k == "gre":
        i = next((n for n, o in enumerate(opts) if re.search(r"not take|n/?a|none", o, re.I)), None)
        return (Answer(opts[i], "profile", k) if i is not None else give("Not taken")) if "not taken" in str((store.profile().get("tests") or {}).get("gre")) else (ASK if req else SKIP)
    if k == "lives_in":
        place = re.split(r"(?:live|reside|located|residing|based|living) (?:in|within)", lab, flags=re.I)[-1]
        mine = [x for x in (F["city"], F["state"], F["country"]) if x]
        if any(re.search(rf"\b{re.escape(x)}\b", place, re.I) for x in mine) or re.search(r"\bU\.?S\.?(A\.?)?(?!\w)", place):
            return give("Yes")
        return give("No") if re.fullmatch(r"\W*(the )?[A-Z][\w. ]{1,30}\W*", place) else (ASK if req else SKIP)
    if k == "enrolled" and re.search(r"\bcanada|phd|ph\.d|doctora", lab, re.I):
        levels = {x["level"] for x in edu if x["current"]}
        if re.search(r"canada", lab, re.I) or re.search(r"complet", lab, re.I):
            return ASK if req else SKIP
        return give("Yes" if "PhD" in levels or ("Master's" in levels and re.search(r"master|\bms\b", lab, re.I)) else "No")
    if k == "enrolled" and opts and choose("Yes", opts) is None:
        return give(next((x["level"] for x in edu if x["current"]), None))
    if k == "enrolled":
        return give("Yes" if any(x["current"] for x in edu) else "No")
    abroad = re.search(r"\b(in|to) (the )?(canada|uk|united kingdom|poland|china|hong kong|singapore|germany|ireland|india|france|netherlands|australia|kuwait|mexico|japan|eu)\b", lab, re.I)
    if k in ("authorized", "sponsor", "relocate") and abroad:
        return ASK if req else SKIP
    if k == "relocate" and not (opts or kind in ("choice", "check", "combo") or re.match(r"(are|would) you", lab, re.I)):
        return ASK if req else SKIP
    if k in ("authorized", "sponsor") and ctx.get("country") and not re.search(r"united states|\bus\b|u\.s", ctx["country"], re.I):
        return ASK                                            # the profile only covers the US
    if k == "authorized" and re.search(r"based on|require|assistance", lab, re.I):
        return ASK if req else SKIP
    if k == "authorized" and re.search(r"without (the need for |requiring |any )?(sponsor|restriction)|unrestricted|any employer", lab, re.I):
        return ASK
    if k == "worked_here":
        co = (ctx.get("company") or "").lower()
        if co and any(co in h["company"].lower() for h in F["history"]):
            return ASK
        return give("No" if opts or kind in ("choice", "check", "combo") else "No, I have not worked there before.")
    if k == "applied_before":
        return ASK if req else SKIP
    if k == "employer":
        h = F["history"]
        return give(h[0]["company"]) if h and re.search(r"previous|recent|last", lab, re.I) else (ASK if req else SKIP)
    if k == "job_title":
        h = F["history"]
        return give(h[0]["title"]) if h and re.search(r"previous|recent|last", lab, re.I) else (ASK if req else SKIP)
    if k == "export":
        return give(F["export_person"]) if re.search(r"u\.?s\.? person", lab, re.I) and len(lab.split()) < 30 else ASK
    if k == "visa_type" and opts and (i := choose(str(F["visa_type"] or ""), opts)) is None:
        i = next((n for n, o in enumerate(opts) if re.search(r"\bf-?1\b|student visa", o, re.I)), None)
        return Answer(opts[i], "profile", k) if i is not None else ASK
    if k == "cover_letter":
        return Answer(ctx["cover_letter"], "cover letter", k) if ctx.get("cover_letter") and kind == "textarea" else SKIP if not req else None
    if k in ("consent",):
        if kind == "check":
            return Answer("yes", "consent", k)
        if len(opts) == 1:
            return Answer(opts[0], "consent", k)
        i = next((n for n, o in enumerate(opts) if re.search(r"^(yes|i (agree|acknowledge|accept|consent|confirm|have read|understand)|acknowledge|agree|accept|confirm)", o, re.I)), None)
        return Answer(opts[i], "consent", k) if i is not None else (ASK if req else SKIP)
    if k == "marketing":
        return give("No") if req and opts else SKIP
    if k == "source" and opts:
        i = next((n for want in (r"company (web)?site|career(s)? (page|site)|our website", r"job board|online|internet|website", r"^other") for n, o in enumerate(opts) if re.search(want, o, re.I)), None)
        return Answer(opts[i], "profile", k) if i is not None else None
    if k in ("languages", "skills"):
        mine = F[k]
        if not mine or kind == "combo":                          # search boxes take one at a time
            return ASK if req else SKIP
        if opts:
            hits = [o for o in opts if any(_n(o) == _n(x) for x in [*mine, *(F.get("skills_more") or [] if k == "skills" else [])])]
            return Answer(hits, "profile", k) if hits and kind == "checks" else (ASK if req else SKIP)
        return give(", ".join(mine))
    if k == "today":
        return give(as_day(F["today"], f))
    if k in OWNER_ONCE and not F.get(k):
        return ASK if req else SKIP
    if k == "additional":
        return SKIP if not req else None
    if k in F:
        v = F["location"] if k == "city" and kind == "combo" else F[k]       # city search boxes list "City, State, Country"
        if kind == "check":
            return Answer("yes", "profile", k) if v == "Yes" else SKIP
        if k in ("authorized", "sponsor", "citizen", "clearance", "relocate") and not opts and kind in ("text", "textarea"):
            wa = store.profile().get("work_authorization") or {}
            v = {"authorized": wa.get("authorized_to_work_in_us"), "sponsor": wa.get("requires_sponsorship_now_or_future")}.get(k) or v
        return give(v)
    if not k and len(opts) == 1 and re.match(r"i (acknowledge|accept|agree|consent|have read|understand)", opts[0], re.I) and not re.search(r"\bai\b|arbitrat", lab + opts[0], re.I):
        return Answer(opts[0], "consent", "consent")
    if not k and req and kind == "check" and re.search(r"\bi (certify|confirm|agree|acknowledge)", lab, re.I):
        return ASK
    return None if req or kind in ("textarea",) and re.search(r"\?|why|describe|tell us", lab, re.I) else SKIP if not k else (ASK if req else SKIP)


def as_day(today: str, f: dict) -> str:
    m = re.match(r"(\d{4})-(\d\d)-(\d\d)", today or "")
    return today if not m or f["kind"] == "date" else f"{m.group(2)}/{m.group(3)}/{m.group(1)}"


# ---------------------------------------------------------------- matching a fact to the options offered
_SAME = [("united states", "united states of america", "usa", "us", "u.s.", "united states (+1)", "+1", "us +1"), ("master's", "masters", "master", "master of science", "ms", "m.s.", "master's degree", "graduate", "masters degree"),
         ("bachelor's", "bachelors", "bachelor", "bachelor of science", "bs", "b.s.", "b.tech", "bachelor's degree", "bachelors degree", "undergraduate"), ("phd", "ph.d.", "doctorate", "doctoral degree", "doctor of philosophy (ph.d.)"),
         ("mobile", "cell", "mobile phone", "cell phone", "personal cell", "home cellular", "cellular", "mobile/cell"), ("male", "man", "m"), ("female", "woman", "f"),
         ("company website", "company's website", "careers page", "our careers page", "company careers page", "careers site", "career site", "our website", "company careers site", "careers website")]


def _n(s: str) -> str:
    s = re.sub(r"[^a-z0-9+ ]", "", re.sub(r"[-/–—]", " ", str(s).lower().replace("’", "'").replace("&", " and ")))
    return " ".join(s.split())                              # "Science & Engineering" = "Science and Engineering"


def _tok(s: str) -> set[str]:
    return {w.rstrip("s") for w in _n(s).split() if w not in ("the", "of", "a", "an", "and", "in", "i", "am", "to", "or", "my")}


def same_answer(value, have: str) -> bool:
    """What the page already shows means the same as the answer ("Home Cellular" = "Mobile",
    "United States of America (+1)" = "United States (+1)"): leave it as it is."""
    v, h = str(value or ""), str(have or "")
    if not v or not h or isinstance(value, list):
        return False
    if choose(v, [h]) is not None or _n(v) == _n(h):
        return True
    dv, dh = re.sub(r"\D", "", v), re.sub(r"\D", "", h)
    if len(dv) >= 10 and len(dh) >= 10 and dv[-10:] == dh[-10:] and not re.search(r"[a-z]", v + h, re.I):
        return True                                          # (508) 502-8692 = 5085028692
    if "," in v and "," in h and same_place(v, [h]) is not None:
        return True                                          # "Boston, MA, USA": the same city, state and country (the owner's yes, 2026-12-26)
    code = re.compile(r"\(\s*\+?\s*(\d{1,4})\s*\)|^\+(\d{1,4})$")
    a, b = code.search(v.strip()), code.search(h.strip())
    return bool(a and b and (a.group(1) or a.group(2)) == (b.group(1) or b.group(2)))


def own_street(F: dict):
    """choose() for a street box that suggests addresses while you type: only the owner's own address counts.
    The same street exists in other states (2026-12-26): the suggestion must name their ZIP, or their city and state."""
    zip5, city, state = str(F.get("zip") or "")[:5], _n(str(F.get("city") or "")), str(F.get("state") or "")
    short = next((k for k, v in STATES.items() if v.lower() == state.lower()), state)

    def pick(value: str, options: list[str]) -> int | None:
        street = _n(value)
        def own(o: str) -> bool:
            n = _n(o)
            if n == street:
                return True
            if not n.startswith(street + " "):
                return False
            rest = f" {n[len(street):].strip()} "
            zips = re.findall(r"\b\d{5}\b", rest)
            if zips:
                return zip5 in zips
            return bool(city) and f" {city} " in rest and any(s and f" {_n(s)} " in rest for s in (state, short))
        return next((i for i, o in enumerate(options) if own(o)), None)
    return pick


def same_place(value: str, options: list[str]) -> int | None:
    """"Boston, Massachusetts, United States" is "Boston, MA, USA": the same city, state and country, or None."""
    def parts(s: str) -> list[str]:
        out = [_n(x) for x in s.split(",") if x.strip()]
        out = [_n(STATES.get(x.upper(), x)) for x in out]
        return ["usa" if x in ("us", "usa", "united states", "united states of america") else x for x in out]
    want = parts(value)
    if len(want) < 2:
        return None
    hits = [i for i, o in enumerate(options) if (got := parts(o)) and got[0] == want[0] and len(got) > 1 and set(want[1:]) <= {*got, "usa"} and set(got[1:]) <= {*want, "usa"}]
    return hits[0] if len(hits) == 1 else None


def choose(value: str, options: list[str]) -> int | None:
    """The option that means `value`, or None when it isn't clear. Never picks a near miss."""
    v, os_ = _n(value), [_n(o) for o in options]
    if not v or not options:
        return None
    if v in os_:
        return os_.index(v)
    if len(ab := [i for i, o in enumerate(os_) if STATES.get(o.upper(), "").lower() == v]) == 1:
        return ab[0]
    for same in _SAME:
        s = [_n(x) for x in same]
        if v in s:
            hits = [i for i, o in enumerate(os_) if o in s] or [i for i, o in enumerate(os_) if any(len(x) > 3 and o.startswith(x) for x in s)]
            if hits:
                return hits[0]
    if v in ("yes", "no"):
        if any(re.match(r"yes\b.*\b(but|will|visa|require)", o) for o in os_) and sum(o.split()[:1] == ["yes"] for o in os_) > 1:
            return None
        hits = [i for i, o in enumerate(os_) if o.split()[:1] == [v]]
        if len(hits) == 1:
            return hits[0]
        if v == "no" and not hits:
            hits = [i for i, o in enumerate(os_) if re.match(r"(none|i (do|have|am|will) not|not |never)", o)]
        return hits[0] if len(hits) == 1 else None
    if DECLINE.search(value):
        hits = [i for i, o in enumerate(options) if DECLINE.search(o)]
        return hits[0] if hits else None
    if "not a protected veteran" in v or "not a veteran" in v:
        hits = [i for i, o in enumerate(os_) if re.search(r"\bnot\b.*veteran|^no\b|no military|never served", o) and not DECLINE.search(options[i])]
        return hits[0] if hits else None
    if "united states" in v.split(",")[-1] and len(v.split()) > 3 and not any(_n(value.split(",")[0]) in o for o in os_):
        return None                                                       # a city must match by city, not by country
    m = re.fullmatch(r"(?:([a-z]+) )?(\d{4})", v)                         # "may 2027" in "Spring 2027 (Jan - May)"
    if m:
        hits = [i for i, o in enumerate(os_) if m.group(2) in o]
        if len(hits) > 1 and m.group(1):
            mo = MONTHS.index(m.group(1)[:3]) + 1 if m.group(1)[:3] in MONTHS else 0
            term = "spring" if 1 <= mo <= 6 else "fall" if mo >= 9 else "summer"
            hits = [i for i in hits if m.group(1)[:3] in os_[i]] or [i for i in hits if term in os_[i]] or ([i for i in hits if "summer" in os_[i]] if mo in (5, 6) else [])
        return hits[0] if len(hits) == 1 else None
    starts = [i for i, o in enumerate(os_) if o.startswith(v + " ") or (v.startswith(o + " ") and len(o) > 3)]
    if len(starts) == 1:
        return starts[0]
    vt = _tok(value)
    scored = sorted(((len(vt & _tok(o)) / max(1, len(vt | _tok(o))), len(vt & _tok(o)) / max(1, len(vt)), -i) for i, o in enumerate(options)), reverse=True)
    best = scored[0]
    if (best[0] >= 0.6 or (best[1] == 1 and len(vt) > 1)) and (len(scored) == 1 or scored[1][:2] != best[:2] or best[1] == 1):
        return -best[2]
    return None
# Cups_Y1106
