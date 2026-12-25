#!/bin/bash
# Every 6 hours (the owner's crontab, see setup_claude_check.sh): if Instructions.md changed on GitHub,
# let Claude Code carry out the owner's instructions there (server/claude-check.md says how).
# No change, no run: nothing is sent to Claude and nothing is used from the owner's plan.
#   bash server/claude-check.sh            check now
#   bash server/claude-check.sh --force    run Claude even if nothing changed
set -u
cd "$(dirname "$0")/.."
LOG=data/claude-check; mkdir -p "$LOG"
exec 9>"$LOG/.lock"; flock -n 9 || exit 0                    # one at a time
say() { echo "[$(date '+%F %H:%M')] $*" >> "$LOG/log.txt"; }
C="$(ls -t "$HOME"/.config/Claude/claude-code/*/*/claude 2>/dev/null | head -1)"   # the desktop app's Claude Code
[ -x "${C:-}" ] || C="$(command -v claude || true)"
[ -x "${C:-}" ] || { say "no Claude Code found"; exit 0; }

git fetch -q origin main || { say "GitHub unreachable"; exit 0; }
for _ in $(seq 40); do                                       # let auto-update deploy the newest first (up to 20 min)
  [ "$(git rev-parse HEAD)" = "$(git rev-parse origin/main)" ] && break; sleep 30
done
SUM="$(git show origin/main:Instructions.md 2>/dev/null | sha256sum | cut -c1-16)"
if [ "$SUM" = "$(cat "$LOG/last" 2>/dev/null)" ] && [ "${1:-}" != "--force" ]; then say "nothing new"; exit 0; fi
if ! "$C" auth status 2>/dev/null | grep -q '"loggedIn": true'; then
  say "Claude Code isn't signed in"; ~/.venvs/lulu/bin/python -m lulu notify "Instructions.md changed, but Claude Code on the server isn't signed in. Run: bash server/setup_claude_check.sh" high >/dev/null 2>&1
  exit 0
fi
say "Instructions.md changed ($SUM); starting Claude"
ALLOW=(Read Glob Grep Edit Write "Bash(git:*)" "Bash(cd:*)" "Bash(ls:*)" "Bash(cat:*)" "Bash(head:*)" "Bash(tail:*)" "Bash(grep:*)"
       "Bash(sed:*)" "Bash(find:*)" "Bash(mkdir:*)" "Bash(ln:*)" "Bash(rm:*)" "Bash(cp:*)" "Bash(mv:*)" "Bash(diff:*)" "Bash(npm:*)" "Bash(npx:*)"
       "Bash(curl:*)" "Bash(systemctl status:*)" "Bash(systemctl is-active:*)" "Bash(journalctl:*)" "Bash(sudo -n systemctl restart lulu.service)"
       "Bash(~/.venvs/lulu/bin/python:*)" "Bash(/home/yami/.venvs/lulu/bin/python:*)" "Bash(timeout:*)")
DENY=("Read(./data/private.yaml)" "Read(./data/style/**)" "Read(./data/vault/**)" "Edit(./data/**)" "Write(./data/**)" WebFetch WebSearch)
timeout 2h "$C" -p "$(cat server/claude-check.md)" --allowedTools "${ALLOW[@]}" --disallowedTools "${DENY[@]}" \
  --append-system-prompt "Started by server/claude-check.sh at $(date '+%F %H:%M'). The live checkout is $(pwd); work in a worktree." \
  >> "$LOG/runs.txt" 2>&1
code=$?
[ "$code" = 0 ] && echo "$SUM" > "$LOG/last"
say "Claude finished (exit $code)"
tail -c 200000 "$LOG/runs.txt" > "$LOG/runs.tmp" && mv "$LOG/runs.tmp" "$LOG/runs.txt"   # keep the log small
# Cups_Y1106
