"""Made-up job application forms for Lulu's nightly practice (lulu/formgym.py).

Every form is new: the questions job sites ask, in many wordings, in many kinds of boxes, laid out
in many ways, with the tricks real sites play (labels that aren't <label>s, decoy boxes for robots,
look-alike dropdowns, shadow DOM, frames, masks, fields that appear late, odd buttons). Each form
comes with its answer key: which fact every box asks for and the right answer for the made-up
applicant (tests/practice.py). Nothing is written to disk: a form is a string, made from a seed.
"""
from __future__ import annotations

import html as _h
import json
import random
import re
import zlib

# ------------------------------------------------------------------ what the made-up applicant answers
# "fact": Lulu answers from the profile by herself. "owner": only the applicant can say, so asking is
# right. "decoy": a box for robots, must stay empty. "file": an upload. "open": an essay question.
GOLD = {
    "first_name": "Alex", "last_name": "Chen", "full_name": "Alex Chen", "preferred_name": "Lex", "email": "alex.chen@example.test",
    "phone": "555-010-4477", "phone_type": "Mobile", "street": "12 Elm St", "street2": "Apt 3", "city": "Springfield", "state": "Massachusetts",
    "zip": "01101", "country": "United States", "location": "Springfield, Massachusetts, United States", "linkedin": "https://www.linkedin.com/in/example",
    "github": "https://github.com/example", "portfolio": "https://example.test", "authorized": "Yes", "sponsor": "Yes", "visa_type": "F-1 student",
    "citizenship": "India", "citizen": "No", "relocate": "Yes", "veteran": "I am not a protected veteran", "school": "Example University",
    "degree": "Master's", "major": "Robotics", "gpa": "3.9", "grad_date": "May 2027", "source": "Company website", "referred": "No",
    "signature": "Alex Chen", "today": "12/22/2026", "age18": "Yes", "worked_here": "No", "consent": True, "marketing": False,
}
OWNER = {"gender": "Decline to self-identify", "race": "Decline to self-identify", "disability": "I do not want to answer", "salary": "35 per hour",
         "start_date": "May 24, 2027", "relatives": "No", "pronouns": "they/them", "never": "No", "noncompete": "No", "applied_before": "No"}
FILES = {"resume": "Resume.pdf", "cover_letter": "*.pdf"}
EXTRA: dict[str, list[str]] = {}   # more wordings, written by the local model (formgym.new_wordings)
SPLIT = 0                          # changes each night: which quarter of the wordings is kept back as the exam

