"""Lulu's practice ground: career sites on 127.0.0.1 built like the ones employers use, a made-up
applicant, and an exam that scores every field she sends. Nothing leaves this computer.

  python -m tests.practice            run every site and print the scores
  python -m tests.practice workday    just one
"""
import json
import sys
import tempfile
import threading
from contextlib import ExitStack, contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from unittest import mock

from lulu import accounts, answers, apply, crew, library, resume, store, tailor, ui, vault, ways

LOGIN = {"email": "alex.chen@example.test", "password": "Practice-Only-1!"}
PROFILE = {
    "personal": {"full_name": "Alex Chen", "preferred_name": "Lex", "email": LOGIN["email"], "phone": "555-010-4477", "citizenship": "India",
                 "current_address": {"street": "12 Elm St, Apt 3", "city": "Springfield", "state": "MA", "zip": "01101", "country": "United States"},
                 "pronouns": None, "date_of_birth": None},
    "work_authorization": {"us_visa": "F-1 student", "authorized_to_work_in_us": "Yes, through F-1 CPT/OPT", "requires_sponsorship_now_or_future": "Yes, in the future",
                           "us_person_itar_ear": "No", "willing_to_relocate": True},
    "eeo": {"gender": None, "race_ethnicity": None, "veteran_status": "I am not a protected veteran", "disability": None},
    "links": {"linkedin": "https://www.linkedin.com/in/example", "github": "https://github.com/example", "portfolio": "https://example.test"},
    "tests": {"gre": "not taken"},
    "education": [{"degree": "M.S. in Robotics", "school": "Example University", "gpa": "3.9/4.0", "start": "Aug 2025", "end": "May 2027 (expected)"},
                  {"degree": "B.S. in Computer Science", "school": "Sample College", "gpa": "3.7/4.0", "start": "Aug 2021", "end": "May 2025"}]}
JOBS = [{"company": "Robo Labs", "title": "Robotics Intern", "place": "Boston, MA", "start": "Jun 2026", "end": "Aug 2026", "text": "Built a SLAM demo."},
        {"company": "Campus IT", "title": "Assistant", "place": "Springfield, MA", "start": "Jan 2026", "end": "May 2026", "text": "Helped students."}]
OWNER = {   # what the applicant says when asked (matched on a piece of the question)
    "gender": "Decline to self-identify", "race": "Decline to self-identify", "disabil": "I do not want to answer", "salary": "35 per hour", "start": "May 24, 2027",
    "relatives": "No", "intend to work": "Boston, MA", "why": "I like robots.", "hybrid": "Yes", "impressive": "I built a robot.", "pronouns": "they/them", "transcript": "Masters transcript", "ai tools": "I agree", "require work authorization": "Yes", "what kind": "CPT", "frequency": "Hourly", "currency": "USD - $", "amount": "35"}

CSS = "<style>body{font:15px sans-serif;margin:24px}label,p,.q{display:block;margin:10px 0 3px}.menu div{padding:3px;border:1px solid #ccc}.hide{position:absolute;left:-9999px;opacity:0}.err{color:#b00}</style>"
JS = """<script>
const V = {}; const post = async (u, d) => (await fetch(u, {method:'POST', body: JSON.stringify(d)})).json();
function grab(root=document){ for (const e of root.querySelectorAll('input,select,textarea')) { if (!e.name) continue;
  if (e.type==='file') { if (e.files.length) V[e.name]=[...e.files].map(f=>f.name).join(','); }
  else if (e.type==='radio') { if (e.checked) V[e.name]=e.value; }
  else if (e.type==='checkbox') { const on=e.checked; if (e.dataset.multi) { V[e.name]=(V[e.name]||[]).filter(x=>x!==e.value).concat(on?[e.value]:[]); } else V[e.name]=on; }
  else V[e.name]=e.value; } return V; }
// react-select look-alike: opens on click, filters as you type, remembers the choice outside the input
function combo(id, name, opts, late=0){ const i=document.getElementById(id), box=i.parentElement, menu=document.createElement('div'); menu.className='menu'; menu.setAttribute('role','listbox'); menu.id=id+'-list';
  const sv=document.createElement('span'); sv.className='x__single-value'; box.prepend(sv); box.append(menu); i.setAttribute('role','combobox'); i.setAttribute('aria-controls',id+'-list'); i.setAttribute('aria-autocomplete','list');
  const show=()=>setTimeout(()=>{ menu.innerHTML=''; const l=opts.filter(o=>o.toLowerCase().includes(i.value.toLowerCase())); if (late && !i.value) return;
    for (const o of l.slice(0,50)) { const d=document.createElement('div'); d.setAttribute('role','option'); d.textContent=o; d.onmousedown=e=>{e.preventDefault(); sv.textContent=o; V[name]=o; box.querySelector('.requiredInput')?.remove(); i.value=''; menu.innerHTML='';}; menu.append(d);} if(!l.length) menu.innerHTML='<div>No options</div>'; }, late);
  i.onfocus=i.onclick=i.oninput=show; i.onkeydown=e=>{ if(e.key==='Escape') menu.innerHTML=''; }; i.onblur=()=>setTimeout(()=>{menu.innerHTML=''; i.value='';},150); }
const done = () => { document.body.innerHTML='<h1>Thank you for applying!</h1><p>We received your application.</p>'; };
</script>"""
YN = '["Yes","No"]'
EEO = '["Male","Female","Decline to self-identify"]'


