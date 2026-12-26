# Instructions for the server

The owner writes here from another computer and pushes to GitHub; the server's auto-update brings
it in within 5 minutes. Any AI agent working on the server reads this file at the start of every
session (see "Instructions to server" in context.md), does what the owner's answers say, and adds
its own questions under **Questions from the server**. When a question is settled, move it with
its answer to **Done**.

**This repository is public.** Write decisions here, never personal details: no addresses, phone
numbers, ID or visa numbers, passwords, salary figures or anything from data/private.yaml. Facts
about you go into Lulu's profile through the app (they stay in the encrypted vault). If a question
needs a private fact, answer "I'll put it in the profile".

## Owner's instructions
<!-- Write anything you want the server to do here, newest first. Example:
- 2026-12-26: run the form gym an extra time tonight. -->

(none open)

## For the Windows laptop (not the server)
<!-- Only the AI agent on the owner's Windows laptop acts on this section. The server's agents skip it. -->
### Standing rule, from 2026-12-26: version numbers
The owner wants v1, v2, v3 ... instead of commit ids, the same on both computers. Before **every** push that changes Lulu, after
pulling: `python scripts/version.py "One plain sentence: what is new"`, commit `VERSIONS.md` with the change, push. If the push is
refused, pull and run it again. Details: *Version numbers* in context.md. Nothing to do now, and no *Result* needed.

### 2026-12-26: what Lulu needs so that more applications go out by themselves (open: only the stories, and IBM)
**Why.** On the first real list of 58 jobs, uploading and pressing Submit worked, but many forms stopped on a question whose answer isn't
saved anywhere. Each answer given once here saves a stop on every later form. **Nothing private goes in this file, in a commit message
or in git as it is** (the repository is public): the answers go in `data/profile.yaml` and travel only in the encrypted vault.

**Part 1: with the owner there (about 20 minutes)**
1. `git pull`. Read "Keeping another machine in step" and the rules in context.md. Run `python -m tests.test_permissions`: it must pass.
2. **Standing answers.** Ask the owner each question below and write their own answer; never guess one from files. No answer: leave it out.
   Put them in `data/profile.yaml` like this (made-up example). Lulu uses an answer only when the form asks the same question word for word,
   so list the wordings a form may use, the ones below included:
   ```yaml
   standing_answers:
     - questions: ["Are you willing to work onsite?", "Are you able to work onsite?", "Are you willing to work in the office?"]
       answer: "Yes"
     - questions: ["Please select the areas in which you have prior hands-on experience"]
       answer: ["Mapping", "Control"]      # a list for "select all that apply"
   ```
   - Are you willing to work onsite? And five days a week in the office?
   - Current company, and current job title. If there is none now: what should the box say?
   - County (of the current address).
   - Will you be in your final undergraduate year in the coming academic year?
   - Do you require work authorization? If yes, what kind? (the choices are usually CPT, OPT, J-1, Other, Not applicable)
   - Would you require an export license? If the owner isn't sure, leave it out: it stays theirs.
   - Which countries are you a citizen or permanent resident of, and since when?
   - Are you proficient with these ML frameworks: PyTorch, TensorFlow, both?
   - Which areas have you worked in: perception, mapping, autolabeling, behavior, prediction, motion planning, control? Which interest you most?
   - Discipline, when a list has no "Robotics Engineering": which of Engineering, Computer Science, Mechanical Engineering, Electrical
     Engineering or Other is right?
   Agreements, signatures and criminal-record questions are never answered from this list; don't add them.
3. **Stories in the owner's own words.** Lulu may send a written answer unread only when every sentence is backed by saved facts, so more
   true facts mean better answers. Ask the owner to tell each of these in 3 to 6 sentences and write down what they say, with real names,
   numbers and results. Correct spelling only; add nothing. Each is one entry under `stories:` in the profile (at most 8, about 600 characters each):
   the project they are proudest of; the most impressive thing they built; a hard bug or failure and how they solved it; working in a team;
   something interesting about them outside work; why robotics; how they use AI tools or agents when they program; a project with a real
   camera or sensor on hardware. **Leave out the protected work** (rule 2 in context.md): if a story touches it, ask for another one.
4. `.\lulu.cmd check`, then `.\lulu.cmd vault push` (the owner types the passphrase themselves; never ask for it in the chat). `git status`
   must show only files in `vault/`. Commit those and push. The server takes them in by itself.

