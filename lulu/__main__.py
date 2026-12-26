"""Lulu command line.

  lulu                      chat with Lulu
  lulu grades               re-read the newest transcript, show grades and GPA
  lulu academics [section] ["query"]   undergraduate grades, school, certificates, letters
  lulu document ["which"]   list your documents, or show where one is
  lulu resume               sync GitHub, propose resume edits, apply the ones you approve
  lulu tailor <url|file>    make your resume for one job (true facts only), and show what it covers
  lulu skills [+ "Nav2, LiDAR" | - "Kubernetes"]   skills you confirmed, or say you have / don't have
  lulu replies              what companies answered, and how your applications are going
  lulu jobs ["focus"]       scan for new jobs / internships / PhD openings
  lulu research ["focus"]   newest papers + research ideas
  lulu apply <url>          prepare and fill an application; submits only after your "yes"
  lulu apply                pick from the latest job radar
  lulu cal "text"           add events you describe to your calendar (Outlook once connected)
  lulu outlook connect      sign in to Outlook once (Microsoft's page), so Lulu can manage the calendar
  lulu outlook status | disconnect
  lulu crew                 how her six specialists are doing, and what they learned
  lulu helper [test]        is the laptop's bigger model on, and how often it helped with odd form boxes
  lulu check                which common job form questions your profile can't answer yet
  lulu remember "fact"      save something for Lulu to remember
  lulu export               refresh the Claude Project files for your iPhone
  lulu links                up to 60 open jobs that fit you, with direct links (also made every morning)
  lulu daily                grades + GitHub + jobs + research + export (for a daily schedule)
  lulu style ...            learn your writing style; draft in your voice (lulu style help)
  lulu pair                 show a QR + code to pair a phone
  lulu presence setup [wifi-address] | watch | status | on | off   home Wi-Fi: is your phone at home
  lulu vault init           create the encrypted vault (asks for a passphrase)
  lulu vault push / pull    lock the latest memory into the vault / unlock inbox messages
  lulu model                show which model each task uses
  lulu model <task|all> <local|local:TAG|opus|sonnet|haiku|fable>  change it, e.g. lulu model chat opus
"""
from __future__ import annotations

import sys