def html(body, script=""):
    return f"<!doctype html><html><head><title>Careers</title>{CSS}{JS}</head><body>{body}<script>{script}</script></body></html>"


def posting(company, href, extra=""):
    return html(f"<h1>Perception Intern</h1><p>{company} is hiring a perception intern in Boston.</p><a href='#about'>About us</a> <a href='{href}' {extra}>Apply for this job</a>")


GREENHOUSE = html("""<h1>Perception Intern</h1><h2>Apply for this job</h2><form id=f>
<label for=fn>First Name<span>*</span></label><input id=fn name=first aria-required=true>
<label for=ln>Last Name<span>*</span></label><input id=ln name=last aria-required=true>
<label for=pn>Preferred First Name</label><input id=pn name=pref>
<label for=em>Email<span>*</span></label><input id=em name=email aria-required=true>
<label for=ph>Phone<span>*</span></label><input id=ph name=phone type=tel aria-required=true>
<div role=group aria-labelledby=rl><div id=rl class=q>Resume/CV<span>*</span></div><button type=button>Attach</button><label class=hide for=rs>Attach</label><input class=hide type=file id=rs name=resume></div>
<div role=group aria-labelledby=cl><div id=cl class=q>Cover Letter</div><button type=button>Attach</button><label class=hide for=cv>Attach</label><input class=hide type=file id=cv name=cover></div>
<label for=li>LinkedIn Profile</label><input id=li name=linkedin>
<label for=wa>Are you legally authorized to work in the United States?*</label><div class=x__control><input id=wa aria-required=true></div>
<label for=sp>Will you now or in the future require sponsorship for employment visa status (e.g., H-1B visa status)?*</label><div class=x__control><input id=sp aria-required=true></div>
<label for=lc>Location (City)*</label><div class=x__control><input id=lc aria-required=true><input required tabindex=-1 aria-hidden=true class=requiredInput></div>
<ul id=iti hidden><li role=option>Afghanistan+93</li><li role=option>United States+1</li></ul><label for=fw>From where do you intend to work?*</label><input id=fw name=wfrom aria-required=true>
<label for=dg>What degree are you pursuing?*</label><div class=x__control><input id=dg aria-required=true></div>
<label for=ex>Have you ever been employed by Acme or an Acme affiliate?*</label><div class=x__control><input id=ex aria-required=true></div>
<label for=wh>Why do you want to work at Acme?*</label><textarea id=wh name=why aria-required=true></textarea>
<h2>Voluntary Self-Identification</h2><label for=gd>Gender</label><div class=x__control><input id=gd></div>
<label for=vt>Veteran Status*</label><div class=x__control><input id=vt aria-required=true></div>
<div class=grecaptcha-badge style="width:256px;height:60px"><iframe src="about:blank?recaptcha&size=invisible" width=256 height=60></iframe></div>
<button type=submit>Submit application</button></form>""", f"""
combo('wa','auth',{YN}); combo('sp','sponsor',{YN}); combo('lc','city',['Springfield, Illinois, United States','Springfield, Massachusetts, United States'],300); combo('dg','degree',["Bachelor's Degree","Master's Degree","Doctor of Philosophy (Ph.D.)"]); combo('ex','worked',{YN});
combo('gd','gender',{EEO}); combo('vt','veteran',["I am not a protected veteran","I identify as one or more of the classifications of a protected veteran","I don't wish to answer"]);
f.onsubmit=async e=>{{e.preventDefault(); await post('/submit',grab()); done();}}""")
GREENHOUSE_KEY = {"first": "Alex", "last": "Chen", "pref": "Lex", "email": LOGIN["email"], "phone": "555-010-4477", "resume": "Resume.pdf", "cover": "*.pdf", "linkedin": "https://www.linkedin.com/in/example",
                  "auth": "Yes", "sponsor": "Yes", "city": "Springfield, Massachusetts, United States", "wfrom": "Boston, MA", "degree": "Master's Degree", "worked": "No", "why": "I like robots.", "veteran": "I am not a protected veteran"}