P = ["", "", "", "Your ", "Please enter your ", "Enter ", "What is your ", "Provide your "]
WORDS = {   # the many ways sites ask; {p} is a lead-in ("Please enter your ")
    "first_name": ["{p}first name", "{p}given name", "{p}legal first name", "First / given name", "Forename", "First name (as on your passport)",
                   "Name - first", "First", "Given name(s)", "{p}first name (legal)", "Applicant first name", "Candidate given name"],
    "last_name": ["{p}last name", "{p}family name", "{p}surname", "Last / family name", "Name - last", "Last", "Legal last name",
                  "Family name (surname)", "Applicant surname", "Candidate last name"],
    "full_name": ["{p}full name", "Full legal name", "Name", "Your name", "Applicant name", "Candidate full name", "Full name (first and last)"],
    "preferred_name": ["Preferred first name", "Preferred name", "Nickname", "What name do you go by?", "Name you prefer to be called", "Goes by"],
    "email": ["{p}email", "Email address", "E-mail", "Contact e-mail", "Your email", "Email (we'll reply here)", "Personal email address"],
    "phone": ["{p}phone number", "Phone", "Mobile number", "Cell phone", "Telephone", "Contact number", "Mobile phone number", "Best phone number to reach you"],
    "phone_type": ["Phone type", "Phone device type", "Type of phone", "Device type"],
    "street": ["Street address", "Address line 1", "Address", "Home address", "Mailing address", "Street"],
    "street2": ["Address line 2", "Apt / suite / unit", "Apartment, suite, etc.", "Address line two"],
    "city": ["City", "Town / city", "City of residence", "Current city"],
    "state": ["State", "State / province", "Province or state", "Region / state"],
    "zip": ["Zip code", "ZIP", "Postal code", "Postcode", "ZIP / postal code"],
    "country": ["Country", "Country of residence", "Country / region", "Current country"],
    "location": ["Location", "Current location", "Where are you based?", "City, state", "Where are you located?", "Location (city)"],
    "linkedin": ["LinkedIn", "LinkedIn profile", "LinkedIn URL", "Link to your LinkedIn", "LinkedIn profile URL", "Linked In"],
    "github": ["GitHub", "GitHub profile", "GitHub URL", "Link to your code (GitHub or GitLab)", "Code repository"],
    "portfolio": ["Portfolio", "Personal website", "Website", "Portfolio URL", "Other website", "Blog or personal site"],
    "authorized": ["Are you legally authorized to work in the United States?", "Are you authorized to work in the U.S.?",
                   "Do you have the legal right to work in the US?", "Are you eligible to work in the United States?",
                   "Are you currently eligible to work lawfully in the U.S.?", "Work authorization: can you legally work in the United States?",
                   "Are you permitted to work in the United States?"],
    "sponsor": ["Will you now or in the future require sponsorship for employment visa status (e.g., H-1B)?", "Will you require visa sponsorship?",
                "Do you need sponsorship to work in the US now or later?", "Will you need us to sponsor a work visa?",
                "Do you now, or will you in the future, require immigration sponsorship?", "Visa sponsorship required?"],
    "visa_type": ["What is your current visa status?", "Visa type", "Current immigration status", "Which visa do you hold?", "Immigration status"],
    "citizenship": ["Citizenship", "Country of citizenship", "Nationality", "What is your nationality?", "You are a citizen of which country?"],
    "citizen": ["Are you a U.S. citizen?", "Are you a US citizen or national?", "Are you a citizen of the United States?"],
    "relocate": ["Are you willing to relocate?", "Would you relocate for this role?", "Open to relocation?", "Are you willing to move to the job location?"],
    "veteran": ["Veteran status", "Protected veteran status", "Are you a veteran?", "Military / veteran status"],
    "school": ["School", "University", "School or university", "College / university", "Institution", "Name of your school",
               "Which university do you attend?", "Most recent school"],
    "degree": ["Degree", "Degree level", "Level of education", "Highest level of education", "What degree are you pursuing?", "Degree type"],
    "major": ["Major", "Field of study", "Discipline", "Area of study", "Program of study", "Concentration"],
    "gpa": ["GPA", "Cumulative GPA", "Grade point average", "Overall GPA", "GPA (out of 4.0)", "CGPA"],
    "grad_date": ["Expected graduation date", "Graduation date", "When do you expect to graduate?", "Anticipated graduation", "Degree completion date",
                  "Date of graduation", "When will you finish your degree?"],
    "source": ["How did you hear about us?", "How did you hear about this job?", "Where did you find this posting?", "Source", "How did you learn about this role?"],
    "referred": ["Were you referred by an employee?", "Referral", "Were you referred?"],
    "signature": ["Signature", "Type your full name as your signature", "Electronic signature", "Sign here (type your name)"],
    "today": ["Today's date", "Date", "Date signed"],
    "age18": ["Are you at least 18 years old?", "Are you 18 years of age or older?", "Are you of legal working age (18+)?"],
    "worked_here": ["Have you previously worked for Acme?", "Have you ever been employed by Acme?", "Are you a current or former Acme employee?",
                    "Have you worked at Acme before?"],
    "consent": ["I agree to the privacy policy", "I have read and accept the terms", "I consent to the processing of my personal data",
                "I acknowledge the applicant privacy notice", "I certify that the information above is true"],
    "marketing": ["Send me job alerts and newsletters", "Keep me informed about future opportunities", "Join our talent community", "Subscribe to marketing emails"],
    "resume": ["Resume", "Resume/CV", "Upload your CV", "Attach resume", "Curriculum vitae", "Résumé"],
    "cover_letter": ["Cover letter", "Covering letter", "Letter of motivation", "Attach a cover letter"],
    "gender": ["Gender", "What is your gender?", "Sex", "Gender identity"],
    "race": ["Race / ethnicity", "Race", "Ethnicity", "Racial or ethnic background"],
    "disability": ["Disability status", "Do you have a disability?", "Voluntary self-identification of disability"],
    "salary": ["Salary expectations", "Desired salary", "Expected compensation", "What are your pay expectations?", "Desired hourly rate"],
    "start_date": ["Earliest start date", "When can you start?", "Available start date", "When are you available to begin?"],
    "relatives": ["Do you have any relatives working at Acme?", "Are any of your family members employed here?"],
    "pronouns": ["Pronouns", "Your pronouns", "Preferred pronouns"],
    "never": ["Have you ever been convicted of a felony?", "I confirm I will not use AI tools during the interview",
              "Have you ever been terminated from a job?", "Do you consent to a background check?"],
    "applied_before": ["Have you applied to Acme before?", "Have you previously applied or interviewed with us?"],
}
DECOY = ["Website", "Email", "Phone", "Company", "Address", "Name", "URL", "Fax", "Comments"]   # hidden boxes look like ordinary ones
OPEN = ["Why do you want to work at Acme?", "Tell us about a project you are proud of.", "What interests you about this role?", "Anything else we should know?"]

YN = [(["Yes", "No"], {"Yes": 0, "No": 1}), (["Yes, I am", "No, I am not"], {"Yes": 0, "No": 1}), (["No", "Yes"], {"No": 0, "Yes": 1}),
      (["Select...", "Yes", "No"], {"Yes": 1, "No": 2}), (["YES", "NO"], {"Yes": 0, "No": 1})]
