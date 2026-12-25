"""New instructions start Claude once, right away; nothing to do, already done, busy or switched off starts nothing.
Runs server/claude-now.sh in a throwaway repo with stand-ins for crontab, pgrep, systemd-run and the phone."""
import os
import shutil
import subprocess
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent.parent
BASH = next((b for b in (r"C:\Program Files\Git\bin\bash.exe", shutil.which("bash")) if b and Path(b).exists()), None)
DOC = "# x\n## Owner's instructions\n<!-- Example:\n- run it. -->\n{own}\n## For the Windows laptop\n- laptop only\n## Questions from the server\n<!-- \"Answer: ...\" -->\n{ask}\n## Done\n### old\nAnswer: (b)\n"


def main():
    if not BASH:
        print("bash not installed: skipped"); return
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as t:
        repo, tools = Path(t) / "r", Path(t) / "bin"
        (repo / "server").mkdir(parents=True); tools.mkdir()
        shutil.copy(HERE / "server/claude-now.sh", repo / "server/claude-now.sh")
        fake = {"crontab": '[ "$CRON" = 1 ] && echo "x # lulu-claude-check"; true', "pgrep": '[ "$BUSY" = 1 ]',
                "systemd-run": '[ "$NOUSER" = 1 ] && exit 1; echo "$*" >> "$STARTED"'}
        for n, body in fake.items():
            (tools / n).write_bytes(f"#!/bin/bash\n{body}\n".encode()); (tools / n).chmod(0o755)
        git = lambda *a: subprocess.run(["git", "-C", str(repo), "-c", "user.name=t", "-c", "user.email=t@example.test", *a], check=True, capture_output=True)
        git("init", "-q")
        started = Path(t) / "started"

        def put(own="", ask="(none open)"):
            (repo / "Instructions.md").write_text(DOC.format(own=own, ask=ask), encoding="utf-8")
            git("add", "Instructions.md"); git("commit", "-q", "--allow-empty", "-m", "x")

        def runs(**env) -> int:
            started.unlink(missing_ok=True)
            e = {**os.environ, "CRON": "1", "STARTED": started.as_posix(), "VENV": "/nowhere", "TOOLS": tools.as_posix(), **env}
            r = subprocess.run([BASH, "-c", 'export PATH="$(cd "$TOOLS" && pwd):$PATH"; bash server/claude-now.sh'], cwd=repo, env=e, capture_output=True, text=True)
            assert r.returncode == 0, r.stderr
            return len(started.read_text().splitlines()) if started.exists() else 0

        put(); assert runs() == 0                                    # nothing open
        put("### new job (to do)\ndo it")
        assert runs(BUSY="1") == 0 and runs(NOUSER="1") == 0          # looks again later
        assert runs() == 1 and runs() == 0                           # once, not every 5 minutes
        put("### new job (to do)\ndo it, and this"); assert runs() == 1
        put(); assert runs() == 0                                    # Claude moved it to Done
        put(ask="### which one?\nAnswer:"); assert runs() == 0        # not answered yet
        put(ask="### which one?\nAnswer: **(b)**"); assert runs() == 1
        put("- another"); assert runs(CRON="0") == 0                  # the owner switched it off
        put("- done already")
        s = subprocess.run([BASH, "-c", "git show HEAD:Instructions.md | sha256sum | cut -c1-16"], cwd=repo, capture_output=True, text=True).stdout
        (repo / "data/claude-check/last").write_text(s); assert runs() == 0
    print("claude-now ok: new instructions and answers start Claude once; nothing open, busy, off or done starts nothing")


if __name__ == "__main__":
    main()
# Cups_Y1106