**Part 2: more practice forms (the agent alone, any time)**
Lulu practises each night on made-up copies of application sites (`lulu/sitegen.py`), but has no copy of these: **ADP** (Hendrickson, Valley),
**Paycor** (Atlas Oil), **IBM's careers site**, **SAP SuccessFactors sign-in and account pages**, and **careers pages that embed Greenhouse** (Waymo).
1. For each, open one public, blank form in a browser and look at how it is built: the kinds of boxes, dropdowns, date boxes, "add another",
   upload, error messages, page order. **Fill in nothing, create no account, send nothing**, and stop at any sign-in or CAPTCHA.
2. Write a made-up copy as a new family in `lulu/sitegen.py`, in the way the others are written: same structure and quirks, but your own
   text, no company names, logos or copied pages. Never copy a CAPTCHA or a check for robots.
3. `python -m tests.test_sites` runs her on the copies. If she fails on one, fix the cause in general (never a rule for one company), and
   never change `Application.review`, `CHECKED`, `accounts.STANDING` or the crew's `BANNED` list: those are the owner's decisions.
4. One commit per family, only with all tests passing. `git pull --rebase` before each push: the server's agent works on the same files.

**Not needed:** anything that keeps the laptop on, a helper model, downloads, or the job-site login.

**Result (2026-12-26, laptop):**
- Part 1, standing answers: done, in the vault. The owner answered every question. The export-licence one is left out for now: the form asks about its own circumstances
  and offers "I'm not sure", so it stays the owner's. New in the code: an answer can differ by kind of job, and `major_also` (see context.md).
