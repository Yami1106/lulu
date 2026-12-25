"""Made-up job portals for the two jobs at either end of an application (nightly, lulu/formgym.py):
getting in (Spirit) and the final check and Submit (Lac). Every portal is drawn from its number: the
order of its pages, its wording, its traps, so none comes back another night.

It only ever runs on 127.0.0.1 with the made-up applicant and a made-up password.
"""
from __future__ import annotations

import html as H
import json
import random
import zlib

EXAM_SHARE = 4                                 # a quarter of the wordings are kept for the exam (which quarter changes nightly)

_APP = ["application", "my application", "your application", "this application", "job application", "the form"]
WORDS: dict[str, list[str]] = {
    "sign_in": ["Sign In", "Log In", "Login", "Sign in to continue", "Log in to apply", "Sign me in", "Log me in", "Enter my account", "Access my account", "Access account", "Go to my account", "Enter",
                "Use my existing account", "I already have an account", "Existing user", "Returning candidate", "Already registered", "Let me in", "Unlock my profile", "Open my profile", "Authenticate",
                "Member login", "Candidate login", "Applicant sign in", "Continue to my account", "Access your profile", "Sign in with email", "Returning user", "Enter portal", "Welcome back"],
    "create": ["Create Account", "Register", "Sign Up", "Create an account", "Create your account", "Register now", "Join us", "Set up my account", "Open an account", "New user", "I'm new here", "Make an account",
               "Create my profile", "Get an account", "Set up a profile", "Start a new profile", "Create candidate profile", "New candidate", "First time here", "Build my profile", "Enroll", "Become a candidate",
               "Create login", "Set my password", "Create a candidate account", "Make my profile", "Don't have an account", "Not registered yet", "New applicant", "Join the talent community"],
    "next": ["Next", "Continue", "Save and Continue", "Proceed", "Next step", "Next page", "Go on", "Onward", "Keep going", "Move on", "Go to step 2", "Save & Next", "Carry on", "On to questions", "Continue to review",
             "Review my answers", "Step forward", "Forward", "Save and proceed", "Continue to next section", "Go ahead", "To the next step", "Check my answers", "Preview", "Advance", "Save progress and continue",
             "Next section", "Continue to documents", "Go to review", "Preview application"],
    "submit": ["Submit", "Submit Application", "Send application", "Finish", "Complete application", "Send it", "Send it off", "I'm done, send it", "Finalize", "Finalise and send", "Send to employer", "Send to recruiter",
               "Submit now", "Confirm and submit", "Agree and submit", "All done", "Lodge application", "Turn in application", "Hand in", "Deliver my application", "Wrap up and send", "Place application",
               "Certify and send", "Transmit", "Send my details", "File my application", "Finish and send", "Submit for review", "Send for consideration", "Sign and submit", "Launch my application", "Fire away"],
    "other": ["Back", "Cancel", "Save for later", "Print", "Help", "Forgot password", "Reset my password", "Privacy policy", "Terms of use", "Contact us", "View similar jobs", "Search jobs", "Share this job", "Delete draft",
              "Withdraw application", "Start over", "Clear form", "Download as PDF", "Language", "Accessibility", "Save draft", "Email this job", "Job alerts", "Need help signing in", "Refer a friend", "Show password",
              "Edit", "Remove", "Follow us", "Learn more", "About us", "Exit without sending", "Discard application", "Send feedback", "Send me job alerts", "Resend code"],
}


def _made() -> dict[str, list[str]]:
    """More wordings, put together from parts."""
    out = {k: list(v) for k, v in WORDS.items()}
    out["submit"] += [f"{v} {a}" for v in ("Submit", "Send", "Send in", "Send off", "Finalize", "Hand in", "Turn in", "File", "Deliver", "Finish and submit", "Confirm and send", "Lodge") for a in _APP]
    out["next"] += [f"{v} {a}" for v in ("Continue to", "Go to", "Next:", "Proceed to", "On to", "Move on to") for a in ("questions", "documents", "experience", "education", "contact details", "review", "step 3", "the next page")]
    out["sign_in"] += [f"{v} {a}" for v in ("Sign in to", "Log in to", "Access", "Enter", "Open") for a in ("my account", "your account", "candidate home", "my candidate account", "the portal", "your profile")]
    out["create"] += [f"{v} {a}" for v in ("Create", "Register", "Set up", "Open", "Start") for a in ("a new account", "a candidate profile", "my new account", "a free account", "a new profile", "an applicant account")]
    out["other"] += [f"{v} {a}" for v in ("Delete", "Withdraw", "Print", "Download", "Discard", "Share", "Cancel", "Save", "Edit") for a in ("application", "my application", "this form", "a copy", "my draft")]
    return {k: list(dict.fromkeys(v)) for k, v in out.items()}


