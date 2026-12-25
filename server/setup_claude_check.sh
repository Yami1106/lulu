#!/bin/bash
# Turn on the 6-hourly Claude check of Instructions.md (no sudo needed).
#   bash server/setup_claude_check.sh          sign Claude Code in (once, in a browser) and schedule it
#   bash server/setup_claude_check.sh --off    stop it
set -euo pipefail
LULU_DIR="$(cd "$(dirname "$0")/.." && pwd)"
LINE="45 3,9,15,21 * * * /bin/bash $LULU_DIR/server/claude-check.sh  # lulu-claude-check"
others() { crontab -l 2>/dev/null | grep -v lulu-claude-check || true; }   # grep finding nothing is no error: it used to stop here with the schedule emptied
if [ "${1:-}" = "--off" ]; then
  others | crontab - ; echo "The Claude check is off."; exit 0
fi
C="$(ls -t "$HOME"/.config/Claude/claude-code/*/*/claude 2>/dev/null | head -1)"; [ -x "${C:-}" ] || C="$(command -v claude)"
if ! "$C" auth status 2>/dev/null | grep -q '"loggedIn": true'; then
  echo "Sign Claude Code in (a browser opens; use your Claude account):"; "$C" auth login
fi
{ others; echo "$LINE"; } | crontab -
echo "Scheduled: 03:45, 09:45, 15:45 and 21:45. It runs Claude only when Instructions.md changed."
crontab -l | grep lulu-claude-check
# Cups_Y1106
