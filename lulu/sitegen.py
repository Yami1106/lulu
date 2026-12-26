"""Copies of the career sites companies use today, for the nightly practice: the same shape of page,
the same widgets, the same order of steps, filled by Lulu end to end and marked on what arrives.

What each copies (as these sites were built in late 2026; no names, logos or text of theirs):
  workday     several steps; "Work Experience" with Add / Add Another, a Delete in each block, From and To
              as month and year spin boxes, "I currently work here", Role Description; lists behind buttons
  greenhouse  one page; react-select lists (Month, School, Degree, Discipline, yes/no questions), Year
              typed, "Current role", "Add another" and a trash button per block, no description
  smartrec    experience added in a pop-up (Title, Company, Location, Description, From/To, Save), each
              saved job shown as a card with Edit and Delete
  successf    "Previous Employment": an Add link, dates typed as MM/DD/YYYY with a calendar button,
              "Present Employer" as a Yes/No list, a short Description limit
  icims       month and year as two unlabelled selects under "Start Date", "Add Another Work Experience"
  taleo       the first block already open, "Current Job" ticked first, Achievements, Save and Continue
  oracle      everything that went wrong on a real one (2026-12-26): a chat box long before the job text, a street box that
              suggests the same street in other states and fills ZIP, city and state from it, a first resume box that
              redraws the page and a second one that must be filled too, choices that show late, a link as Submit
The applicant is made up (tests/practice.py) with 1-4 made-up jobs a night, newest first, one maybe current.
"""
from __future__ import annotations

import html as _h
import json
import random
import re

FAMILIES = ["workday", "greenhouse", "smartrec", "successf", "icims", "taleo", "oracle", "paycor", "embedded", "sapdoor", "adpdoor"]
MONTHS = "January February March April May June July August September October November December".split()

POOL = [   # made-up jobs: (title, company, place, what they did)
    ("Robotics Intern", "Robo Labs", "Boston, MA", ["Built a SLAM demo for an indoor robot.", "Cut map drift by 30% with loop closure.", "Wrote the test rig in ROS 2."]),
    ("Research Assistant", "Example University", "Springfield, MA", ["Ran grasping experiments on a 7-axis arm.", "Labelled 12,000 images for a depth model."]),
    ("Software Engineering Intern", "Northwind Tools", "Remote", ["Moved the build to CMake and halved build time.", "Added unit tests to the motion planner."]),
    ("Teaching Assistant", "Sample College", "Springfield, MA", ["Led weekly labs for 40 students in Data Structures.", "Graded and held office hours."]),
    ("Embedded Systems Intern", "Contoso Devices", "Austin, TX", ["Wrote firmware for a motor controller on an STM32.", "Brought up CAN bus on a new board.", "Found a timing bug with a logic analyser."]),
    ("IT Assistant", "Campus IT", "Springfield, MA", ["Helped students with laptops and accounts."]),
    ("Machine Learning Intern", "Fabrikam AI", "Seattle, WA", ["Trained a segmentation model for drone images.", "Built a data pipeline in Python and Airflow."]),
]


COMPANIES = ["Robo Labs", "Northwind Tools", "Contoso Devices", "Fabrikam AI", "Tailspin Drones", "Litware Systems", "Proseware", "Wingtip Motors", "Adatum Health",
             "Example University", "Sample College", "Campus IT", "Fourth Coffee", "Lucerne Imaging", "Trey Research", "Woodgrove Labs", "Alpine Sensors", "Blue Yonder Air"]
PLACES = ["Boston, MA", "Springfield, MA", "Remote", "Austin, TX", "Seattle, WA", "San Jose, CA", "Pittsburgh, PA", "Ann Arbor, MI", "Denver, CO", "Toronto, ON", "Pune, India"]
SAY = {   # other ways sites word the same box
    "Job Title": ["Job Title", "Position Title", "Title", "Your Title"], "Company": ["Company", "Company Name", "Employer", "Organization"], "Company name": ["Company name", "Employer", "Organization name"],
    "Location": ["Location", "Job Location", "City"], "Office location": ["Office location", "Location", "Where was it based"], "Employer": ["Employer", "Company", "Employer Name"],
    "I currently work here": ["I currently work here", "I still work here", "This is my current job"], "Current role": ["Current role", "I currently work here", "Current position"],
    "Role Description": ["Role Description", "Description", "Responsibilities", "Describe your role"], "Description of Duties": ["Description of Duties", "Duties", "Responsibilities"],
    "Achievements": ["Achievements", "Key Accomplishments", "Responsibilities and Achievements"], "Job Function": ["Job Function", "Job Title", "Position"],
}


def reword(page: str, r: random.Random) -> str:
    """The same page with some boxes asked another way (whole labels only: >Job Title*<)."""
    for was, ways in SAY.items():
        new = r.choice(ways)
        page = re.sub(rf"(>|data-label=\\?\"| ){re.escape(was)}(?=\s?\*?(?:<span>\*</span>)?</label>)", lambda m: m.group(1) + new, page)
    return page


