# Lulu: context and server setup

Read this first when setting Lulu up on a new machine (written for the always-on Ubuntu laptop).
On any other machine (the main Windows laptop, a new one), start with *Keeping another machine in
step* right below: it says what changed, what syncs through git and what doesn't.
On the Windows laptop, then run `git pull` and do any open item in "For the Windows laptop" in
Instructions.md (CLAUDE.md, which Claude Code reads by itself, says the same).

## Instructions to server

**New instructions start Claude within about 5 minutes of being deployed** (2026-12-25, the owner's wish:
`server/claude-now.sh`, run by auto-update when it has nothing to deploy; once per version of the file, and only if
there is an open item or an answer; needs the owner logged in on the server, else the next check does it).
**Claude also checks it by itself every 6 hours** (03:45, 09:45, 15:45, 21:45, the owner's crontab, set up with
`bash server/setup_claude_check.sh`). `server/claude-check.sh` waits for auto-update to deploy the
newest commit. If Instructions.md is unchanged since the last good run, it stops there, so nothing is
sent and nothing is spent. Otherwise it runs the desktop app's Claude Code headless with the brief in
`server/claude-check.md` and a fixed list of allowed tools: no web, nothing written in data/, and
`sudo` only to restart lulu.service. The phone gets a summary. Logs are in data/claude-check/. Nightly
rest waits for a check that is running.

**Every session on the server starts by reading [Instructions.md](Instructions.md).** The owner
writes instructions and answers there from another computer and pushes them; do what they say
(within the rules in this file), and put any question for the owner there, under *Questions from
the server*, instead of waiting for them in a chat. The repository is public: decisions only in
that file, never personal details.

<!-- Owner's notes to the server: -->

## Keeping another machine in step (updated 2026-12-22)

There are two machines. The **server** (Ubuntu, ASUS Vivobook, RTX 4050, hostname
`yami-Vivobook`, repo in `~/lulu`) runs Lulu all the time and does all the local-model and
training work. The **main Windows laptop** (repo wherever it was cloned, `lulu.cmd`) is where
applications get submitted (browser logins) and where the vault was created.

**What syncs, and how**

| What | How it moves | Notes |
|---|---|---|
| Code, docs (this file) | git, branch `main` on GitHub | The server pulls `origin/main` every 5 min and deploys by itself (*Auto-update*). On the laptop: `git pull` in the Lulu folder. |
| Personal data (`data/`: profile, settings, memory, tracker, `private.yaml`) | the encrypted vault (`vault/`, in git) | `lulu vault push` locks this machine's copy, then commit + push `vault/`; `lulu vault restore --force --only <paths>` writes it on the other machine. Never by plain git. |
| Documents (`data/documents/`: transcripts, certificates, letters) | `vault/docs/*.bin`, one encrypted file each | Locked by `lulu vault push` on the laptop; the server unlocks new ones by itself at start. |
| Writing-style corpus (`data/style/corpus.jsonl`) | its own vault, `vault/style.vault.json` | Same commands. |
| Ollama models (`qwen3:4b-instruct-2507-q4_K_M`, `lulu-style`), style adapters (`data/style/models/`), the spelling cache, saved chats (`data/chats/`) | **server only**, never synced | Rebuilt on the server by itself. Don't copy them; the laptop doesn't need them. |
| Claude Code chats (`~/.claude/projects`) | each machine has its own | The server's are imported for style training automatically every night. The laptop's: see below. |

**No laptop helper (the owner's decision, 2026-12-25):** the laptop isn't kept on like the server, so Lulu uses only what the server
has. The helper that borrowed the laptop's graphics card was built, never used, and removed. Don't build it again or make anything depend on
the laptop being on.

**Using Lulu from the laptop (or any computer) without installing it:** the server's app is
private to your Tailscale devices at `https://<server>.<tailnet>.ts.net` (the same address the
phone uses; Tailscale must be on). Open it in a browser, get a 6-digit code with `lulu pair` on the server (or Settings → iPhone →
pairing code in the app on the server), and type it in. Same chat, same history, same model picker.
On the server itself the app is `http://127.0.0.1:8765/` (no pairing needed there).
**Running Lulu on the laptop itself** (old way, still works): `git pull`, `.\lulu.cmd` (chat in
the terminal) or the desktop icon. It then uses Claude, because Ollama and the style model are on
the server only (set `llm: {local: false}` in that machine's `data/private.yaml`, or install
Ollama there with the same model). Two Lulu servers don't share chats (history is per server); prefer the server's app.

**Sending the laptop's Claude Code chats for style training:** on the laptop
`.\lulu.cmd style import-claude-history` (adds them to `data/style/prompts.md`, filters as below),
then `.\lulu.cmd vault push`, commit and push `vault/`. On the server:
`lulu vault restore --force --only data/style/prompts.md`. The server's nightly import then merges
its own chats back in (it rescans `~/.claude/projects` each time), so nothing is lost.

**Job applications (2026-12-22, the owner's main goal: `apply.py`, `forms.py`, `answers.py`, `accounts.py`)**
- `forms.py` reads every field on a page (iframes, shadow DOM, custom dropdowns, uploads) and fills it, then
  checks the value stuck. `answers.py` maps a question to a fact by rule, never by guess: what no rule knows is
  drafted or asked in one card (`ui.form`), remembered in `data/memory/answers.json` and offered next time.
  Declarations are asked unless the owner gave a standing answer (`declare.py`); codes always. Add a rule there when a question is asked too often.
- `apply.run` walks the pages, creates an account or signs in, uploads the documents asked for, and stops at the
  review: **the owner approves** the screenshot and every answer, unless their rule for sending without asking is met (rule 3). CAPTCHAs, email
  codes and unknown dead ends are handed over, never bypassed. One application at a time (`apply._ONE`).
- **Job-site login:** the owner saves it in Settings → Job-site login. Encrypted in `data/job_login.bin` on that
  machine only (not in the vault, not on GitHub); used only on https job sites the owner said yes to, never on
  Google/Microsoft/LinkedIn sign-ins. A password typed in chat is hidden and not kept.
- **Resume:** applications upload `resume.for_applications()`, a copy without the protected entry. The resume
  uploaded before this did contain it. PDFs are printed through Playwright (`printing.py`): starting Chromium
  directly fits how it failed on the Ubuntu 24.04 server (its sandbox is blocked there; not confirmed from the
  server's log). `resume.ready()` makes the file at every server start and alerts the phone if it can't.
- **Live preview (`web/src/ApplyPreview.tsx`):** one card in the chat shows the page as it looks now, with the field
  just filled outlined, what Lulu is doing, and every answer with where it came from (`Application.show` →
  `ui.preview`). Answers are kept with the chat; pictures only in memory (`server.PREVIEWS`). Stop works mid-form.
- **The desktop icon and the phone show the server's app**, so an update appears there once the server has rebuilt and
  restarted. A plain `git pull` on the server does neither; the updater notices (`data/.built_version`) and finishes
  the job within 5 minutes, or at once with `sudo systemctl start lulu-update`. Open windows reload by themselves.
- **What starts an application** is decided in code (`router.application`): "apply to <link>", a bare job link, "open your
  browser", "let me do the captcha", "apply to that job", "try again". If the chat model still claims it can't open a
  browser or apply, `router.denies` swaps that for how to start (the 4B model did this on 2026-12-22).
- **Steps only a person may do** (security check, CAPTCHA, "robots only" sign-in, email code; NVIDIA's Workday,
  2026-12-22): Lulu's browser appears live in the chat (`web/src/LiveBrowser.tsx`), the owner clicks and types in it,
  presses "Done, Lulu can go on", and she continues. `lulu/takeover.py` plays the owner's clicks and keys on the page
  (`/api/browser`, frames from `/api/preview/<id>?live=`); what is typed is never stored or logged. Lulu never solves,
  disguises or dodges these herself (`GUARD`, `PEOPLE_ONLY` in `apply.py`). A CAPTCHA is asked for after the yes to submit.
- **Live view speed** (2026-12-23): `Takeover._cast` streams the page with Chromium's screencast (a frame only when the
  page changes, ~30/s, a few KB each) while someone watches, then one full-resolution screenshot once the page holds
  still (the stream is CSS-pixel size), screenshots only as a fallback; the app fetches frames as
  plain JPEG (`?live=n&raw=1`, facts in X-Frame/X-Focus/X-Url/X-Hands headers, `liveFrame` in `web/src/api.ts`) and
  sends one scroll per animation frame. App speed: `Markdown` is memoized, no backdrop blur, the star field is still
  (an endless twinkle behind blurred panels repainted the window every frame), and `.msg` uses `content-visibility`.
- **Sign-in on job sites**: Lulu signs in and creates accounts herself with the saved job-site login (`account()` in
  `apply.py`; email-then-password pages, Create Account with Verify Password, "already exists" then Sign In). The one
  exception is a form with a box marked "for robots only" (Workday): that is the owner's, once per company, and the
  browser profile keeps them signed in afterwards. Never fill around that box.
- **Workday pick lists** say what's chosen only to screen readers ("1 item selected, United States of America (+1)"):
  `forms.picked` reads that as the value. With a country-code box on the page the phone goes in as 10 digits.
- **Learning the way forward** (`lulu/ways.py`, 2026-12-23): no rule per site's wording. When the rules find no
  button, or a page keeps coming back, Lulu presses what moved this same site on before (store `site_ways`, per
  host), else her model (local, `private=True`) reads the page's buttons and picks one; whatever moves the page is
  remembered. When she hands the browser over, the label of the owner's last click (`Takeover.clicks`, labels
  only) is learned if it moved the page (not on sign-in steps). Never chosen or learned: submit, social sign-in,
  create account, back/delete, site menus. Each button is tried once per page.
- **Workday, whole walk on NVIDIA's real form** (2026-12-23): `Application.drawn()` waits until fields and buttons
  stop changing before acting (Save and Continue appears ~1 s after a click, the fields ~4 s). Fields inside
  header/nav (Workday's Settings menu) are not form fields. A dropdown labelled "Select One Required" takes its
  question from the fieldset legend. A box a saved draft already answered the same way (`answers.same_answer`:
  "Home Cellular" = Mobile, same (+1), same phone digits) is left alone. `ways.usable` never picks dropdowns,
  policy/menu links or links to another site, nothing is learned that left the site, and a page that comes back
  only because required answers are missing goes to the owner, not to the fallback.
- **Progress page and application dates** (2026-12-26, `lulu/progress.py`, `web/src/Progress.tsx`): the app's Progress view shows the nightly
  practice, each of the six (score alone, their own part of the job, by night), what they trained on, whole applications by career site and the
  writing-style training. It only reads `nights.jsonl`, `crew.json` and `retrain.log`, and passes on numbers only (never a draft, or an answer from
  a real form). Applications are sorted newest first in day groups, with what was sent today on top; the dates come from Status and Notes
  (`store.tracker_dates`), so keep writing "Submitted YYYY-MM-DD" and "was: ..." there. Test: `tests/test_progress.py`.
- **A picture is never the way on** (2026-12-26, `doors.wordless`): since fb06d66 the button learner took the calendar and pencil icons for "next", so
  every Workday and SmartRecruiters copy failed in the night's practice (0 of 13). Buttons without words now get no learned meaning, and a
  button a rule knows comes before a learned one. `tests/test_sites.py` covers it: run it after any change to `doors.py`.
- **Enter never sends** (2026-12-26, `forms._enter`; test: `tests/test_permissions.py`): in a search box whose list was slow, Lulu pressed Enter, and in a plain form
  Enter also presses Submit: a half-filled practice form was sent before the owner's yes. While she presses Enter, clicks on a submit button and `submit` events are now
  blocked. Always use `_enter`, never `press("Enter")`, in a form.
- **Three more site copies** (2026-12-26, `sitegen._paycor`, `_embedded`, `_sapdoor`; looked at on the laptop, nothing filled in): Paycor (Yes/No and Continue are
  plain boxes with `onclick`; bare "Yes"/"No" beside tick boxes; pay in three boxes: currency, amount, frequency), a careers page with Greenhouse built in (a label that
  points at no box, "I do not accept" cookies), and SuccessFactors' sign-in and new-account pages (terms behind a link: `Application.statement`). IBM has no copy: it asks
  to sign in before showing a form.
- **ADP's way in** (2026-12-26, `sitegen._adpdoor`; the owner allowed accepting its notice to look): a privacy notice over the job page, then name, email and phone, with
  buttons that are web components. The owner's standing yes covers plain notices on ADP too ("Accept on ADP too", 2026-12-26; `accounts.NOTICES`, the notice only, not
  sign-ins or accounts there). On other sites Lulu shows them the notice and asks (`Application.privacy_notice`, `forms.NOTICE_JS`; no yes = the application stops there). Only before anything is filled, and never for one that also mentions cookies, arbitration, marketing, texts, background checks or AI, and it is named under "You agree to". ADP then
  checks the email or phone with a code, and its Continue button carries an invisible reCAPTCHA: neither is in the copy, and both stay the owner's if they show up.
  A phone box holding only "+1" counts as empty.
- **Standing answers** can differ by kind of job (`answer: {internship: ..., full_time: ...}`), and an education entry's `major_also` lists, in order, the owner's
  stand-ins for a list without their subject (`answers._major`).
- **The second pass, causes fixed in general** (2026-12-26; tests: `tests/test_permissions.py`, `tests/test_surprise.py`): only words that appear *after* Submit are a
  receipt (a blank form can thank people for their interest: GrayMatter); a posting already applied to is skipped however its link ends; TomSelect dropdowns and MM/YYYY
  pairs (Waymo); a cookie notice over the page is always declined, never accepted (Evolv); an upload box that disappears because the file is attached (Stanford); slow
  server-side lists (First Solar); a menu behind "Apply" (Sephora); an emailed code is waited for 3 minutes. The model is no longer told *what* it must not mention: a small
  one repeats it. Practice forms have these too (`formgen`). `standing_answers` and `stories` in the profile hold the owner's own answers and stories
  ("For the Windows laptop" in Instructions.md).
- **First real batch, stopped by the owner, and what it taught** (2026-12-26; tests: `tests/test_surprise.py`):
  - *Wrong home.* Oracle's street box suggests addresses; she took the same street in another state. Now only a suggestion with
    the owner's ZIP, or their city and state, counts (`answers.own_street`); with none, the street stays as typed.
  - *A job she hadn't read.* Oracle shows a chat box and footer seconds before the job, and she wrote for a job she made up.
    `Application.read_posting` waits for the job itself, `names_job` checks it is the one on the list, and with no description
    she stops. The list's own title is the role. Lever and Ashby links to the bare form open the description first (`posting_url`).
  - *Open jobs taken for closed*: "until the position is filled" (`CLOSED`).
  - *An answer pressed as "Next"*: buttons that belong to a question carry `field` and are never the way on. A Submit in plain
    words beats a learned "Next". A `#` link is a button.
  - *Choices not seen*: shown late, or as a chip beside the box; lists covered by something invisible; boxes redrawn after a
    resume is read (`Application.fill` looks again once). A resume box never offers certificates.
  - *One question held up 58 jobs.* In a list a question waits 3 minutes (20 s after one went unanswered), then that job is set
    aside and done again at the end, where it waits as long as it takes (`ui.patience`, `leads.apply`). Running out of time is
    not a No from the owner. Each job's result is said as it ends.
  - *Citizenship is not where they live*: "citizen of which country" no longer gets the country of residence. "When...?" never gets
    an answer that isn't a time (`crew.misfit`).
- **Resume file name** (owner, 2026-12-26): what a company gets is called `Firstname_Company.pdf` (`tailor.file_name`), also when the usual
  resume goes (`tailor.called`). A resume the owner attached keeps its own name.
- **Learning or memorizing** (owner, 2026-12-26; `lulu/surprise.py`): each night she is scored twice with the same kinds of
  question: forms like her practice, and forms with layouts, controls and wordings her practice never uses, plus the wordings the
  local model wrote that night (trained on only from the next night). The gap is what she memorized. First measured: 92.7%
  against 79.8%. **Never train on it and never copy its wordings into a rule, `formgen.WORDS` or a lesson**: fix causes in general, and
  when a wording there has been used to fix something, retire it to formgen and write a new one. The Oracle faults above are a
  seventh career-site copy (`sitegen._oracle`), so those are practised.
- **Form gym** (2026-12-24, `lulu/formgen.py`, `lulu/formgym.py`, `lulu/fieldnet.py`): at 00:05 the server
  starts `python -m lulu gym` (50 min, done before the 01:00 style window; nightly rest waits for it).
  Thousands of brand-new forms (about 300 a second on 4 workers) with the made-up applicant from
  `tests/practice.py`, never the owner's details: many wordings, label tricks (aria-labelledby,
  placeholders, floating, split with hidden words, tables, sr-only), look-alike widgets (listbox
  buttons, react-select combos, radio cards, toggle pills, native), shadow DOM, masks, uploads behind
  buttons and drop zones, hidden decoys, essay questions, several steps, decoy buttons. Each box is
  marked against the key (right / wrong / asked / blank / robot / unread). The boxes train
  `fieldnet` (averaged perceptron, pure Python), which `answers.key_of` consults only after every
  rule fails and only above a margin calibrated on a quarter of the wordings kept back each night
  (99% right there); owner-only keys still go to the owner. Then whole forms are filled end to end
  against a local page and marked on what arrives. Phone report; `python -m lulu gym --status`.
  Widgets (2026-12-24, later): also on/off switches (role=switch), native and split month/year dates,
  selects with coded values in optgroups, tick-several lists, Workday search (type, Enter, a chip),
  slow typeaheads that load after 700 ms, buttons that only change colour, and odd Next buttons
  (icon only, div role=button, a link, disabled until required boxes are filled, sticky footer).
  A **fill drill** (`formgym.fill_drill`, up to 10 min a night) fills every box for real and checks
  `window.__grab()`; the phone report names the three hardest kinds. Found and fixed with it:
  switches and colour-only buttons weren't read, a lone "Month"/"Year" took the group's question,
  search lists didn't try MA for Massachusetts or MS for Master's, her own typing left in a search
  box was taken for a choice, "Company website" didn't match "Our careers page". All kinds 98–100%.
  **Real-site copies** (2026-12-25, `lulu/sitegen.py`, `formgym.site_walk`, `tests/test_sites.py`): six
  copies built the way today's career sites are (Workday, Greenhouse — checked against live public
  forms —, SmartRecruiters pop-ups, SuccessFactors, iCIMS, Taleo; no names or logos), with 1–4
  made-up jobs a night, one maybe current, descriptions in sentences or bullets, limits of 255–2000.
  Up to 15 min of the midnight session; the phone report gives each site's score and the hardest part.
  First run: most jobs wrong. Fixed: a date pair's own "To" group was taken for the section (dates
  lost their job); at most 3 blocks were ever added; Greenhouse's blocks, all called "Employment",
  were numbered from the box name (title-1) and counted by their company boxes; "Start date month" in
  a block went to the owner's "earliest start date" rule; a question after the Education block
  ("authorized to work?") was read as part of it and **answered with a date** — now a block never
  answers a question or a legal key (answers.LEGAL), and a heading whose section has its own boxes
  ends there; pop-up entries are filled and saved one job at a time (Applier.fill_popup);
  unlabelled month/year lists read their hover text or "(Month)" first option; "Job Function" and
  "Achievements" are the title and description; a current job's empty end date isn't asked about;
  long descriptions are cut at a sentence or whole word (forms.shorten). After: 48/48 sent, 100%.
  **Nights that finish** (2026-12-25): the first night was killed after 9 minutes: a push was deployed
  at 00:15 and restarting lulu.service kills everything it started. Now server/update.sh waits for
  the gym and the style training (up to 6 h), a session cut short starts again until 05:00 (3 tries,
  `formgym.due`), a dead session's marker no longer counts, and its output is in data/formgym/last.log.
  **Never the same forms**: a form is made from its number and no two nights share numbers
  (`first_seed`); the local model adds wordings nightly; the site copies change companies, places,
  duties and labels too (`sitegen.reword`). Against memorizing: the exam's wordings are taken out of
  the training data, kept misses included, and a crew that doesn't do as well on them isn't kept.
