#!/bin/bash
# Lulu's nightly rest: once tonight's style training is over, warn the owner, wait 10 minutes,
# then power off with the laptop's clock alarm set to switch it back on 3 hours later.
# Started at 01:05 by lulu-rest.timer, as the owner (not root). The only root step is
# /usr/local/sbin/lulu-poweroff, a fixed root-owned copy that sudoers allows and nothing else.
# To keep the laptop on tonight: touch ~/lulu/data/.stay_on   (removed again in the morning)
#   bash server/lulu-rest.sh --dry-run     say what it would do now, change nothing
set -u
LULU_DIR="${LULU_DIR:-$(cd "$(dirname "$0")/.." && pwd)}"
PY="${VENV:-$HOME/.venvs/lulu}/bin/python"
STAY="$LULU_DIR/data/.stay_on"
WARN=600                      # seconds of warning before switching off
WAKE_AFTER=$((3 * 3600))      # seconds between power-off and the alarm switching it back on (lulu-poweroff)
WINDOW_END=5                  # training only starts 01:00-05:00
GIVE_UP=10                    # still not done by 10:00: skip tonight rather than switch off by day
DRY=0; [ "${1:-}" = "--dry-run" ] && DRY=1
STATE="$LULU_DIR/data/style/models/retrain_state.json"
log() { echo "lulu-rest: $*"; }

training() { pgrep -f "ml/style/retrain.py" >/dev/null || pgrep -f "lulu gym" >/dev/null || pgrep -f "server/claude-check.sh" >/dev/null; }   # training, practice or a Claude check
since_midnight() {            # did a retrain finish (or fail) tonight?
  python3 - "$STATE" <<'PY' 2>/dev/null
import json, sys, time
s = json.load(open(sys.argv[1])); t = time.localtime(); start = time.mktime((t.tm_year, t.tm_mon, t.tm_mday, 0, 30, 0, 0, 0, -1))
sys.exit(0 if max(s.get("last_train", 0), s.get("last_error_at", 0)) > start else 1)
PY
}
lulu_busy() {                 # in the middle of an application or a reply
  local tok; tok="$(cat "$LULU_DIR/data/.runtime_token" 2>/dev/null)" || return 1
  curl -s -m 5 -H "X-Lulu-Token: $tok" http://127.0.0.1:8765/api/state \
    | python3 -c "import json,sys; sys.exit(0 if json.load(sys.stdin).get('busy') else 1)" 2>/dev/null
}
tell() {                      # phone (Lulu's push) and the desktop
  (cd "$LULU_DIR" && "$PY" -m lulu notify "$1" high) >/dev/null 2>&1 || true
  DBUS_SESSION_BUS_ADDRESS="unix:path=/run/user/$(id -u)/bus" notify-send -u critical "Lulu" "$1" 2>/dev/null || true
}

while :; do
  h=$((10#$(date +%H)))
  if [ "$h" -ge "$GIVE_UP" ] || [ "$h" -lt 1 ]; then log "outside the night; not switching off today."; rm -f "$STAY"; exit 0; fi
  if [ -e "$STAY" ]; then log "asked to stay on tonight ($STAY)."; [ "$DRY" = 1 ] || rm -f "$STAY"; exit 0; fi
  if training; then why="training is running"
  elif ! since_midnight && [ "$h" -lt "$WINDOW_END" ]; then why="training may still start before 0$WINDOW_END:00"
  elif lulu_busy; then why="Lulu is busy"
  else break
  fi
  [ "$DRY" = 1 ] && { log "would wait: $why"; exit 0; }
  sleep 300
done

back=$(date -d "@$(( $(date +%s) + WARN + WAKE_AFTER ))" '+%H:%M')
if [ "$DRY" = 1 ]; then log "would warn, switch off in $((WARN / 60)) minutes and be back on about $back"; exit 0; fi
tell "Training's done. Switching the laptop off in $((WARN / 60)) minutes; back on about $back. To keep it on: touch ~/lulu/data/.stay_on"
sleep "$WARN"
if [ -e "$STAY" ]; then log "asked to stay on; not switching off."; rm -f "$STAY"; exit 0; fi
lulu_busy && { log "Lulu got busy; not switching off tonight."; exit 0; }
log "switching off; back on about $back."
exec sudo -n /usr/local/sbin/lulu-poweroff "$WAKE_AFTER"
# Cups_Y1106
