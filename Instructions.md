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

### 2026-12-25: use the laptop's helper for odd form questions (to do, now)
The owner said yes to this on 2026-12-25 and wants it started now, not at the next 6-hourly check. The laptop's side is ready: see the *Result* in the section below.

1. **What it does.** When the six lean one way about a box but aren't sure (`crew.huddle`), ask the laptop's
   `qwen3.5:9b` instead of the server's model **if the helper is on**. If it is off, slow or answers badly, ask the
   server's own model as today. An application must never wait, fail or be asked about because the laptop is off.
2. **How.** Plain Ollama API on port 11434 of the laptop's Tailscale address, `"think": false`, the same prompt and
   schema. Check that it's there with a timeout of about 1 second and remember the answer for a minute, so a helper that is off
   doesn't slow every box. The first question loads the model: allow about 60 seconds for that one, 10 after it.
   Allow for the helper switching off in the middle of a form.
3. **Finding it.** Look the laptop up with `tailscale status --json` and keep its name or address in `data/`,
   which stays out of git. If you can't tell which device it is, write a question below.
4. **What may be sent:** only what `huddle` sends now: the box's label, its heading and its options. Never the
   owner's answers, profile, logins, documents, writing data or anything protected. The last look over the
   finished answers (`crew.second_look`) and all writing stay on the server.
5. **Unchanged:** legal, consent, identity and work-permission boxes are never decided this way (`BANNED`), and
   nothing is submitted before the owner approves. Night practice doesn't use the helper: it must give the same
   result whether the laptop is on or off. Don't try to wake the laptop or turn the helper on, and don't use its API
   for anything but asking questions (no downloading or deleting models).
6. **Test** with a stand-in helper on localhost: on, off, too slow, a broken answer, and going off half way. If the
   real one is on, ask it one made-up question and say in *Done* whether it answered; if it's off, say it is untested.
   Show in Lulu's Settings or `lulu crew` whether the helper is on and how often it was used.

## For the Windows laptop (not the server)
<!-- Only the AI agent on the owner's Windows laptop acts on this section. The server's agents skip it. -->
(none open)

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
as for people only still go to the owner (`GUARD`, `PEOPLE_ONLY`), and nothing is submitted before the
owner approves it.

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
