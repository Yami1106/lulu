"""The exam Lulu can't have learned by heart: forms with layouts, controls and wordings her practice never uses.

Nightly practice (lulu/formgym.py) scores her twice with the same made-up applicant and the same kinds of question:
  known    new forms, but in layouts and wordings she trains on
  unseen   these forms: other layouts, other controls, the wordings below, and the ones the local model
           wrote that same night (they join the training only the night after)
The gap between the two is what she memorized rather than understood.

Keep it honest: nothing here is ever trained on, and misses are reported by kind of question only, never
kept as lessons (formgym.learn drops these wordings if they turn up elsewhere). When something here fails,
fix the cause in general. Never copy a wording from here into a rule, formgen.WORDS or a lesson.
"""
from __future__ import annotations

import html as _h
import json
import re

from . import formgen

HELD = {   # none of these appear in formgen.WORDS (tests/test_surprise.py)
    "first_name": ["What should we put as your given (first) name?", "Forename(s) as printed on your ID", "First name / Nombre"],
    "last_name": ["Surname as printed on your ID", "Last name / Apellido", "And your family name?"],
    "full_name": ["Name in full", "Who is applying? (first and last name)", "Your complete name"],
    "preferred_name": ["What do your friends call you?", "Name for your badge, if different", "Known as"],
    "email": ["Where can we email you?", "E-mail for updates on this application", "Email / Correo"],
    "phone": ["Number we can call you on", "Daytime telephone", "Best number for a quick call"],
    "phone_type": ["Is this a mobile or a landline?", "What kind of number is this?"],
    "street": ["House number and street", "Street and number", "Residential address, first line"],
    "street2": ["Flat, unit or floor", "Unit number, if any"],
    "city": ["Which city do you live in?", "City or municipality", "Town"],
    "state": ["State or territory you live in", "US state"],
    "zip": ["5-digit ZIP", "Zip / post code of your home"],
    "country": ["Which country do you live in?", "Country you are living in now"],
    "location": ["Where do you live right now? (city and state)", "Your base (city, state)"],
    "linkedin": ["Paste your LinkedIn link", "LinkedIn page"],
    "github": ["Where can we see your code? (GitHub)", "GitHub handle or link"],
    "portfolio": ["Got a website? Share it", "Link to your own site"],
    "authorized": ["Can you lawfully take up employment in the United States today?", "US work authorization: do you have it?", "Do you hold valid permission to work in the USA?"],
    "sponsor": ["Would Acme have to sponsor a visa for you, now or later?", "Is visa sponsorship something you will need at any point?", "Will your employment depend on us filing for a work visa?"],
    "visa_type": ["If you are on a visa, which one?", "Your present U.S. immigration category"],
    "citizenship": ["Which passport do you hold?", "Your nationality, as in your passport"],
    "citizen": ["Do you hold U.S. citizenship?", "US citizen?"],
    "relocate": ["Could you move for this position?", "Is moving closer to the office an option for you?"],
    "veteran": ["Have you served in the U.S. armed forces? (protected veteran self-ID)", "Service in the military"],
    "school": ["Where are you studying?", "Name of the university you attend now", "Current or last university"],
    "degree": ["Which degree are you working towards?", "Qualification level"],
    "major": ["What are you studying?", "Your course of study", "Subject"],
    "gpa": ["Your grade average so far (4.0 scale)", "Current GPA, up to now"],
    "grad_date": ["Last month of your studies", "Month and year you will graduate"],
    "source": ["What brought you to this opening?", "Who or what told you about us?"],
    "referred": ["Did someone at Acme refer you?", "Is an employee recommending you?"],
    "signature": ["Type your name to sign", "Your typed name counts as a signature"],
    "today": ["Date of signing", "Signed on (date)"],
    "age18": ["Have you turned 18?", "Can you confirm you are 18+?"],
    "worked_here": ["Did Acme ever employ you?", "Ever been on Acme's payroll?"],
    "consent": ["Tick to accept our candidate privacy policy", "I am happy for you to process my data for this application"],
    "marketing": ["Yes, email me about other openings", "Add me to your mailing list"],
    "resume": ["Your CV as a PDF", "Drop your résumé here", "Add résumé file"],
    "cover_letter": ["Cover letter, if you wrote one", "Add a covering letter file"],
    "gender": ["How do you describe your gender?", "I identify my gender as"],
    "race": ["Which ethnic group do you belong to?", "Race or ethnic origin"],
    "disability": ["Do you live with a disability?", "Disability self-identification"],
    "salary": ["What would you like to earn?", "Pay you are hoping for"],
    "start_date": ["From when are you free to start?", "First day you could work"],
    "relatives": ["Does anyone in your family work at Acme?", "Any relatives on our staff?"],
    "pronouns": ["How should we refer to you? (pronouns)", "Pronouns you use"],
    "never": ["Do you have a felony conviction?", "May we run a background check?"],
    "applied_before": ["Have we had an application from you before?", "Applied to Acme in the past?"],
}
LAYOUTS = ["definition", "card", "right", "sentence", "note", "numbered", "grid", "tooltip"]
CONTROLS = ["datalist", "dialog", "details", "tiles", "menu"]