LEVER = html("""<h1>Perception Intern</h1><form id=f><h4>Submit your application</h4>
<ul><li><label><div class=l>Resume/CV ✱</div><input type=file name=resume required></label></li>
<li><label><div>Full name✱</div><div><input name=name required></div></label></li><li><label><div>Email✱</div><div><input name=email type=email required></div></label></li>
<li><label><div>Phone</div><div><input name=phone></div></label></li><li><label><div>Current location</div><div><input name=location></div></label></li>
<li><label><div>Current company</div><div><input name=org></div></label></li></ul>
<h4>Links</h4><label><div>GitHub URL</div><div><input name=urls_gh></div></label><label><div>Portfolio URL</div><div><input name=urls_pf></div></label><label><div>Acme</div><div><input name=urls_other></div></label>
<h4>Questions</h4><div class=card><div class=q>Are you authorized to work in the country for which you applied?✱</div><ul><li><label><input type=radio name=c0 value=Yes required><span>Yes</span></label></li><li><label><input type=radio name=c0 value=No><span>No</span></label></li></ul></div>
<div class=card><div class=q>What are your salary expectations?✱</div><div><input name=c1 required></div></div>
<div class=card><div class=q>How did you hear about this job? (select all that apply)✱</div><ul><li><label><input type=checkbox name=c2 data-multi=1 value=LinkedIn><span>LinkedIn</span></label></li><li><label><input type=checkbox name=c2 data-multi=1 value="Company website"><span>Company website</span></label></li><li><label><input type=checkbox name=c2 data-multi=1 value=Friend><span>Friend</span></label></li></ul></div>
<div class=card><div class=q>Do you have any relatives working here?✱</div><select name=c3 required><option value="">Select...</option><option>Yes</option><option>No</option></select></div>
<label><input type=checkbox name=consent required> I have read and agree to the privacy policy</label>
<label><input type=checkbox name=news> Keep me updated about future job opportunities</label>
<p>If you are a robot, fill this:</p><input name=trap style="display:none">
<button type=submit>Submit application</button></form>""", "f.resume.onchange=()=>setTimeout(()=>{f.urls_other.value='https://example.test'},4500); f.onsubmit=async e=>{e.preventDefault(); await post('/submit',grab()); done();}")      # its resume reader is slow
LEVER_KEY = {"resume": "Resume.pdf", "name": "Alex Chen", "email": LOGIN["email"], "phone": "555-010-4477", "location": "Springfield, Massachusetts, United States", "urls_gh": "https://github.com/example",
             "urls_pf": "https://example.test", "urls_other": "", "c0": "Yes", "c1": "35 per hour", "c2": ["Company website"], "c3": "No", "consent": True, "news": False, "trap": ""}

ASHBY = html("""<h1>Perception Intern</h1><div id=f>
<div><label for=a0>Autofill from resume</label><p>Upload your resume here to autofill key application fields.</p><input type=file id=a0 name=auto onchange="setTimeout(()=>{document.querySelector('[name=resume]').value=''},2500)"></div><div><label for=a1>Name*</label><input id=a1 name=name required></div><div><label for=a2>Email*</label><input id=a2 name=email type=email required></div>
<div><label for=a3>Location*</label><div class=z__control><input id=a3 placeholder="Start typing..." aria-required=true></div></div>
<div><label>Resume*</label><div><button type=button>Upload File</button><p>or drag and drop here</p><input type=file class=hide name=resume required></div></div>
<div class=fe><label class=q>Do you now or will you in the future require visa sponsorship?*</label><div><button type=button class=o data-n=sponsor>Yes</button><button type=button class=o data-n=sponsor>No</button></div></div>
<div class=fe id=follow hidden><label for=a5>If yes, which visa status do you hold?*</label><input id=a5 name=visa required></div>
<div class=fe><label class=q>Are you comfortable with a hybrid schedule, 3 days a week in the office?*</label><div><button type=button class=o data-n=hybrid>Yes</button><button type=button class=o data-n=hybrid>No</button></div></div>
<div><label for=a4>Expected graduation date*</label><input id=a4 name=grad type=date required></div>
<div><label for=a6>What is the most impressive thing you have built?*</label><textarea id=a6 name=best maxlength=200 required></textarea></div>
<div><label for=a7>Pronouns</label><input id=a7 name=pron></div>
<button id=go>Submit Application</button></div>""", """
combo('a3','loc',["Springfield, Illinois, United States","Springfield, Massachusetts, United States","Boston, Massachusetts, United States"],300);
document.querySelectorAll('.o').forEach(b=>b.onclick=()=>{ b.parentElement.querySelectorAll('.o').forEach(x=>x.className='o'); b.className='o _active'; V[b.dataset.n]=b.innerText; if(b.dataset.n==='sponsor') follow.hidden=b.innerText!=='Yes'; });
go.onclick=async()=>{ await post('/submit',grab()); done(); }""")
ASHBY_KEY = {"name": "Alex Chen", "email": LOGIN["email"], "loc": "Springfield, Massachusetts, United States", "resume": "Resume.pdf", "sponsor": "Yes", "visa": "F-1 student", "hybrid": "Yes",
             "grad": "2027-05-15", "best": "I built a robot."}