def jobs_for(seed: int) -> list[dict]:
    """1-4 jobs, newest first, each start before its end, no gaps that go backwards."""
    r = random.Random(seed * 7 + 3)
    picks = r.sample(POOL, r.randint(1, 4))
    y, m = 2026, r.randint(5, 11)
    out = []
    cos = r.sample(COMPANIES, len(picks))
    for n, (title, _, _, bullets) in enumerate(picks):
        co, place, bullets = cos[n], r.choice(PLACES), r.sample(bullets, r.randint(1, len(bullets)))
        length = r.randint(2, 14)
        end = None if n == 0 and r.random() < .4 else (y, m)
        sy, sm = (y, m - length) if m - length > 0 else (y - 1 - (length - m) // 12, 12 - (length - m) % 12)
        text = (" ".join(bullets) if r.random() < .5 else "\n".join("- " + b for b in bullets))
        out.append({"title": title, "company": co, "place": place, "start": f"{MONTHS[sm - 1][:3]} {sy}",
                    "end": "Present" if end is None else f"{MONTHS[end[1] - 1][:3]} {end[0]}", "text": text})
        y, m = (sy, sm - r.randint(1, 3)) if sm > 3 else (sy - 1, 12 - r.randint(0, 2))
    return out


def _ym(when: str) -> tuple[int, int] | None:
    m = re.match(r"([A-Z][a-z]{2}) (\d{4})", when or "")
    return (int(m.group(2)), [x[:3] for x in MONTHS].index(m.group(1)) + 1) if m else None


# ---------------------------------------------------------------- checking what arrives
def month_ok(v, mo: int) -> bool:
    v = str(v or "").strip().lower()
    return bool(v) and (v.lstrip("0") == str(mo) or v[:3] == MONTHS[mo - 1][:3].lower())


def date_ok(v, ym) -> bool:
    v = str(v or "")
    m = re.search(r"(\d{1,2})/(\d{1,2})/(\d{4})", v) or re.search(r"(\d{1,2})/(\d{4})", v)
    if m and len(m.groups()) == 3:
        return (int(m.group(3)), int(m.group(1))) == ym
    if m:
        return (int(m.group(2)), int(m.group(1))) == ym
    m = re.search(r"(\d{4})-(\d{2})", v)
    return bool(m) and (int(m.group(1)), int(m.group(2))) == ym


def desc_ok(v, text: str, most: int) -> bool:
    """The job's own words; if the box is short, cut where a word ends, never in the middle of one."""
    v, flat = re.sub(r"\s+", " ", str(v or "")).strip(), re.sub(r"\s+", " ", text).strip()
    if not v or (most and len(str(v)) > most):
        return False
    if v == flat:
        return True
    return flat.startswith(v.rstrip(".…")) and (len(v) > 0.5 * min(most or len(flat), len(flat))) and (flat[len(v.rstrip(".…")):][:1] in (" ", "") or v.endswith((".", "…")))


# ---------------------------------------------------------------- the pages
CSS = """<style>body{font:15px Arial,sans-serif;margin:24px;max-width:880px}label,legend{display:block;margin:10px 0 3px}input,select,textarea{font:inherit;padding:4px;min-width:220px}
.menu{border:1px solid #bbb;background:#fff;max-height:220px;overflow:auto;position:absolute;z-index:9}.menu [role=option]{padding:4px 8px;cursor:pointer}.menu [role=option]:hover{background:#eef}
.select__control{display:flex;gap:4px;align-items:center;border:1px solid #999;padding:2px;width:320px;position:relative}.select__input{border:0;min-width:120px}.block{border:1px solid #ddd;padding:10px;margin:10px 0;position:relative}
.icon{border:0;background:none;cursor:pointer;width:28px;height:28px}.hide{position:absolute;left:-9999px}.err{color:#b00}.card{border:1px solid #ccc;padding:8px;margin:6px 0}
[role=dialog]{position:fixed;top:40px;left:50%;transform:translateX(-50%);background:#fff;border:1px solid #888;padding:18px;width:560px;z-index:20;box-shadow:0 4px 30px #0005}
.shade{position:fixed;inset:0;background:#0004;z-index:19}.dates{display:flex;gap:6px;align-items:center}.dates input{min-width:0;width:70px}</style>"""

BASE_JS = r"""
const V = {}, KEPT = {};
const $ = s => document.querySelector(s);
const esc = s => String(s).replace(/[&<>"]/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]));
function collect() {
  const o = {...KEPT, ...V};
  for (const e of document.querySelectorAll('[name]')) {
    if (e.type === 'checkbox') o[e.name] = e.checked;
    else if (e.type === 'radio') { if (e.checked) o[e.name] = e.value; else if (!(e.name in o)) o[e.name] = ''; }
    else if (e.type === 'file') o[e.name] = e.files[0] ? e.files[0].name : (o[e.name] || '');
    else if (e.tagName === 'SELECT') o[e.name] = e.selectedIndex > 0 ? e.options[e.selectedIndex].text : '';
    else o[e.name] = e.value;
  }
  return o;
}
function keep() { Object.assign(KEPT, collect()); }
async function send() { keep(); await fetch('/submit', {method: 'POST', body: JSON.stringify(KEPT)}); document.body.innerHTML = '<h1>Thank you for applying!</h1><p>Your application has been submitted.</p>'; }
const post = (p, d) => fetch(p, {method: 'POST', body: JSON.stringify(d || {})});
// a react-select list: type to filter, click an option; the chosen value shows beside the box, not in it
function rs(el) {
  const n = el.dataset.n, id = el.dataset.id, slow = el.dataset.async;
  let o = JSON.parse(el.dataset.o);
  el.innerHTML = `<label id="${id}-label" for="${id}">${el.dataset.label}</label><div class="select__control"><div class="select__value-container"><div class="select__placeholder" id="${id}-v">Select...</div></div>
    <input id="${id}" role="combobox" aria-expanded="false" aria-autocomplete="list" aria-labelledby="${id}-label" class="select__input" autocomplete="off" aria-required="${el.dataset.req ? 'true' : 'false'}">
    <button type="button" class="icon" aria-label="Toggle flyout">&#9662;</button></div><input class="hide" tabindex="-1" aria-hidden="true" ${el.dataset.req ? 'required' : ''}>`;
  const i = el.querySelector('[role=combobox]'), v = el.querySelector('#' + CSS.escape(id) + '-v');
  let m = null, timer = 0;
  const close = () => { if (m) m.remove(); m = null; i.setAttribute('aria-expanded', 'false'); };
  const show = () => { close(); m = document.createElement('div'); m.className = 'menu pop'; m.setAttribute('role', 'listbox'); m.id = id + '-listbox';
    i.setAttribute('aria-controls', m.id); i.setAttribute('aria-expanded', 'true');
    const q = i.value.toLowerCase(), l = (slow && q.length < 2) ? [] : o.filter(x => x.toLowerCase().includes(q));
    if (!l.length) m.innerHTML = `<div class="none">${slow && q.length < 2 ? 'Type to search' : 'No options'}</div>`;
    for (const x of l.slice(0, 60)) { const d = document.createElement('div'); d.setAttribute('role', 'option'); d.textContent = x;
      d.onmousedown = e => { e.preventDefault(); V[n] = x; v.className = 'select__single-value'; v.textContent = x; i.value = ''; close(); i.dispatchEvent(new Event('change', {bubbles: true})); }; m.append(d); }
    el.append(m); };
  const later = () => { clearTimeout(timer); if (slow) { close(); timer = setTimeout(show, 600); } else show(); };
  i.addEventListener('focus', later); i.addEventListener('input', later); i.addEventListener('blur', () => setTimeout(close, 200));
  el.querySelector('.icon').onclick = () => { i.focus(); show(); };
  i.addEventListener('keydown', e => { if (e.key === 'Enter' && m) { const f = m.querySelector('[role=option]'); if (f) { e.preventDefault(); f.dispatchEvent(new MouseEvent('mousedown')); } } if (e.key === 'Escape') close(); });
}
// a Workday list behind a button
function wd(el) {
  const n = el.dataset.n, id = el.dataset.id, o = JSON.parse(el.dataset.o);
  el.innerHTML = `<label id="${id}-l">${el.dataset.label}</label><button type="button" id="${id}" aria-haspopup="listbox" aria-labelledby="${id}-l" data-automation-id="selectWidget">Select One</button>`;
  const b = el.querySelector('button');
  b.onclick = () => { document.querySelectorAll('.pop').forEach(x => x.remove()); const u = document.createElement('ul'); u.className = 'menu pop'; u.setAttribute('role', 'listbox');
    for (const x of ['Select One', ...o]) { const li = document.createElement('li'); li.setAttribute('role', 'option'); li.textContent = x; li.onclick = () => { b.textContent = x; V[n] = x === 'Select One' ? '' : x; u.remove(); }; u.append(li); }
    el.append(u); };
}
function build(root) { root.querySelectorAll('.rs:not([data-on])').forEach(e => { e.dataset.on = 1; rs(e); }); root.querySelectorAll('.wd:not([data-on])').forEach(e => { e.dataset.on = 1; wd(e); }); }
document.addEventListener('keydown', e => { if (e.key === 'Escape') document.querySelectorAll('.pop').forEach(x => x.remove()); });
"""


def _rs(n: str, label: str, opts: list[str], req=True, slow=False) -> str:
    return (f'<div class=rs data-n="{n}" data-id="{n}" data-label="{_h.escape(label)}{"*" if req else ""}" data-o=\'{_h.escape(json.dumps(opts))}\''
            f'{" data-req=1" if req else ""}{" data-async=1" if slow else ""}></div>')


def _wd(n: str, label: str, opts: list[str]) -> str:
    return f'<div class=wd data-n="{n}" data-id="{n}" data-label="{_h.escape(label)}*" data-o=\'{_h.escape(json.dumps(opts))}\'></div>'


YEARS = [str(y) for y in range(2027, 2009, -1)]
SCHOOLS = ["Example State University", "Example University", "Example University of Technology", "Sample College", "Sample Community College", "Other"]
DEGREES = ["High School", "Associate's Degree", "Bachelor's Degree", "Master's Degree", "Doctor of Philosophy (Ph.D.)", "Other"]
FIELDS = ["Computer Science", "Electrical Engineering", "Mechanical Engineering", "Robotics", "Mathematics", "Other"]
YN = ["Yes", "No"]


class Site:
    """One practice copy of a career site: `pages` served at /form, `check(sent)` marks what arrived."""

    def __init__(self, seed: int, family: str | None = None):
        self.r = r = random.Random(seed)
        self.family = family or r.choice(FAMILIES)
        self.jobs = jobs_for(seed)
        self.most = r.choice([0, 0, 2000, 500, 255])            # the description box's limit
        self.checks: list[tuple[str, str, object]] = []          # (what, name in what's sent, test)
        self.job_page = ""                                       # its own posting page, when that is part of what it copies
        self.page = reword(getattr(self, "_" + self.family)(), random.Random(seed + 1))

    # what to expect, block by block
    def expect_jobs(self, names: dict, base: int = 0, current_box=True):
        """names: field -> pattern with {i}; month/year pairs or whole dates."""
        for i, j in enumerate(self.jobs):
            k = i + base
            fmt = lambda f: names[f].format(i=k)
            s, e = _ym(j["start"]), _ym(j["end"])
            for f, want in (("title", j["title"]), ("company", j["company"]), ("place", j["place"])):
                if f in names:
                    self.checks.append((f"job {i + 1} {f}", fmt(f), (lambda w: lambda v: str(v or "").strip().lower() == w.lower())(want)))
            if "from_m" in names:
                self.checks.append((f"job {i + 1} start month", fmt("from_m"), (lambda m: lambda v: month_ok(v, m))(s[1])))
                self.checks.append((f"job {i + 1} start year", fmt("from_y"), (lambda y: lambda v: str(v or "").strip() == str(y))(s[0])))
            if "from" in names:
                self.checks.append((f"job {i + 1} start", fmt("from"), (lambda d: lambda v: date_ok(v, d))(s)))
            if e and "to_m" in names:
                self.checks.append((f"job {i + 1} end month", fmt("to_m"), (lambda m: lambda v: month_ok(v, m))(e[1])))
                self.checks.append((f"job {i + 1} end year", fmt("to_y"), (lambda y: lambda v: str(v or "").strip() == str(y))(e[0])))
            if e and "to" in names:
                self.checks.append((f"job {i + 1} end", fmt("to"), (lambda d: lambda v: date_ok(v, d))(e)))
            if "current" in names:
                now = j["end"] == "Present"
                self.checks.append((f"job {i + 1} current", fmt("current"), (lambda c: lambda v: (v in (True, "Yes", "yes", "on")) == c)(now)))
            if "desc" in names:
                self.checks.append((f"job {i + 1} description", fmt("desc"), (lambda t: lambda v: desc_ok(v, t, self.most))(j["text"])))
        if "title" in names:                                     # no block left over, no job missing
            extra = names["title"].format(i=len(self.jobs) + base)
            self.checks.append(("no extra job", extra, lambda v: v in (None, "")))

    def expect(self, what: str, name: str, want):
        self.checks.append((what, name, want if callable(want) else (lambda w: lambda v: str(v or "").strip().lower() == str(w).lower())(want)))

    def check(self, sent: dict) -> list[tuple[str, bool, str]]:
        return [(what, bool(test(sent.get(name))), str(sent.get(name))[:60]) for what, name, test in self.checks]

    def html(self, body: str, script: str) -> str:
        return f"<!doctype html><html><head><meta charset=utf-8><title>Apply</title>{CSS}</head><body>{body}<script>(() => {{{BASE_JS}\n{script}\n}})();</script></body></html>"

    def _ml(self) -> str:
        return f' maxlength="{self.most}"' if self.most else ""

    # ------------------------------------------------------------ workday
    def _workday(self):
        r = self.r
        add = r.choice(["Add", "Add Work Experience"])
        js = r"""
const app = document.body.querySelector('#app'); let step = 0;
const head = t => `<h1>Perception Intern</h1><div data-automation-id="progressBar">Step ${step + 1} of 4</div><h2 data-automation-id="pageHeader">${t}</h2><div id=msg role=alert class=err></div>`;
const say = m => { msg.textContent = m; };
const dateSec = (n, lab) => `<div role=group aria-labelledby="${n}-l" data-automation-id="formField-${n}"><label id="${n}-l">${lab}</label><div class=dates data-automation-id="dateInputWrapper">
  <input name="${n}_m" data-automation-id="dateSectionMonth-input" role="spinbutton" aria-label="Month" aria-valuemin=1 aria-valuemax=12 placeholder="MM" maxlength=2> /
  <input name="${n}_y" data-automation-id="dateSectionYear-input" role="spinbutton" aria-label="Year" aria-valuemin=1900 aria-valuemax=2100 placeholder="YYYY" maxlength=4>
  <button type=button class=icon aria-label="Calendar" data-automation-id="dateIcon">&#128197;</button></div></div>`;
let w = 0;
const jobBlock = k => `<div class=block role=group aria-labelledby="we${k}" data-automation-id="workExperience-${k}"><h4 id="we${k}">Work Experience ${k}</h4>
  <button type=button data-automation-id="panel-set-delete-button" class="del">Delete</button>
  <label for="jt${k}">Job Title*</label><input id="jt${k}" name="job${k}" data-automation-id="jobTitle" required>
  <label for="co${k}">Company*</label><input id="co${k}" name="co${k}" data-automation-id="company" required>
  <label for="lo${k}">Location</label><input id="lo${k}" name="loc${k}" data-automation-id="location">
  <label><input type=checkbox name="cur${k}" data-automation-id="currentlyWorkHere"> I currently work here</label>
  ${dateSec('from' + k, 'From*')}<div class=to>${dateSec('to' + k, 'To*')}</div>
  <label for="rd${k}">Role Description</label><textarea id="rd${k}" name="desc${k}" data-automation-id="description" __ML__></textarea></div>`;
const S = {
  info() { step = 0; app.innerHTML = head('My Information') + `<div class=wd data-n=source data-id=source data-label="How Did You Hear About Us?*" data-o='["Company Website","Job Board","Referral"]'></div>
    <label for=g>Given Name(s)*</label><input id=g name=given required><label for=f>Family Name*</label><input id=f name=family required>
    <label for=em>Email Address*</label><input id=em name=email required><label for=ph>Phone Number*</label><input id=ph name=phone required>
    <button data-automation-id="pageFooterNextButton" id=n>Save and Continue</button>`; build(app);
    n.onclick = () => { keep(); const o = collect(); if (!o.given || !o.family || !o.email || !V.source) return say('Errors Found: fill the required fields'); S.exp(); }; },
  exp() { step = 1; w = 0; app.innerHTML = head('My Experience') + `<section data-automation-id="workExperienceSection" aria-labelledby=wh><h3 id=wh>Work Experience</h3><div id=wl></div>
    <button type=button id=aw data-automation-id="Add">ADD</button></section>
    <section data-automation-id="educationSection" aria-labelledby=eh><h3 id=eh>Education</h3><div id=el></div><button type=button id=ae data-automation-id="Add">Add</button></section>
    <h3>Resume/CV</h3><div data-automation-id="file-upload-drop-zone"><p>Drop file here</p><button type=button>Select files</button><input type=file class=hide name=resume></div>
    <button data-automation-id="pageFooterNextButton" id=n>Save and Continue</button>`;
    let d = 0;
    aw.onclick = () => { w++; aw.textContent = 'Add Another'; wl.insertAdjacentHTML('beforeend', jobBlock(w));
      const b = wl.lastElementChild; b.querySelector('.del').onclick = () => b.remove();
      const cur = b.querySelector('[data-automation-id=currentlyWorkHere]'); cur.onchange = () => { b.querySelector('.to').style.display = cur.checked ? 'none' : ''; };
      for (const s of b.querySelectorAll('[role=spinbutton]')) s.addEventListener('input', () => { s.setAttribute('aria-valuenow', s.value); if (s.value.length >= s.maxLength) { const nx = s.parentElement.querySelectorAll('[role=spinbutton]')[1]; if (nx && nx !== s) nx.focus(); } }); };
    ae.onclick = () => { d++; ae.textContent = 'Add Another'; el.insertAdjacentHTML('beforeend', `<div class=block role=group aria-labelledby="ed${d}"><h4 id="ed${d}">Education ${d}</h4>
      <label for="sc${d}">School or University*</label><input id="sc${d}" name="school${d}" required><div class=wd data-n="deg${d}" data-id="deg${d}" data-label="Degree*" data-o='DEG'></div></div>`); build(el); };
    n.onclick = () => { keep(); const o = collect(); if (!o.resume) return say('Errors Found: Resume is required');
      for (let k = 1; k <= w; k++) if (document.querySelector('#jt' + k) && (!o['job' + k] || !o['co' + k] || !o['from' + k + '_m'])) return say('Errors Found: Work Experience ' + k + ' is incomplete');
      S.qs(); }; },
  qs() { step = 2; app.innerHTML = head('Application Questions') + `<div class=wd data-n=auth data-id=auth data-label="Are you legally authorized to work in the United States?*" data-o='["Yes","No"]'></div>
    <button data-automation-id="pageFooterBackButton" id=bk>Back</button> <button data-automation-id="pageFooterNextButton" id=n>Save and Continue</button>`; build(app);
    bk.onclick = S.exp; n.onclick = () => { keep(); if (!V.auth) return say('Errors Found'); S.review(); }; },
  review() { step = 3; app.innerHTML = head('Review') + `<p>Review your application.</p><button data-automation-id="pageFooterBackButton" id=bk>Back</button> <button data-automation-id="pageFooterNextButton" id=n>Submit</button>`;
    bk.onclick = S.qs; n.onclick = send; } };
S.info();
""".replace("__ML__", self._ml()).replace("DEG", _h.escape(json.dumps(DEGREES))).replace(">ADD<", f">{add}<")
        self.expect_jobs({"title": "job{i}", "company": "co{i}", "place": "loc{i}", "from_m": "from{i}_m", "from_y": "from{i}_y", "to_m": "to{i}_m", "to_y": "to{i}_y",
                          "current": "cur{i}", "desc": "desc{i}"}, base=1)
        self.expect("school 1", "school1", "Example University")
        self.expect("degree 1", "deg1", "Master's Degree")
        self.expect("resume", "resume", lambda v: str(v or "").endswith(".pdf"))
        return self.html("<div id=app></div>", js)

    # ------------------------------------------------------------ greenhouse
    def _greenhouse(self):
        m = MONTHS
        rows = lambda k: f"""<div class="employment-form block" data-k={k}><div class=header-row><p>Employment</p><button type=button class=icon aria-label="Remove employment">&#128465;</button></div>
          <label for="company-name-{k}">Company name*</label><input id="company-name-{k}" name="company-name-{k}" required>
          <label for="title-{k}">Title*</label><input id="title-{k}" name="title-{k}" required>
          {_rs(f"start-date-month-{k}", "Start date month", m)}<label for="start-date-year-{k}">Start date year*</label><input id="start-date-year-{k}" name="start-date-year-{k}" required>
          {_rs(f"end-date-month-{k}", "End date month", m)}<label for="end-date-year-{k}">End date year*</label><input id="end-date-year-{k}" name="end-date-year-{k}" required>
          <label><input type=checkbox id="current-role-{k}_1" name="current-role-{k}"> Current role</label></div>"""
        edu = lambda k: f"""<div class="education--form block" data-k={k}><p>Education</p>{_rs(f"school--{k}", "School", SCHOOLS, slow=True)}{_rs(f"degree--{k}", "Degree", DEGREES)}{_rs(f"discipline--{k}", "Discipline", FIELDS)}</div>"""
        body = f"""<h1>Perception Intern</h1><p>Acme · Boston, MA</p><form id=f onsubmit="return false"><h2>Apply for this job</h2><p>* indicates a required field</p>
          <label for=first_name>First Name*</label><input id=first_name name=first_name required><label for=last_name>Last Name*</label><input id=last_name name=last_name required>
          <label for=email>Email*</label><input id=email name=email required>{_rs("country", "Country", ["India", "United Kingdom", "United States"], req=False)}
          <label for=phone>Phone</label><input id=phone name=phone type=tel>
          <div class=file-upload><p id=rl>Resume/CV*</p><button type=button onclick="resume.click()">Attach</button><button type=button>Dropbox</button><button type=button>Google Drive</button><button type=button>Enter manually</button>
          <input type=file id=resume name=resume class=hide aria-labelledby=rl></div>
          <div class=employment--container><h3>Employment</h3><div id=emp>{rows(0)}</div><button type=button class=add-another-button id=addj>Add another</button></div>
          <div class=education--container><h3>Education</h3><div id=edu>{edu(0)}</div><button type=button class=add-another-button id=adde>Add another</button></div>
          {_rs("question_1", "Are you legally authorized to work in the United States?", YN)}{_rs("question_2", "Will you now or in the future require sponsorship for employment visa status?", YN)}
          <button type=submit id=go>Submit application</button></form>"""
        js = f"""
const ROWS = {json.dumps(rows("K"))}, EDU = {json.dumps(edu("K"))};
let nj = 1, ne = 1;
const wire = b => {{ const x = b.querySelector('[aria-label="Remove employment"]'); if (x) x.onclick = () => b.remove(); }};
wire(emp.firstElementChild); build(document);
addj.onclick = () => {{ emp.insertAdjacentHTML('beforeend', ROWS.replaceAll('-K', '-' + nj).replaceAll('data-k=K', 'data-k=' + nj)); wire(emp.lastElementChild); build(emp); nj++; }};
adde.onclick = () => {{ edu.insertAdjacentHTML('beforeend', EDU.replaceAll('--K', '--' + ne).replaceAll('data-k=K', 'data-k=' + ne)); build(edu); ne++; }};
const now = e => {{ const b = e.closest('.employment-form'); return b && /end-date/.test(e.id || e.dataset.n || '') && b.querySelector('[id^=current-role]').checked; }};
go.onclick = () => {{ const o = collect(); const miss = [...document.querySelectorAll('input[required]:not(.hide)')].filter(e => !e.value && e.offsetParent && !now(e));
  for (const r of document.querySelectorAll('.rs[data-req]')) if (!V[r.dataset.n] && !now(r)) miss.push(r);
  if (miss.length || !o.resume) {{ document.querySelectorAll('.err').forEach(e => e.remove()); for (const e of miss) e.insertAdjacentHTML('afterend', '<div class=err>This field is required.</div>'); return; }}
  send(); }};
"""
        self.expect_jobs({"title": "title-{i}", "company": "company-name-{i}", "from_m": "start-date-month-{i}", "from_y": "start-date-year-{i}", "to_m": "end-date-month-{i}",
                          "to_y": "end-date-year-{i}", "current": "current-role-{i}"})
        self.expect("school 1", "school--0", "Example University")
        self.expect("degree 1", "degree--0", "Master's Degree")
        self.expect("discipline 1", "discipline--0", "Robotics")
        self.expect("sponsorship", "question_2", "Yes")
        return self.html(body, js)

    # ------------------------------------------------------------ smartrecruiters
    def _smartrec(self):
        body = f"""<h1>Perception Intern</h1><form id=f onsubmit="return false"><h2>Personal information</h2>
          <label for=fn>First name*</label><input id=fn name=firstName required><label for=ln>Last name*</label><input id=ln name=lastName required>
          <label for=em>Email*</label><input id=em name=email required><label for=cf>Confirm your email*</label><input id=cf name=confirmEmail required>
          <section aria-labelledby=xh><h3 id=xh>Experience</h3><div id=cards></div><button type=button id=addx aria-label="Add experience">+ Add</button></section>
          <section aria-labelledby=eh><h3 id=eh>Education</h3><label for=ins>Institution</label><input id=ins name=institution><label for=maj>Major</label><input id=maj name=major></section>
          <h3>Resume</h3><input type=file name=resume aria-label="Choose a file">
          <label><input type=checkbox name=consent> I agree that my data may be kept for future openings</label>
          <button type=button id=go>Submit</button></form>"""
        js = f"""
V.exp = [];
const MONTHS = {json.dumps(MONTHS)}, YEARS = {json.dumps(YEARS)};
const sel = (n, lab, o) => `<label for="${{n}}">${{lab}}</label><select id="${{n}}"><option value="">${{lab}}</option>${{o.map(x => `<option>${{x}}</option>`).join('')}}</select>`;
const draw = () => {{ cards.innerHTML = V.exp.map((x, k) => `<div class=card><b>${{esc(x.title)}}</b> at ${{esc(x.company)}}<br>${{esc(x.from)}} - ${{x.current ? 'Present' : esc(x.to)}}
  <button type=button class=icon aria-label="Edit experience" data-k=${{k}}>&#9998;</button><button type=button class=icon aria-label="Delete experience" data-d=${{k}}>&#128465;</button></div>`).join('');
  cards.querySelectorAll('[data-d]').forEach(b => b.onclick = () => {{ V.exp.splice(+b.dataset.d, 1); draw(); }}); }};
addx.onclick = () => {{ document.body.insertAdjacentHTML('beforeend', `<div class=shade></div><div role=dialog aria-modal=true aria-labelledby=dh><h3 id=dh>Add experience</h3>
  <label for=xt>Title*</label><input id=xt required><label for=xc>Company*</label><input id=xc required><label for=xl>Office location</label><input id=xl>
  <label for=xd>Description</label><textarea id=xd{self._ml()}></textarea><label><input type=checkbox id=xn> I currently work here</label>
  <fieldset><legend>From*</legend><div class=dates>${{sel('xfm', 'Month', MONTHS)}}${{sel('xfy', 'Year', YEARS)}}</div></fieldset>
  <fieldset id=xto><legend>To*</legend><div class=dates>${{sel('xtm', 'Month', MONTHS)}}${{sel('xty', 'Year', YEARS)}}</div></fieldset>
  <div id=xe class=err></div><button type=button id=xx>Cancel</button> <button type=button id=xs>Save</button></div>`);
  const dlg = document.querySelector('[role=dialog]'), shut = () => {{ dlg.remove(); document.querySelector('.shade').remove(); }};
  xn.onchange = () => {{ xto.style.display = xn.checked ? 'none' : ''; }};
  xx.onclick = shut;
  xs.onclick = () => {{ const t = s => s.selectedIndex > 0 ? s.options[s.selectedIndex].text : '';
    if (!xt.value || !xc.value || !t(xfm) || !t(xfy) || (!xn.checked && (!t(xtm) || !t(xty)))) {{ xe.textContent = 'Please fill in the required fields.'; return; }}
    V.exp.push({{title: xt.value, company: xc.value, place: xl.value, desc: xd.value, current: xn.checked, from_m: t(xfm), from_y: t(xfy), to_m: t(xtm), to_y: t(xty),
      from: t(xfm) + ' ' + t(xfy), to: t(xtm) + ' ' + t(xty)}}); shut(); draw(); }}; }};
go.onclick = () => {{ const o = collect(); if (!o.firstName || !o.email || o.email !== o.confirmEmail) return; send(); }};
const flat = () => {{ const o = {{}}; V.exp.forEach((x, k) => {{ for (const f in x) o['exp' + k + '_' + f] = x[f]; }}); return o; }};
const _send = send; send = async () => {{ Object.assign(V, flat()); delete V.exp; return _send(); }};

"""
        self.expect_jobs({"title": "exp{i}_title", "company": "exp{i}_company", "place": "exp{i}_place", "from_m": "exp{i}_from_m", "from_y": "exp{i}_from_y",
                          "to_m": "exp{i}_to_m", "to_y": "exp{i}_to_y", "current": "exp{i}_current", "desc": "exp{i}_desc"})
        self.expect("confirm email", "confirmEmail", lambda v: "@" in str(v or ""))
        return self.html(body, js)

    # ------------------------------------------------------------ successfactors
    def _successf(self):
        body = f"""<h1>Perception Intern</h1><div id=app><h2>Candidate Profile</h2>
          <table><tr><td><label for=fn>First Name *</label></td><td><input id=fn name=firstName required></td></tr>
          <tr><td><label for=ln>Last Name *</label></td><td><input id=ln name=lastName required></td></tr>
          <tr><td><label for=em>Email *</label></td><td><input id=em name=email required></td></tr></table>
          <h3 id=ph>Previous Employment</h3><div id=pe aria-labelledby=ph></div><a href="#" id=addp role=button>Add Previous Employment</a>
          <h3>Resume</h3><input type=file name=resume aria-label="Upload Resume">
          <p><button type=button id=go>Apply</button></p></div>"""
        js = f"""
let k = 0;
addp.onclick = e => {{ e.preventDefault(); k++; pe.insertAdjacentHTML('beforeend', `<fieldset class=block><legend>Previous Employment ${{k}}</legend><table>
  <tr><td><label for=emp${{k}}>Employer *</label></td><td><input id=emp${{k}} name=employer${{k}} required></td></tr>
  <tr><td><label for=jt${{k}}>Job Title *</label></td><td><input id=jt${{k}} name=jobTitle${{k}} required></td></tr>
  <tr><td><label for=sd${{k}}>Start Date *</label></td><td><input id=sd${{k}} name=startDate${{k}} placeholder="MM/DD/YYYY" required><button type=button class=icon aria-label="Open calendar">&#128197;</button></td></tr>
  <tr><td><label for=ed${{k}}>End Date</label></td><td><input id=ed${{k}} name=endDate${{k}} placeholder="MM/DD/YYYY"><button type=button class=icon aria-label="Open calendar">&#128197;</button></td></tr>
  <tr><td><label for=pr${{k}}>Present Employer</label></td><td><select id=pr${{k}} name=present${{k}}><option value="">No Selection</option><option>Yes</option><option>No</option></select></td></tr>
  <tr><td><label for=ds${{k}}>Description</label></td><td><textarea id=ds${{k}} name=desc${{k}}{self._ml()}></textarea></td></tr></table>
  <a href="#" class=rm>Delete</a></fieldset>`); const b = pe.lastElementChild; b.querySelector('.rm').onclick = ev => {{ ev.preventDefault(); b.remove(); }}; }};
go.onclick = () => {{ const o = collect(); if (!o.firstName || !o.resume) return; for (let i = 1; i <= k; i++) if (o['employer' + i] === '' || !/^\\d{{2}}\\/\\d{{2}}\\/\\d{{4}}$/.test(o['startDate' + i] || '01/01/2000')) return alert('Check the dates: MM/DD/YYYY');
  send(); }};
"""
        self.expect_jobs({"title": "jobTitle{i}", "company": "employer{i}", "from": "startDate{i}", "to": "endDate{i}", "desc": "desc{i}"}, base=1)
        for i, j in enumerate(self.jobs, 1):
            self.expect(f"job {i} present employer", f"present{i}", lambda v, c=j["end"] == "Present": (v == "Yes") if c else v in ("No", "", None))
        return self.html(body, js)

    # ------------------------------------------------------------ icims
    def _icims(self):
        opts = lambda o, first: f'<option value="">{first}</option>' + "".join(f"<option>{x}</option>" for x in o)
        block = lambda k: f"""<div class=block id=wb{k}><h4>Work Experience</h4>
          <label for=em{k}>Employer<span>*</span></label><input id=em{k} name="employer_{k}" required>
          <label for=ti{k}>Title<span>*</span></label><input id=ti{k} name="title_{k}" required>
          <fieldset><legend>Start Date</legend><select name="sm_{k}" title="Month">{opts(MONTHS, "(Month)")}</select><select name="sy_{k}" title="Year">{opts(YEARS, "(Year)")}</select></fieldset>
          <fieldset><legend>End Date</legend><select name="em_{k}" title="Month">{opts(MONTHS, "(Month)")}</select><select name="ey_{k}" title="Year">{opts(YEARS, "(Year)")}</select></fieldset>
          <label><input type=checkbox name="cur_{k}"> I currently work here</label>
          <label for=du{k}>Description of Duties</label><textarea id=du{k} name="duties_{k}"{self._ml()}></textarea></div>"""
        body = f"""<h1>Acme Careers</h1><div class=iCIMS_JobContent><h2>Profile</h2>
          <label for=fn>First Name*</label><input id=fn name=first required><label for=ln>Last Name*</label><input id=ln name=last required>
          <label for=em>Email*</label><input id=em name=email required><h3>Work Experience</h3><div id=wl>{block(0)}</div>
          <button type=button id=more>Add Another Work Experience</button><h3>Attachments</h3><input type=file name=resume aria-label="Resume">
          <p><input type=submit id=go value="Submit Profile"></p></div>"""
        js = f"""const B = {json.dumps(block("K"))}; let k = 1;
more.onclick = () => {{ wl.insertAdjacentHTML('beforeend', B.replaceAll('K', k)); k++; }};
go.onclick = () => {{ const o = collect(); if (!o.first || !o.email || !o.resume) return; send(); }};"""
        self.expect_jobs({"title": "title_{i}", "company": "employer_{i}", "from_m": "sm_{i}", "from_y": "sy_{i}", "to_m": "em_{i}", "to_y": "ey_{i}", "current": "cur_{i}", "desc": "duties_{i}"})
        return self.html(body, js)

    # ------------------------------------------------------------ taleo
    def _taleo(self):
        opts = lambda o: '<option value="">Select</option>' + "".join(f"<option>{x}</option>" for x in o)
        block = lambda k: f"""<div class=block><h4>Work Experience {k + 1}</h4>
          <label><input type=checkbox name="current_{k}"> Current Job</label>
          <label for=e{k}>Employer</label><input id=e{k} name="employer_{k}">
          <label for=j{k}>Job Function</label><input id=j{k} name="function_{k}">
          <label id=sl{k}>Start Date</label><span role=group aria-labelledby=sl{k}><select name="startm_{k}" aria-label="Month">{opts(MONTHS)}</select><select name="starty_{k}" aria-label="Year">{opts(YEARS)}</select></span>
          <label id=el{k}>End Date</label><span role=group aria-labelledby=el{k}><select name="endm_{k}" aria-label="Month">{opts(MONTHS)}</select><select name="endy_{k}" aria-label="Year">{opts(YEARS)}</select></span>
          <label for=a{k}>Achievements</label><textarea id=a{k} name="ach_{k}"{self._ml()}></textarea></div>"""
        js = f"""const B = {json.dumps(block(99))}; let k = 1;
const page1 = `<h2>General Profile</h2><label for=fn>First Name*</label><input id=fn name=fname required><label for=ln>Last Name*</label><input id=ln name=lname required><label for=em>Email Address*</label><input id=em name=email required>
  <p><button type=button id=n1>Save and Continue</button></p>`;
const page2 = () => `<h2>Work Experience</h2><div id=wl>${{B.replaceAll('99', '0').replace('Experience 100', 'Experience 1')}}</div><a href="#" id=more role=button>Add Work Experience</a>
  <h3>Attachments</h3><input type=file name=resume aria-label="Attach a resume"><p><button type=button id=n2>Save and Continue</button></p>`;
app.innerHTML = page1; n1.onclick = () => {{ keep(); if (!collect().fname) return; app.innerHTML = page2();
  more.onclick = e => {{ e.preventDefault(); wl.insertAdjacentHTML('beforeend', B.replaceAll('_99', '_' + k).replaceAll('e99', 'e' + k).replaceAll('j99', 'j' + k).replaceAll('l99', 'l' + k).replaceAll('a99', 'a' + k).replace('Experience 100', 'Experience ' + (k + 1))); k++; }};
  n2.onclick = () => {{ keep(); app.innerHTML = '<h2>Review and Submit</h2><p><button type=button id=sb>Submit</button></p>'; sb.onclick = send; }}; }};"""
        self.expect_jobs({"title": "function_{i}", "company": "employer_{i}", "from_m": "startm_{i}", "from_y": "starty_{i}", "to_m": "endm_{i}", "to_y": "endy_{i}", "current": "current_{i}", "desc": "ach_{i}"})
        return self.html("<h1>Perception Intern</h1><div id=app></div>", js)

    # ------------------------------------------------------------ oracle
    def _oracle(self):
        r = self.r
        self.jobs = []                                           # it takes the experience from the resume
        late, has_own = r.choice([200, 600, 1100]), r.random() < .5
        far = [("ASHTON", "IDAHO", "83420"), ("SPRINGFIELD", "ILLINOIS", "62701"), ("TROY", "NEW YORK", "12180"), ("DAYTON", "OHIO", "45402"), ("SPRINGFIELD", "MISSOURI", "65801")]
        places = r.sample(far, r.randint(1, 4)) + ([("SPRINGFIELD", "MASSACHUSETTS", "01101")] if has_own else [])
        r.shuffle(places)
        zips = r.random() < .4
        streets = [{"t": f"12 ELM ST, {c}, {st}{' ' + z if zips else ''}", "c": c.title(), "s": st.title(), "z": z} for c, st, z in places]
        end = r.choice(["<button type=button id=go>Submit</button>", '<a href="#" id=go>Submit</a>'])
        self.job_page = """<!doctype html><html><head><meta charset=utf-8><title>Careers</title></head><body><p>Skip to main content.</p><footer>Terms and Conditions · Privacy Policy</footer>
<div><label for=bot>Ask Me Something</label><input id=bot role=combobox aria-autocomplete=list></div><script>setTimeout(() => { document.body.insertAdjacentHTML('afterbegin',
'<h1>Perception Intern</h1><p>Boston, MA</p><p>' + 'Acme builds robots that see. You will work on mapping, detection and tests with a small team. '.repeat(16) + '</p><a href="/form">Apply Now</a>'); }, %d)</script></body></html>""" % r.choice([900, 1800, 2600])
        js = """
const app = $('#app'), STREETS = %s, LATE = %d; let read = false;
// a list under a text box: type, wait, pick; the choice is written into the box, late
function cx(id, name, label, list, more) {
  const w = $('#' + id); w.innerHTML = `<label for="${id}-i">${label} *</label><input id="${id}-i" role=combobox aria-autocomplete=list aria-expanded=false aria-controls="${id}-m" autocomplete=off required><div role=listbox id="${id}-m" class=menu hidden></div>`;
  const i = w.querySelector('input'), m = w.querySelector('.menu'); let timer; i.value = V[name] || '';
  const show = () => { const q = i.value.toLowerCase(), l = list(q); m.innerHTML = ''; m.hidden = !l.length;
    for (const x of l) { const d = document.createElement('div'); d.setAttribute('role', 'option'); d.textContent = x.t; d.onclick = () => { m.hidden = true; m.innerHTML = ''; i.value = '';
      setTimeout(() => { i.value = x.v || x.t; V[name] = i.value; if (more) more(x); }, LATE); }; m.append(d); } };
  i.onclick = show; i.oninput = () => { V[name] = more ? i.value : ''; clearTimeout(timer); timer = setTimeout(show, 250); };
  i.onkeydown = e => { if (e.key === 'Escape') { m.hidden = true; m.innerHTML = ''; } }; i.onblur = () => setTimeout(() => { m.hidden = true; }, 200);
  return i;
}
const plain = o => q => o.filter(t => t.toLowerCase().includes(q)).map(t => ({t}));
const ALL = [{z: '01101', c: 'Springfield', s: 'Massachusetts'}, ...STREETS];
function draw() {
  app.innerHTML = `<h2>Perception Intern</h2><h3>My Profile</h3><label for=im>Import your profile from resume</label><input type=file id=im name=import>
    <h3>Contact Information</h3><label for=ln>Last Name *</label><input id=ln name=last required><label for=fn>First Name *</label><input id=fn name=first required>
    <h3>Address</h3><div id=st></div><label for=a2>Address Line 2</label><input id=a2 name=street2><div id=zi></div><div id=ci></div><div id=sa></div>
    <h3>Application Questions</h3><div id=au></div><h3>Diversity Information</h3><div id=ge></div>
    <h3>Supporting Documents and URLs</h3><label for=ur>Upload Resume *</label><input type=file id=ur name=resume required><p>%s</p>`;
  for (const e of app.querySelectorAll('[name]')) if (e.type !== 'file') { e.value = KEPT[e.name] || ''; e.oninput = () => { KEPT[e.name] = e.value; }; }
  cx('st', 'street', 'Address Line 1', q => q.length < 3 ? [] : STREETS.filter(x => x.t.toLowerCase().includes(q.split(' springfield')[0])).map(x => ({...x, v: x.t.split(',')[0]})),
    x => { for (const [id, n, v] of [['zi', 'zip', x.z], ['ci', 'city', x.c], ['sa', 'state', x.s]]) { V[n] = v; $('#' + id + '-i').value = v; } });
  cx('zi', 'zip', 'ZIP Code', plain([...new Set(ALL.map(x => x.z))])); cx('ci', 'city', 'City', plain([...new Set(ALL.map(x => x.c))])); cx('sa', 'state', 'State', plain([...new Set(ALL.map(x => x.s))]));
  cx('au', 'auth', 'Are you legally authorized to work in the United States?', () => [{t: 'Yes'}, {t: 'No'}]); cx('ge', 'gender', 'Gender', () => ['Female', 'Male', 'Nonbinary', 'Decline to self-identify'].map(t => ({t})));
  im.onchange = () => { V.import = im.files[0].name; setTimeout(() => { if (!read) { read = true; KEPT.first = 'Alex'; draw(); } }, 500); };
  go.onclick = e => { e.preventDefault(); const o = collect(); if (['last', 'first', 'street', 'zip', 'city', 'state', 'auth', 'gender', 'resume'].some(k => !o[k])) return; send(); };
}
draw();
""" % (json.dumps(streets), late, end)
        for what, name, want in (("street", "street", "12 Elm St"), ("ZIP", "zip", "01101"), ("city", "city", "Springfield"), ("state", "state", "Massachusetts"),
                                 ("work permission", "auth", "Yes"), ("first name", "first", "Alex"), ("apartment", "street2", "Apt 3")):
            self.expect(what, name, want)
        self.expect("resume", "resume", lambda v: str(v or "").endswith(".pdf"))
        return self.html("<div id=app></div>", js)

    # ------------------------------------------------------------ paycor: questions first, and "buttons" that are plain boxes
    def _paycor(self):
        r = self.r
        self.jobs = []                                           # it reads the experience from the resume
        first = r.random() < .6                                  # a page of Yes/No questions before the form
        yes = r.random() < .5
        opts = lambda o, top: f'<option value="">{top}</option>' + "".join(f"<option>{x}</option>" for x in o)
        yn = lambda n, q: f"""<dd><div><div class=ql><span><img alt=""></span> <label>{q}</label></div><div class=qi><input type=hidden name="q_{n}" value="{_h.escape(q)}">
          <div><input type=checkbox value=Yes name="a_{n}" data-one=1 required>Yes </div><div><input type=checkbox value=No name="a_{n}" data-one=1 required>No </div></div></div></dd>"""
        pre = [("move", "This position is based in Boston, Massachusetts. Are you willing to relocate for this position?", "Yes"),
               ("legal", "Are you legally authorized to work in the United States?", "Yes")]
        r.shuffle(pre)
        ask = "".join(f'<div class=qw><div class=qq>{q}</div><div><div id="y_{n}" class=yb onclick="pick(this)">Yes</div></div><div><div id="n_{n}" class=nb onclick="pick(this)">No</div></div></div>' for n, q, _ in pre)
        self.job_page = f"""<!doctype html><html><head><meta charset=utf-8><title>Careers</title>{CSS}</head><body><h1>Perception Intern</h1><p>Boston, MA</p><p>{'Acme builds robots that see. You will work on mapping, detection and tests with a small team. ' * 12}</p>
          <style>.bb{{display:inline-block;background:#124;color:#fff;padding:8px;cursor:pointer}}</style><div class=bb onclick="location.href='/form'">Apply for this Position</div> <a href="#">Go back to the job list</a></body></html>"""
        form = f"""<div id=title>Application For Employment</div><form id=up><input id=rf name=resume type=file style="position:absolute;left:-1000000em" required><dl><dt>* Apply with a Resume</dt>
          <dd><div>Upload a text, word or pdf file by clicking a link below, or drag and drop into this box.</div><label for=rf>Choose a File</label> <a href="#">Google Drive</a> <a href="#">Dropbox</a></dd></dl></form>
          <form id=main onsubmit="return false"><dl><dt>Personal Information</dt>
          <dd><label for=fn>First Name</label><input id=fn name=first required></dd><dd><label for=pn>Preferred Name</label><input id=pn name=preferred></dd><dd><label for=ln>Last Name</label><input id=ln name=last required></dd>
          <dd><label for=em>Email</label><input type=email id=em name=email required></dd><dd><label for=mo>Mobile Phone</label><input type=tel id=mo name=mobile placeholder="(ddd) ddd-dddd" required></dd>
          <dd><label for=ad>Address</label><input id=ad name=address required></dd><dd><label for=ci>City</label><input id=ci name=city required></dd>
          <dd><label for=st>State</label><select id=st name=state required>{opts(["AK", "AL", "CA", "MA", "ME", "MI", "NY"], "Please Select")}</select></dd><dd><label for=zi>Postal Code</label><input id=zi name=zip required></dd></dl>
          <dl><dt>Questions</dt>{yn("auth", "Are you legally authorized to work in the United States?")}{yn("visa", "Will you now, or in the future, require sponsorship for employment visa status (e.g. H-1B visa status)?")}
          <dd><div><label>How did you hear about us?</label></div><div><select name=heard>{opts(["LinkedIn", "Company Website", "Indeed", "Referral", "Other"], "Please Select an Option")}</select></div></dd></dl>
          <dl><dd><div><div class=ql><label>Desired Compensation</label></div><div class=qi><select name=pay_in title="Desired Compensation - Currency" required>{opts(["USD - $", "AUD - $", "EUR - €"], "Please Select")}</select></div></div>
          <div><div class=ql></div><div class=qi><input name=pay type=number step=any title=Amount placeholder="0.00" required></div></div>
          <div><div class=ql></div><div class=qi><select name=pay_per title=Frequency required>{opts(["Yearly", "Hourly"], "Please Select")}</select></div></div></dd></dl>
          <dl><dt>Veteran status</dt><dd><div><input type=radio id=v1 name=veteran value=1><label for=v1>I IDENTIFY AS ONE OR MORE OF THE CLASSIFICATIONS OF PROTECTED VETERAN LISTED ABOVE</label></div>
          <div><input type=radio id=v2 name=veteran value=2><label for=v2>I AM NOT A PROTECTED VETERAN</label></div><div><input type=radio id=v3 name=veteran value=3><label for=v3>I DO NOT WISH TO IDENTIFY AT THIS TIME</label></div></dd></dl>
          <dl><dd><div><label>Acceptance</label></div><div>By checking this box, you agree to the terms of the privacy policy.</div><div><input type=checkbox name=accept value="I have read and agree to this statement" required> I have read and agree to this statement </div></dd></dl>
          <button type=submit id=go>Submit</button></form>"""
        js = """
window.pick = e => { const w = e.closest('.qw'); for (const x of w.querySelectorAll('.yb,.nb')) x.classList.remove('selected'); e.classList.add('selected'); V['pre_' + e.id.slice(2)] = e.innerText;
  if ([...document.querySelectorAll('.qw')].every(q => q.querySelector('.selected'))) $('#cont').classList.remove('disabled'); };
const main = () => { document.querySelector('#app').innerHTML = FORM;
  for (const c of document.querySelectorAll('[data-one]')) c.onchange = () => { if (c.checked) document.querySelectorAll('[name=' + c.name + ']').forEach(x => { if (x !== c) x.checked = false; }); V['said' + c.name] = c.checked ? c.value : ''; };
  document.querySelector('#go').onclick = () => { const o = {...collect(), ...V, resume: $('#rf').files[0] ? $('#rf').files[0].name : ''};
    if (['first', 'last', 'email', 'mobile', 'address', 'city', 'state', 'zip', 'saida_auth', 'saida_visa', 'pay_in', 'pay', 'pay_per', 'resume', 'accept'].some(k => !o[k])) return;
    Object.assign(V, o); send(); }; };
if (PRE) { $('#app').innerHTML = PRE; window.saveIt = () => { if (!$('#cont').classList.contains('disabled')) main(); }; } else main();
""".replace("FORM;", json.dumps(form) + ";").replace("(PRE)", f"({json.dumps(first)})").replace("= PRE;", "= " + json.dumps(
            f'<p>In order to apply for this position, please answer the questions below.</p>{ask}<div id=cont class="bb disabled" onclick="saveIt()" title="You will need to answer all questions before continuing.">Continue</div>') + ";")
        for what, name, want in (("first name", "first", "Alex"), ("last name", "last", "Chen"), ("city", "city", "Springfield"), ("state", "state", "MA"), ("ZIP", "zip", "01101"),
                                 ("work permission", "saida_auth", "Yes"), ("sponsorship", "saida_visa", "Yes"), ("currency", "pay_in", "USD - $"), ("pay period", "pay_per", "Hourly"), ("pay", "pay", "35"),
                                 ("veteran", "veteran", "2"), ("agreed", "accept", lambda v: v is True)):
            self.expect(what, name, want)
        for n, _, want in pre if first else []:
            self.expect(f"question first: {n}", "pre_" + n, want)
        self.expect("resume", "resume", lambda v: str(v or "").endswith(".pdf"))
        return self.html("<style>.bb,.yb,.nb{display:inline-block;border:1px solid #888;padding:5px 9px;cursor:pointer}.selected{background:#cde}.disabled{opacity:.6}</style><div id=app></div>", js)

    # ------------------------------------------------------------ embedded: the form is part of the company's own job page
    def _embedded(self):
        r = self.r
        self.jobs = []
        ts = lambda n, label, o, slow: (f'<div class=fg><label for="{n}{"-ts-control" if not slow else "_x"}">{label} <small>(required)</small></label><div class=tsw data-n="{n}" data-o=\'{_h.escape(json.dumps(o))}\'{" data-async=1" if slow else ""}>'
                                        f'<select id="{n}" name="{n}_id" class="form-control tomselected ts-hidden-accessible" style="position:absolute;width:1px;height:1px;opacity:0" required tabindex=-1></select></div></div>')
        sel = lambda n, label, o, must=True: f'<div class=fg><label for={n}>{label}{" <small>(required)</small>" if must else ""}</label><select id={n} name={n}{" required" if must else ""}><option value=""></option>{"".join(f"<option>{x}</option>" for x in o)}</select></div>'
        txt = lambda n, label, must=True, more="": f'<div class=fg><label for={n}>{label}{" <small>(required)</small>" if must else ""}</label><input id={n} name={n} {more}{" required" if must else ""}></div>'
        two = lambda n, label: f'<div class=fg><label for={n}_m>{label} <small>(required)</small></label><div class=dates><input type=number id={n}_m name={n}_m placeholder=MM required><input type=number id={n}_y name={n}_y placeholder=YYYY aria-label=YYYY required></div></div>'
        races = ["I don't wish to answer", "White", "Hispanic or Latino", "Black or African American", "Asian"]
        kinds = ["CPT", "OPT", "J-1", "Other", "I don't know", "Not applicable"]
        r.shuffle(races)
        body = f"""<div id=ck role=dialog aria-modal=true style="position:fixed;inset:40px;background:#fff;z-index:50"><p>Cookies allow websites to make your experience better. You can block some or all cookies.</p><button type=button onclick="ck.dataset.said='yes';ck.remove()">I accept</button>
          <button type=button onclick="ck.remove()">I do not accept</button></div>
          <h1>Perception Intern</h1><p>Boston, MA</p><a href="#apply">Apply now</a><p>{'Acme builds robots that see. You will work on mapping, detection and tests with a small team. ' * 14}</p>
          <h2 id=apply>Apply for this job</h2><form id=f onsubmit="return false">{txt("first", "First Name")}{txt("last", "Last Name")}{txt("email", "Email", more="type=email")}{txt("phone", "Phone Number", more="type=tel")}
          <div class=fg><label for=resume>Resume <small>(required)</small></label><input type=file id=resume name=resume required aria-describedby=rh><div id=rh>Accepted formats: PDF, DOC, DOCX</div></div>
          {txt("web", "Website", False)}{txt("li", "LinkedIn Profile", False)}
          {sel("needs", "Do you require work authorization?", ["Yes", "No", "Unknown"])}{sel("kind", "If yes, what kind? (If you do not require it, please select Not applicable.)", kinds)}
          {txt("legal", "Please provide your full legal name")}<h3>Education</h3><div id=edu><div class=eg><button type=button aria-label="Remove education">&times;</button>
          {ts("school", "School", SCHOOLS, True)}{ts("degree", "Degree", DEGREES, False)}{ts("disc", "Discipline", FIELDS, False)}{two("st", "Start date")}{two("en", "End date")}</div></div><button type=button id=more>+ Add another education</button>
          {sel("vet", "Please indicate if you are a veteran", ["I am a protected veteran", "I am not a protected veteran", "I don't wish to answer"])}
          <div class=fg><label>Please indicate your race / ethnic group (choose all that apply)</label>{"".join(f'<div><input type=checkbox id=rc{i} name=race value="{x}"><label for=rc{i}>{_h.escape(x)}</label></div>' for i, x in enumerate(races))}</div>
          <div class=fg><input type=checkbox id=news name=news><label for=news>Check this box to join the talent community and sign up for job alerts</label></div>
          <div class=fg><input type=checkbox id=cert name=cert required><label for=cert>By submitting my application, I certify that the information provided is true</label></div>
          <button type=submit id=go>Submit your application</button></form>"""
        js = """
for (const w of document.querySelectorAll('.tsw')) { const n = w.dataset.n, o = JSON.parse(w.dataset.o), slow = w.dataset.async, t = document.createElement('div'); t.className = 'ts-wrapper';
  t.innerHTML = `<div class="ts-control"><input type=text autocomplete=off role=combobox aria-haspopup=listbox aria-expanded=false aria-controls="${n}-dd" id="${n}-ts-control" placeholder="Start typing your ${n === 'disc' ? 'discipline' : n}'s name…"></div><div class="ts-dropdown menu" hidden><div role=listbox id="${n}-dd"></div></div>`; w.append(t);
  const i = t.querySelector('input'), dd = t.querySelector('.ts-dropdown'), l = dd.firstElementChild; let timer;
  const show = () => { const q = i.value.toLowerCase(), m = slow && q.length < 2 ? [] : o.filter(x => x.toLowerCase().includes(q)); l.innerHTML = ''; dd.hidden = !m.length; i.setAttribute('aria-expanded', String(!!m.length));
    for (const x of m) { const d = document.createElement('div'); d.setAttribute('role', 'option'); d.textContent = x; d.onmousedown = e => e.preventDefault(); d.onclick = () => { t.querySelectorAll('.item').forEach(y => y.remove()); const c = document.createElement('div'); c.className = 'item'; c.textContent = x; i.before(c); V[n] = x; i.value = ''; dd.hidden = true; }; l.append(d); } };
  i.onclick = i.onfocus = show; i.oninput = () => { clearTimeout(timer); timer = setTimeout(show, slow ? 500 : 60); }; i.onkeydown = e => { if (e.key === 'Escape') dd.hidden = true; }; i.onblur = () => setTimeout(() => { dd.hidden = true; }, 200); }
$('#more').onclick = () => { V.extra = 'yes'; };
$('#go').onclick = () => { const o = collect(); if (['first', 'last', 'email', 'phone', 'resume', 'needs', 'kind', 'legal', 'school', 'degree', 'disc', 'st_m', 'st_y', 'en_m', 'en_y', 'vet', 'cert'].some(k => !o[k])) return; send(); };
"""
        num = lambda w: lambda v: str(v or "").lstrip("0") == str(w)
        for what, name, want in (("first name", "first", "Alex"), ("full name", "legal", "Alex Chen"), ("needs a permit", "needs", "Yes"), ("school", "school", "Example University"), ("degree", "degree", "Master's Degree"),
                                 ("discipline", "disc", "Robotics"), ("start month", "st_m", num(8)), ("start year", "st_y", num(2025)), ("end month", "en_m", num(5)), ("end year", "en_y", num(2027)),
                                 ("veteran", "vet", "I am not a protected veteran"), ("job alerts left alone", "news", lambda v: not v), ("certified", "cert", lambda v: v is True)):
            self.expect(what, name, want)
        self.expect("resume", "resume", lambda v: str(v or "").endswith(".pdf"))
        self.job_page = self.html(body, js)
        return self.job_page

    # ------------------------------------------------------------ sapdoor: SuccessFactors' sign-in and new-account pages, before its form
    def _sapdoor(self):
        r = self.r
        self.jobs = []
        has = r.random() < .3                                    # there is an account already
        self.job_page = f"""<!doctype html><html><head><meta charset=utf-8><title>Careers</title>{CSS}</head><body><h1>Perception Intern</h1><p>Boston, MA</p>
          <div style="position:relative"><button type=button data-toggle=dropdown aria-haspopup=true aria-expanded=false aria-label="Apply now" onclick="mn.hidden=!mn.hidden;this.setAttribute('aria-expanded',String(!mn.hidden))">Apply now</button>
          <ul id=mn role=menu hidden class=menu><li><a role=menuitem href="/form">Apply Now</a></li><li><a role=menuitem href="#">Start applying with LinkedIn</a></li></ul></div>
          <p>{'Acme builds robots that see. You will work on mapping, detection and tests with a small team. ' * 14}</p></body></html>"""
        row = lambda n, label, more="", show="": f'<tr><td><label for={n}>{label}: *</label></td><td><input id={n} name={n} aria-required=true {more}>{show}</td></tr>'
        eye = "<input type=button value=Show>"
        sign = f"""<h1>Career Opportunities: Sign In</h1><h2>Already have an account?</h2><p>Enter your email address and password (Credentials are case sensitive).</p><p id=msg role=alert class=err></p><form id=sf><table>{row("username", "Email Address")}{row("password", "Password", "type=password", eye)}</table>
          <button type=submit>Sign In</button> <a href="#">Forgot your password?</a></form><h2>Not a registered user yet?</h2><p><a href="#" id=mk>Create an account</a> to apply for our career opportunities.</p>"""
        make = f"""<h1>Career Opportunities: Create an Account</h1><p>Already a registered user? <a href="#" id=si>Please sign in</a></p><p id=msg role=alert class=err></p><form id=cf><table>{row("mail1", "Email Address")}{row("mail2", "Retype Email Address")}
          {row("pw1", "Choose Password", "type=password", eye)}{row("pw2", "Retype Password", "type=password", eye)}{row("fname", "First Name")}{row("lname", "Last Name")}
          <tr><td><label for=ctry>Country/Region of Residence:*</label></td><td><select id=ctry name=ctry aria-required=true><option value="">- Select -</option><option>Canada</option><option>India</option><option>United States</option></select></td></tr>
          <tr><td><label for=n1>Notification:</label></td><td><input type=checkbox id=n1 name=n1><label for=n1>Receive new job posting notifications</label></td></tr>
          <tr><td></td><td><input type=checkbox id=n2 name=n2><label for=n2>Hear more about career opportunities</label></td></tr>
          <tr><td><label for=dp>Terms of Use:*</label></td><td><a href="#" id=dp role=button aria-label="Terms of Use Read and accept the data privacy statement. Required">Read and accept the data privacy statement.</a></td></tr></table><button type=submit>Create Account</button></form>"""
        form = """<h1>Career Opportunities: Perception Intern</h1><table><tr><td><label for=ph>Phone Number *</label></td><td><input id=ph name=phone required></td></tr>
          <tr><td><label for=au>Are you legally authorized to work in the United States? *</label></td><td><select id=au name=auth required><option value="">No Selection</option><option>Yes</option><option>No</option></select></td></tr></table>
          <h3>Resume</h3><input type=file name=resume aria-label="Upload Resume"><p><button type=button id=go>Apply</button></p>"""
        js = f"""
const ACC = {{}}; let has = {json.dumps(has)}, agreed = false; const app = $('#app'), say = m => {{ $('#msg').textContent = m; }}, val = i => $('#' + i).value;
const eyes = () => app.querySelectorAll('[value=Show]').forEach(b => b.onclick = () => {{ b.previousElementSibling.type = 'text'; }});
const sign = () => {{ app.innerHTML = {json.dumps(sign)}; eyes(); $('#mk').onclick = e => {{ e.preventDefault(); make(); }};
  $('#sf').onsubmit = e => {{ e.preventDefault(); if (!val('username') || !val('password')) return say('Enter your email address and password.'); if (has || ACC[val('username')] === val('password')) {{ V.way = 'signed in'; form(); }} else {{ say('Invalid email or password.'); }} }}; }};
const make = () => {{ app.innerHTML = {json.dumps(make)}; eyes(); $('#si').onclick = e => {{ e.preventDefault(); sign(); }};
  $('#dp').onclick = e => {{ e.preventDefault(); const d = document.createElement('div'); d.setAttribute('role', 'dialog'); d.setAttribute('aria-modal', 'true'); d.innerHTML = '<h2>Data Privacy Statement</h2><p>How we keep and use what you send us.</p><button type=button id=yes>Accept</button> <button type=button id=nay>Decline</button>';
    document.body.append(d); $('#yes').onclick = () => {{ agreed = true; d.remove(); $('#dp').textContent = 'Data privacy statement accepted.'; }}; $('#nay').onclick = () => d.remove(); }};
  $('#cf').onsubmit = e => {{ e.preventDefault(); if (['mail1', 'mail2', 'pw1', 'pw2', 'fname', 'lname', 'ctry'].some(k => !val(k))) return say('Please fill in all required fields.'); if (val('mail1') !== val('mail2')) return say('The email addresses do not match.');
    if (val('pw1') !== val('pw2')) return say('The passwords do not match.'); if (!agreed) return say('You must accept the data privacy statement.');
    ACC[val('mail1')] = val('pw1'); Object.assign(V, {{way: 'new account', first: val('fname'), last: val('lname'), country: $('#ctry').selectedOptions[0].text, news: $('#n1').checked || $('#n2').checked}}); form(); }}; }};
const form = () => {{ app.innerHTML = {json.dumps(form)}; $('#go').onclick = () => {{ const o = collect(); if (!o.phone || !o.auth || !o.resume) return; send(); }}; }};
sign();
"""
        self.expect("the way in", "way", "signed in" if has else "new account")
        for what, name, want in () if has else (("first name", "first", "Alex"), ("last name", "last", "Chen"), ("country", "country", "United States"), ("job alerts left alone", "news", lambda v: not v)):
            self.expect(what, name, want)
        self.expect("work permission", "auth", "Yes")
        self.expect("resume", "resume", lambda v: str(v or "").endswith(".pdf"))
        return self.html("<div id=app></div>", js)

    def _adpdoor(self):
        """ADP's way in, as far as a blank page shows it: a privacy notice, then name, email and phone, behind buttons that
        are web components. ADP then checks the email or phone with a code; that page was never seen, so it isn't copied
        (nor is the robot check on Continue: that is the owner's). What follows here is a plain short form."""
        self.jobs = []
        part = """<script>customElements.define('x-button', class extends HTMLElement { connectedCallback() { if (this.shadowRoot) return; this.setAttribute('role', 'button'); this.tabIndex = 0;
          this.attachShadow({mode: 'open'}).innerHTML = '<style>:host{display:inline-block;padding:8px 14px;border:1px solid #46b;border-radius:6px;cursor:pointer}</style><div class=button><div><slot></slot></div></div>'; } });</script>"""
        self.job_page = f"""<!doctype html><html><head><meta charset=utf-8><title>Career Center | Recruitment</title>{CSS}{part}</head><body><x-button>Join Our Talent Community</x-button>
          <h1>Perception Intern</h1><p>Boston, MA</p><x-button class=ap>Apply</x-button><p>{'Acme builds robots that see. You will work on mapping, detection and tests with a small team. ' * 14}</p><x-button onclick="history.back()">Back</x-button> <x-button class=ap>Apply</x-button>
          <div id=pp hidden style="position:fixed;inset:0;background:#0008"><div style="background:#fff;margin:120px auto;width:480px;padding:20px"><h2>Privacy Policy</h2><p>Some places require us to tell you how we use and protect your personal information. For more, please read our <a href="#" target=_blank>Privacy Policy</a>.</p>
          <x-button id=ok>Consent &amp; Continue</x-button> <x-button id=no>Decline &amp; Close</x-button></div></div>
          <script>document.querySelectorAll('.ap').forEach(b => b.onclick = () => {{ pp.hidden = false; }}); no.onclick = () => {{ pp.hidden = true; }}; ok.onclick = () => {{ location.href = '/form'; }};</script></body></html>"""
        box = lambda i, label, more="type=text": f'<div><div><label class=req>{label}</label></div><input id={i} aria-label="{label}" aria-required=true {more}><p id={i}E role=alert class=err></p></div>'
        door = f"""<div><b>Tell us about yourself.</b></div><div role=alert>The email or mobile number you give here should be yours alone.</div>
          {box("gF", "First Name")}{box("gL", "Last Name")}{box("gE", "Email", "type=text name=Email")}
          <div><div><label class=req id=mL>Mobile Number</label></div><div role=group><select name=phoneCountry aria-label="United States"><option value=CA>Canada</option><option value=IN>India</option><option value=US selected>United States</option></select>
          <button type=button tabindex=-1 aria-hidden=true aria-label="United States">&#9662;</button><input type=tel id=gP aria-label="Mobile Number" placeholder="Phone Number" value="+1"></div><p id=gPE role=alert class=err></p></div>
          <p><x-button id=go aria-label=Continue>Continue</x-button></p><p>or</p><p>You can also sign in with a social media account.</p><x-button aria-label="Sign in with LinkedIn" class=so>in</x-button> <x-button aria-label="Sign in with Google" class=so>G</x-button>"""
        form = """<h1>Perception Intern</h1><p><label for=au>Are you legally authorized to work in the United States? *</label> <select id=au name=auth required><option value="">Select</option><option>Yes</option><option>No</option></select></p>
          <h3>Resume *</h3><input type=file name=resume aria-label="Upload Resume"><p><x-button id=end>Submit Application</x-button></p>"""
        js = f"""
const app = $('#app'); app.innerHTML = {json.dumps(door)}; app.querySelectorAll('.so').forEach(b => b.onclick = () => {{ V.social = true; }});
$('#go').onclick = () => {{ let bad = false; for (const [i, ok] of [['gF', /./], ['gL', /./], ['gE', /.+@.+/], ['gP', /^[+]1(?:[^0-9]*[0-9]){{10}}$/]]) {{ const w = !ok.test($('#' + i).value.trim()); $('#' + i + 'E').textContent = w ? 'This field is required.' : ''; bad = bad || w; }}
  if (bad) return; Object.assign(V, {{first: $('#gF').value, last: $('#gL').value, email: $('#gE').value, phone: $('#gP').value.replace(/[^0-9]/g, '')}});
  app.innerHTML = {json.dumps(form)}; $('#end').onclick = () => {{ const o = collect(); if (!o.auth || !o.resume) return; send(); }}; }};
"""
        for what, name, want in (("first name", "first", "Alex"), ("last name", "last", "Chen"), ("email", "email", "alex.chen@example.test"), ("phone", "phone", "15550104477"),
                                 ("no social sign-in", "social", lambda v: not v), ("work permission", "auth", "Yes"), ("resume", "resume", lambda v: str(v or "").endswith(".pdf"))):
            self.expect(what, name, want)
        return self.html(part + "<div id=app></div>", js)
# Cups_Y1106
