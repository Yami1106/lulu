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

### 2026-12-25: sending applications without asking (to do, now)
**The owner's rule, in their words:** if the entire crew accepts, everything follows the details they gave, and it was reviewed with 98-100%
accuracy, submit without asking. Built on the laptop: `Application.review` in `lulu/apply.py` (see context.md, rule 3). On by default, with a
switch in Settings. Only made-up sites were tried. On the server:
1. `python -m tests.test_autosubmit`, `test_apply`, `test_crew` and `test_doors` pass.
2. Before trusting it, measure the second look with this machine's own model (`crew.second_look`, made-up applicant, practice sites only): out of
   at least 20 correct forms, how often does it object; and out of at least 20 with one answer put in the wrong box, how often does it notice?
   Improve its wording if it misses many. **Never loosen the gate** to make it send more: when in doubt, it asks.
3. Submit nothing real. Write the two numbers here.

### 2026-12-25: turn on the daily job links (to do, now)
New from the laptop: `lulu/leads.py` (job links) and `lulu/gcal.py` (Google Calendar); see context.md. Tested there with made-up data, and
the link list with the live sources. On the server:
1. `python -m tests.test_leads`, `test_gcal`, `test_apply`, `test_tailor` and `test_router` pass.
2. Run `lulu links` once so today's list is there (about half a minute). The morning run makes it from now on.
3. The web app was rebuilt, and Digests → Links shows the list.
4. Don't start any application, and don't connect the calendar: both are the owner's to start.
5. Write the results here: how many links and any source that failed. No company names, no personal details.

## For the Windows laptop (not the server)
<!-- Only the AI agent on the owner's Windows laptop acts on this section. The server's agents skip it. -->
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