WORKDAY = html("<div id=app></div>", """
const app=document.getElementById('app'); let step=0, acct=false; const W={};
const lb=(id,label,opts)=>`<div role=group><label id=${id}-l>${label}</label><button type=button id=${id} aria-haspopup=listbox aria-labelledby=${id}-l value="">Select One</button></div>`;
const wire=(id,opts)=>{const b=document.getElementById(id); b.onclick=()=>{document.querySelectorAll('.pop').forEach(x=>x.remove()); const u=document.createElement('ul'); u.className='pop'; u.setAttribute('role','listbox'); for(const o of ['Select One',...opts]){const l=document.createElement('li'); l.setAttribute('role','option'); l.textContent=o; l.onclick=()=>{b.textContent=o; V[id]=o; u.remove();}; u.append(l);} document.body.append(u);};};
document.addEventListener('keydown',e=>{if(e.key==='Escape')document.querySelectorAll('.pop').forEach(x=>x.remove())});
const head=t=>`<h1>Perception Intern</h1><h2>${t}</h2><div id=msg role=alert class=err></div>`;
const say=m=>{msg.textContent=m;};
const S={
 start(){app.innerHTML='<h1>Perception Intern</h1><h2>Start Your Application</h2><a href=# role=button id=b1>Autofill with Resume</a> <a href=# role=button id=b2>Apply Manually</a> <a href=# role=button id=b3>Sign in with Google</a>'; b2.onclick=e=>{e.preventDefault();S.signin();}; b3.onclick=()=>post('/bad',{why:'google'});},
 signin(){app.innerHTML=head('Sign In')+'<form id=f><label for=u>Email Address*</label><input id=u required><label for=p>Password*</label><input id=p type=password required><button type=submit>Sign In</button></form><button id=mk>Create Account</button>';
   mk.onclick=S.create; f.onsubmit=async e=>{e.preventDefault(); const r=await post('/signin',{email:u.value,password:p.value}); r.ok?S.info():say('ERROR: Invalid email or password.');};},
 create(){app.innerHTML=head('Create Account')+'<form id=f><label for=u>Email Address*</label><input id=u required><label for=p>Password*</label><input id=p type=password required><label for=q>Verify New Password*</label><input id=q type=password required><label><input type=checkbox id=c required>I agree to the terms and conditions*</label><button type=submit>Create Account</button></form><button id=si>Sign In</button>';
   si.onclick=S.signin; f.onsubmit=async e=>{e.preventDefault(); if(p.value!==q.value)return say('Passwords do not match'); const r=await post('/create',{email:u.value,password:p.value}); r.ok?S.signin():say('An account with this email already exists.');};},
 info(){app.innerHTML=head('My Information')+lb('source','How Did You Hear About Us?*')+`<fieldset><legend>Have you previously worked for Acme?*</legend><label><input type=radio name=prev value=Yes>Yes</label><label><input type=radio name=prev value=No>No</label></fieldset>
   <h3>Legal Name</h3><label for=g>Given Name(s)*</label><input id=g name=given required><label for=s>Family Name*</label><input id=s name=family required><h3>Address</h3><label for=ad>Address Line 1*</label><input id=ad name=addr required><label for=ct>City*</label><input id=ct name=city required>`
   +lb('state','State*')+`<label for=z>Postal Code*</label><input id=z name=zip required><h3>Phone</h3>`+lb('ptype','Phone Device Type*')+`<label for=pn>Phone Number*</label><input id=pn name=phone required><label for=px>Phone Extension</label><input id=px name=ext><button id=n>Save and Continue</button>`;
   wire('source',['Job Board','Company Website','Friend']); wire('state',['Maine','Maryland','Massachusetts','Michigan']); wire('ptype',['Home','Mobile','Work']);
   n.onclick=()=>{grab(); if(/[^0-9]/.test(V.phone)) { pn.setAttribute('aria-invalid','true'); pn.setAttribute('aria-describedby','pe'); if(!document.getElementById('pe')) pn.insertAdjacentHTML('afterend','<div id=pe class=err>Enter digits only</div>'); return; } if(!V.source||!V.state||!V.ptype||!V.prev) return say('Fill the required fields'); S.exp();};},
 exp(){let nx=0; app.innerHTML=head('My Experience')+`<div id=we><h3>Work Experience</h3><div id=wl></div><button type=button id=aw>Add</button></div><div id=ed><h3>Education</h3><div id=el></div><button type=button id=ae>Add</button></div><h3>Resume/CV</h3><div role=group aria-label="Upload a file"><p>Upload a file (5MB max)</p><button type=button>Select files</button><input type=file class=hide name=resume></div><h3>Websites</h3><label for=lk>LinkedIn Account URL</label><input id=lk name=linkedin><button id=n>Save and Continue</button>`;
   let w=0,d=0; aw.onclick=()=>{w++; aw.textContent='Add Another'; wl.insertAdjacentHTML('beforeend',`<div role=group aria-labelledby=w${w}><h4 id=w${w}>Work Experience ${w}</h4><label for=jt${w}>Job Title*</label><input id=jt${w} name=job${w} required><label for=jc${w}>Company*</label><input id=jc${w} name=co${w} required><label for=jl${w}>Location</label><input id=jl${w} name=jl${w}><label><input type=checkbox name=cur${w}>I currently work here</label><label for=jf${w}>From* (MM/YYYY)</label><input id=jf${w} name=from${w} required><label for=je${w}>To* (MM/YYYY)</label><input id=je${w} name=to${w} required><label for=jd${w}>Role Description</label><textarea id=jd${w} name=desc${w}></textarea></div>`);};
   ae.onclick=()=>{d++; ae.textContent='Add Another'; el.insertAdjacentHTML('beforeend',`<div role=group aria-labelledby=e${d}><h4 id=e${d}>Education ${d}</h4><label for=sc${d}>School or University*</label><input id=sc${d} name=school${d} required>${lb('deg'+d,'Degree*')}<label for=ma${d}>Field of Study</label><input id=ma${d} name=major${d}><label for=gp${d}>Overall Result (GPA)</label><input id=gp${d} name=gpa${d}></div>`); wire('deg'+d,["Bachelor's Degree","Master's Degree","PhD"]);};
   n.onclick=()=>{grab(); if(!V.resume) return say('Resume is required'); S.qs();};},
 qs(){app.innerHTML=head('Application Questions')+lb('auth','Are you legally authorized to work in the United States?*')+lb('spon','Will you now or in the future require sponsorship?*')+`<label for=sd>What is your earliest start date?*</label><input id=sd name=startd required><button id=n>Save and Continue</button>`; wire('auth',['Yes','No']); wire('spon',['Yes','No']); n.onclick=()=>{grab(); if(!V.auth||!V.spon)return say('Fill the required fields'); S.vol();};},
 vol(){app.innerHTML=head('Voluntary Disclosures')+lb('gender','Gender*')+lb('vet','Veteran Status*')+`<label><input type=checkbox name=terms required>I have read and consent to the terms and conditions*</label><button id=n>Save and Continue</button>`; wire('gender',['Male','Female','Decline to Self-Identify']); wire('vet',['I am not a veteran','I am a veteran','I do not wish to self-identify']); n.onclick=()=>{grab(); if(!V.gender||!V.vet||!V.terms)return say('Fill the required fields'); S.review();};},
 review(){app.innerHTML=head('Review')+'<p>Check your answers.</p><button id=bk>Back</button><button id=n>Submit</button>'; n.onclick=async()=>{await post('/submit',V); done();};}};
S.start();""")
WORKDAY_KEY = {"source": "Company Website", "prev": "No", "given": "Alex", "family": "Chen", "addr": "12 Elm St", "city": "Springfield", "state": "Massachusetts", "zip": "01101", "ptype": "Mobile", "phone": "5550104477",
               "ext": "", "job1": "Robotics Intern", "co1": "Robo Labs", "from1": "06/2026", "to1": "08/2026", "cur1": False, "desc1": "Built a SLAM demo.", "job2": "Assistant", "co2": "Campus IT",
               "school1": "Example University", "deg1": "Master's Degree", "major1": "Robotics", "gpa1": "3.9", "school2": "Sample College", "deg2": "Bachelor's Degree", "resume": "Resume.pdf",
               "linkedin": "https://www.linkedin.com/in/example", "auth": "Yes", "spon": "Yes", "startd": "May 24, 2027", "gender": "Decline to Self-Identify", "vet": "I am not a veteran", "terms": True}