- Part 1, stories: **still open**, the owner has been asked for them.
- Part 2: three copies made: `paycor`, `embedded` (Greenhouse inside a company's page) and `sapdoor` (SuccessFactors sign-in and new account). They share fixes in
  `forms.py`, so they are one commit. With the owner's yes to its privacy notice, ADP's way in is copied too (`adpdoor`): the notice and the first page. What
  comes after its code check was not seen, so it isn't copied. **Not made:** IBM, which shows nothing before signing in.
- **Found, and important:** Enter in a slow search box could send a half-filled form without the owner's yes. Fixed (`forms._enter`). Server: update before the
  next real application, and look in today's log for one that was sent earlier than expected.
- **For the owner to decide:** SAP also uses `career41.sapsf.com`, which `accounts.STANDING` leaves out on purpose, so she asks there each time. **Decided 2026-12-26: yes, same rules** (added on the server).

### 2026-12-25: send the server what it still needs (done 2026-12-25)
The owner asked for this list, and has everything on this laptop. **Nothing private goes in this file, in a commit message or in git
as it is**: the repository is public. Private facts and files travel only in the encrypted vault (`vault/`) or are typed into Lulu's app.

**Part 1: what the laptop's agent does, with the owner there**
1. `git pull`. Read "Keeping another machine in step" and the rules in context.md.
2. **One missing fact:** the month the owner's bachelor's degree started (job forms ask for it). Ask the owner, or read it from their own
   documents and let them confirm. Put it in `data/profile.yaml`, in the bachelor's entry under `education`, as `start: Aug 2000` (month and year; it has only the year now).
   `.\lulu.cmd check` should then no longer list it.
3. **A newer master's transcript, only if there is one.** The server already has the one named "latest, sem 3". If a newer unofficial
   transcript exists, add it: `python -c "from pathlib import Path; from lulu import library; library.add(Path(r'<the PDF>'), 'Masters unofficial transcript (latest, sem 4)', 'masters')"`
   (use Lulu's own Python, the one `lulu.cmd` starts).
4. **Send both:** `.\lulu.cmd vault push` (the owner types the passphrase themselves; never ask for it in the chat). Check with
   `git status` that only files in `vault/` changed, then commit those and push. The server takes them in by itself.
5. **The helper's first real test:** tell the owner to run `powershell -File scripts\helper_on.ps1` and to leave the window open for
   half an hour. The server watches for it tonight and tests it by itself.
6. Write under *Result*: which of 2, 3 and 5 were done, without the facts themselves. Push.

**Part 2: only the owner can do these, and none is urgent**
- **Google Calendar:** in Lulu's app, Settings > Google Calendar shows the steps. The key file goes into that page only: never in git, in
  this file or in a chat. Delete the downloaded file afterwards.
- **Skills:** postings ask for skills Lulu doesn't know the owner has. Tell her in the app what is true, like "I know Python" or
  "I don't know Bazel". Only the owner's own word counts: the agent must not guess from files.

**Not needed:** Outlook (it stays unconnected until the university's IT agrees), the job-site login (saved on the server), any other
document (all of them arrived).

**Result (2026-12-25, laptop):**
- 2 done: the start month is in the profile, confirmed by the owner; `lulu check` lists nothing missing. It is in the new vault.
- 3 nothing to send: "latest, sem 3" is still the newest transcript.
- 5 cancelled: the owner doesn't want a laptop helper, as the laptop isn't kept on. It is removed from the code; don't watch for it or
  wait for it. `data/helper.json` on the server can be deleted.
- Part 2: Google Calendar is connected. Skills: the owner's list from their resumes, GitHub README and LinkedIn page is in the vault (`skills_more`),
  with their current LinkedIn address. The owner opened that page for the laptop's agent once; Lulu and the server still never read LinkedIn.
- Also fixed: the owner tidied Downloads on the laptop, so Lulu didn't find the resume folder, transcripts and job tracker there, and the
  first `vault push` would have dropped the tracker. `config.find` now finds moved files, and `vault push` keeps the tracker it had.
  Test: `python -m tests.test_moved`. The new vault was compared with the old one: only the profile differs.

### 2026-12-25: is a bigger model on the RTX 5060 worth it? (done 2026-12-25: yes)
**Why.** The laptop (Windows, RTX 5060 8 GB, 32 GB RAM) can run a 9B model; the server (6 GB) only runs a 4B
one well. The nightly training stays on the server: form practice and the crew use the processor, not the
graphics card, and the writing-style training already finishes there. The laptop could help in one way: as an
optional helper that reads odd form questions better while it is on. Test that before setting anything up.

**The owner's limits.** Daily-use laptop: nothing starts by itself, nothing runs all day, at most a few hours.
As little disk as possible: the test needs about 11 GB (Ollama at least 4 GB, the model about 6.6 GB), and all of
it is removed if the test fails.

**Part 1: the test (under an hour, mostly downloading)**
1. `git pull` in the Lulu folder. Read "Rules for anyone (or any AI agent) working in this repo" in context.md.
2. Check free space and `nvidia-smi`. Tell the owner what will be downloaded, how big it is and where it goes, and
   wait for a yes. If they have an external drive, put the models there: set the user variable `OLLAMA_MODELS`
   to a folder on it before the first download.
3. If Ollama isn't installed, install it from https://ollama.com/download/windows. No WSL and no Linux are needed.
   Turn off "Ollama" under Settings > Apps > Startup.
4. `ollama pull qwen3.5:9b` (check the size on its page first).
5. With games and other heavy apps closed: `python scripts/helper_bench.py qwen3.5:9b`. While it runs, `ollama ps`
   should say 100% GPU. The test uses made-up questions only.
6. Compare with the server's model (qwen3:4b-instruct-2507-q4_K_M, 2026-12-25): **boxes 25/36; bad answers caught
   8/8; good answers wrongly doubted 4/10; 0.3 s each.**
   **Worth it** means all of: boxes 30/36 or more, caught 7/8 or more, doubted 2/10 or fewer, 3 s or less each.
7. Write the script's last line under *Result* below and push only this file.
8. Not worth it: `ollama rm qwen3.5:9b`, uninstall Ollama if step 3 installed it, delete the models folder it
   made, and stop. Worth it: tell the owner the result, and do Part 2 only after they say yes.

**Part 2: the helper, only after a good result and the owner's yes**
1. Two files in `scripts/`: `helper_on.ps1` starts Ollama for a set time (2 hours unless told otherwise) and then
   stops it; `helper_off.ps1` stops it now. Started by hand only: no service, no scheduled task.
2. It listens only on the laptop's own Tailscale address (`OLLAMA_HOST=<tailscale ip -4>:11434`, set inside the
   script, not for all of Windows). Never 0.0.0.0, never a router port. The Windows firewall rule allows port
   11434 only from the server's Tailscale address; adding it needs the owner at the administrator prompt.
3. Don't write addresses or device names in this file or in git: the repository is public.
4. Write "helper ready" under *Result* and push. The server's half is a separate job for the server, once the
   owner asks for it under *Owner's instructions*: use the helper when it answers, and its own model when it doesn't.

**Never:** copy data/, the writing-style corpus, the vault or the trained models to the laptop for this; upload
anything; disable sleep or change power settings.

**Result:** Part 1 run 2026-12-25 on the Windows laptop, 100% on the graphics card: **worth it** (all four limits met).
`qwen3.5:9b: boxes 31/36; bad answers caught 8/8; good answers wrongly doubted 2/10; 0.4s a box, 0.3s an answer`
**Part 2 done 2026-12-25, with the owner's yes: helper ready.** `scripts/helper_on.ps1` (2 hours, `-Hours` up to 6) and
`scripts/helper_off.ps1`, started by hand only. Tested on the laptop: answers on its Tailscale address, stops by itself,
stops with helper_off or when the window is closed, and frees the graphics card. Not yet tried from the server.
For the server's half (not started; it waits for the owner under *Owner's instructions*): model `qwen3.5:9b`, port 11434 on
the laptop's Tailscale address (find it with `tailscale status`, keep it out of git), plain Ollama API, send `"think": false`.
It is off most of the time: use a short connect timeout and fall back to the server's own model. Tailscale's own firewall
rule lets all the owner's devices in, so the setup adds a block rule for everyone but the server as well as the allow rule.

## Questions from the server
<!-- The server adds questions here. Answer under each one: "Answer: ..." -->

(none open)

## Done
<!-- Settled questions, with their answers and the date. -->

### 2026-12-25: sending applications without asking (done 2026-12-25, commit "Second look asks one box at a time")
The owner asked for the four tests to pass and for the second look to be measured with this machine's model before it is trusted.

**Done** by Claude on the server. Made-up applicant and practice forms only; nothing real was submitted.
- **The two numbers**, on 40 forms the wording was not tuned on: **it objected to 3 of 40 correct forms, and noticed 37 of 40 wrong boxes.** (A second set of
  40, before the name fix below: 4 of 40 and 37 of 40.) Before: 8 of 40 and 24 of 40, so it missed 4 in 10. About 0.4 s a box.
- **What changed:** she reads one box at a time instead of the whole list, with examples. For long written answers she first says what it is about and which
  company it names; another company, or text left like "[describe ...]", is always an objection. The gate itself (`Application.review`) was not touched.
- **What the numbers don't cover:** the wrong answers were of another kind than the question (a city in a phone box). Two of the same kind
  swapped, like first and last name, are harder and weren't measured. Long answers were only tried on 28 examples also used for tuning: 12 of 14 bad ones noticed.
- **Found by it and fixed:** "Full name (first and last)" got only the first name, and practice marked that as right.
- **Also fixed:** the practice applicant's letters were checked against the owner's real profile; now practice never reads it. The tests failed in a clean copy for that reason.
- **Tests:** `test_autosubmit`, `test_apply`, `test_crew`, `test_doors` pass.
- **Applying by herself each day:** its lock test runs `scripts/look_bench.py`, which is in this commit, so Lulu takes that test by herself (100 forms, between 10:00
  and 20:00). It needs 95%; 37 of 40 is 92.5%, so it will probably stay locked, but it can pass. If it does, she says so on the phone and starts applying. Switch: Settings, Sending applications.

### 2026-12-25: turn on the daily job links (done 2026-12-25)
**Done** by Claude on the server. No application was started and the calendar was left alone.
- **Links:** 60, no source failed. The morning run makes the list from now on.
- **Tests:** `test_leads`, `test_gcal`, `test_apply`, `test_tailor`, `test_router` pass.
- **App:** rebuilt, the Links tab is in the version being served and today's list is in the file it shows. Checked in the files, not by looking at the screen.

### 2026-12-25: check tailored resumes and reply tracking on the server (done 2026-12-25, `35a0244`)
The owner asked the server to check the tailored resumes and the reply tracking built on the laptop, and to fix what is wrong.

**Done** by Claude on the server. Nothing was submitted, and Outlook and LinkedIn were left alone.
- **Tests:** `test_tailor`, `test_replies` and `test_router` pass. `test_router` first failed in a clean copy of the code, because
  one part of it needed a real profile on disk; it now uses a made-up one. Lulu herself was not at fault.
- **Resume source:** there. 5 postings from the latest job radar tried: 4 resumes made, 1 posting no longer online (Lulu said she could not read it).
- **All 4:** one page, "everything reads correctly". Every line that differs from the usual resume was compared with it: only the summary, the
  order of skills, the GPA from the transcript, and a few skill words the resume already shows. Nothing untrue found.
- **Fixed: the coverage score was too high.** The summary names the job applied for, and a skill in that job title was counted as covered: one posting
  said 29% when the true figure is 0%. The resume itself was right, only the number was wrong.
- **Coverage now** (usual resume -> made for the job): 0 -> 0%, 37 -> 45%, 76 -> 76%, 88 -> 88%. So the number often stays the same: it only rises when
  a true skill was not written down yet. Order and the summary change every time. Skills you have but Lulu does not know: tell her "I know ...".
- **Outlook:** not connected (never set up on the server).

### 2026-12-25: use the laptop's helper for odd form questions (done 2026-12-25, `ce7a022`; real laptop untested)
The owner asked that Lulu use the laptop's `qwen3.5:9b` for boxes the six only lean on, while the helper is on, and
the server's own model whenever it is off, slow or unclear.

**Done** by Claude on the server (`lulu/helper.py`, called by `crew.huddle`):
- Sent: only the box's label, heading and options. Protected wording is kept on the server, and legal, consent, identity and
  work-permission boxes are never asked. The last look over the answers and all writing stay on the server.
- It looks for the laptop at most once a minute, for 1 second. A question that loads the model gets 60 seconds, the next ones 10.
  The model unloads after about 5 quiet minutes, so after a pause the 60 seconds apply again.
- After one "too slow" the laptop is left alone for 10 minutes, so a form waits for it once, not at every box.
- Night practice doesn't use it.
- Shown in Settings (Laptop helper), `lulu crew` and `lulu helper`: on or off, how often it answered, how often the server took over.
- Tested with a stand-in on localhost: on, off, too slow, broken answers, going off half way (`tests/test_helper.py`).
- **Not tested with the real laptop**, and it isn't known whether it was on: the unattended session isn't allowed to run
  `tailscale`, so it couldn't look. To try it: turn the helper on, then run `lulu helper test` on the server (one made-up question).
  If it says the helper is off while it is on, write that under *Owner's instructions*.

### 2026-12-24: fill forms the way a person would (done 2026-12-24)
The owner wants Lulu to fill a form as a careful person looking at the page would, and to learn that
in the nightly practice.

1. **Only fill what a person can see.** A text box that is off the screen, transparent, clipped to nothing or
   hidden stays empty, and Lulu carries on without asking. Decide by what is drawn on the page, not by
   the box's name or wording.
2. **Don't skip real boxes.** Uploads, radio buttons and tick boxes are often an invisible control behind a
   visible button, card or label. If a person can see and use that visible part, fill it. The same goes for
   boxes that appear after scrolling, on a later step or after another answer: check again when they show.
3. **A visible box that says "leave this blank"** stays blank.
4. **Read like a person:** use the visible label, help text and section heading; answer what is asked; leave
   optional boxes blank when there is no true answer; look over the page before moving on.
5. **Teach it:** in the form gym, an empty decoy is right and a filled one is wrong. Aim for 0 filled decoys
   with no rise in "unread" or "blank" on real boxes. Add a test with both kinds, and put both numbers in
   the nightly report.

**What this does not mean:** no pretending to be a person to get past a check. No faked typing rhythm or mouse
movement, no disguising the browser. CAPTCHAs, security checks, email codes and sign-in steps a site marks
as for people only still go to the owner (`GUARD`, `PEOPLE_ONLY`), and a finished form goes out only after the
owner approves it, or by their rule for sending without asking (context.md, rule 3).

When it's done, move this to **Done** and update the "Open: hidden robot boxes" note in context.md.

**Done** 2026-12-24 by Claude on the server:
- `lulu/forms.py` reads only typed boxes a person can see: on the page, not transparent, not
  clipped to nothing. Scroll boxes still count. Uploads, radios and tick boxes hidden behind a
  visible button, card or label are still read.
- A visible box saying to leave it blank is left empty (`blank_box` in `lulu/answers.py`).
- Practice: hidden decoys now look like ordinary boxes ("Website", "Email"), plus visible "leave
  this blank" boxes and real radios and ticks hidden behind their labels.
- Results on the same 600 practice forms: decoys filled 239 → 0; real boxes unread 404 → 404 and
  left blank 59 → 59; boxes right 92.3% → 94.4%.
- Both numbers are in the nightly report. Test: `tests/test_formgym.py` (person()).
- Bot checks, CAPTCHAs, email codes and people-only steps still go to the owner.
- Merged the same evening with the laptop's version: hidden boxes are read but marked `unseen` and never filled, so a sign-in
  page's hidden "robots only" box is still noticed and that page still goes to the owner.


### 2026-12-24: hidden "robot" boxes in practice forms
The nightly form practice includes boxes real sites hide from people to catch bots (off the screen,
invisible, "leave this blank"). Today Lulu fills some of them. By the rule in context.md she never
dodges bot checks, so she is not being taught to skip them. Should she:
- (a) stop and hand the page to you when she finds such a box (safest; some applications will wait for you), or
- (b) leave boxes no person can see empty and carry on (what a person does without knowing it's there), or
- (c) leave things as they are?

Answer: **(b)**, decided by the owner on 2026-12-24. Leave boxes no person can see empty and
carry on. The work it needs is under *Owner's instructions*.