def main(argv: list[str]) -> None:
    cmd, rest = (argv[0], argv[1:]) if argv else ("chat", [])
    arg = " ".join(rest)
    if cmd in ("-h", "--help", "help"):
        print(__doc__)
    elif cmd == "chat":
        from .chat import repl
        repl()
    elif cmd == "grades":
        from . import grades
        print(grades.report(grades.refresh()))
    elif cmd == "document":
        from . import library
        print(library.give(arg, True) if arg else "\n".join(f"{d['kind']:<14} {d['title']}" for d in library.listing())
              or "No documents on this machine yet.")
    elif cmd == "academics":
        from . import academics
        if rest and rest[0] not in academics.SECTIONS:
            sys.exit("Sections: " + ", ".join(academics.SECTIONS))
        print(academics.lookup(rest[0] if rest else "summary", " ".join(rest[1:])))
    elif cmd == "resume":
        from . import grades, resume
        grades.refresh()
        resume.interactive_update()
    elif cmd == "tailor":
        from pathlib import Path
        from . import tailor
        what = arg or input("Link to the job (or a text file with the posting): ")
        print(tailor.tailor(Path(what).read_text(encoding="utf-8") if not what.startswith("http") and Path(what).is_file() else what))
    elif cmd == "skills":
        from . import tailor
        words = [x for x in " ".join(rest[1:]).split(",")]
        print(tailor.confirm(words if rest[:1] == ["+"] else [], words if rest[:1] == ["-"] else []))
    elif cmd == "replies":
        from . import replies
        print(replies.report())
    elif cmd == "links":
        from . import leads
        leads.refresh()
        print(leads.report())
    elif cmd == "jobs":
        from . import jobs
        from .config import DIGESTS
        jobs.scan(arg)
        print((DIGESTS / "jobs_latest.md").read_text(encoding="utf-8"))
    elif cmd == "research":
        from . import research
        from .config import DIGESTS
        research.digest(arg)
        print((DIGESTS / "research_latest.md").read_text(encoding="utf-8"))
    elif cmd == "apply":
        from . import apply, store
        url = arg
        if not url:
            latest = store.load("jobs_latest", [])
            if not latest:
                sys.exit("No job radar yet. Run `lulu jobs` first, or give a URL.")
            for i, o in enumerate(latest, 1):
                print(f"[{i}] {o['role']} - {o['company']} (fit {o['fit_score']}/10)")
            picks = input("Which ones? (e.g. 1,4): ")
            urls = [latest[int(x) - 1]["url"] for x in picks.replace(" ", "").split(",")
                    if x.isdigit() and 0 < int(x) <= len(latest)]
        else:
            urls = [url]
        for u in urls:
            apply.run(u)
    elif cmd == "cal":
        from . import calendar_tool
        print(calendar_tool.add(arg or input("What should go on the calendar? ")))
    elif cmd == "outlook":
        from . import outlook
        sub = rest[0] if rest else "status"
        try:
            if sub == "connect":
                print(outlook.connect(lambda m: print(m + "\n(Waiting for you to finish signing in...)")))
            elif sub == "disconnect":
                outlook.disconnect()
                print("Disconnected: Lulu's Outlook tokens are deleted.")
            else:
                s = outlook.settings()
                print("Outlook: " + ("connected" if outlook.connected() else
                      "app set up, not signed in: run `lulu outlook connect`" if s else
                      "not set up: add outlook.client_id to data/private.yaml (steps in lulu/outlook.py)"))
        except outlook.OutlookError as e:
            sys.exit(str(e))
    elif cmd == "remember":
        from . import store
        store.remember(arg)
        print("Saved.")
    elif cmd == "export":
        from . import export
        from .config import EXPORT
        export.run()
        print(f"Updated files in {EXPORT}\nUpload them to your 'Lulu' Claude Project "
              "(replace the old ones).")
    elif cmd == "daily":
        daily()
    elif cmd == "style":
        style_cmd(rest)
    elif cmd == "gym":
        from . import formgym
        formgym.main(rest)
    elif cmd == "crew":
        from . import crew
        print(crew.report())
    elif cmd == "helper":
        from . import helper
        helper.main(rest)
    elif cmd == "check":
        from . import profilecheck
        profilecheck.main(rest)
    elif cmd == "notify" and rest[:1] == ["setup"]:
        print("Phone alerts are Lulu's own notifications. On your phone, open Lulu from the home screen,\n"
              "tap 'Turn on notifications', then Allow. Test it:  lulu notify")
    elif cmd == "notify":
        _server_call("/api/notify/test", {"text": rest[0] if rest else "Test notification from Lulu",
                                          "priority": rest[1] if len(rest) > 1 else "default"})
        print("Sent. If nothing arrives, tap 'Turn on notifications' in Lulu on your phone.")
    elif cmd == "pair":
        pair_phone()
    elif cmd == "presence":
        from . import presence
        presence.cli(rest)
    elif cmd == "vault":
        from . import vault
        sub = rest[0] if rest else "help"
        if sub == "init":
            vault.init()
        elif sub == "push":
            vault.push()
        elif sub == "restore":
            only = rest[rest.index("--only") + 1:] if "--only" in rest else None
            vault.restore(force="--force" in rest, only=only)
        elif sub == "pull":
            got = vault.pull_inbox()
            print(f"{len(got)} message(s) from the inbox." if got else "Inbox empty.")
        elif sub == "set" and len(rest) == 2 and rest[1] in ("github_token", "anthropic_api_key"):
            vault.set_secret(rest[1])
        else:
            print("lulu vault init | push | pull | restore [--force] [--only PATH ...] | set github_token")
    elif cmd == "model":
        from . import models
        if len(rest) == 2:
            try:
                models.set_model(rest[0].lower(), rest[1])
            except ValueError as e:
                sys.exit(str(e))
        elif rest:
            sys.exit("Usage: lulu model <task|all> <local|local:TAG|opus|sonnet|haiku|fable>")
        print(models.describe())
    else:
        print(__doc__)
        sys.exit(f"Unknown command: {cmd}")