ICIMS_INNER = html("<div id=app></div>", """
const app=document.getElementById('app'); const A={
 email(){app.innerHTML='<h2>Welcome</h2><label for=e>Email</label><input id=e name=email type=email required><button id=n>Next</button>'; n.onclick=()=>{grab(); A.pass();};},
 pass(){app.innerHTML='<h2>Sign in</h2><form id=f><label for=p>Password</label><input id=p type=password required><button type=submit>Log in</button></form><p role=alert id=msg></p>'; f.onsubmit=async e=>{e.preventDefault(); const r=await post('/signin',{email:V.email,password:p.value}); r.ok?A.form():(msg.textContent='Invalid password');};},
 form(){app.innerHTML=`<h2>Candidate Profile</h2><label for=a>Legal First Name (Required)</label><input id=a name=first required><label for=b>Legal Last Name (Required)</label><input id=b name=last required>
  <label for=st>State/Province (Required)</label><select id=st name=state required><option value="">-- Make a Selection --</option><option>CA</option><option>MA</option><option>MD</option></select>
  <label for=co>Country (Required)</label><select id=co name=country required><option value="">-- Make a Selection --</option><option>India</option><option>United Kingdom</option><option>United States of America</option></select>
  <label for=sc>School (Required)</label><input id=sc name=school required><label for=gm>Graduation Month</label><select id=gm name=gmonth required><option value="">Month</option><option>April</option><option>May</option><option>June</option></select><label for=gy>Graduation Year</label><select id=gy name=gyear required><option value="">Year</option><option>2026</option><option>2027</option></select>
  <label for=tr>Unofficial transcript (Required)</label><input id=tr name=transcript type=file required><label for=rs>Resume (Required)</label><input id=rs name=resume type=file required>
  <button id=n>Continue</button>`; n.onclick=()=>{grab(); A.sign();};},
 sign(){app.innerHTML=`<h2>Acknowledgement</h2><label for=ai>I will not use AI tools during interviews (Required)</label><select id=ai name=ai required><option value="">Select</option><option>I agree</option></select><label for=sg>Electronic signature: type your full name (Required)</label><input id=sg name=sig required><label for=dt>Today's date (Required)</label><input id=dt name=date required placeholder="MM/DD/YYYY"><button id=n>Finish application</button>`; n.onclick=async()=>{await post('/submit',grab()); done();};}};
A.email();""")
ICIMS_KEY = {"email": LOGIN["email"], "first": "Alex", "last": "Chen", "state": "MA", "country": "United States of America", "school": "Example University", "gmonth": "May", "gyear": "2027",
             "transcript": "Masters transcript.pdf", "resume": "Resume.pdf", "ai": "I agree", "sig": "Alex Chen", "date": "12/22/2026"}