class Form(formgen.Form):
    """The same applicant and answer key as formgen.Form, on a page built another way."""

    def wording(self, k: str) -> str:
        return self.r.choice(HELD[k] + formgen.EXTRA.get(k, []))         # EXTRA here: only what was written tonight

    def labelled(self, t: str, label: str, box: str) -> str:
        r, s = self.r, self.r.choice(LAYOUTS)
        plain = _h.escape(re.sub("<[^>]+>", "", _h.unescape(label)))
        with_id = box.replace(" ", f' id="i{t}" ', 1)
        if s == "definition":                                            # <dt> question, <dd> box, nothing ties them
            return f"<dl class=row><dt>{label}</dt><dd>{box}</dd></dl>"
        if s == "card":                                                  # a heading, a line of help, then the box
            return f'<article class="row crd"><h4>{label}</h4><p class=help>{r.choice(["Takes a second.", "We only use this for your application.", "Up to 100 characters."])}</p><div><div>{box}</div></div></article>'
        if s == "right":                                                 # the question comes after the box
            return f'<div class="row rt">{with_id} <label for="i{t}">{label}</label></div>'
        if s == "sentence":
            return f"<p class=row>{label} {box}</p>"
        if s == "note":                                                  # the question is the group's name, the box only says "Your answer"
            return f'<div class=row role=group aria-label="{plain}"><div aria-hidden=true>{label}</div>{box.replace(" ", " placeholder=\"Your answer\" ", 1)}</div>'
        if s == "numbered":
            return f'<div class=row><div class=qno>{r.randint(1, 30)}.</div><label for="i{t}">{label}</label>{with_id}</div>'
        if s == "grid":
            return f'<div class="row g2"><div class=c1><strong>{label}</strong></div><div class=c2>{box}</div></div>'
        return f'<div class=row><label for="i{t}">{label} <button type=button class=tip aria-label="More information">?</button></label>{with_id}</div>'      # tooltip

    def choice(self, kind: str, t: str, label: str, opts: list[str], a: str, nm: str) -> str:
        r, c = self.r, self.r.choice(CONTROLS)
        opts = opts[1:] if opts[0].lower().startswith("select") else opts
        n, data = _h.escape(nm), _h.escape(json.dumps(opts))
        self.truth[-1]["kind"] = c
        if c == "datalist":                                              # the browser's own suggestion list
            o = "".join(f'<option value="{_h.escape(x)}">' for x in opts)
            return self.labelled(t, label, f'<input list="d{t}" {a}>') + f'<datalist id="d{t}">{o}</datalist>'
        if c == "tiles":                                                 # real radios, out of sight under big tiles, question in a heading
            o = "".join(f'<label class=tile><input type=radio class=off name="{n}" value="{_h.escape(x)}" data-t="{t}"><span>{_h.escape(x)}</span></label>' for x in opts)
            return f'<section class=row role=radiogroup aria-labelledby="h{t}"><h4 id="h{t}">{label}</h4>{o}</section>'
        return f'<div class=row data-s={c} data-t="{t}" data-n="{n}" data-o=\'{data}\'><span class=cap id="l{t}">{label}</span></div>'

    def page(self, wrap: bool = True) -> str:
        if self.seed % 3 == 0 and len(self.steps) > 1:                   # one question a page
            items = [x for s in self.steps for x in s][:7]
            shown = "".join(items)
            self.truth = [t for t in self.truth if f'"{t["t"]}"' in shown]
            self.steps = [[x] for x in items]
        return super().page(wrap).replace("</style>", CSS + "</style>", 1).replace("</body>", JS + "</body>", 1)