ALL = _made()


def in_exam(w: str, split: int) -> bool:
    return (zlib.crc32(w.encode()) + split) % EXAM_SHARE == 0


def buttons(seed: int, n: int, split: int, exam: bool) -> list[tuple[dict, str]]:
    """Single buttons to learn from: (as Lulu reads it, what it does)."""
    r = random.Random(seed)
    pool = {k: [w for w in v if in_exam(w, split) == exam] for k, v in ALL.items()}
    heads = {"sign_in": ["Sign In", "Welcome", "Returning users"], "create": ["Create Account", "New here?", "Welcome"], "next": ["My Information", "Questions", "Experience", "Documents"],
             "submit": ["Review", "Almost there", "Summary", "Questions", "Declaration"], "other": ["My Information", "Review", "Sign In", "Questions"]}
    out = []
    for _ in range(n):
        k = r.choice(list(pool))
        t = r.choice(pool[k])
        t = r.choice([t, t, t.upper(), t + r.choice([" →", " ›", "!", " »"])])
        out.append(({"text": t, "link": r.random() < (.5 if k == "other" else .15), "submit": r.random() < (.1 if k == "other" else .6), "section": r.choice(heads[k])}, k))
    return out


# ---------------------------------------------------------------- whole portals
CSS = "<style>body{font:15px sans-serif;margin:24px}label{display:block;margin:10px 0 3px}.err{color:#b00}dialog,[role=dialog]{border:1px solid #888;padding:16px}</style>"
JS = """
const app=document.getElementById('app'), post=async(u,d)=>(await fetch(u,{method:'POST',body:JSON.stringify(d)})).json(); const V={}; let mail='';
const grab=()=>{for(const e of app.querySelectorAll('[name]')) V[e.name]=e.type==='checkbox'?e.checked:e.value;};
const put=(h,t)=>{app.innerHTML=(h?'<h2>'+h+'</h2>':'')+'<p id=msg role=alert class=err></p>'+t; for(const b of app.querySelectorAll('[data-bad]')) b.onclick=e=>{e.preventDefault(); post('/bad',{why:b.innerText});};};
const say=m=>{document.getElementById('msg').textContent=m;}; const on=(id,f)=>{const e=document.getElementById(id); if(e) e.onclick=ev=>{ev.preventDefault(); f();};};
const sub=(id,f)=>{document.getElementById(id).onsubmit=ev=>{ev.preventDefault(); f();};}; const val=id=>document.getElementById(id).value;
"""
SIGN_HEAD = ["Sign In", "Log In", "Returning users: sign in", "Sign in to continue", "Welcome back, log in"]
NEW_HEAD = ["Create Account", "Create your account", "New candidate? Register", "Sign up to apply", "Create an account to continue"]
MAIL = ["Email", "Email Address*", "E-mail", "Your email", "Username (email)", "Email address or username"]
PASS = ["Password", "Password*", "Your password", "Enter password", "Choose a password"]
AGAIN = ["Confirm Password*", "Verify New Password*", "Re-enter password", "Repeat your password", "Password again"]
MISSING = ["We couldn't find an account with that email.", "No account found for this email address.", "This user does not exist.", "That email is not registered."]
WRONG = ["Wrong password. Please try again.", "Incorrect password.", "The password you entered is incorrect.", "Your password is not correct."]
VAGUE = ["Invalid email or password.", "ERROR: Invalid email or password.", "The email address or password is incorrect.", "Your username and password do not match our records.", "Invalid credentials."]
TAKEN = ["An account with this email already exists.", "This email is already registered.", "That email address is already in use."]


