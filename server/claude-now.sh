#!/bin/bash
# New instructions from the owner start Claude at once instead of at the next 6-hourly check.
# server/update.sh calls this on every run (5 minutes) once the newest version is deployed.
# Each version of Instructions.md is started once from here; if that run fails, the 6-hourly check tries
# again, so a problem can't use up the owner's Claude plan every 5 minutes.
# Off with the rest: bash server/setup_claude_check.sh --off
set -u
cd "$(dirname "$0")/.."
LOG=data/claude-check; mkdir -p "$LOG"
SUM="$(git show HEAD:Instructions.md 2>/dev/null | sha256sum | cut -c1-16)"      # the same sum as claude-check.sh
[ "$SUM" = "$(cat "$LOG/last" 2>/dev/null)" ] && exit 0
[ "$SUM" = "$(cat "$LOG/tried" 2>/dev/null)" ] && exit 0
pgrep -f "server/claude-check.sh" >/dev/null && exit 0       # one is at work: look again in 5 minutes

# Is there something to do? Claude's own notes (an item moved to Done) also change the file.
section() { git show HEAD:Instructions.md | tr -d '\r' | awk -v h="## $1" '$0==h {on=1; next} /^## / {on=0} on' | sed -e 's/<!--.*-->//g' -e '/<!--/,/-->/d'; }
section "Owner's instructions" | grep -q '[^[:space:]]' \
  || section "Questions from the server" | grep -q 'Answer:.*[[:alnum:]]' || exit 0

say() { echo "[$(date '+%F %H:%M')] $*" >> "$LOG/log.txt"; echo "claude-now: $*"; }
tell() { "${VENV:-$HOME/.venvs/lulu}/bin/python" -m lulu notify "$1" "$2" >/dev/null 2>&1 || true; }
if ! crontab -l 2>/dev/null | grep -q lulu-claude-check; then
  echo "$SUM" > "$LOG/tried"; say "new instructions, but the Claude check is off"
  tell "New instructions for the server, but its Claude check is off. Run: bash server/setup_claude_check.sh" default
  exit 0
fi
# Outside the update's own service: systemd ends whatever that leaves running.
export XDG_RUNTIME_DIR="${XDG_RUNTIME_DIR:-/run/user/$(id -u)}"
if systemd-run --user --quiet --collect --unit=lulu-claude-now /bin/bash "$PWD/server/claude-check.sh"; then
  echo "$SUM" > "$LOG/tried"; say "new instructions: started Claude"
  tell "New instructions: Claude is starting on them now." low
else
  echo "claude-now: couldn't start Claude now (nobody logged in?); trying again in 5 minutes, or the 6-hourly check will"
fi
# Cups_Y1106