CSS = """.crd{border:1px solid #ddd;border-radius:10px;padding:12px}.crd h4{margin:0}.help{color:#777;font-size:13px;margin:2px 0 6px}.rt label{display:inline}
.qno{float:left;margin-right:6px;color:#999}.g2{display:grid;grid-template-columns:240px 1fr}.tip{border-radius:50%;width:18px;height:18px;padding:0;font-size:11px}
.tile{display:inline-block;border:2px solid #ccc;border-radius:8px;padding:12px;margin:4px;position:relative}.tile:has(input:checked){border-color:#246}
.dlg{position:fixed;inset:60px 25%;background:#fff;border:1px solid #666;padding:14px;z-index:30;overflow:auto}.dlg button{display:block;margin:4px 0}"""

# Three controls of its own. What was chosen is kept in hidden inputs, which formgen's page collects.
JS = r"""<script>(() => {
const wire = root => { for (const w of root.querySelectorAll('[data-s]')) {
  const n = w.dataset.n, t = w.dataset.t, o = JSON.parse(w.dataset.o), lab = 'l' + t, how = w.dataset.s;
  const keep = document.createElement('input'); keep.type = 'hidden'; keep.name = n; w.append(keep);
  if (how === 'details') {                    // <details>: the summary shows the choice
    const d = document.createElement('details'), s = document.createElement('summary'); s.textContent = 'Choose'; s.setAttribute('role', 'combobox'); s.setAttribute('aria-haspopup', 'listbox'); s.setAttribute('aria-labelledby', lab); s.dataset.t = t;
    const u = document.createElement('ul'); u.setAttribute('role', 'listbox');
    for (const x of o) { const li = document.createElement('li'); li.setAttribute('role', 'option'); li.textContent = x; li.onclick = () => { keep.value = x; s.textContent = x; d.open = false; }; u.append(li); }
    d.append(s, u); w.append(d);
  } else if (how === 'dialog') {              // a button opens a window with the choices
    const b = document.createElement('button'); b.type = 'button'; b.setAttribute('aria-haspopup', 'listbox'); b.setAttribute('aria-labelledby', lab); b.textContent = 'Select'; b.dataset.t = t;
    b.onclick = () => { const g = document.createElement('div'); g.className = 'dlg'; g.setAttribute('role', 'listbox');
      for (const x of o) { const c = document.createElement('button'); c.type = 'button'; c.setAttribute('role', 'option'); c.textContent = x; c.onclick = () => setTimeout(() => { keep.value = x; b.textContent = x; g.remove(); }, 350); g.append(c); }
      w.append(g); };
    w.append(b);
  } else {                                    // a row of menu items that say which one is ticked
    const g = document.createElement('div'); g.setAttribute('role', 'radiogroup'); g.setAttribute('aria-labelledby', lab); g.dataset.t = t;
    for (const x of o) { const c = document.createElement('span'); c.className = 'pill'; c.setAttribute('role', 'radio'); c.setAttribute('aria-checked', 'false'); c.tabIndex = 0; c.textContent = x;
      c.onclick = () => { for (const e of g.children) e.setAttribute('aria-checked', String(e === c)); keep.value = x; }; g.append(c); }
    w.append(g);
  }
} };
wire(document); for (const x of document.querySelectorAll('x-part')) wire(x.shadowRoot);
})();</script>"""
# Cups_Y1106