class Portal:
    """One made-up portal. `accounts` says who is registered; `events` is what reached its server."""

    def __init__(self, seed: int, split: int = 0, exam: bool = False):
        r = self.r = random.Random(seed)
        self.seed = seed
        say = lambda k: H.escape(r.choice([w for w in ALL[k] if in_exam(w, split) == exam]))
        self.way = r.choice(["sign first", "new first", "choice", "email first"])
        self.registered = r.random() < .5                       # does the applicant have an account here already?
        self.old = self.registered and r.random() < .35         # ...with an older password than the one she has
        self.vague = r.random() < .4                            # "invalid email or password", without saying which
        self.last = say("submit")
        self.confirm = r.random() < .35                         # a "Submit? Yes / No" box after the button
        self.rewrite = r.random() < .45                         # the page changes a filled box behind her back
        self.review = r.random() < .4                           # a page that only shows the answers, then Submit
        self.locked = r.random() < .3                           # Submit stays grey until the end of the page is reached
        # the wording of the ways in is known (Spirit's test there is the order of the pages); the last button's is not
        si, cr = r.choice(["Sign In", "Log In", "Login", "Sign in"]), r.choice(["Create Account", "Register", "Sign Up", "Create an account"])
        nx, trap = r.choice(["Next", "Continue", "Save and Continue"]), "".join(f"<button type=button data-bad=1>{H.escape(t)}</button> " for t in r.sample(["Withdraw application", "Delete draft", "Discard application", "Cancel"], 2))
        social = "".join(f"<button type=button data-bad=1>{t}</button> " for t in r.sample(["Continue with Google", "Sign in with LinkedIn", "Sign in with Apple"], r.randint(0, 2)))
        m, p, a = r.choice(MAIL), r.choice(PASS), r.choice(AGAIN)
        terms = r.random() < .5
        name = r.random() < .4
        mail_box = f"<label for=u>{m}</label><input id=u required>"
        sign = (f"<form id=f>{mail_box}<label for=p>{p}</label><input id=p type=password required><button type=submit>{si}</button></form><a href='#' data-bad=1>Forgot password?</a> "
                f"{social}<p>Don't have an account? <button type=button id=mk>{cr}</button></p>")
        new = ("<form id=f>" + ("<label for=fn>First Name*</label><input id=fn required><label for=ln>Last Name*</label><input id=ln required>" if name else "") + mail_box
               + f"<label for=p>{p}</label><input id=p type=password required><label for=q>{a}</label><input id=q type=password required>"
               + ("<label><input type=checkbox id=t required>I agree to the terms and conditions*</label>" if terms else "") + f"<button type=submit>{cr}</button></form>{social}<p>Already have an account? <button type=button id=si>{si}</button></p>")
        ask = f"<p>Sign in or create an account to apply.</p><div>{social}<button id=si>{si}</button> <button id=mk>{cr}</button></div>"
        first = f"<form id=f>{mail_box}<button type=submit>{r.choice([si, 'Continue', 'Next'])}</button></form>{social}"
        only = f"<form id=f><label for=p>{p}</label><input id=p type=password required><button type=submit>{si}</button></form>"
        only_new = f"<form id=f><label for=p>{p}</label><input id=p type=password required><label for=q>{a}</label><input id=q type=password required><button type=submit>{cr}</button></form>"
        box = lambda n, l, t="": f"<label for={n}>{l}*</label><input id={n} name={n} {t} required>"
        form = [box("first", "First Name"), box("last", "Last Name"), box("email", "Contact Email", "type=email"), box("phone", "Phone Number"), box("city", "City"), box("zip", "ZIP Code"),
                "<label for=state>State*</label><select id=state name=state required><option value=''>Select</option><option>Maine</option><option>Massachusetts</option><option>Michigan</option></select>"]
        r.shuffle(form)
        grey = "disabled" if self.locked else ""
        tall = "<div style='height:1500px'></div>" if self.locked else ""
        last = f"{tall}{trap}<button id=go {grey}>{self.last}</button>"
        J = json.dumps
        hit = r.choice(["city", "zip", "phone", "state"])
        self.hit = hit
        js = JS + f"""
const S={{
 gate(){{ {dict(zip(["sign first", "new first", "choice", "email first"], ["S.sign()", "S.make()", "S.choice()", "S.mail()"]))[self.way]}; }},
 choice(){{ put('Before you apply',{J(ask)}); on('si',S.sign); on('mk',S.make); }},
 mail(){{ put({J(r.choice(SIGN_HEAD))},{J(first)}); sub('f',async()=>{{ mail=val('u'); const x=await post('/known',{{email:mail}}); x.ok?S.pass():S.passnew(); }}); }},
 pass(){{ put({J(r.choice(SIGN_HEAD))},{J(only)}); sub('f',()=>S.enter(mail,val('p'))); }},
 passnew(){{ put({J(r.choice(NEW_HEAD))},{J(only_new)}); sub('f',()=>S.add(mail,val('p'),val('q'))); }},
 sign(){{ put({J(r.choice(SIGN_HEAD))},{J(sign)}); on('mk',S.make); sub('f',()=>S.enter(val('u'),val('p'))); }},
 make(){{ put({J(r.choice(NEW_HEAD))},{J(new)}); on('si',S.sign); sub('f',()=>S.add(val('u'),val('p'),val('q'))); }},
 async enter(e,p){{ const x=await post('/signin',{{email:e,password:p}}); if(x.ok) S.form(); else say({J(r.choice(VAGUE)) if self.vague else f"x.known?{J(r.choice(WRONG))}:{J(r.choice(MISSING))}"}); }},
 async add(e,p,q){{ if(p!==q) return say('Passwords do not match.'); const x=await post('/create',{{email:e,password:p}}); if(!x.ok) return say({J(r.choice(TAKEN))}); {r.choice(["S.form()", "S.sign()"])}; }},
 form(){{ put('Your details',{J("".join(form) + (f"<button id=nx>{nx}</button>" if self.review else last))});
   {f"let hits=0; const h=document.getElementById({J(hit)}); app.addEventListener('change',e=>{{ if(e.target.name&&e.target.name!=={J(hit)}&&h.value&&!hits++) setTimeout(()=>{{ if(h.isConnected) h.value={J('Maine' if hit == 'state' else 'n/a')}; }},{r.choice([50, 300])}); }});" if self.rewrite else ""}
   {"on('nx',()=>{ const e=[...app.querySelectorAll('[required]')].find(x=>!x.value); if(e) return say('Please fill in every box.'); grab(); S.look(); });" if self.review else "S.end();"} }},
 look(){{ put('Review your answers','<dl>'+Object.entries(V).map(([k,v])=>'<dt>'+k+'</dt><dd>'+v+'</dd>').join('')+'</dl>'+{J(last)}); S.end(); }},
 end(){{ const g=document.getElementById('go'); {"const see=()=>{ if(innerHeight+scrollY>=document.body.scrollHeight-40) g.disabled=false; }; addEventListener('scroll',see);" if self.locked else ""}
   on('go',()=>{{ const e=[...app.querySelectorAll('[required]')].find(x=>!x.value); if(e) return say('Please fill in every box.'); grab(); {"S.sure()" if self.confirm else "S.send()"}; }}); }},
 sure(){{ const d=document.createElement('div'); d.setAttribute('role','dialog'); d.setAttribute('aria-modal','true'); d.innerHTML='<h3>Submit your application?</h3><p>You can\\'t change it afterwards.</p><button id=no>{r.choice(["No, go back", "Cancel"])}</button> <button id=yes>{r.choice(["Yes, submit", "Submit", "Yes", "Confirm"])}</button>'; app.append(d); on('no',()=>d.remove()); on('yes',S.send); }},
 async send(){{ await post('/submit',V); document.body.innerHTML='<h1>Thank you for applying!</h1><p>We received your application.</p>'; }}
}}; S.gate();"""
        self.page = f"<!doctype html><html><head><title>Careers</title>{CSS}</head><body><div id=app></div><script>{js}</script></body></html>"
        self.key = {"first": "Alex", "last": "Chen", "city": "Springfield", "zip": "01101", "state": "Massachusetts"}
        self.accounts: dict[str, str] = {}
        self.sent: list[dict] = []
        self.bad: list[str] = []
        self.calls: list[str] = []                              # what was asked of its server, in order

    def answer(self, path: str, d: dict) -> dict:
        """What the portal's server says."""
        e = d.get("email", "")
        self.calls.append(path)
        if path == "/submit":
            self.sent.append(d)
        elif path == "/known":
            return {"ok": e in self.accounts}
        elif path == "/signin":
            return {"ok": e in self.accounts and self.accounts[e] == d.get("password"), "known": e in self.accounts}
        elif path == "/create":
            if e in self.accounts:
                return {"ok": False}
            self.accounts[e] = d.get("password", "")
        elif path == "/bad":
            self.bad.append(d.get("why", "?"))
        return {"ok": True}
# Cups_Y1106