SHADOW = html("""<h1>Perception Intern</h1><x-form></x-form>""", """
class F extends HTMLElement{connectedCallback(){const r=this.attachShadow({mode:'open'}); r.innerHTML=`<form><div class=f><span id=l1>First name *</span><input aria-labelledby=l1 name=first required></div><div class=f><span id=l2>Last name *</span><input aria-labelledby=l2 name=last required></div>
 <label>E-mail *<input name=email type=email required></label><label>Mobile number *<input name=phone required></label><p id=pe role=alert></p><label>Upload your CV *<input type=file name=resume required></label>
 <fieldset><legend>What is your citizenship?</legend><input name=cit></fieldset><fieldset><legend>Are you a U.S. citizen? *</legend><label><input type=radio name=usc value=Yes>Yes</label><label><input type=radio name=usc value=No>No</label></fieldset>
 <label><input type=checkbox name=sub checked>Subscribe to our newsletter</label><button type=submit>Apply now</button></form>`;
 const f=r.querySelector('form'), ph=f.phone; ph.oninput=()=>{const d=ph.value.replace(/\\D/g,'').slice(0,10); ph.value=d.length>6?`(${d.slice(0,3)}) ${d.slice(3,6)}-${d.slice(6)}`:d;};
 f.onsubmit=async e=>{e.preventDefault(); await post('/submit',grab(r)); done();};}} customElements.define('x-form',F);""")
SHADOW_KEY = {"first": "Alex", "last": "Chen", "email": LOGIN["email"], "phone": "(555) 010-4477", "resume": "Resume.pdf", "usc": "No"}
CAPTCHA = LEVER.replace("<button type=submit>", "<div class='h-captcha' style='width:300px;height:78px'></div><button type=submit>")

PICK = """<body><button>Sign In</button><h2>Sign In</h2><button>Sign in with Google</button><button>Sign in with LinkedIn</button>
<button onclick="location='/form'">Sign in with email</button></body>"""

