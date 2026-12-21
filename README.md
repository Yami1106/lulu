# Lulu: a personal career and research agent

Lulu runs on your laptop or server (Python + a local open-source model through Ollama by default,
Claude one click away in the app's model picker) and exports its memory to a Claude
Project, so you can use it from the Claude app on your iPhone.

**Easiest: double-click the Lulu icon on your desktop** (or search "Lulu" in Start).
The window has Chat, Tasks & approvals, Memory, Applications and Digests. `Ctrl K` opens the
command palette, `Esc` stops the current task, `↑` brings back your last prompt.
Settings → Quit Lulu stops it. The commands below still work in a terminal.

**iPhone app** (works while the laptop is on):
1. Install Tailscale on this PC and on your iPhone (App Store), sign in to the same account.
2. Tailscale admin console → DNS: turn on MagicDNS and HTTPS Certificates.
3. Run `powershell -ExecutionPolicy Bypass -File scripts\setup_phone.ps1`.
4. In Lulu: Settings → iPhone → Show pairing QR code. Scan it, Share → Add to Home Screen,
   open Lulu from the Home Screen, type the 6-digit code.
Revoke a phone any time under Settings → Paired devices.

**Changing the interface:** the React + Tailwind source is in `web/`. After edits run
`npm run build` in `web/`; the build lands in `lulu/webdist/`, which the server serves.
Components in `web/src/rb/` are from React Bits (MIT + Commons Clause, see the license file there).

| Task | Command | What happens |
|---|---|---|
| Talk to Lulu | `lulu.cmd` | Chat; Lulu picks its own tools |
| Grades | `lulu.cmd grades` | Reads the newest transcript in `Downloads\Masters grades`, recomputes the GPA, flags mismatches and new grades |
| Resume | `lulu.cmd resume` | Syncs GitHub, proposes edits, applies only the ones you approve, prints a 1-page PDF to `Downloads\Resumes` (old one backed up) |
| Job / PhD radar | `lulu.cmd jobs ["focus"]` | Web search for new openings that fit you, skipping ones already in your tracker |
| Research | `lulu.cmd research ["focus"]` | Newest arXiv papers in CV/RO/ML ranked for you, plus 3 research ideas |
| Apply | `lulu.cmd apply <url>` or `lulu.cmd apply` | Reads the posting, writes the cover letter, fills the form, then shows you where and what. **Submits only after you type `yes`.** Logs the tracker |
| Calendar | `lulu.cmd cal "Meet Prof. Li Tue 3pm, Unity Hall"` | Shows the events, then opens pre-filled Google Calendar and Outlook events for you to Save |
| Remember | `lulu.cmd remember "fact"` | Saves a fact to Lulu's long-term notes |
| iPhone | `lulu.cmd export` | Refreshes `export\claude_project\` |
| Daily | `lulu.cmd daily` | Grades + GitHub + jobs + research + export (read-only) |
| Models | `lulu.cmd model` / `lulu.cmd model jobs sonnet` | Show or change which model (local, opus, sonnet, haiku, fable) each task uses; `all` changes every task |

## Setup (once)

1. **Claude access.** Lulu needs a Claude Console account (separate from claude.ai).
   Either sign in with Anthropic's CLI (`ant auth login`), or create an API key in the
   Console and set it for your user:
   `setx ANTHROPIC_API_KEY "<your key>"` (then open a new terminal).
2. **Daily schedule (optional):** `powershell -File scripts\register_daily.ps1`
3. **iPhone:** run `lulu.cmd export`. On claude.ai create a Project named **Lulu**, paste
   `export\claude_project\00_INSTRUCTIONS.md` into its instructions, and upload the other
   files. After later exports, replace the files. Use it from the Claude iPhone app.
   Connect Google Calendar in the Claude app if you want phone Lulu to add events.

## What Lulu will not do
- Submit any application without your `yes` for that application.
- Enter passwords, pay application fees, or solve CAPTCHAs (it pauses so you can do them).
- Read your SSN, passport, visa, IRS or bank files (blocked in `lulu/config.py`).
- Guess personal facts: `null` fields in `data/profile.yaml` (date of birth, EEO answers,
  TOEFL) are asked on each form. Fill them in the profile if you want them answered automatically.

## Files
- `data/profile.yaml`: everything Lulu knows about you (edit freely)
- `data/memory/`: grades, GitHub snapshot, seen jobs/papers, your notes
- `data/digests/`: job radar and research digests
- `data/browser_profile/`: Lulu's Edge profile, which keeps your job-site logins
- Python environment: `%USERPROFILE%\.venvs\lulu`

<!-- Cups_Y1106 -->