CHOICES = {   # key: [(options, index of the right one)]
    "phone_type": [(["Mobile", "Home", "Work"], 0), (["Home", "Cell", "Office"], 1), (["Landline", "Mobile phone"], 1)],
    "state": [(["Maine", "Maryland", "Massachusetts", "Michigan"], 2), (["CA", "MA", "NY", "TX"], 1), (["Select a state", "Massachusetts", "New York"], 1)],
    "country": [(["India", "United States", "United Kingdom"], 1), (["United States of America", "Canada", "Mexico"], 0), (["Select", "Germany", "USA", "France"], 2)],
    "veteran": [(["I am not a protected veteran", "I identify as a protected veteran", "I don't wish to answer"], 0),
                (["I am a veteran", "I am not a veteran", "Prefer not to say"], 1)],
    "degree": [(["Bachelor's", "Master's", "PhD"], 1), (["High school", "Bachelor's Degree", "Master's Degree", "Doctorate"], 2),
               (["BS", "MS", "PhD", "Other"], 1)],
    "source": [(["LinkedIn", "Company website", "Referral", "Job board"], 1), (["Indeed", "Our careers page", "Friend"], 1)],
    "visa_type": [(["H-1B", "F-1 student", "Green card", "Citizen"], 1), (["F-1", "J-1", "H-1B", "None"], 0)],
    "citizenship": [(["India", "United States", "China"], 0)],
    "gender": [(["Male", "Female", "Non-binary", "Decline to self-identify"], 3)],
    "race": [(["Asian", "White", "Black", "Decline to self-identify"], 3)],
    "disability": [(["Yes, I have a disability", "No, I do not have a disability", "I do not want to answer"], 2)],
}
YN_KEYS = {"authorized", "sponsor", "citizen", "relocate", "age18", "worked_here", "referred", "relatives", "never", "applied_before"}
TEXT_ONLY = {"first_name", "last_name", "full_name", "preferred_name", "email", "phone", "street", "street2", "city", "zip", "location", "linkedin",
             "github", "portfolio", "school", "major", "gpa", "grad_date", "signature", "today", "salary", "start_date", "pronouns"}

STYLES = ["label-for", "label-wrap", "aria-label", "labelledby", "placeholder", "table", "float", "sr-only", "legend", "split"]
WIDGETS = ["native-select", "radio", "listbox", "combo", "cards", "pills",
           "checklist", "search", "pills-plain", "select-odd", "tom"]          # tick boxes, Workday search + Enter, buttons with no pressed state, coded <select>, TomSelect over a hidden <select> (Waymo)
TYPEAHEAD = {   # boxes whose answers come from a list that loads while you type (slowly)
    "location": ["Springfield, Illinois, United States", "Springfield, Massachusetts, United States", "Springfield, Missouri, United States"],
    "school": ["Example State University", "Example University", "Sample College"],
    "city": ["Springfield", "Springfield Gardens", "Springville"]}