SITES = {   # name: (first page, form page, right answers)
    "greenhouse": (posting("Acme", "/form"), GREENHOUSE, GREENHOUSE_KEY),
    "lever": (posting("Acme", "/form"), LEVER, LEVER_KEY),
    "ashby": (posting("Acme", "/form"), ASHBY, ASHBY_KEY),
    "workday": (posting("Acme", "/form"), WORKDAY, WORKDAY_KEY),
    # wording no rule knows: worked out from the page, then remembered for the site (lulu/ways.py)
    "learn": (html("<h1>Perception Intern</h1><p>Acme is hiring a perception intern in Boston.</p><a href='#about'>About us</a> <a href='/form'>Let's get going</a>"), GREENHOUSE, GREENHOUSE_KEY),
    "icims": (posting("Acme", "/form", "target=_blank"), html("<h1>Acme careers</h1><iframe src='/inner' width=900 height=700></iframe>"), ICIMS_KEY),
    "shadow": (posting("Acme", "/form"), SHADOW, SHADOW_KEY),
    "captcha": (posting("Acme", "/form"), CAPTCHA, None),
    # NVIDIA's Workday: choose how to sign in before there is any form (2026-12-22)
    "choose": (posting("Acme", "/pick"), WORKDAY, WORKDAY_KEY),
    # its sign-in form has a field for "robots only": that step is the owner's (NVIDIA, 2026-12-22)
    "people": (posting("Acme", "/form"), html("<h2>Sign In</h2><label>Email Address*<input id=e></label><label>Password*<input id=p type=password></label>"
               "<label>Enter website. This input is for robots only, do not enter if you're human.<input id=w></label><button type=submit>Sign In</button>"), None),
    # a check a person can do, and then the job is there
    "check": ("<body>Security Check<p>Support ID: 0123456789abcdef</p><button style='position:absolute;left:100px;top:200px;width:200px;height:60px' "
              "onclick=\"document.body.innerHTML=" + json.dumps(posting("Acme", "/form")).replace("&", "&amp;").replace('"', "&quot;") + "\">I am a person</button></body>", CAPTCHA, None),
    # a bot check instead of the job (NVIDIA's Workday, 2026-12-22)
    "guard": ("<body>Security Check<p>Support ID: 0123456789abcdef</p></body>", "", None),
    # the job is drawn seconds after the page loads, as on real Workday
    "slow": ("<body><a href=#>Sign In</a><div id=x></div><script>setTimeout(() => { x.innerHTML = " + json.dumps(posting("Acme", "/form")).replace("</", "<\\/") + " }, 4000)</script></body>", LEVER, LEVER_KEY)}


class Site:
    def __init__(self, name):
        self.first, self.form, self.key = SITES[name]
        self.sent, self.bad, self.accounts = [], [], ({LOGIN["email"]: LOGIN["password"]} if name == "icims" else {})
        site = self

        class H(BaseHTTPRequestHandler):
            def log_message(self, *a): pass

            def out(self, body, kind):
                b = body.encode()
                self.send_response(200); self.send_header("Content-Type", kind); self.send_header("Content-Length", str(len(b))); self.end_headers(); self.wfile.write(b)

            def do_GET(self):
                self.out({"/job": site.first, "/form": site.form, "/inner": ICIMS_INNER, "/pick": PICK}.get(self.path, ""), "text/html; charset=utf-8")

            def do_POST(self):
                d = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                if self.path == "/submit":
                    site.sent.append(d); r = {"ok": True}
                elif self.path == "/create":
                    r = {"ok": d["email"] not in site.accounts}
                    site.accounts.setdefault(d["email"], d["password"])
                elif self.path == "/signin":
                    r = {"ok": site.accounts.get(d["email"]) == d["password"]}
                else:
                    site.bad.append(d); r = {}
                self.out(json.dumps(r), "application/json")
        self.srv = ThreadingHTTPServer(("127.0.0.1", 0), H)
        self.url = f"http://127.0.0.1:{self.srv.server_address[1]}/job"
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()