- **The crew talks** (2026-12-25, `lulu/crew.py`): on an unclear box each of the six says what it
  thinks, all hear it, each thinks again; both rounds are counted. They learn to listen on wordings
  their first-round learner hadn't seen. Measured on 4 exams (661 wordings): each alone +10 points
  after hearing the others, together 81.6% -> 82.9%, same precision. With few wordings talking made
  them worse, so every night's exam is sat both ways and the better one is used. What the owner
  teaches on real forms (the box's label, never the answer) joins all six's next training (`lessons`).
- **Practice stays out of the owner's memory**: `practice.applicant` gives the made-up applicant its own board,
  store, login file and notifications. (2026-12-25: whole-form practice wrote 15 made-up lessons on the real
  board; cleared.) A plain Yes/No teaches nothing about what a question asks (`crew.heard`).
- **The two ends of an application** (2026-12-25, the owner's roles; `lulu/doors.py`, `Application.account`,
  `recheck`, `go_over`, `submit`). **Spirit gets in**: sign-in, create-account, email-first and "choose how"
  pages, with the login from Settings only (never from the chat, a file or a model). The owner's
  order (2026-12-25): sign in first; make the account only when the site says there is none; when it says the
  password is wrong, push a notification and wait (`wrong_password`), because there may be an older one. That goes
  in Settings under the site's name (`accounts.save_own`, same encrypted file), then "Try again". "Invalid email or
  password" doesn't say which, so making the account settles it: "already exists" means the password was wrong.
  A refused password is remembered and not typed there again unasked; three tries at most, or sites lock accounts. Social sign-ins are never pressed; mailed codes, security questions,
  CAPTCHAs and "people only" forms go to the owner. **Lac ends it**: reads every filled box back on each
  page, puts back what the site changed, then goes over the answers with Lulu (`crew.second_look`, one box at a time, scored with `scripts/look_bench.py`; local
  model; oddities are shown on the approval card, never changed). After the owner's yes it reads the page
  once more, so what goes out is what was approved, and presses Submit, plus a plain "Submit? Yes/No"
  pop-up. A pop-up that asks to certify or agree is the owner's.
  **On a filled form a button nobody is sure of counts as Submit** (`might_send`): the owner is asked first.
  What buttons did on real sites is remembered (labels only) and joins the nightly training.
  Practice: `lulu/gategen.py` draws new portals nightly (`portal_walk`), with last buttons worded in ways
  the learner never trained on; the report counts "sent without a yes" (must stay 0). Tests: tests.test_doors.
- **After the nightly rest** the laptop is up with Lulu running before anyone logs in (checked
  2026-12-25: on at 08:40:40, Lulu at 08:40:52, login at 09:47). `bash server/setup_autologin.sh`
  (optional, owner runs it) logs the desktop in by itself and locks it; `--open`, `--off`.
  Kept on disk, capped: `data/formgym/` (fieldnet.json ~ a few MB, misses.jsonl 5,000 rows,
  wordings.json 150 per key, nights.jsonl 30). Forms live only in memory; browser and uploads in
  /dev/shm, deleted at the end. Found and fixed on day one: hidden text inside labels was read
  ("best Ignorephone"); stale button tags made clicks fail on changing pages; "Name - last",
  "Country / region", "Type of phone" misread. Hidden boxes (owner's decision, 2026-12-24): typed
  boxes no person can see are marked `unseen` and stay empty (`drawn()` in forms.py: off the page,
  transparent, clipped to nothing; scroll boxes still count), a visible "leave this blank" box stays
  empty (`blank_box`), and uploads/radios/ticks behind a visible button or label are still filled.
  Practice measured it on the same 600 forms: decoys filled 239 → 0, real boxes unread/blank
  unchanged. This is not getting past checks: CAPTCHAs, security checks, codes and people-only
  steps still go to the owner. Open: a single School/Degree box sometimes gets the bachelor's.
- **Private profile check** (2026-12-24, asked for by the owner; `lulu/profilecheck.py`): the gym's counterpart with
  the owner's real profile. Asks the common form questions through `answers.answer` (no browser, site or model) and
  lists what has no usable answer. `run_tonight` starts it before the gym, **in its own process**, so the practice
  still never sees the owner's details. Findings are fixed texts from that file: never put an answer, a school or
  company name, or an exception's message in them. Phone alert only when the list changes; kept in
  `data/profile_check.json`. By hand: `lulu check`. Test (includes the leak check): `python -m tests.test_profilecheck`.
- **Pay and start date without asking** (2026-12-24, the owner's decision; `_pay`, `_start`, `posted_pay` in
  `answers.py`): only where a form insists, and only with `job_search.pay` / `job_search.start_date_ok` in the
  profile (the figures live there, never here). Pay is kept inside the range the posting gives. Still asked: PhD/RA,
  contract, other currencies, an hourly job asking for a yearly figure, current/previous/minimum pay, yes/no
  questions. The owner sees both in the review before anything is submitted. Test: `python -m tests.test_pay`.
- **Standing answers to legal questions** (2026-12-24, the owner's decision; `lulu/declare.py`, profile
  `declarations`): the owner answered them once, so Lulu no longer stops for each one. The answers are in the
  encrypted profile only: never write them here. She answers only when every subject in the question is covered
  and it's plain which way it is asked; else the owner is asked. **She never states that no AI was used**: the
  generic "I certify..." rule used to agree to that, fixed the same day. The owner still sees every answer before
  submitting. New wordings go into `tests/test_declare.py` first, with the unclear ones in its ASK list.
- **The crew** (2026-12-24, the owner's design; `lulu/crew.py`): six specialists work a form with Lulu.
  Doomking reads, Cupsy fetches facts, Haba matches options, Spirit finds the way on, Mel writes, Lac checks.
  **One language model, not seven** (6 GB of VRAM): each specialist is a small learner on the CPU (~0.3 MB for all,
  0.1 ms a box) that sees a box through its own kind of clue; the shared model is asked only when they lean one way
  without being sure (`huddle`), and isn't told what they think. They act alone only when 5 of 6 agree above a bar set on
  wordings none has seen. They settle what a box is *asking*; the answer still comes from `answers.answer`.
  Never by vote (`BANNED`): legal, consent, identity, work permission. Trained every night in the gym
  (`formgym.learn_crew`, one process each), kept only if at least 95% right and no worse than last night's.
  Sharing: `data/crew/board.json` (private, this machine only) keeps what the owner's answers teach: what a wording
  meant, which option was right, how they word an essay. See it with `lulu crew`. Test: `python -m tests.test_crew`.
  Measured on 4 held-back groups, 287 unseen wordings: six voting act on 37% at 98.1% right; one learner 33% at 94.8%.
  Fixed on the way: hidden boxes are left empty (`unseen` in `forms.read`; the login page's "robots only" box still goes
  to the owner), toggle buttons other than Yes/No are read, "ResumeDrag and drop" no longer glued, "Finish" and a
  short last page's "Apply" are submit buttons, a box named `cf[1]` is no longer taken for the second school.
- **Unattended running** (2026-12-24): nobody needs to log in. lulu, ollama, tailscaled and the timers are
  system services that start at boot; the browser uses its own Xvfb screen. sleep/suspend targets are
  masked and the lid is ignored, so the login screen can't suspend the laptop. The RTC wake was tested
  for real (off 08:31, back on by itself 11:32). `server/update.sh` now also: restarts Lulu after two
  runs in a row without an HTTP 200 (a hang, which Restart=always doesn't catch); puts aside tracked
  edits made on the server (`git stash`) and server-only commits (branch `server-local-<date>`) and
  follows GitHub, with a phone alert, instead of stopping; and after an update waits up to 30 s for
  the page to answer before deciding to roll back. Changed `server/*.service|timer` files still need
  the owner's `bash server/setup_ubuntu.sh` (root); `server/lulu-rest.sh` changes apply by themselves.
- **Nightly rest** (2026-12-24, opt-in with `bash server/setup_rest.sh`): `lulu-rest.timer` starts
  `server/lulu-rest.sh` at 01:05 as the owner. It waits while `ml/style/retrain.py` runs, and until 05:00
  if no retrain happened yet tonight, then warns (phone push + desktop), waits 10 minutes and calls
  `sudo -n /usr/local/sbin/lulu-poweroff 10800` (root-owned copy of `server/lulu-poweroff.sh`, the only
  sudoers entry; it sets the RTC alarm with `rtcwake -m no` and powers off). It skips the night if Lulu is
  busy, if `data/.stay_on` exists, or if it's past 10:00. GNOME's idle-delay is 0 here, so session idleness
  can't tell whether someone is using the laptop; the warning is the safeguard. Waking from off needs the
  BIOS to honour RTC alarms (on AC power). `lulu-daily.timer` is Persistent, so a missed 07:30 run catches up.
- **One docked browser**: several views can be open (Show browser, a hand-over card); only the newest is drawn on
  the right, the others show "Show it on the right" (`docked`/`docks` in `LiveBrowser.tsx`).
- **Workday My Experience** (checked on NVIDIA's real page, 2026-12-23): "Search" boxes (`data-uxi-widget-type=selectinput`:
  Field of Study) are combos: type, Enter, wait for the results to replace the A-Z list (`unlike=`), and with one
  result Workday picks it on Enter. Chosen chips (`selectedItemList`) carry role=option and are never read as a list.
  Month 06 shown as "6" is the same number; "&" matches "and". Workday keeps one address for every page, so the
  "still drawing" wait is per page (url + fields) and `settle` waits out spinners.
- **The server's browser** runs as an ordinary window on a virtual screen (`lulu/display.py`, needs `Xvfb`, which
  `playwright install --with-deps chromium` in `setup_ubuntu.sh` installs; check with `which Xvfb`, else
  `sudo apt install xvfb`). Without it the browser is hidden, as before, and the live view still works.
  Not yet seen on the real server or past NVIDIA's sign-in. If a site still shows its check after the owner did it,
  it doesn't accept this browser: apply there by hand.
- She waits until a page is really drawn (`Application.arrive`), drops "concerns" that aren't (`real_concerns`), and
  uses a resume attached in the chat (`resume.attach`) unless it mentions protected work; then the clean copy, saying so.
- **The chat model never speaks for `apply_to`:** "apply to <link>", "try again" and "upload my resume" run the tool in
  code (`router.application`), and its outcome is shown word for word. The small model had claimed it "integrated"
  the resume and asked the owner to upload it.
- Practice ground: `tests/practice.py` has 12 fake career sites (Greenhouse, Lever, Ashby, Workday, iCIMS, shadow
  DOM, CAPTCHA, sign-in menu, people-only sign-in, security check, slow page) and a fictional applicant. To teach her a new kind of form, add it there first.
  Test: `python -m tests.test_apply`. No real application has been submitted yet: watch the first few.

**Chat answers what was asked; several chats at once (2026-12-22)**
- She recited the profile whatever was asked: the local model got the whole profile and every tool with each
  message, plus summaries of older chats in each new one. Now `router.needs()` picks the tools and whether the
  profile is needed; a general question gets neither (`chat._setup`, local model only; Claude still gets all).
- She handed over a certificate nobody asked for: "I need help with a file" counted as asking. A file now needs
  a request for it (`library.NOT_MINE`) that mostly matches its name (`router._names_it`).
- **New chat works while a task runs.** `server.Conversation` is one chat with its own task, questions and stop;
  `server.Session` holds the running ones and which is on screen. Leaving a chat doesn't stop it; the Recents list
  shows "Working…" or "Needs you". `ui.use_here` sends a task's questions to its own chat. `/api/state` is busy
  while any chat works, so the auto-updater waits. All local chats share one GPU, so replies may queue.
- Tested on the laptop with `llama3.2` standing in, not the server's model.

**Choosing a better local model (to do on the server)**
- `python -m tests.model_exam <tag> <tag>` scores models on Lulu's own jobs: right answers, profile leaks,
  needless tools, complete emails, speed. Candidate for 6 GB: `qwen3.5:4b` (3.3 GB) against the current
  `qwen3:4b-instruct-2507-q4_K_M`. `qwen3.5:9b` (6.6 GB) doesn't fit the GPU and would spill to the CPU.
  Switch (`llm.local.model` in `data/private.yaml`) only if it scores better. The server's RAM isn't recorded here.

**Emails keep their purpose (2026-12-22, `lulu/purpose.py`)**
- The owner asked for a mail "regarding the phd openings and mention my profile in brief" and got only a
  profile, addressed to a professor from an old email. Causes: the writer never saw the owner's facts or
  a purpose, copied an example's *content*, and nothing checked the result; "wite" also slipped past
  `compose.detect`, so the chat model rephrased the request first.
- Now, all in code: `purpose.brief()` finds the topic and whether an answer is wanted; `plan()` gives the
  writer the order (greeting, why, brief facts, the request, sign-off) and true facts from the profile,
  grades and redacted resume; `missing()` checks the finished draft last (the style clean-up can delete the
  request), with up to two retries; `patch()` adds a still-missing sentence itself. Old emails are shown
  with names masked. Follow-up rewrites may not drop the question. Made-up numbers and names are flagged.
- Tested on the laptop with `llama3.2` standing in, not with `lulu-style`: after deploying, try the
  request above once on the server. Test: `python -m tests.test_purpose`.

**DONE: details for job applications (asked by the server 2026-12-22, filled in on the laptop the same day)**
- **Nothing to run on the server.** At its next start `vault.catch_up()` takes the laptop's `data/profile.yaml`
  from the vault (`vault.take_profile`; before this change only the academic files were taken). It does so once
  per version, so later edits on the server stay; values only the server has are kept, and the profile it
  replaced is saved as `data/profile.before_vault.yaml`. Check: the log says `vault: updated the profile`.
- **In the profile now:** `experience` (3 jobs, dates from the resume), `education` starts, `skills`, the full
  LinkedIn address, and under `personal`/`eeo`/`job_search`: languages, pronouns, phone type and code, the
  owner's own voluntary answers, internship and full-time start, graduation date, `heard_about`.
- **`answers.py` uses them:** new rules for spoken languages and skills. A start date is offered by the kind of
  job (`_availability`: internship or full-time) and the owner still confirms it each time.
- **A year without a month** (the B.Tech start: no document gives the month) answers "Year" boxes only;
  `as_date` never makes up a month, she asks.
- **Date of birth** is given only where a form requires it. **Relatives at the company:** the owner's standing answer is
  `personal.relatives_at_employer`, used for plain questions only (friends, relationships, "I confirm..." are asked).
- **Still empty:** the B.Tech start month (TOEFL/IELTS: the owner says not needed). Legal declarations: see *Standing answers* above.
- **Protected keywords travel too** (`vault.take_keywords`): the filter missed one spelling. The server adds the
  laptop's new keywords to its own `private.yaml` (nothing else there changes), uses them at once, and
  drops matching pieces from its writing data. Check: `vault: 1 new protected keyword(s)`.
- Test: `python -m tests.test_profile_sync`.

**Writing data from the laptop: mail and documents (2026-12-22, answers the server's request)**
- **Nothing to run on the server.** At start, `vault.catch_up()` takes the laptop's mail and documents out
  of the corpus in the vault (`style.merge_from_laptop`): they replace the server's copies of the same two
  sources (`mail-pst`, `downloads`); its own chats stay. Everything is filtered again on the way in and
  the profile is rebuilt. Changed writing also makes the nightly retrain due. Don't restore
  `corpus.jsonl` by hand. Check: the log says `style data: N emails and document passages merged`.
- **Labels:** `mine` = the owner's voice. `human` = other people's writing, kept as general human tone at
  the owner's request and trained under its own instruction (`HUMAN_ASK`), never as the owner's voice.
  `reference` = vocabulary only.
- **Fixed in the older data (don't use old copies):** quoted replies were left inside most of the owner's
  emails (Outlook puts blank lines in its From/Sent/To block); third-party papers and manuals, letters
  from institutions and teammates' reports were labelled `mine`; and over 1,000 near-duplicate passages
  (drafts of the same report) are gone. Own reports over 60 pages are now read.
- **Training mix** (`ml/style/prepare.py`): the owner's emails are repeated up to 6x with varied requests,
  get their neutral rewrites first, and validation is split by piece so nothing leaks into it.
- **Emails are still few (76).** The mailbox holds no more and the owner's Gmail has nothing useful, so
  don't ask for those again. What would help: emails the owner writes or corrects in Lulu.
- Rules: mail moves only inside the encrypted vault, never as plain files; never train on Claude's replies.

**What changed on 2026-12-22: academic records and documents**
- **Studies** (`lulu/academics.py`, chat tool `academic_records`, CLI `lulu academics [section] ["query"]`):
  every undergraduate subject and grade, SGPA/CGPA, school marks, certificates and recommendation
  letters, from `data/memory/academics.json`. The numbers were checked against the printed averages;
  Lulu looks them up and never computes a GPA. Masters grades still come from `grades.json`.
- **Documents** (`lulu/library.py`, chat tool `send_document`, CLI `lulu document ["which"]`): Lulu gives
  the actual PDF (transcripts, degree, certificates, letters) as a card in the chat: *Open* / save on
  a computer, the share sheet on a phone. **Owner's rule: only when they explicitly ask for the
  document.** `library.asked_for()` enforces it in code, whatever the model decides; the model sees
  file names, never contents. Served by `GET /api/documents/<id>` to paired devices only.
  Files are in `data/documents/`; in git each is its own encrypted `vault/docs/<random>.bin` (key inside
  the main vault). Add one on the laptop with `library.add(path, title, kind)`, then `lulu vault push`.
- **Never in Lulu's data** (owner's rule, `lulu/private_docs.py`): passport, visa, I-20/I-94/CPT,
  national IDs, bank/loan/finance and medical papers. `style._save_corpus` filters every save, so no
  importer can bring them back; 117 such pieces were removed from the corpus. Extra titles:
  `style.skip_titles` in `private.yaml`. `lulu style purge-private` runs it by hand.
- **The server catches up by itself**: `vault.catch_up()` runs at every start of `lulu.service` (so after
  each auto-update). It takes a newer `academics.json` / `documents.json` from the vault, unlocks missing
  documents, and purges private papers from the server's own corpus and rewrite cache. It never touches
  `private.yaml`, `profile.yaml` or anything the server added. **No corpus restore is needed; don't
  `--force` it.** Check on the server: `lulu document` lists 44, `lulu academics` prints the summary,
  and Lulu's log shows the `vault:` lines.
- **Checked on the server (2026-12-22):** catch-up ran (44 documents, academics summary). Both tools
  work on the local model: semester 5 subjects listed, provisional certificate handed over as a PDF
  card. Fix `61bb696`: the small model looked up "12th grade" under *undergraduate* and said the marks
  didn't exist; a query that names school (10th/12th) or masters now wins over the picked section.
  The style model gets retrained after the purge in tonight's run: any new message makes it due, and a
  one-off `lulu-force-retrain` user timer at 01:45 forces it if the nightly run hasn't started.

**What changed on 2026-12-21** (newest first; `git log` has the details):
- Applications, from the owner's NVIDIA try (2026-12-22):
  - **Browser like the desktop app** (`web/src/LiveBrowser.tsx`): on a wide screen Lulu's browser docks on
    the right with back/forward/reload and an address bar (padlock, host, path; `takeover.py` now sends
    `url`), and the chat makes room (`html.browser-docked` in `index.css`); on a phone it opens full screen.
    "In chat" / "Beside chat" switch it; a small card in the chat says where it is.
  - **Messages while she works** (`lulu/aside.py`, `Conversation.side` in `server.py`): the message box no
    longer locks. A question while she waits on question cards is answered from those cards (local model,
    no tools); anything else is queued and runs when the task ends. Asides join the history afterwards.
  - **Clearer questions**: each card shows where it sits (`Applier.where`): section, the job/school in that
    block, start or end date, the site's help text. Bare Month/Year boxes now know if they're the start or
    end (`range` in `forms.read`: Workday `formField-startDate/endDate`, a From/To label, or order in the
    block), so work-experience dates come from the resume instead of being asked.
  - **Login in the chat**: an email and password in one message are saved as the job-site login
    (`accounts.save`, encrypted); the password is still blanked before the chat, its history or a model
    sees it. Answers typed in the cards were already remembered (`answers.remember`).
  Test: `tests.test_aside`.
  - **Show browser, any time** (2026-12-22): every application keeps one `Takeover` open for the
    whole run (`Application.live`), so the card has a Show/Hide browser button, and question and
    submit cards have one too. Each question has "Show on page" (`{"t":"show"}` scrolls to and
    outlines its field). **The owner's clicks come first**
    (their rule, 2026-12-26): looking, scrolling and Show on page leave her working; a click, a tap or a
    key takes the browser from her (`Takeover.grab`, `Application.step_aside`). She waits until "Let Lulu
    go on", or 20 s without a tap, then reads the page afresh (`YourHands`), keeps what they changed and
    never puts her own answer back. A box changed by hand means the review always asks, and a change after
    the yes to Submit asks again. Clicks are played while a model thinks too (`Application.thinking`).
    On a phone: one finger moves the page, two zoom, a tap clicks, hold and drag drags; pictures are sent
    phone-sized (`want`). Pictures are taken only while the app is looking. Test: `tests.test_takeover`.
  - **The globe, always there** (`lulu/freebrowser.py`, `/api/browser/open|close`): a globe in the
    chat header, the phone header and a Browser row in the menu, on every screen. While an application
    runs it shows that application live, so you can watch her go page to page. Otherwise it opens her
    browser for the owner: same profile as applications, so signing in to a site there (Workday)
    carries over to her next application. It has an address bar that takes an address or a search
    (`{"t":"goto"}`, free browser only). It closes when an application starts (the profile can only
    be open once), when closed, or after 20 idle minutes.
  - **Carrying on after a sign-in**: "I've logged in" / "done" / "go on" in the chat releases her
    browser step (`aside.done_saying`), and a sign-in hand-over ends by itself once the sign-in page
    has gone (`ask` ends when `tick()` returns True). Side answers talk only about what's on screen.
  - **Workday dates** (2026-12-22): `forms.blocks` marks each field with the job or school whose Job
    Title / School box sits above it, so "From"/"To" Month and Year boxes get that entry's dates even
    when the section heading doesn't say "Work Experience 2". Workday education years use
    `firstYearAttended`/`lastYearAttended`. Job locations no longer end up at the start of descriptions.
  - **Lulu's hand in the live view** (`forms.point`, `Application.aim`): while the owner watches,
    a drawn cursor glides to each box she fills or button she presses, the box gets a pink outline,
    a tag says what she's doing ("Filling: Company", "Clicking Save and Continue"), and a ring shows
    each click. The view updates while the next page loads. It is drawn in her own browser only
    (pointer-events none, its words in CSS so page text and form reading ignore it), and costs
    nothing when nobody is watching.
  - **Resizable docked browser**: drag its left edge (or arrow keys on it; double-click resets). The
    width is remembered per device. The chat keeps its room while any browser view is docked (`docked`
    in `LiveBrowser.tsx`), so closing one view no longer lets another cover the chat.
- Old chats after an update (2026-12-22): each saved chat records the code version (`chats.version()`,
  the git commit). Reopened under a newer version, Lulu's next message in it starts with `UPDATED_NOTE`
  (`lulu/chat.py`), once: she was updated, use her tools now, don't copy her earlier replies there (the
  small model kept repeating "I can't give you the transcript"). The routed requests (`compose.py`,
  `router.py`) never depended on the history, so they work in old chats as in new ones.
- Tools picked in code for what the small local chat model kept getting wrong (2026-12-22):
  `lulu/compose.py` sends every email/document write, rewrite or follow-up ("again", "over 50
  words", "slightly more professional") to the writer, and the writer's text is shown exactly as it
  came out in a copyable block with the check line under it. The chat model no longer retypes it;
  it had been putting em dashes back. `lulu/router.py` hands over a document when the owner asks for
  the file ("give me my undergraduate transcript" -> send_document, reply written in code), and runs
  academic_records before the model answers any grades/GPA/subjects/school/certificate question.
  The style lint also flags stock email lines ("Looking forward to hearing from you", "It's been a
  while since we last connected"; `STOCK_PHRASES` in `style.py`) unless the owner's own text had
  them. Word counts asked for ("over 50 words") are checked and retried once; a longer version that
  adds numbers, times or names the owner didn't give is thrown away and the owner is told.
  Tests: `tests.test_compose`, `tests.test_router`.
- Spelling + grammar checks on every email and document Lulu writes (2026-12-22, `lulu/grammar.py`):
  aspell and LanguageTool must agree on a spelling fix, then LanguageTool's grammar rules fix clear
  mistakes only (one possible fix, never style or tone). No AI anywhere in either check: the old
  local-Qwen spelling confirmation is gone. New dependency `language_tool_python` (Java needed);
  on another machine run `pip install -r requirements.txt`, and LanguageTool (~250 MB) downloads
  itself on first use. Details under *Spelling and grammar* below.
- Memory page, *Academics* tab (was *Grades*): Masters grades, then the undergraduate record from
  `data/memory/academics.json` (CGPA, credits, classification, each semester folded with its SGPA;
  tap to see the subjects), school marks and certificates. Served by `/api/memory` as `academics`
  (`_academics_view()` in `server.py`: no register number; certificates matching protected keywords
  are left out). Chat answers came from this file before; only the page was missing it.
- One layout for phone and desktop (2026-12-22): the menu (`Sidebar` in `web/src/App.tsx`: New
  chat, Search, the views, *Recents*, status, Settings) is the fixed sidebar from 768px up and a
  slide-out drawer on phones (☰ button top left, or swipe in from the left edge; tap outside or swipe
  left to close; a pink dot on ☰ means approvals are waiting). The phone's bottom tab bar and the
  History dropdown are gone; the phone top bar is ☰, the page name, and a new-chat button. The
  message box is two rows everywhere: the text on top, then attach · context bar · model · send.
  On a phone, Return adds a new line (send with the button); on a computer Enter sends. Service
  worker cache `lulu-shell-v4`.
- `067f4ae` App sidebar works like a chat app: **New chat** on top, the views, then
  **Recents**, the saved chats grouped by day (Today, Yesterday, …), newest first, the open one
  highlighted, delete on hover (on phones it's in the slide-out menu, see above). A **context bar** next to the model picker shows how full the chat's context window
  is (pink, yellow past 60%, red past 85%; hover or tap for "used/limit" tokens). The server sends it
  with every `/api/events` reply (`Lulu.context()` in `chat.py`): the tokens the model last reported
  (input + cached + output) plus ~4 characters a token for anything since; limit = `num_ctx` on the
  local model (16k), 1M on Claude. Right after reopening a chat it is an estimate until the next reply.
- `9d695f2`, `15d5639`, `0f9ee65` New look, chosen by the owner: a **deep violet nebula** background
  (`#130b26`, not navy and not Claude-like charcoal) with a pure-CSS twinkling **star field** and faint
  pink/teal glow (`web/src/index.css`, no WebGL), bright starlight text, pink only for actions. Font
  **Atkinson Hyperlegible Next**; all text sizes raised (replies 17px). New replies are **typed out**
  word by word (`web/src/Typewriter.tsx`; at most ~4 s, tap to finish; history and reopened chats show
  at once). The service worker cache is `lulu-shell-v3`; a phone may need Lulu closed and reopened
  once to pick up a new look.
- `499d463` Chat: LaTeX (KaTeX; `$$…$$` in chat text, ordinary LaTeX inside ```latex blocks), copy
  buttons on replies and code blocks, document/image upload (paperclip or drag-drop; `lulu/uploads.py`,
  20 MB a file, PDF/Word/PowerPoint/text/images).
- **New focus** (issues #3-#8; a fifth job, the owner's studies, was added 2026-12-22): Lulu does four jobs: rewrite/draft in the owner's voice, Outlook
  calendar, document summaries, job search + applications; plus context across chats. Chat now
  offers only those tools (8, was 13) and a 168-word system prompt (was ~350); grades, resume,
  research and phone export stay in the code and CLI (`lulu grades`, `lulu resume`, ...).
- Images (issue #9): attached images are read by a local vision model, `qwen3-vl:4b-instruct`
  (installed 2026-12-22; `qwen3-vl:4b`, the thinking variant, is also installed but takes minutes).
  No setting needed: Lulu uses any Ollama model that reports the vision capability, preferring
  Qwen3-VL non-thinking variants (`llm.local.vision_model` in `private.yaml` overrides; "" turns it
  off). The owner's message goes with the image, so the description covers what was asked; the
  chat model then acts on it (a calendar screenshot → `add_calendar_events`, etc.). ~20-40 s per
  image; the vision model unloads right after so the chat model gets the GPU back.
- Mail in the style corpus: restored on the server from the vault on 2026-12-22 (103 sent =
  `mail-pst/mine`, 469 inbox = `mail-pst/reference`, all 572 `local_only`).
- Jobs (issue #8): the radar now reads company job boards directly (`lulu/boards.py`: public
  Greenhouse/Lever/Ashby JSON, 24 robotics/autonomy/perception companies by default; add more in
  `profile.yaml` as `job_search.boards: [greenhouse:<name>, lever:<name>, ashby:<name>]`), so it
  works on the local model (which can't web-search; with Claude it also searches the web).
  Senior roles are skipped; the model scores fit; code adds the flags it misses (PhD-only
  internships, citizenship/clearance, export control) and caps those scores.
  `apply_to` runs headless on the server: see "Job applications" at the top.
- **Google Calendar** (`lulu/gcal.py`, 2026-12-25; replaces Outlook as the calendar): chat can add (with a clash warning), list,
  change and delete events; each change is approved first. It goes in through a Google service account the owner shares **one
  calendar** with, so it can never reach Gmail. The owner connects it in Settings → Google Calendar (steps are shown there). The key
  is encrypted in `data/google_calendar.bin` on that machine only; never print it, commit it or write the calendar's address in public
  files. Protected events reach the model only as "Busy (private)". Nobody is emailed (`sendUpdates=none`).
- **Job links** (`lulu/leads.py`, 2026-12-25): every morning (`lulu daily`) and on request, up to 60 open jobs that fit the owner, from
  the public SimplifyJobs lists on GitHub and the company boards in `lulu/boards.py`. Robotics/vision, AI and computer science each get a share of the places (`leads.SHARE`; the owner: all of them are good). Plain rules, no model. Shown in Digests → Links;
  "apply to links 1-10" applies one by one: one yes covers preparing the named jobs; each finished form is then sent by rule 3. Jobs that would reject the owner anyway are skipped. **Never LinkedIn or Indeed**: their terms forbid
  programs, and the owner could lose the account.
- Outlook calendar (**not connected, and not to be**, unless the university's IT says yes; issue #7, `lulu/outlook.py`, Microsoft Graph): chat can add (with a clash
  warning), list, change and delete Outlook events; each change is shown for approval first.
  **Owner step, once:** register a free app at entra.microsoft.com (App registrations → New;
  personal + work/school accounts; Authentication → allow public client flows; API permissions →
  Microsoft Graph delegated `Calendars.ReadWrite` + `offline_access`), put its client ID in
  `data/private.yaml` as `outlook: {client_id: …, tenant: common}`, then run
  `lulu outlook connect` on the server and sign in on Microsoft's page with the code shown.
  Tokens stay in `data/outlook_token.json` (owner-only, server only; `lulu outlook disconnect`).
  A university account may need IT to allow the app. Until connected, adding gives pre-filled
  Outlook/Google links in the chat (the server has no screen to open tabs on).
- Context across chats (issue #6): when the owner leaves a chat, the local model writes a short
  summary into its `data/chats/<id>.json`; a new chat automatically gets the 1-2 most related
  earlier chats (word overlap on titles, summaries, first messages), and `recall_past_chats`
  searches on request. A long local chat folds its oldest turns into a summary once the history
  passes ~36k characters (cuts only before a typed message, so tool calls stay paired). Claude
  keeps the full history.
- Long attachments on the local model (issue #5, `lulu/summarize.py`): a document over ~30k
  characters is read in ~10k-character parts; notes per part (facts, numbers, names, dates) go to
  the model in place of the full text, condensed again if still too long. Progress shows as a
  "Reading …" step. Short files go in whole; on Claude nothing changes. ~1.5 min per 40k chars.
- `rewrite_in_my_style` / `lulu style rewrite "…"` (issue #4): same facts, the owner's voice.
  The first `lulu-style` invented names and dates when rewriting, so until a model trained on
  **rewrite pairs** passes a fact check, plain Qwen rewrites (guided by the owner's examples).
  `prepare.py` now builds rewrite pairs (plain Qwen's neutral version → the owner's original,
  up to 600 new per night, cached in `data/style/train/neutral_cache.json`); `retrain.py` checks
  the new model keeps facts and sets `rewrite_pairs` in `retrain_state.json`.
- Chat history (issue #2): every chat is saved to `data/chats/<id>.json` on the server
  (`lulu/chats.py`; server only, git-ignored, not in the vault). After a restart the last chat
  reopens; the app lists, reopens, continues and deletes chats (*Recents* in the sidebar; on a phone,
  in the slide-out menu). Saved after each message and each turn; big attachments are kept as a note.
- Desktop browser no longer drops to the iPhone pairing screen after a restart (issue #1): the
  desktop token is kept across restarts (`data/.runtime_token`), a stale page reloads itself once,
  and the pairing screen shows the "Add to Home Screen" steps only on iPhone/iPad.
- Style model retrains **every night** on whatever chats exist (was: 40 new messages and a week).
- `b2c5243` Style training also takes the owner's Claude Code chats on the server, and spell-fixes
  the **training copy** of every prompt (spelling only; the originals in `prompts.md` and
  `lulu_prompts.jsonl` are never changed). Owner's rule.
- `2c62d3c` Every style draft is spell-checked before it's returned (`lulu/spelling.py`; keeps
  "i", "dont", lowercase, British spellings, names, technical terms).
- `9f4aaca`, `69a70e1` `lulu-style` (Qwen3-4B + the owner's style adapter, Q8_0) is served by
  Ollama and used for the `writing` task; it retrains itself at night (`lulu style retrain`).
  Retrained with the chat-template fix at 18:45; drafts no longer start with empty `<think>` tags.
- `04d9c8e`, `f02706b` Model picker in the chat box (local first, Claude Opus, *More models*);
  local model is the default; `update.sh` builds the web app with nvm's Node 22.
- `2e6d35b` Local models: backend layer (`llm.py`, `ollama.py`, `models.py`), privacy route
  (protected work and the style corpus go only to the local model).
- Earlier the same day: Tailscale Funnel phone access + server hardening, Lulu's own Web Push
  notifications (ntfy dropped), crash alerts, document upload in chat, writing-style learning
  (corpus, profile, drafting, training scripts), server auto-update, ESP32 presence-sensing spec.

**Current settings on the server** (`data/settings.yaml`, not in git): every task on the local
model, `writing` on `local:lulu-style`, the job radar (`jobs`) on the local model too, so it finds
nothing new until `lulu model jobs opus` (local models can't search the web yet).

**For an agent working on another machine:** make changes there, commit (with the
`Co-Authored-By:` line and the `Cups_Y1106` footer in new files), push to `main`; the server
deploys within 5 minutes and rolls back by itself if the checks fail. Don't edit `~/lulu` on the
server without committing. Update this file's *Keeping another machine in step* section with
anything the next machine must know. Never commit `data/`; protected keywords never go in code
or docs.

## What Lulu is

A personal career and research agent:

- finds jobs and PhD openings and ranks them for you
- prepares applications and submits after you approve, or by your rule when everything checks out (rule 3)
- keeps your resume current from GitHub and grades
- tracks your grades exactly from transcript PDFs
- sends a daily research digest (newest arXiv papers + project ideas)
- adds calendar events you describe

It runs on a local open-source model (Ollama, Qwen3-4B) by default, with Claude one click away in
the chat box's model picker; see *Local models* below. The interface is one React app used on desktop and phone.

## Privacy model (important)

| What | Where it lives |
|---|---|
| Code | This public repo (all rights reserved, see `LICENSE`). Contains **no personal details**. |
| Personal data: profile, private settings, grades, memory, resume, tracker, API key | `vault/lulu.vault.json`, encrypted with AES-256-GCM. The key comes from **your passphrase** (PBKDF2, 600k rounds). Safe to keep in a public repo **only if the passphrase is strong**. |
| Documents (transcripts, certificates, letters) | `vault/docs/*.bin`, AES-256-GCM, random names; the key is inside `lulu.vault.json`, so the same passphrase protects them. |
| Unlocked copy on a machine | `data/` (git-ignored, never committed) |
| Protected/confidential work | Keywords in `data/private.yaml` (inside the vault). Lulu asks twice before reading anything that matches, and never puts it in applications. |

**Never commit `data/`, `export/`, or any plain-text personal file.** If unsure, run `git status` before pushing.

## After applying: tailored resumes and replies (2026-12-25)

**A resume per job (`lulu/tailor.py`, word list in `lulu/skillwords.py`).** The owner wants to get past automatic filters. Every
application Lulu prepares makes one (about 2 s, no model needed): the posting's skills are weighed (title > required > preferred), those that are
true go first and in the posting's spelling, the most relevant projects go on top, a two-line summary names the role, and it stays on one page.
- **Only true things.** Sources: the resume, `skills` and `skills_more` (the long list: matched and ticked, never typed out) in the profile, courses passed, and what the owner confirmed ("I know Nav2" in the
  chat, `lulu skills`). `_honest()` stops any other skill or number. Skills asked for but not known are reported, never added.
  Bullets are never reworded. No hidden text or keyword stuffing: don't add it, recruiters see it and it is dishonest.
- In `skillwords.py` words on one line must mean the same thing. Different tools (GTSAM, Ceres) get a line each.
- Protected work is removed first, as for the usual resume. A resume the owner attached in the chat is sent as it is.
- `knockouts()`: no visa sponsorship, 3+ years, PhD only. Said before the form is opened: no resume gets past those.
- `check()` reads the PDF back as hiring systems do. If anything fails, the usual resume goes and the owner is told.
- The coverage score leaves out the job title quoted in the summary (fixed 2026-12-25: it counted as a skill). Tried on the server with 4 real postings.
- Shown in the final approval, and as a card in the chat. Files: `data/resume/tailored/`. Scores: `data/memory/tailored.json`.
- By hand: `lulu tailor <link|file>`, or "make my resume for <link>".

**Replies (`lulu/replies.py`).** Every 15 minutes on the server once Outlook is connected (`lulu outlook connect`, owner only).
- First only sender, recipients, date and subject. Protected work is dropped there and its people blocked (hashes in `data/replies.json`).
  Only mail matching a company in the tracker is opened. Fixed rules say what it is; if they can't, this machine's model (never Claude).
- Changes the tracker's Status (`Rejected`, `Interview`, `Online test`, `Needs you`, `Offer` + date) and keeps the old one in Notes. The phone buzzes only
  when the owner has to act. If it can't tell which role, or it looks like a scam, the tracker isn't touched.
- Never kept or logged: the mail's text or sender. Never: answering, opening links, adding calendar events.
- Without Outlook the owner says it: "Acme rejected me". `lulu replies` or "how are my applications going" shows the numbers, with how many
  rejections came within two days and whether tailored resumes do better.

## Layout

```
lulu/            Python agent + server
  server.py      app server (127.0.0.1:8765). Desktop token, phone pairing, event stream
  chat.py        chat tool loop, Claude or the local model (approvals pause it)
  llm.py         every model call: backend interface, Anthropic + local, privacy route
  models.py      backend + model per task (settings.yaml, private.yaml `llm:`)
  ollama.py      local backend (Ollama native API, Claude-only content -> text)
  chats.py       saved conversations (data/chats/): list, open, continue, delete
  style.py       writing style: corpus import, profile, drafting in the owner's voice, prompt log
  purpose.py     what an email is for: plan, check and repair of drafts
  spelling.py    spelling-only fixes for drafts and for the training copy of prompts
  summarize.py   long attachments on the local model: read in parts, answer from notes
  outlook.py     Outlook calendar via Microsoft Graph (device-code sign-in, tokens on the server)
  boards.py      company job boards (Greenhouse, Lever, Ashby public APIs) for the job radar
  style_retrain.py  nightly check (01:00-05:00) that starts ml/style/retrain.py when due
  vault.py       encrypted vault, inbox, phone notifications (push.py)
  push.py        Lulu's own phone notifications (Web Push, encrypted per phone; keys in the vault)
  persona.py     reads data/private.yaml (owner details; nothing personal in code)
  confidential.py   protected-work rules
  private_docs.py   keeps identity, immigration, finance and medical papers out of the data
  academics.py   undergraduate/school grades, certificates, letters (academic_records tool)
  library.py     documents given on request (send_document tool), locked in vault/docs/
  apply.py forms.py answers.py accounts.py   job applications (pages, fields, answers, job-site login)
  tailor.py skillwords.py   a resume for one job, true facts only
  replies.py     answers to applications, from the inbox (read-only)
  printing.py    HTML to PDF (resume, cover letter) through Playwright
  jobs.py research.py resume.py grades.py calendar_tool.py github_sync.py
web/             React + Tailwind app (Vite). `npm run build` -> lulu/webdist/
  src/App.tsx    shell: Sidebar (desktop sidebar = phone drawer), phone top bar, panels
  src/Chat.tsx   chat stream, approvals, composer (attach, model picker, context bar)
  src/History.tsx  saved chats: the Recents list (useChats, RecentChats)
  src/Typewriter.tsx  types out new replies; src/index.css  palette, fonts, star field
  src/rb/        React Bits components (their own license)
ml/style/        style-model training on the server: prepare, train_sft, train_dpo, export_gguf,
                 to_gguf (our Q8_0 GGUF writer), retrain (the whole nightly pipeline), compare
tests/           python -m tests.<name>: test_llm_backends, test_chats, test_style,
                 test_style_retrain, test_spelling, test_grammar, test_compose, test_router, test_aside, test_profile_sync, test_summarize, test_outlook, test_jobs,
                 test_vault, test_academics, test_library, test_mail_import, test_purpose, test_apply, test_tailor, test_replies;
                 practice.py (fake career sites), model_exam (compare local models)
server/          Ubuntu setup script + systemd units (setup_ubuntu.sh, setup_ollama.sh, update.sh)
scripts/         Windows helpers (shortcuts, Tailscale phone link)
vault/           encrypted vault (appears after `lulu vault init` on the main laptop)
```

## Before you start (on the main Windows laptop, once)

The server gets your data from the vault, so the vault has to exist and be pushed first:

1. In the Lulu folder: `.\lulu.cmd vault init`. Choose a passphrase (at least 10 characters; mixing letters, numbers and symbols makes it much harder to guess,
   or use 3–4 random words) and save it in a password manager. It can't be recovered.
2. `.\lulu.cmd vault push`, then commit and push `vault/` to GitHub.

## Server setup (Ubuntu)

Requirements: Ubuntu 22.04 or 24.04, internet, your sudo password, your vault passphrase,
and the Tailscale account you already use on the phone and laptop.

```bash
sudo apt-get update && sudo apt-get install -y git
git clone https://github.com/Yami1106/lulu.git ~/lulu
cd ~/lulu
bash server/setup_ubuntu.sh
```

What the script does (each step is safe to rerun):

1. System packages + automatic security updates
2. NVIDIA driver (for local AI models later). **Reboot once** afterwards.
3. Keeps the laptop awake with the lid closed (never sleeps)
4. Tailscale. Sign in with the **same account** as your phone and laptop.
5. Firewall: blocks everything except your Tailscale devices
6. Python environment, Lulu's packages, Playwright Chromium, and a `lulu` command
7. Node.js 22 + builds the app (an nvm Node 22 counts; auto-update then uses it, see below)
8. Asks for your **vault passphrase**. Stores it in `/etc/lulu/vault_passphrase` (root-only,
   handed privately to Lulu's service), then restores your data into `data/`.
9. Installs and starts `lulu.service` (always on, restarts itself) and `lulu-daily.timer`
   (7:30 every morning), and shares Lulu over HTTPS with your Tailscale devices only.

Then:

```bash
sudo reboot          # only if the script said so (NVIDIA driver / lid setting)
lulu pair            # prints a QR code + 6-digit code; scan with your phone
```

On the phone: scan, then **Share → Add to Home Screen**, open Lulu from the Home Screen and
enter the code. Your main laptop can use the same address in a browser and pair the same way.

### BIOS (manual, recommended)

- **Power on when AC power is restored** (often "AC Recovery" or "Restore on AC Power Loss"),
  so Lulu comes back after a power cut.
- If your laptop supports a **battery charge limit** (60–80%), turn it on; a laptop that's
  always plugged in lasts longer that way.

### Full-disk encryption

If Ubuntu was installed without disk encryption, the unlocked `data/` folder and the passphrase
file are readable by anyone who takes the disk out. Reinstalling with encryption (LUKS) fixes
that, but then the machine needs the disk passphrase at every boot unless TPM unlock is set up.

## Server status (2026-12-21)

The always-on server (Ubuntu 24.04, ASUS Vivobook, RTX 4050 Laptop GPU, NVIDIA driver 620) is set up:
`setup_ubuntu.sh` ran end to end, the vault unlocked into `data/`, `lulu.service` is running,
`lulu-daily.timer` is enabled, and the iPhone is paired.

- **Private only (owner's decision, 2026-12-21):** `tailscale serve` shares
  `https://<server>.<tailnet>.ts.net` with the owner's Tailscale devices; nothing is on the public
  internet. Funnel was tried the same day and switched off: **don't turn it back on** unless the owner
  asks. `server/update.sh` enforces this every 5 minutes (turns Funnel off and alerts the phone),
  unless `data/private.yaml` has `access: public`. Phones need the Tailscale app on, ideally with
  VPN On Demand. Lulu's own login stays as a second layer: paired device keys, 6-digit pairing code
  (10 min, 5 tries, 10 attempts/min overall), body-size limits, timeouts, a connection cap; the
  desktop token is never given to proxied requests. Never open router ports.
- Wi-Fi is saved system-wide, so the server reconnects after a reboot without a login.
- **Open items for the owner:**
  - Disable key expiry for the server in the Tailscale admin console (otherwise it drops off the tailnet when the key expires).
  - Turn on VPN On Demand in the iPhone Tailscale app.
  - BIOS "power on when AC is restored": not found in this laptop's BIOS; skipped. After a power cut
    longer than the battery lasts, someone has to press the power button.
- Web build needs TypeScript 7 typings: WebCrypto inputs must be `Uint8Array<ArrayBuffer>` (see `web/src/vault.ts`).
- Web build needs Node 20+. The system Node is Ubuntu's 18; Node 22 comes from nvm
  (`~/.nvm/versions/node/`). `update.sh` switches to nvm's Node when the system one is too old.
- Ollama (`ollama.service`, 127.0.0.1:11434) runs the local model `qwen3:4b-instruct-2507-q4_K_M`
  and the owner's style model `lulu-style`; see *Local models* and *Writing style*.
- aspell with US and British dictionaries is installed (used by `lulu/spelling.py`).
- The ML venv is `~/lulu/ml/.venv` (Unsloth, TRL, peft); the 16-bit base
  `Qwen/Qwen3-4B-Instruct-2507` and Unsloth's 4-bit copy are in the Hugging Face cache.

## Everyday commands (on the server)

| Command | What it does |
|---|---|
| `lulu pair` | Pair a new phone or computer |
| `journalctl -u lulu -f` | Live logs |
| `sudo systemctl restart lulu` | Restart Lulu |
| `systemctl list-timers lulu-daily.timer` | When the next daily run is |
| `journalctl -u lulu-update -n 30` | What auto-update did recently |
| `systemctl list-timers lulu-update.timer` | When it next checks GitHub |
| `bash server/setup_rest.sh` / `--off` | Nightly rest on/off: power off after the night's training, back on 3 h later |
| `touch ~/lulu/data/.stay_on` | Keep the laptop on tonight (rest skips once) |
| `cd ~/lulu && git pull && bash server/setup_ubuntu.sh` | Manual update (also needed after setup/systemd files change) |
| `lulu notify "test"` | Send a test alert to your phone |
| `lulu vault push` | Lock this machine's latest memory into the vault (then commit + push `vault/`) |
| `lulu model jobs haiku` | Change which model a task uses (`local` = the Ollama model) |
| `bash server/setup_ollama.sh` | Install/update Ollama and the local models |
| `lulu style retrain` | Style-model status; `--now` retrains (~2 h), `--export-only` rebuilds `lulu-style` |
| `lulu style draft "…"` | Write something in the owner's voice (spell-checked) |
| `lulu chat` | Chat in the terminal (also logged for style training) |

## Auto-update (keeps the server in step with GitHub)

Changes are made on the main laptop (or anywhere), committed, and pushed to `main`. The server
picks them up by itself: `lulu-update.timer` runs `server/update.sh` every 5 minutes, which

1. fetches `origin/main` and does nothing if that version is already built and running (`data/.built_version`; a manual
   `git pull` alone doesn't count);
2. waits if Lulu is busy with a task (tries again 5 minutes later), but for at most 30 minutes
   (`MAX_BUSY_WAIT`): after that it updates anyway and sends a low-priority phone note;
3. fast-forwards, reinstalls Python packages if `requirements.txt` changed, rebuilds the app if
   `web/` changed, and checks that Lulu imports and the vault tests pass;
4. restarts `lulu.service` and checks it came back up;
5. on any failure, **rolls back** to the version that was running, restarts it, and sends a
   high-priority phone alert. That broken commit is never retried; push a fix instead.
   A fix to `update.sh` itself only takes effect on the run *after* the one that pulls it (the
   running copy is the old one), so if `update.sh` was the problem, deploy that once by hand:
   `cd ~/lulu && git merge --ff-only origin/main`, rebuild `web/` with Node 22, run the checks,
   `sudo systemctl restart lulu` (done this way for f02706b on 2026-12-21);
6. sends a low-priority alert on success: "Lulu is now v12: what is new" (see *Version numbers*). A push without a new number
   (notes only) says nothing.

**Version numbers (every computer, 2026-12-26).** The owner sees v1, v2, v3 ..., never a commit's id. One push to `main` that
changes Lulu = one version, whichever computer it comes from. Last thing before the push, after merging or rebasing on
`origin/main`:

    python scripts/version.py "One plain sentence: what is new"

It puts the next number after GitHub's newest at the top of `VERSIONS.md`; commit that file and push. If the push is refused or
`VERSIONS.md` conflicts (the other computer was first), merge and run it again: it takes GitHub's list and puts this push on top
with the next number. Never write a number by hand. The sentence goes to the owner's phone and to a public repository: plain
words, nothing private. When telling the owner about a version, say "v12", not the commit. `data/.built_version` stays a commit id.

Rules that keep it working:

- **Don't leave uncommitted edits in `~/lulu` on the server.** Auto-update pauses (and alerts
  once) until they're committed and pushed, or discarded. An agent working on the server should
  commit and push its changes, like on any other machine.
- If the server's copy and GitHub ever diverge (someone force-pushed), it stops and alerts;
  fix it by hand (`git status`, `git log`), not automatically.
- It never touches `data/`. Memory isn't synced by git, only code. If `server/*.service`,
  `*.timer` or `setup_ubuntu.sh` change, the alert says to rerun the setup script once.
- It may restart only `lulu.service`: `/etc/sudoers.d/lulu-update` allows exactly that one
  command without a password, nothing else.

**One-time step on an existing server** (set up before auto-update existed):
`cd ~/lulu && git pull && bash server/setup_ubuntu.sh`. It's safe to rerun; it installs the
update timer and the restart permission.

## What runs where

- **Server (always on):** chat, job radar, research digest, grades/resume suggestions,
  calendar links, phone access.
- **Main laptop:** the same app; applications open in a visible browser there, so a CAPTCHA or an
  email code can be done by hand. The server fills forms without a screen and hands those over.

## Troubleshooting

- **Phone says "reconnecting":** server off or asleep, or Tailscale off on the phone.
  On the server, check `systemctl status lulu` and `tailscale status`.
- **"Couldn't unlock the vault":** wrong passphrase. Run `sudo rm /etc/lulu/vault_passphrase` and rerun the script.
- **`tailscale serve` asks to enable HTTPS:** open the printed link, click Enable, rerun the script.
- **`lulu: command not found`:** open a new terminal, or run `~/.local/bin/lulu`.

## Planned next

- Self-hosted search (SearXNG) for the local model
- Search over your documents (synced with Syncthing, protected folders excluded)
- Writing style: done (profile + retrieval + fine-tuned `lulu-style`, retrained nightly). Left:
  the blind test `ml/style/compare.py` (needs the owner), and an automatic way to send the
  laptop's Claude Code chats to the server (today: vault push/restore, see above).
- ESP32 Wi-Fi presence sensing: full build spec below

## Local models (Ollama): moving off Claude

Goal: depend on Claude less and less, then run on open-source models on the server for privacy.
Done 2026-12-21: a backend layer. `lulu/llm.py` sends every request through a backend:
`OllamaBackend` (`lulu/ollama.py`, Ollama's native `/api/chat` on 127.0.0.1:11434; the default)
or `AnthropicBackend` (Claude, same request as before). `lulu/models.py` picks backend + model
per task (`route()`) and lists the choices for the app (`choices()`: the Ollama server's models
plus Claude's). The app's model picker is `web/src/ModelPicker.tsx`.

**Choosing models:** the chat box has a model picker (local models first, Claude Opus, then
*More models* for Sonnet/Haiku/Fable); Settings has one per task; or `lulu model <task|all> <name>`.
Defaults: every task on the local model except the job radar (`jobs`, needs web search → Opus).
A task already saved in `data/settings.yaml` keeps its saved model. `llm: {local: false}` in
`data/private.yaml` turns the local backend off (everything on Claude, as before).

**Install** (server, once): `bash server/setup_ollama.sh` (add `--vision` for a local image model,
`--style` for the style model). It installs Ollama, limits it to 127.0.0.1, sets it up for 6 GB
(one model loaded, flash attention, 8-bit KV cache, 16k context, unloads after 10 min) and pulls
the default model. Optional settings in `data/private.yaml` (these are the defaults; then `lulu vault push`):

```yaml
llm:
  local:
    url: http://127.0.0.1:11434
    model: qwen3:4b-instruct-2507-q4_K_M
    vision_model: qwen2.5vl:3b        # optional
    num_ctx: 16384
  tasks:                              # optional; others keep their settings.yaml model
    writing: {backend: local, model: lulu-style}
    calendar: {backend: local}
```

**Models that fit the RTX 4050 (6 GB), Q4_K_M:**

| Model | Size | Use |
|---|---|---|
| `qwen3:4b-instruct-2507-q4_K_M` | ~2.5 GB | default: tools, JSON, long context; leaves room for 8–16k context |
| `qwen3:8b` (Q4_K_M) | ~5.2 GB | better reasoning; 4k–8k context only, nothing else on the GPU |
| `llama3.1:8b` (Q4_K_M) | ~4.9 GB | solid tool calling, English writing |
| `qwen2.5vl:3b` / `gemma3:4b` | ~3.2 / 3.3 GB | vision: describes attached images as text |
| `lulu-style` | ~4.3 GB (Q8_0) | Qwen3-4B + the owner's style adapter (below); built and retrained by Lulu |

The GPU is shared: the nightly retrain unloads Ollama's models first and Lulu's local chat runs
on the CPU while it trains. For training by hand, stop Ollama or let it unload first.

**Privacy route (enforced in `llm.py`):** while the local backend is on (the default), a request containing protected
work (`confidential.is_confidential`, including attached PDFs and tool results) or the style
corpus (`style.draft`) goes **only** to the local backend, whatever the task is set to. If the local
server is down, the request fails; it never falls back to Claude. Style drafting can then also use
local-only examples (university mail). With `llm: {local: false}` there is no privacy route
(everything goes to Claude, as before 2026-12-21).

**What the local backend does with Claude-only features:** text and Word/PowerPoint/LaTeX documents
become text; PDFs are extracted locally (`uploads.text_of`, no figures); images are described by
`vision_model` or replaced by a placeholder; `web_search`/`web_fetch` are left out (the model is
told it can't browse; job radar needs Claude or SearXNG later); server-side `fallbacks`, betas,
caching and effort are dropped; client tools map to Ollama function tools; structured outputs use
Ollama's `format` schema.

**Serving the style adapter** (`data/style/models/dpo-adapter`, or `sft-adapter`):
`ml/.venv/bin/python ml/style/export_gguf.py --create` merges the LoRA into the 16-bit
`Qwen/Qwen3-4B-Instruct-2507` (Hugging Face cache, ~8 GB, downloaded 2026-12-21) on the CPU,
writes a **Q8_0 GGUF** (~4.3 GB, ~27 tokens/s) with our own converter `ml/style/to_gguf.py`, and
runs `ollama create lulu-style`. The converter copies everything but the weights (tokenizer,
Jinja chat template, tensor layout) from the installed `qwen3:4b-instruct-2507` through Ollama's
API, so it matches what Ollama runs; checked by converting the plain base model and comparing
answers and tool calls with the official one. Why not the usual tools: Ollama 0.40 imports
safetensors only through MLX (not on Linux) and has dropped LoRA `ADAPTER`s, and running
llama.cpp's freshly cloned converter was blocked by the agent's safety rules (2026-12-21).
`writing` is routed to `local:lulu-style` (in `data/settings.yaml`). Chat stays on the plain
Qwen model: the style model writes *as* the owner, not as an assistant.
- Training uses Qwen's own 2507 chat template (`official_template()` in `train_sft.py` /
  `train_dpo.py`). Unsloth's tokenizer copy has the hybrid Qwen3 template, which wraps every
  answer in an empty `<think></think>`; the 2026-12-21 adapters learned to write those tags.
  The local backend strips empty `<think>`/`<tool_call>` tags at the start of a reply.

Tests: `python -m tests.test_llm_backends` (fake Ollama + mocked Claude; live checks run when
Ollama and the default model are present), `python -m tests.test_style_retrain` and
`python -m tests.test_spelling` and `python -m tests.test_grammar`.

**Status (2026-12-21):** deployed (f02706b). Ollama is installed and enabled on the server with
`qwen3:4b-instruct-2507-q4_K_M`; live checks pass (tool call, `.tex` attachment, protected prompt
kept local). The owner ran `lulu model all local`, so **every task is on the local model, the job
radar included**; with no web search it finds nothing new. Put it back with `lulu model jobs opus`.
`lulu-style` is built and `writing` uses it. The first adapters had the think-tag habit (see
above); the retrain with the fixed template finished at 18:45 (112 min) and drafts come out clean,
in the owner's casual lowercase voice. From now on retraining runs by itself at night.
Left:
- Web search for local models (SearXNG), so the job radar can go local too.
- A 4B model is weaker than Claude at long applications and form filling; move `apply` back to
  Claude if its drafts are poor.

## Writing style: Lulu learns how the owner writes

Code: `lulu/style.py` (import, cleanup, profile, matching examples, "AI tells" check, drafting),
`ml/style/` (training on the server). Corpus and models live in `data/style/` (git-ignored,
never in the vault, never uploaded).

**Privacy rules (enforced in code):** only mail **sent by the owner** is kept (addresses in
`data/private.yaml` → `style.my_addresses`); protected-keyword matches are left out unless the
owner says yes twice (`--include-protected`); sources in `style.local_only_sources` (university
mail, e.g. `uni`) are **never sent to an outside AI service**. They're excluded from Claude prompts
and used only by models running on the server.

### 0. Start with the owner's prompts (already collected)

`data/style/prompts.md` holds everything the owner typed to Claude: Claude Code chats and the
claude.ai export (~3,000 prompts, ~130k words; pasted text, code, logs, system notes, Claude's
replies and protected material left out). It's in the vault.
`data/style/corpus.jsonl` (locked separately in `vault/style.vault.json`) also has ~1,240 passages
of the owner's documents (reports, statements, coursework, slides) and ~1,380 reference passages
(papers, course material) from the laptop's Downloads, sorted by `lulu style inventory-downloads`.
Never train on Claude's replies: Anthropic's terms don't allow using Claude outputs to train models.
Lulu also logs every message the owner sends her (app, phone, `lulu chat`) to
`data/style/lulu_prompts.jsonl` (protected-keyword matches left out), and every nightly retrain
first imports the owner's **Claude Code chats on the server** (`~/.claude/projects`, same filters
as `import-claude-history`), so the data keeps growing on its own. (claude.ai chats aren't on disk:
those come in only through `lulu style import-claude-export`.)
**Prompts are spell-fixed for training, nothing else** (since 2026-12-21, owner's rule): the
corpus copy goes through `lulu/spelling.py` (see *Spelling* above); the originals in `prompts.md`
and `lulu_prompts.jsonl` are never changed. Results are cached per prompt in
`data/style/spelling_cache.json`, so each prompt is checked once. First pass (2026-12-21, 21:30): 3,089 prompts
checked, 301 typos fixed in 275 (plcae→place, becasue→because); run-together words like
"algorithmto" are left as written, since splitting them isn't a spelling fix. **Retraining is automatic** (see *Automatic retraining* below). To rebuild by hand on the server:

```bash
lulu vault restore --force --only data/style/prompts.md data/style/corpus.jsonl data/private.yaml   # asks for the passphrase
lulu style import-claude-history   # merges the server's own Claude Code prompts in too
lulu style import-prompts          # (re)builds prompt examples from prompts.md + Lulu's log
python ml/style/prepare.py         # then train as in step 3 (add --with-domain 1500 for research vocabulary)
```

Mail and Overleaf (below) are optional extras.

### Automatic retraining (since 2026-12-21)

Lulu's server checks every night between 01:00 and 05:00 (`lulu/style_retrain.py`, a thread in
`lulu.service`, no timer or sudo). **It retrains every night on whatever chats exist** (owner's
rule since 2026-12-21: no minimum); a night is skipped only if not a single new message came in
(Lulu's log or Claude Code chats on the server), since that would rebuild the same model.
Then `ml/style/retrain.py` runs, about 2 hours:
`lulu style import-claude-history` (Claude Code chats + Lulu's log, spell-fixed copy) → `prepare.py` → `train_sft.py` (Qwen3-4B 4-bit, + 1500 domain
passages) → `train_dpo.py` (1000 pairs) → `export_gguf.py` (merge, our Q8_0 GGUF, Ollama import) → a test
draft → `writing` routed to `local:lulu-style` (only if it was on the plain local model).
- Before training it unloads Ollama's models and needs 4.5 GB of free VRAM; while it trains
  (`data/style/models/.training`), Lulu's local chat runs on the CPU (slower, but no clash).
- Any failure restores the previous adapters and keeps the previous `lulu-style`; the phone gets
  an alert either way. A `lulu.service` restart kills a running retrain; it's retried next night.
- `lulu style retrain` shows the status; `--now` starts one, `--export-only` only rebuilds
  `lulu-style` from the current adapter. Log: `data/style/models/retrain.log`.
- Never trained on: Claude's replies, protected-keyword matches, other people's words.

### 1. Export the writing (owner)

- **Gmail:** takeout.google.com → only *Mail* → export → download the `.mbox`.
- **University mail (Outlook / Microsoft 365):** classic Outlook desktop → File → Open & Export →
  Import/Export → *Export to a file* → `.pst` → choose **Sent Items** only. On the server, convert:
  `sudo apt install pst-utils && readpst -r -o data/style/raw/uni Sent.pst`
  (gives an `mbox` file inside the output folder). Check the university's acceptable-use policy first, and keep
  it local-only.
- **Overleaf:** each project → Menu → Download → Source (`.zip`). Rename to `mine-<name>.zip` if
  the owner wrote it, `ai-<name>.zip` if AI wrote it. AI-written ones teach Lulu what *not* to sound like.

Put exports in `data/style/raw/` on the server (git-ignored).

### 2. Import and build the profile (server)

```bash
lulu vault restore --force --only data/private.yaml   # once: picks up the style settings (asks for the passphrase)
lulu style import-mbox data/style/raw/gmail.mbox --source gmail
lulu style import-mbox data/style/raw/uni/<path>/mbox --source uni      # local-only
lulu style import-overleaf data/style/raw/mine-*.zip data/style/raw/ai-*.zip
lulu style stats
lulu style profile
```

Drafting works right away: in the app, ask "write an email to … in my style", or run
`lulu style draft "email to Prof. X asking about RA openings"`. Check any text with `lulu style lint FILE`.

**Spelling and grammar (since 2026-12-22, `lulu/grammar.py`):** every email and document Lulu
writes (draft_in_my_style, rewrite_in_my_style) goes through two checks, in order, with no AI
model at all (the owner asked for library-only checks):
1. *Spelling* (`lulu/spelling.py`): aspell (US and British dictionaries, plus the owner's document
   vocabulary and the request's words) proposes a fix, and it is applied only if LanguageTool's
   dictionary makes the same correction first. Keeps lowercase, "dont", "im", British spellings,
   names, acronyms, technical terms, code and URLs. Words only one dictionary flags are reported
   (`spelling_unsure`), not changed. The training copy of the owner's prompts uses the same fix.
2. *Grammar*: LanguageTool rules for clear mistakes only (GRAMMAR, CONFUSED_WORDS, CASING,
   PUNCTUATION, MISC categories, plus lowercase "i" and space-before-comma). Style, wordiness,
   formality, typography and British/US rules are never used, so the tone stays the owner's. A
   fix is made only when the rule has exactly one replacement; two rounds (one fix can expose
   another). The rest is reported (`grammar_left`). Code, LaTeX, URLs and emails are skipped.
The result lists `spelling_fixed`, `grammar_fixed` and what's left; the chat shows it in one
"(Spelling and grammar check: ...)" line under the draft. Normal chat replies are not checked.
LanguageTool 6.8 runs as a local Java server (`language_tool_python`, files in
`~/.cache/language_tool_python`, ~400 MB, downloaded once with the owner's OK; Java 21 is on the
server). Its public web API is never used. It starts on first use (~3 s) and stops after 10 idle
minutes. Without Java or the package, nothing is changed. Tests: `python -m tests.test_grammar`,
`python -m tests.test_spelling`.

### 3. Fine-tune a local model (server GPU, RTX 4050 6 GB)

```bash
python3 -m venv ml/.venv && . ml/.venv/bin/activate
pip install unsloth           # follow docs.unsloth.ai for the CUDA-matching install
python ml/style/prepare.py    # builds data/style/train/
python ml/style/train_sft.py --model <3-4B instruct, 4-bit>   # LoRA adapter, ~1 h for a few hundred examples
python ml/style/train_dpo.py  # prefer the owner's text over generic/AI text
python ml/style/compare.py    # blind test: can the owner tell their writing from the model's?
```

Aim for a few hundred or more examples. Unsloth/TRL arguments change between versions; adjust
the scripts to the installed version, keeping the data paths and privacy rules.
Serving and retraining are automatic (above). `compare.py` (the blind test) still needs the owner.

## Rules for anyone (or any AI agent) working in this repo

1. **Never commit personal data.** `data/`, `export/`, Wi-Fi passwords, CSI recordings, API keys,
   and tokens stay out of git. Personal data goes only into the encrypted vault (`lulu vault push`).
   Run `git status` and check before every push.
2. **Protected work:** anything matching the keywords in `data/private.yaml` → `protected` needs
   the owner's "yes" and then "are you sure?" "yes" before it's read. Never put it in
   applications, cover letters, or the resume. Never copy those keywords into code or docs.
3. **Approvals:** Lulu never adds calendar events or edits the resume without the owner approving in the app. **Applications:** the owner
   approves which jobs are prepared. A finished form then goes out without asking only by the owner's own rule (2026-12-25), checked in
   code by `Application.review`: all six of the crew accept, and 98-100% of the filled boxes come from the owner's details and read back
   right from the page. The 2% can only be harmless boxes the site filled in itself, never one Lulu filled or a legal one. CAPTCHA, unsure
   button, no-sponsorship posting, untrue letter, or a check that couldn't run (model away): the owner is asked, with the reason. What
   went out is kept in `data/applications/` and notified. Never loosen this without the owner. Switch: Settings → Sending applications.
   **Allowed once for all (owner, 2026-12-26), each with its own limit in code (`tests/test_permissions.py`):** (1) a written answer ("Why us?") goes out unread
   only when `apply.checked_answer` finds every sentence backed by the owner's facts or the posting (`scripts/claim_bench.py`: 16 of 16 false sentences caught; it must stay
   at all of them); (2) the job-site login, new accounts included, on SAP's sites only (`accounts.STANDING`), for jobs on the owner's list, and a plain privacy notice there when the account is made ("plain ones only", `Application.statement`), and "Only recruiters managing jobs I apply to" when it asks who may see the profile (`Application.visible_to`), and a plain privacy notice before the form on ADP (`accounts.NOTICES`): anything that says more, or can't be read, is the owner's; (3) citizenship *facts*
   (`answers._status`), never a statement to acknowledge or sign, nor a licence question; (4) the same city, state and country spelled differently is a match.
   **By herself, daily (owner, 2026-12-25: "Yes, once it passes"):** `lulu/daily_apply.py` starts up to 10 applications a day from the job links with no yes for the
   list, on the server only. Locked until `crew.second_look` notices 95% of wrong boxes on 100 made-up forms (`scripts/look_bench.py`), for exactly that wording and
   model. Everything above still holds for each form, and any question means the job is left to the owner. Never lower the bar, retry a wording or skip a question to send more.
4. **Code convention:** every new source file ends with a one-line comment containing only
   `Cups_Y1106` in that language's comment syntax (skip formats with no comments, like JSON).
5. **Commits** end with `Co-Authored-By:` lines for any AI that helped. Keep the repo public, with
   no open-source license (see `LICENSE`).

## ESP32 build: Wi-Fi presence sensing (CSI)

**Goal:** a classic **ESP32 DevKit** (ESP32-WROOM, CP210x USB), plugged into the server by USB,
senses whether the owner is in the room from Wi-Fi **Channel State Information (CSI)**: how the
Wi-Fi signal between the ESP32 and the router is disturbed by a body. No camera, no extra
hardware. A small neural network trained on the server's RTX 4050 (6 GB) runs **on the ESP32**. The
ESP32 reports `present` / `away` (plus confidence) to Lulu over USB serial.

**What Lulu does with it:** when the owner is away, non-urgent items wait and urgent ones go
to the phone (Lulu's own push notifications). When the owner comes back, Lulu prepares a short briefing (new jobs, papers,
approvals waiting). Presence is never sent off the server and isn't stored long-term.

### Hardware and placement

- The ESP32 is connected to the server by USB (power + serial). The server and ESP32 both sit
  in the room to be sensed. The ESP32 joins the home **2.4 GHz** Wi-Fi.
- Best signal: the router and the ESP32 on opposite sides of where the owner usually sits, so
  the body crosses the radio path. Keep it fixed; moving it means recalibrating.
- Linux needs serial access: `sudo usermod -aG dialout $USER`, then log out and in. The board
  shows up as `/dev/ttyUSB0`; use a udev rule for a stable `/dev/lulu-esp32` name.

### Toolchain

- **ESP-IDF v5.x** (Espressif's official SDK, needed for the CSI APIs):
  `git clone -b v5.3 --recursive https://github.com/espressif/esp-idf ~/esp/esp-idf && ~/esp/esp-idf/install.sh esp32`,
  then `. ~/esp/esp-idf/export.sh` in each shell. Use the newest stable 5.x if 5.3 is gone.
- Reference code: Espressif's **esp-csi** repo (`https://github.com/espressif/esp-csi`),
  especially `examples/get-started/csi_recv_router` (ESP32 connected to a router, CSI from
  the router's replies). Start from it; don't copy large chunks without keeping its license.
- On-device inference: Espressif's **esp-tflite-micro** component (TensorFlow Lite Micro for
  ESP32), added to the project's `idf_component.yml`.
- Training on the server: Python venv in `ml/` with PyTorch (CUDA) or TensorFlow, numpy, pyserial.
  Export int8 TFLite (`ai-edge-litert` / TF converter) → C array (`xxd -i`) → firmware.

### Repo layout to create

```
esp32/presence/          ESP-IDF project (firmware)
  main/                  wifi.c (STA join + ping at ~100 Hz), csi.c (callback -> ring buffer),
                         model.cc (TFLM inference), serial.c (line protocol), main.c
  main/secrets.h.example WIFI_SSID / WIFI_PASS placeholders. Real secrets.h is git-ignored.
ml/                      data collection, training, export
  collect.py             reads serial, saves labeled CSI windows to data/csi/ (git-ignored)
  train.py               trains on GPU, reports held-out accuracy, exports int8 model
  export.py              .tflite -> esp32/presence/main/model_data.cc
lulu/presence.py         reads predictions from serial, smooths them, tells Lulu
```

Add `esp32/**/build/`, `esp32/**/sdkconfig`, `esp32/**/secrets.h` and `data/csi/` to `.gitignore`.

### Firmware behavior

1. Join Wi-Fi as a station (credentials from `secrets.h`, compiled in, never committed).
2. Ping the router (gateway IP) about 100 times a second to generate steady traffic.
3. Enable CSI: `esp_wifi_set_csi_config(...)` (LLTF on), `esp_wifi_set_csi_rx_cb(cb, NULL)`,
   `esp_wifi_set_csi(true)`. In the callback, keep only frames from the router's MAC; take
   **amplitudes** of the 52 useful HT20 subcarriers (drop guard/DC/null bins) plus RSSI.
4. Two modes over serial (921600 baud, one line per message):
   - `RAW` (collection): `CSI,<ms>,<rssi>,<a0>,...,<a51>`
   - `RUN` (default): run the model on a sliding window, print `PRES,<ms>,<p_present>` about twice
     a second. Switch modes by sending `MODE RAW` / `MODE RUN`.
5. If the model file is missing or Wi-Fi drops, print `STATUS,<text>`, keep retrying, never crash-loop.

### Data collection (owner in the loop)

`python ml/collect.py --label present|away|moving --minutes 3` records labeled windows.
Protocol:
- At least **30–60 minutes total**, spread over **at least 3 different days**, morning and evening.
- `present`: sitting at the desk, normal work. `moving`: walking around the room.
  `away`: nobody in the room (door both open and closed).
- Note anything unusual (others in the room, router moved) in `data/csi/notes.md`.

### Model and training

- Input: windows of **1.5 s** (~150 frames × 52 subcarriers), hop 0.5 s. Per-session amplitude
  normalization; optional per-subcarrier variance features.
- Model: a small 1-D CNN over time (depthwise-separable convs, ~10–30k params) → 2 classes
  (`present` = present + moving, `away`). Must fit easily in the classic ESP32's RAM:
  int8, <100 KB model, inference well under 100 ms.
- **Test on a held-out day** (never split windows from the same session across train/test,
  which leaks). Report accuracy, false "away" rate, and confusion matrix. Target ≥ 95% on the
  held-out day before wiring it into Lulu.
- Keep the float model too, for comparing on-device vs server accuracy.

### Lulu integration

- `lulu/presence.py` (a thread started by `lulu/server.py`, enabled only when the serial
  device exists): reads `PRES` lines and smooths them (e.g. present if mean p > 0.6 over 10 s;
  away only after 2 min of low p, so short trips don't flip it).
- Exposes the state to the app (`/api/state` gains `presence`) and to the chat agent.
- **Away → present:** post a short briefing in the chat stream (only counts and titles).
- **Away:** urgent items go to the phone as Lulu's own push notifications; everything else waits.
- Add a Settings toggle to turn presence features off. Never log raw CSI outside `data/csi/`.

### Status (2026-12-21)

- Done: ESP-IDF v5.5.7 in `~/esp/esp-idf` (esp-csi reference in `~/esp/esp-csi`), firmware in
  `esp32/presence/` builds and runs on the board (ESP32-D0WD-V3, CP210x on `/dev/ttyUSB0`): RAW and
  RUN modes, line protocol, no-model and no-Wi-Fi fallbacks. TFLite Micro is compiled in with an empty
  placeholder model. Collection tools in `ml/presence/` (`collect`, `monitor`, `plot`, shared `common`).
  How to build, flash and collect: `esp32/README.md`.
- Owner steps left for milestone 1: `bash esp32/setup_host.sh` (udev rule, needs sudo),
  `bash esp32/presence/make_secrets.sh` (2.4 GHz Wi-Fi), reflash, `collect --check`, record and plot.
- Window/preprocessing contract (firmware ↔ training): 150 consecutive frames × 52 subcarriers,
  hop 50; per-window `(x - mean) / (std + 1e-3)` over all values; int8 input; output either one
  P(present) or softmax over `[away, present]`. Defined in `ml/presence/common.py` and `main/model.cc`.

- **Presence: paused (2026-12-21).** Owner decided it isn't needed; notifications reach the phone
  anywhere via Lulu's push notifications regardless. CSI presence on the ESP32 was dropped (no data recorded); Bluetooth
  presence was tried and dropped (iPhone rotates its BLE address and the classic-only pairing gave no
  IRK, so it couldn't be tracked). `lulu/presence.py` now does home-Wi-Fi detection (Tailscale LAN path
  or the phone's Wi-Fi address) and is turned off (`lulu presence off`). The ESP32 firmware stays as is;
  its new job is still open.

### Milestones (do in order, check each with the owner)

1. Firmware streams `RAW` CSI over serial; `collect.py` saves it. Plot amplitude heatmaps for
   present vs away to confirm there's signal.
2. Collect data with the owner (protocol above).
3. Train on GPU; reach the held-out-day target; export int8.
4. On-device inference in `RUN` mode; compare on-device vs server predictions.
5. `lulu/presence.py` + app/state + briefing + notification gating; owner tests a full day.
<!-- Cups_Y1106 -->
