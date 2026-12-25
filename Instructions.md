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