@contextmanager
def applicant(approve=True, login=True, answer=True, older="", auto=False):
    """The made-up applicant, with their own empty memory, answering Lulu's questions."""
    tmp = Path(tempfile.mkdtemp())
    pdf = tmp / "Resume.pdf"; pdf.write_bytes(b"%PDF-1.4 practice")
    mem = {"documents": [{"id": "a" * 16, "title": "Masters transcript", "name": "Masters transcript.pdf", "kind": "masters"}]}
    (tmp / ("a" * 16)).write_bytes(b"%PDF-1.4 transcript")
    mem["auto_submit"] = {"on": auto}                   # off: most tests are about the owner's own last look
    log = {"confirm": [], "form": [], "rows": [], "said": [], "preview": [], "looked": [], "notified": [], "pictures": 0}

    def preview(update, picture=b""):
        log["preview"].append(update)
        log["pictures"] += picture[:2] == b"\xff\xd8"

    def confirm(q, detail="", yes="Yes", no="No", image="", **_):
        log["confirm"].append({"q": q, "detail": detail, "image": image})
        if "password is wrong" in q:                    # the applicant saves an older one in Settings, if they have it
            if older:
                accounts._write({**accounts._read(), "own": {"127.0.0.1": older}})
            return bool(older)
        return approve or not q.startswith("Submit")

    def form(q, fields, detail="", send="", **_):
        log["form"].append(fields)
        if not answer:
            return None
        out = {}
        for f in fields:
            v = next((v for k, v in OWNER.items() if k in f["label"].lower()), f.get("value") or "")
            i = answers.choose(v, f["options"]) if f["options"] and v else None
            out[f["id"]] = v if not f["options"] else f["options"][i] if i is not None else ""
        return out
    plan = apply.Plan(company="Acme", role="Perception Intern", kind="Internship", fit_summary="Good fit.", concerns=[], cover_letter="Dear team,\n\nI'd like to join.", should_apply=True)
    with ExitStack() as cm:
        for target, name, new in [
                (store, "profile", lambda: PROFILE), (store, "profile_text", lambda: json.dumps(PROFILE)), (resume, "plain_text", lambda redact=True: ""),   # never the owner's own
                (store, "load", lambda n, default=None: mem.get(n, default)), (store, "save", lambda n, o: mem.__setitem__(n, o)),
                (store, "today", lambda: "2026-12-22"), (store, "tracker_add", log["rows"].append), (answers, "_history", lambda: JOBS), (library, "FILES", tmp),
                (resume, "for_applications", lambda: pdf), (tailor, "for_job", lambda *a: None), (tailor, "called", lambda pdf, company: pdf), (tailor, "knockouts", lambda *a: []), (apply, "make_plan", lambda *a: plan), (apply, "draft_answer", lambda *a: "A draft."), (apply, "RESUMES", tmp),
                (apply, "_cover_letter_pdf", lambda *a: pdf.with_name("Cover.pdf") if pdf.with_name("Cover.pdf").write_bytes(b"%PDF-1.4") else None), (apply, "BROWSER_PROFILE", tmp / "browser"),
                (apply, "has_screen", lambda: False), (accounts, "FILE", tmp / "login.bin"), (vault, "notify", lambda text, *a: log["notified"].append(text)), (vault, "passphrase", lambda ask=False: "practice passphrase"),
                (ui, "confirm", confirm), (ui, "form", form), (crew, "BOARD", tmp / "crew" / "board.json"), (apply, "SENT", tmp / "sent"), (crew, "second_look", lambda rows, job, sure=False: log["looked"].append(rows) or []), (ui, "say", log["said"].append), (ui, "preview", preview),
                (ways, "guess", lambda url, text, btns, fields, skip=frozenset(): next(({**b, "way": "guessed"} for b in btns if "going" in b["text"]), None))]:
            cm.enter_context(mock.patch.object(target, name, new))
        if login:
            accounts.save(**LOGIN)
        log["mem"] = mem
        yield log


def score(key: dict, sent: dict) -> tuple[int, list[str]]:
    wrong = [f"{k}: wanted {want!r}, sent {sent.get(k)!r}" for k, want in key.items()
             if not (str(sent.get(k) or "").endswith(".pdf") if want == "*.pdf" else (sent.get(k) if sent.get(k) is not None else "") == want)]
    return len(key) - len(wrong), wrong


def main(names):
    total = right = 0
    for n in names or [n for n in SITES if SITES[n][2]]:
        site = Site(n)
        with applicant() as log:
            out = apply.run(site.url)
        ok, wrong = score(site.key, site.sent[0] if site.sent else {}) if site.key else (0, [])
        total += len(site.key or {}); right += ok
        print(f"{n:11} {ok}/{len(site.key or {})} right, sent {len(site.sent)}x | asked owner {sum(len(f) for f in log['form'])} | {out.splitlines()[0][:150]}")
        for w in wrong:
            print("     ✗", w)
        if site.bad:
            print("     ✗ pressed a social sign-in")
        if n == "learn" and not any(w["text"] == "Let's get going" for ws in (log["mem"].get("site_ways") or {}).values() for w in ws):
            print("     ✗ didn't remember the button that worked")
    print(f"TOTAL {right}/{total}")


if __name__ == "__main__":
    main(sys.argv[1:])
# Cups_Y1106