def _style_retrain(args: list[str]) -> None:
    """Status of the nightly style retraining, or start one in the background."""
    import json
    import subprocess
    import time
    from . import style_retrain
    from .config import DATA
    models = DATA / "style" / "models"
    if not style_retrain.available():
        sys.exit("No training setup here (ml/.venv); retraining runs on the server.")
    if "--now" in args or "--export-only" in args:
        if style_retrain.running():
            sys.exit("A retrain is already running; see data/style/models/retrain.log")
        extra = ["--export-only"] if "--export-only" in args else ["--force"]
        subprocess.Popen([str(style_retrain.ML_PY), str(style_retrain.SCRIPT), *extra], cwd=style_retrain.ROOT,
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
        print("Started in the background (about 2 hours with training). Follow it with:\n"
              f"  tail -f {models / 'retrain.log'}")
        return
    st = json.loads((models / "retrain_state.json").read_text()) if (models / "retrain_state.json").exists() else {}
    when = lambda t: time.strftime("%Y-%m-%d %H:%M", time.localtime(t)) if t else "never"
    due = subprocess.run([str(style_retrain.ML_PY), str(style_retrain.SCRIPT), "--due"], cwd=style_retrain.ROOT,
                         capture_output=True, text=True)
    print(f"Training now:  {'yes' if style_retrain.running() else 'no'}\n"
          f"Last trained:  {when(st.get('last_train'))}\n"
          f"Last exported: {when(st.get('last_export'))} (Ollama model lulu-style)\n"
          f"Next check:    nightly 01:00-05:00; {'due' if due.returncode == 0 else 'not due'}: {due.stdout.strip()}")
    if st.get("last_error"):
        print(f"Last error:    {st['last_error']} ({when(st.get('last_error_at'))})")
    print(f"Log:           {models / 'retrain.log'}")


def style_cmd(rest: list[str]) -> None:
    import json
    from . import style
    sub, args = (rest[0], rest[1:]) if rest else ("help", [])
    flag = lambda f: f in args
    opt = lambda f: args[args.index(f) + 1] if f in args and args.index(f) + 1 < len(args) else None
    pos = [a for i, a in enumerate(args) if not a.startswith("--") and (i == 0 or not args[i - 1].startswith("--"))]
    if sub == "import-mbox" and pos:
        print(json.dumps(style.import_mbox(pos[0], opt("--source") or "gmail", flag("--include-protected")), indent=2))
    elif sub == "import-pst" and pos:
        from . import mail_import          # sent = your voice, inbox = reference; protected work removed
        print(json.dumps(mail_import.import_pst(pos), indent=2))
        print(json.dumps(style.build_profile()["samples"], indent=2))
    elif sub == "import-outlook":
        from . import outlook
        try:
            r = style.import_outlook(int(opt("--limit") or 2000), opt("--source") or "uni", flag("--include-protected"))
        except outlook.OutlookError as e:
            sys.exit(str(e))
        print(json.dumps(r, indent=2))
        print(json.dumps(style.build_profile()["samples"], indent=2))
    elif sub == "import-overleaf" and pos:
        for z in pos:
            print(z, json.dumps(style.import_overleaf(z, opt("--label"), flag("--include-protected"))))
    elif sub == "import-claude-history":
        print(json.dumps(style.extract_claude_history(), indent=2))
        print(json.dumps(style.import_prompts(), indent=2))
    elif sub == "inventory-downloads":
        from . import documents
        print(json.dumps(documents.inventory(), indent=2))
        print("Review/edit the CSV (label: mine|reference|ai|review|skip, include: yes|no), "
              "then run: lulu style import-documents")
    elif sub == "import-documents":
        from . import documents
        print(json.dumps(documents.import_documents(), indent=2))
    elif sub == "import-claude-export" and pos:
        print(json.dumps(style.import_claude_export(pos[0]), indent=2))
        print(json.dumps(style.import_prompts(), indent=2))
    elif sub == "import-prompts":
        print(json.dumps(style.import_prompts(), indent=2))
    elif sub == "profile":
        print(json.dumps(style.build_profile(), indent=2))
    elif sub == "purge-private":              # saving filters them out (lulu/private_docs.py)
        before = style._load_corpus()
        style._save_corpus(before)
        after = len(style._load_corpus())
        print(f"Removed {len(before) - after} pieces from identity/immigration/finance/medical papers; {after} left.")
        style.build_profile()
    elif sub == "stats":
        print(json.dumps(style.stats(), indent=2))
    elif sub == "lint" and pos:
        from pathlib import Path
        text = Path(pos[0]).read_text(encoding="utf-8") if Path(pos[0]).exists() else " ".join(pos)
        print("\n".join(style.lint(text)) or "No AI tells found.")
    elif sub == "retrain":
        _style_retrain(args)
    elif sub == "rewrite" and (pos or not sys.stdin.isatty()):
        text = " ".join(pos) if pos else sys.stdin.read()
        d = style.rewrite(text, opt("--how") or "", opt("--kind") or "email")
        print(d["text"])
        if d["issues_left"]:
            print("\n[style flags] " + "; ".join(d["issues_left"]))
    elif sub == "draft" and pos:
        d = style.draft(" ".join(pos), opt("--kind") or "email")
        print(d["text"])
        if d["issues_left"]:
            print("\n[style flags] " + "; ".join(d["issues_left"]))
    else:
        print("lulu style import-outlook [--limit 2000]   your Outlook Sent Items (after lulu outlook connect)\n"
              "lulu style import-mbox FILE.mbox --source gmail|uni [--include-protected]\n"
              "lulu style import-overleaf mine-X.zip ai-Y.zip [--label mine|ai]\n"
              "lulu style rewrite \"TEXT\" [--how shorter]  (or pipe text in: rewrite it in your voice)\n"
              "lulu style import-claude-history   (your Claude Code prompts -> data/style/prompts.md)\n"
              "lulu style import-claude-export FILE.zip  (claude.ai data export: your typed prompts only)\n"
              "lulu style import-pst A.pst [B.pst] (Outlook export: sent = your voice, inbox = reference; protected work removed)\n"
              "lulu style purge-private          (remove passport/visa/I-20/finance/medical text from the style data)\n"
              "lulu style import-prompts          (prompts.md + what you've typed to Lulu -> style data)\n"
              "lulu style inventory-downloads     (sort Word/PDF/PowerPoint files; writes a CSV to review)\n"
              "lulu style import-documents        (extract text from the CSV rows marked include=yes)\n"
              "lulu style profile | stats | lint FILE_OR_TEXT | draft \"what to write\" [--kind email|document]\n"
              "lulu style retrain [--now | --export-only]   (status of the nightly retraining; or start it now)")


def _server_call(path: str, body: dict) -> dict:
    """POST to the running server with its local token (the server holds the vault; no passphrase)."""
    import json
    import urllib.error
    import urllib.request
    from .server import PORT, TOKEN_FILE
    if not TOKEN_FILE.exists():
        sys.exit("Lulu's server isn't running on this machine.")
    req = urllib.request.Request(f"http://127.0.0.1:{PORT}{path}", data=json.dumps(body).encode(),
                                 method="POST", headers={"X-Lulu-Token": TOKEN_FILE.read_text().strip(),
                                                         "Content-Type": "application/json"})
    try:
        return json.loads(urllib.request.urlopen(req, timeout=30).read())
    except urllib.error.HTTPError as e:
        sys.exit(f"Lulu's server: {json.loads(e.read() or b'{}').get('error', e.reason)}")
    except Exception as e:
        sys.exit(f"Couldn't reach Lulu's server: {e}")


def pair_phone() -> None:
    """Show a pairing code and QR for a new phone (works on a server with no screen)."""
    import json
    import urllib.request
    from .server import PORT, TOKEN_FILE
    if not TOKEN_FILE.exists():
        sys.exit("Lulu's server isn't running on this machine.")
    req = urllib.request.Request(f"http://127.0.0.1:{PORT}/api/pair/start", data=b"{}", method="POST",
                                 headers={"X-Lulu-Token": TOKEN_FILE.read_text().strip(),
                                          "Content-Type": "application/json"})
    try:
        p = json.loads(urllib.request.urlopen(req, timeout=10).read())
    except Exception as e:
        sys.exit(f"Couldn't reach Lulu's server: {e}")
    if p.get("url"):
        try:
            import qrcode
            q = qrcode.QRCode(border=1)
            q.add_data(p["url"])
            q.print_ascii(invert=True)
        except ImportError:
            pass
        print(f"Open on your phone: {p['url']}")
    else:
        print("Tailscale HTTPS isn't set up on this machine yet (run the setup script's phone step).")
    print(f"Pairing code: {p['code'][:3]} {p['code'][3:]}   (10 minutes, one use)")


def daily() -> None:
    """Unattended run: reads and searches only. Never applies or edits the resume."""
    from . import export, github_sync, grades, jobs, leads, research
    steps = [("grades", lambda: grades.refresh()), ("github", github_sync.sync),
             ("jobs", jobs.scan), ("job links", leads.refresh), ("research", research.digest), ("export", export.run)]
    for name, fn in steps:
        try:
            fn()
            print(f"✓ {name}")
        except Exception as e:
            print(f"✗ {name}: {type(e).__name__}: {e}")


if __name__ == "__main__":
    main(sys.argv[1:])
# Cups_Y1106