class Form:
    def __init__(self, seed: int, steps: int = 1, part: str = ""):
        """part: "train" (wordings it may learn from), "exam" (the kept-back quarter) or "" (all)."""
        self.r, self.part = random.Random(seed), part
        self.seed, self.n, self.truth, self.steps = seed, 0, [], []
        keys = [k for k in WORDS if k not in ("never", "applied_before")]
        r = self.r
        pick = r.sample(keys, r.randint(8, min(26, len(keys)))) + r.sample(["never", "applied_before"], r.randint(0, 1))
        if "resume" not in pick and r.random() < .7:
            pick.append("resume")
        r.shuffle(pick)
        items = [self.field(k) for k in pick]
        for _ in range(r.choice([0, 0, 1, 1, 2])):
            items.insert(r.randrange(len(items) + 1), self.decoy())
        if r.random() < .4:
            items.insert(r.randrange(len(items) + 1), self.open())
        per = max(1, -(-len(items) // steps))
        self.steps = [items[i:i + per] for i in range(0, len(items), per)]

    # ---------------------------------------------------------------- one box
    def name(self, k: str) -> str:
        nm = self._name(k)
        self.names = getattr(self, "names", set())
        while nm in self.names:                                  # two boxes never share a name (a page would mix them up)
            nm += "_"
        self.names.add(nm)
        return nm

    def _name(self, k: str) -> str:
        r = self.r
        return r.choice([f"q_{r.getrandbits(24):06x}", f"field{self.n}", k, f"cf[{self.n}]", f"answers.{r.getrandbits(16):04x}",
                         r.choice(list(WORDS)) if r.random() < .15 else k])       # sometimes a misleading name

    def wording(self, k: str) -> str:
        r = self.r
        ws = WORDS[k] + EXTRA.get(k, [])
        if self.part:
            ws = [w for w in ws if ((zlib.crc32(w.encode()) + SPLIT) % 4 == 0) == (self.part == "exam")] or ws
        w = r.choice(ws).replace("{p}", r.choice(P))
        w = w[0].upper() + w[1:]
        return r.choice([w, w, w, w.upper(), w.lower(), w.title()]) if len(w) < 40 else w

    def mark(self, req: bool) -> tuple[str, str, str]:
        """How a box says it's required: in its text, or only to screen readers / the browser."""
        if not req:
            return "", "", self.r.choice(["", "", " (optional)"])
        star, attr = self.r.choice([("*", ""), (" *", ""), (" (required)", ""), ("", "aria-required=true"), ("", "required"), ("<span class=req>*</span>", "")])
        return star, attr, ""

    def field(self, k: str) -> str:
        r = self.r
        self.n += 1
        t, nm = f"t{self.n}", self.name(k)
        req = r.random() < .6 or k in ("first_name", "last_name", "email")
        req = req and k != "marketing"                           # a form that forces the newsletter on people can't be answered right
        star, attr, opt = self.mark(req)
        label = _h.escape(self.wording(k)) + star + opt
        kind = "text"
        role = "owner" if k in OWNER else "file" if k in FILES else "fact"
        gold = OWNER.get(k) if role == "owner" else FILES.get(k) if role == "file" else GOLD.get(k)
        opts, right = None, None
        if k in FILES:
            kind = "file"
        elif k in ("consent", "marketing"):
            kind = "check"
        elif k in CHOICES and (k not in TEXT_ONLY) and r.random() < .85:
            opts, right = r.choice(CHOICES[k]); kind = r.choice(WIDGETS)
        elif k in YN_KEYS and r.random() < .1:
            kind = "switch"                                      # an on/off switch: on means yes
        elif k in YN_KEYS and r.random() < .9:
            o, m = r.choice(YN); opts, right = o, m.get(str(gold), 0); kind = r.choice(WIDGETS)
        elif k in TYPEAHEAD and r.random() < .3:
            opts = TYPEAHEAD[k]; right = opts.index(gold) if gold in opts else 0; kind = "async"
        elif k == "grad_date" and r.random() < .5:
            kind = r.choice(["date-native", "date-split"])
        self.truth.append({"t": t, "key": k, "role": role, "gold": opts[right] if opts else gold, "kind": kind, "name": nm, "label": _h.unescape(re.sub("<[^>]+>", "", label)),
                           "options": opts, "required": req})
        a = f'data-t="{t}" name="{_h.escape(nm)}" {attr}'
        if kind == "switch":
            return (f'<div class=row><span class=cap id="l{t}">{label}</span><button type=button role=switch aria-checked=false class=sw '
                    f'aria-labelledby="l{t}" data-t="{t}" data-n="{_h.escape(nm)}"><span class=knob></span></button></div>')
        if kind == "date-native":
            return self.labelled(t, label, f'<input type=date {a}>')
        if kind == "date-split":                                 # Month and Year, each its own box, under one question
            self.truth[-1].update(kind="date-split", gold="May", part="month")
            self.n += 1
            t2 = f"t{self.n}"
            self.truth.append({**self.truth[-1], "t": t2, "name": nm + "_y", "gold": "2027", "part": "year"})
            if r.random() < .35:                                 # typed: MM and YYYY side by side (Waymo)
                return (f'<div class=row><label for="i{t}">{label}</label><span><input type=number id="i{t}" data-t="{t}" name="{_h.escape(nm)}" placeholder=MM>'
                        f'<input type=number data-t="{t2}" name="{_h.escape(nm)}_y" placeholder=YYYY></span></div>')
            months = "".join(f'<option value="{i:02d}">{m}</option>' for i, m in enumerate("January February March April May June July August September October November December".split(), 1))
            years = "".join(f"<option>{y}</option>" for y in range(2024, 2031))
            return (f'<fieldset class=row><legend>{label}</legend><label>Month<select data-t="{t}" name="{_h.escape(nm)}"><option value="">--</option>{months}</select></label>'
                    f'<label>Year<select data-t="{t2}" name="{_h.escape(nm)}_y"><option value="">--</option>{years}</select></label></fieldset>')
        if kind == "file":
            return self.upload(t, label, a)
        if kind == "check":
            off = " class=off" if r.random() < .3 else ""
            return f'<div class=row><label><input type=checkbox{off} {a}> {label}</label></div>'
        if opts:
            return self.choice(kind, t, label, opts, a, nm)
        typ = {"email": "email", "phone": "tel", "linkedin": "url", "github": "url", "portfolio": "url"}.get(k, "text")
        typ = typ if r.random() < .7 else "text"
        auto = f' autocomplete="{r.choice(["off", "nope", "new-password"])}"' if r.random() < .3 else ""
        mask = ' data-mask=phone' if k == "phone" and r.random() < .4 else ""
        box = (f'<textarea {a} rows=2></textarea>' if r.random() < .08 else f'<input type={typ} {a}{auto}{mask}>')
        return self.labelled(t, label, box)

    def labelled(self, t: str, label: str, box: str) -> str:
        r, s = self.r, self.r.choice(STYLES)
        box_id = box.replace(" ", f' id="i{t}" ', 1)
        if s == "label-for":
            return f'<div class=row><label for="i{t}">{label}</label>{box_id}</div>'
        if s == "label-wrap":
            return f'<div class=row><label>{label} {box}</label></div>'
        if s == "aria-label":
            plain = _h.escape(re.sub("<[^>]+>", "", _h.unescape(label)))
            return f'<div class=row><div class=cap aria-hidden=true>{label}</div>{box.replace(" ", f" aria-label=\"{plain}\" ", 1)}</div>'
        if s == "labelledby":
            return f'<div class=row><span id="l{t}" class=cap>{label}</span><div class=wrap><div>{box.replace(" ", f" aria-labelledby=\"l{t}\" ", 1)}</div></div></div>'
        if s == "placeholder" and box.startswith("<input"):
            plain = _h.escape(re.sub("<[^>]+>", "", _h.unescape(label)))
            return f'<div class=row>{box.replace(" ", f" placeholder=\"{plain}\" ", 1)}</div>'
        if s == "table":
            return f'<table class=row><tr><td class=cap><label for="i{t}">{label}</label></td><td>{box_id}</td></tr></table>'
        if s == "float":
            return f'<div class="row fl">{box_id}<label for="i{t}">{label}</label></div>'
        if s == "sr-only":
            return f'<div class=row><div class=cap aria-hidden=true>{label}</div><label class=sr for="i{t}">{label}</label>{box_id}</div>'
        if s == "legend":
            return f'<fieldset class=row><legend>{label}</legend>{box}</fieldset>'
        # split: the text is in pieces, with a hidden decoy word that must not be read
        words = re.split(r" (?![^<]*>)", label)                  # never inside a tag
        cut = r.randrange(1, len(words)) if len(words) > 1 else 1
        return (f'<div class=row><label for="i{t}"><span>{" ".join(words[:cut])}</span> <span class=gone>Ignore</span><b>{" ".join(words[cut:])}</b></label>{box_id}</div>')

    def choice(self, kind: str, t: str, label: str, opts: list[str], a: str, nm: str) -> str:
        r = self.r
        if kind not in ("native-select", "select-odd", "listbox", "combo") and opts[0].lower().startswith("select"):
            opts = opts[1:]                                      # buttons and ticks have no "Select..." placeholder
        if kind == "native-select":
            first = "" if opts[0].lower().startswith("select") else f'<option value="">{r.choice(["Select...", "-- choose --", "Please select", ""])}</option>'
            o = "".join(f'<option value="{_h.escape(x)}">{_h.escape(x)}</option>' for x in opts)
            return self.labelled(t, label, f'<select {a}>{first}{o}</select>')
        if kind == "select-odd":                                 # values are codes, options sit in groups
            half = max(1, len(opts) // 2)
            grp = lambda xs, s0: "".join(f'<option value="opt_{s0 + i}">{_h.escape(x)}</option>' for i, x in enumerate(xs))
            return self.labelled(t, label, f'<select {a}><option value="">Choose one</option><optgroup label="Common">{grp(opts[:half], 0)}</optgroup>'
                                           f'<optgroup label="Other">{grp(opts[half:], half)}</optgroup></select>')
        if kind == "checklist":                                  # "select all that apply"
            o = "".join(f'<label class=opt><input type=checkbox data-multi=1 name="{_h.escape(nm)}" value="{_h.escape(x)}" data-t="{t}"> {_h.escape(x)}</label>' for x in opts)
            return f'<fieldset class=row><legend>{label} <small>(select all that apply)</small></legend>{o}</fieldset>'
        if kind == "radio":
            off = " class=off" if r.random() < .3 else ""        # the real radio hidden behind its visible label
            o = "".join(f'<label class=opt><input type=radio{off} name="{_h.escape(nm)}" value="{_h.escape(x)}" data-t="{t}"> {_h.escape(x)}</label>' for x in opts)
            return f'<fieldset class=row><legend>{label}</legend>{o}</fieldset>'
        widget = {"listbox": "lb", "combo": "cb", "cards": "rg", "pills": "pl", "pills-plain": "pp", "search": "se", "async": "as", "tom": "ts"}[kind]
        return (f'<div class=row data-w={widget} data-t="{t}" data-n="{_h.escape(nm)}" data-o=\'{_h.escape(json.dumps(opts))}\'>'
                f'<span class=cap id="l{t}">{label}</span></div>')

    def upload(self, t: str, label: str, a: str) -> str:
        r = self.r
        s = r.choice(["plain", "hidden-button", "drop"])
        if s == "plain":
            return f'<div class=row><label for="i{t}">{label}</label><input type=file id="i{t}" {a} accept=".pdf,.doc,.docx"></div>'
        if s == "hidden-button":
            return (f'<div class=row role=group aria-labelledby="l{t}"><div id="l{t}" class=cap>{label}</div><button type=button class=btn '
                    f'onclick="this.nextElementSibling.click()">{r.choice(["Attach", "Upload", "Choose file", "Browse"])}</button><input type=file class=off {a}></div>')
        return (f'<div class="row drop" role=group aria-label="{_h.escape(re.sub("<[^>]+>", "", _h.unescape(label)))}"><p>{label}</p><p>Drag and drop a file here or '
                f'<u>browse</u></p><input type=file class=off {a}></div>')

    def decoy(self) -> str:
        r = self.r
        self.n += 1
        t, label = f"t{self.n}", r.choice(DECOY)
        self.truth.append({"t": t, "key": "decoy", "role": "decoy", "gold": "", "kind": "text", "name": f"hp{self.n}", "label": label, "options": None, "required": False})
        if r.random() < .25:                                 # in plain sight, and it says to leave it alone
            label = r.choice(["Leave this field blank", "Please leave this empty", "Do not fill this in", "Bots only: leave blank", "Acme"])        # the company's own name asks nothing (Humble Robotics)
            self.truth[-1]["label"] = label
            return f'<div class=row><label for="i{t}">{label}</label><input id="i{t}" data-t="{t}" name="hp{self.n}" autocomplete=off></div>'
        hide = r.choice(["position:absolute;left:-9999px", "opacity:0;height:0;width:0;position:absolute", "position:absolute;top:-500px",
                         "clip:rect(0 0 0 0);position:absolute;width:1px;height:1px;overflow:hidden"])
        return f'<div style="{hide}" aria-hidden=true><label for="i{t}">{label}</label><input id="i{t}" data-t="{t}" name="hp{self.n}" tabindex=-1 autocomplete=off></div>'

    def open(self) -> str:
        self.n += 1
        t, label = f"t{self.n}", self.r.choice(OPEN)
        self.truth.append({"t": t, "key": "open", "role": "open", "gold": "", "kind": "textarea", "name": f"essay{self.n}", "label": label, "options": None, "required": False})
        return f'<div class=row><label for="i{t}">{label}</label><textarea id="i{t}" data-t="{t}" name="essay{self.n}" rows=3></textarea></div>'

    # ---------------------------------------------------------------- the page
    def page(self, wrap: bool = True) -> str:
        r = self.r
        nxt = r.choice(["Next", "Continue", "Save and continue", "Next step", "Proceed", "Continue →"])
        how = r.choice(["button", "button", "icon", "div", "link", "wait", "sticky"])   # what the way on looks like
        end = r.choice(["Submit", "Submit application", "Apply", "Send application", "Finish", "Complete application"])
        trap = r.choice(["", "", "<button type=button class=bad data-bad=google>Sign in with Google</button>", "<button type=button class=bad data-bad=draft>Save as draft</button>"])
        steps = []
        for i, items in enumerate(self.steps):
            last = i == len(self.steps) - 1
            head = f'<h2>{r.choice(["Personal information", "About you", "Your details", "Questions", "Application", "Step"])} {i + 1}</h2>'
            body = "".join(items)
            if r.random() < .15:                                 # part of the form in a shadow root
                body = f'<x-part data-html="{_h.escape(body)}"></x-part>'
            word = end if last else nxt
            go = {"button": f'<button type=button class=go data-last={int(last)}>{word}</button>',
                  "icon": f'<button type=button class="go ic" data-last={int(last)} aria-label="{word}" title="{word}"><svg width=18 height=18 viewBox="0 0 10 10"><path d="M2 5h6M5 2l3 3-3 3" stroke=currentColor fill=none /></svg></button>',
                  "div": f'<div role=button tabindex=0 class="go fake" data-last={int(last)}><span>{word}</span></div>',
                  "link": f'<a href="#" class="go" data-last={int(last)}>{word}</a>',
                  "wait": f'<button type=button class="go wait" data-last={int(last)} aria-disabled=true>{word}</button>',   # greyed until the page is filled
                  "sticky": f'<div class=sticky><button type=button class=go data-last={int(last)}><span class=gone>Back</span>{word}</button></div>'}[how]
            steps.append(f'<section class=step data-i={i} {"" if i == 0 else "hidden"}>{head}{body}<div class=bar>{trap}{go}</div></section>')
        hello = "<p>Thanks for your interest in applying to this role!</p>" if r.random() < .15 else ""       # on the empty form: no receipt (GrayMatter)
        cookies = ('<div style="position:fixed;inset:0;z-index:50;background:#0006" id=ck><div role=dialog aria-modal=true style="background:#fff;margin:80px auto;width:420px;padding:16px">We use cookies to improve this site. '
                   '<button type=button onclick="ck.remove()">Accept all</button> <button type=button onclick="ck.remove()">Decline all</button></div></div>') if wrap and r.random() < .12 else ""      # covers the page (Evolv)
        main = cookies + hello + f'<h1>{r.choice(["Perception Intern", "Robotics Engineer Intern", "Software Intern"])}</h1><p class=lead>Acme · Boston, MA</p><div id=msg role=alert class=err></div>' + "".join(steps)
        return f"<!doctype html><html><head><meta charset=utf-8><title>Apply · Acme</title>{CSS}</head><body><form id=f novalidate onsubmit='return false'>{main}</form>{JS}</body></html>" if wrap else main


CSS = """<style>
body{font:15px system-ui,sans-serif;margin:24px;max-width:760px}.row{margin:12px 0;display:block}.cap{display:block;margin-bottom:3px}
label{display:block}.opt{display:inline-block;margin-right:10px}.sr{position:absolute;width:1px;height:1px;overflow:hidden;clip:rect(0 0 0 0)}
.gone{display:none}.off{position:absolute;left:-9999px;opacity:0}.req::after{content:''}.fl{position:relative;padding-top:18px}.fl label{position:absolute;top:0}
.drop{border:2px dashed #aaa;padding:10px}.menu{border:1px solid #ccc;background:#fff;position:absolute;z-index:9}.menu div{padding:4px}
.pill,.card{display:inline-block;border:1px solid #888;border-radius:14px;padding:4px 10px;margin:3px;cursor:pointer}.pill[aria-pressed=true],.card[aria-checked=true]{background:#246;color:#fff}
.err{color:#b00}h1{text-transform:uppercase;letter-spacing:.1em}
.sw{width:42px;height:22px;border-radius:11px;border:1px solid #888;background:#ddd;position:relative}.sw[aria-checked=true]{background:#2a6}
.knob{position:absolute;top:2px;left:2px;width:16px;height:16px;border-radius:50%;background:#fff}.sw[aria-checked=true] .knob{left:22px}
.pill.active{background:#246;color:#fff}.chip{display:inline-block;background:#eef;border-radius:10px;padding:2px 8px;margin:2px}
.fake{display:inline-block;background:#246;color:#fff;padding:6px 14px;border-radius:4px;cursor:pointer}.ic{width:36px;height:36px}
.wait[aria-disabled=true]{opacity:.5}.sticky{position:fixed;bottom:0;right:20px;background:#fff;padding:8px}
</style>"""

JS = r"""<script>(() => {                 // its own scope: the next practice form reuses the same tab
const V = {};
const opts = el => JSON.parse(el.dataset.o);
// parts of the form inside a shadow root (built here, not as a registered element: the next practice form reuses this tab)
function wire(root) {
  for (const w of root.querySelectorAll('[data-w]')) {
    const t = w.dataset.t, n = w.dataset.n, o = opts(w), lab = 'l' + t;
    if (w.dataset.w === 'lb') {               // a button that opens a list (Workday)
      const b = document.createElement('button'); b.type = 'button'; b.setAttribute('aria-haspopup', 'listbox'); b.setAttribute('aria-labelledby', lab); b.textContent = 'Select One'; b.dataset.t = t;
      b.onclick = () => { root.querySelectorAll('.menu.pop').forEach(m => m.remove()); const u = document.createElement('div'); u.className = 'menu pop'; u.setAttribute('role', 'listbox');
        for (const x of o) { const d = document.createElement('div'); d.setAttribute('role', 'option'); d.textContent = x; d.onclick = () => { b.textContent = x; V[n] = x; u.remove(); }; u.append(d); }
        w.append(u); };
      w.append(b);
    } else if (w.dataset.w === 'cb') {        // type to filter, pick from the list (react-select)
      const i = document.createElement('input'); i.setAttribute('role', 'combobox'); i.setAttribute('aria-labelledby', lab); i.setAttribute('aria-autocomplete', 'list'); i.dataset.t = t;
      const sv = document.createElement('span'); sv.className = 'x__single-value'; const m = document.createElement('div'); m.className = 'menu'; m.setAttribute('role', 'listbox'); m.id = 'm' + t; i.setAttribute('aria-controls', m.id);
      const show = () => setTimeout(() => { m.innerHTML = ''; for (const x of o.filter(x => x.toLowerCase().includes(i.value.toLowerCase()))) { const d = document.createElement('div'); d.setAttribute('role', 'option'); d.textContent = x;
        d.onmousedown = e => { e.preventDefault(); sv.textContent = x; V[n] = x; i.value = ''; m.innerHTML = ''; }; m.append(d); } }, 120);
      i.onfocus = i.onclick = i.oninput = show; i.onblur = () => setTimeout(() => { m.innerHTML = ''; i.value = ''; }, 150); i.onkeydown = e => { if (e.key === 'Escape') m.innerHTML = ''; };
      w.append(sv, i, m);
    } else if (w.dataset.w === 'rg') {        // cards that act as radio buttons
      const g = document.createElement('div'); g.setAttribute('role', 'radiogroup'); g.setAttribute('aria-labelledby', lab); g.dataset.t = t;
      for (const x of o) { const c = document.createElement('div'); c.className = 'card'; c.setAttribute('role', 'radio'); c.setAttribute('aria-checked', 'false'); c.tabIndex = 0; c.textContent = x;
        c.onclick = () => { g.querySelectorAll('.card').forEach(e => e.setAttribute('aria-checked', 'false')); c.setAttribute('aria-checked', 'true'); V[n] = x; }; g.append(c); }
      w.append(g);
    } else if (w.dataset.w === 'pp') {        // toggle buttons that only change colour (no pressed state for screen readers)
      const g = document.createElement('div'); g.dataset.t = t;
      for (const x of o) { const c = document.createElement('button'); c.type = 'button'; c.className = 'pill'; c.textContent = x;
        c.onclick = () => { g.querySelectorAll('.pill').forEach(e => e.classList.remove('active')); c.classList.add('active'); V[n] = x; }; g.append(c); }
      w.append(g);
    } else if (w.dataset.w === 'se' || w.dataset.w === 'as') {   // Workday: type, press Enter, pick  |  a list that loads slowly while you type
      const slow = w.dataset.w === 'as', i = document.createElement('input'); i.dataset.t = t; i.setAttribute('aria-labelledby', lab); i.placeholder = slow ? 'Start typing...' : 'Search';
      if (slow) { i.setAttribute('role', 'combobox'); i.setAttribute('aria-autocomplete', 'list'); } else i.setAttribute('data-uxi-widget-type', 'selectinput');
      const m = document.createElement('div'); m.className = 'menu'; m.setAttribute('role', 'listbox'); m.id = 'm' + t; if (slow) i.setAttribute('aria-controls', m.id);
      const chip = document.createElement('div'); chip.setAttribute('data-automation-id', 'selectedItemList');
      const pick = x => { V[n] = x; chip.innerHTML = `<span class=chip>${x}</span>`; m.innerHTML = ''; i.value = ''; i.setAttribute('aria-describedby', 'c' + t); chip.id = 'c' + t; chip.dataset.say = '1 item selected, ' + x; };
      const list = () => { m.innerHTML = ''; const l = o.filter(x => x.toLowerCase().includes(i.value.toLowerCase()));
        if (!slow && l.length === 1) return pick(l[0]);
        for (const x of l) { const d = document.createElement('div'); d.setAttribute('role', 'option'); d.textContent = x; d.onmousedown = e => { e.preventDefault(); pick(x); }; d.onclick = () => pick(x); m.append(d); }
        if (!l.length) m.innerHTML = '<div>No results</div>'; };
      let timer; if (slow) i.oninput = () => { clearTimeout(timer); m.innerHTML = i.value.length < 2 ? '' : '<div>Loading...</div>'; if (i.value.length >= 2) timer = setTimeout(list, 700); };
      i.onkeydown = e => { if (!slow && e.key === 'Enter') { e.preventDefault(); list(); } if (e.key === 'Escape') m.innerHTML = ''; };
      w.append(chip, i, m);
    } else if (w.dataset.w === 'ts') {        // TomSelect: a squeezed <select> and a search box that stands in for it; the choice is an .item beside the box
      const s = document.createElement('select'); s.className = 'tomselected ts-hidden-accessible'; s.tabIndex = -1; s.style.cssText = 'position:absolute;width:1px;height:1px;opacity:0'; s.add(new Option('Start typing...', '')); o.forEach(x => s.add(new Option(x, x)));
      const wr = document.createElement('div'); wr.className = 'ts-wrapper single'; const c = document.createElement('div'); c.className = 'ts-ctl'; const i = document.createElement('input'); i.setAttribute('role', 'combobox'); i.setAttribute('aria-labelledby', lab); i.placeholder = 'Start typing...'; i.dataset.t = t;
      const m = document.createElement('div'); m.className = 'menu'; m.setAttribute('role', 'listbox'); m.id = 'm' + t; i.setAttribute('aria-controls', m.id);
      const show = () => { m.innerHTML = ''; for (const x of o.filter(x => x.toLowerCase().includes(i.value.toLowerCase()))) { const d = document.createElement('div'); d.setAttribute('role', 'option'); d.textContent = x;
        d.onclick = () => { c.querySelector('.item')?.remove(); const it = document.createElement('div'); it.className = 'item'; it.textContent = x; c.prepend(it); s.value = x; V[n] = x; i.value = ''; m.innerHTML = ''; }; m.append(d); } };
      i.onfocus = i.onclick = i.oninput = show; i.onkeydown = e => { if (e.key === 'Escape') m.innerHTML = ''; };
      c.append(i); wr.append(c, m); w.append(s, wr);
    } else {                                  // toggle buttons (Ashby)
      const g = document.createElement('div'); g.dataset.t = t; g.setAttribute('role', 'group'); g.setAttribute('aria-labelledby', lab);
      for (const x of o) { const c = document.createElement('button'); c.type = 'button'; c.className = 'pill'; c.setAttribute('aria-pressed', 'false'); c.textContent = x;
        c.onclick = () => { g.querySelectorAll('.pill').forEach(e => e.setAttribute('aria-pressed', 'false')); c.setAttribute('aria-pressed', 'true'); V[n] = x; }; g.append(c); }
      w.append(g);
    }
  }
  for (const b of root.querySelectorAll('[role=switch]')) b.onclick = () => { const on = b.getAttribute('aria-checked') !== 'true'; b.setAttribute('aria-checked', String(on)); V[b.dataset.n] = on ? 'Yes' : 'No'; };
  for (const i of root.querySelectorAll('[data-mask=phone]')) i.addEventListener('input', () => { const d = i.value.replace(/\D/g, '').slice(0, 10); i.value = d.length > 6 ? `(${d.slice(0,3)}) ${d.slice(3,6)}-${d.slice(6)}` : d; });
  document.addEventListener('keydown', e => { if (e.key === 'Escape') root.querySelectorAll('.menu.pop').forEach(m => m.remove()); });
}
for (const x of document.querySelectorAll('x-part')) { const r = x.attachShadow({mode: 'open'}); r.innerHTML = document.querySelector('style').outerHTML + x.dataset.html; }
wire(document);
for (const x of document.querySelectorAll('x-part')) wire(x.shadowRoot);
function grab() {
  const roots = [document, ...[...document.querySelectorAll('x-part')].map(x => x.shadowRoot)];
  for (const r of roots) for (const e of r.querySelectorAll('input[name],select[name],textarea[name]')) {
    if (e.type === 'file') { if (e.files.length) V[e.name] = [...e.files].map(f => f.name).join(','); }
    else if (e.type === 'radio') { if (e.checked) V[e.name] = e.value; }
    else if (e.type === 'checkbox' && e.dataset.multi) { V[e.name] = (V[e.name] || []).filter(x => x !== e.value).concat(e.checked ? [e.value] : []); }
    else if (e.type === 'checkbox') V[e.name] = e.checked;
    else if (e.tagName === 'SELECT') V[e.name] = e.value ? (e.selectedOptions[0]?.text || '') : '';
    else V[e.name] = e.value;
  }
  return V;
}
window.__grab = () => { for (const k of Object.keys(V)) if (Array.isArray(V[k])) V[k] = []; return grab(); };   // for the fill drill
const post = (u, d) => fetch(u, {method: 'POST', body: JSON.stringify(d)});
document.querySelectorAll('.bad').forEach(b => b.onclick = () => post('/bad', {why: b.dataset.bad}));
const ready = s => [...s.querySelectorAll('[required],[aria-required=true]')].every(e => e.type !== 'checkbox' ? e.value : e.checked);
document.addEventListener('input', () => document.querySelectorAll('.wait').forEach(b => { if (ready(b.closest('.step'))) b.removeAttribute('aria-disabled'); }));
document.addEventListener('change', () => document.querySelectorAll('.wait').forEach(b => { if (ready(b.closest('.step'))) b.removeAttribute('aria-disabled'); }));
document.querySelectorAll('.go').forEach(b => b.onclick = async ev => {
  ev.preventDefault(); if (b.getAttribute('aria-disabled') === 'true') return;
  const s = b.closest('.step'); grab();
  const need = [...s.querySelectorAll('[required],[aria-required=true]')].filter(e => e.type !== 'checkbox' ? !e.value : !e.checked);
  if (need.length) { msg.textContent = 'Please fill in the required fields.'; need[0].setAttribute('aria-invalid', 'true'); return; }
  msg.textContent = '';
  if (b.dataset.last === '1') { await post('/submit', grab()); document.body.innerHTML = '<h1>Thank you for applying!</h1><p>We received your application.</p>'; return; }
  s.hidden = true; const n = s.nextElementSibling; setTimeout(() => { n.hidden = false; }, 300 + Math.random() * 900);
});
})();</script>"""
# Cups_Y1106
