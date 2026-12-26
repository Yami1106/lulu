#!/usr/bin/env bash
# Lulu auto-update (run every 5 minutes by lulu-update.timer).
# Pulls new commits from GitHub, rebuilds what changed, checks Lulu still works, restarts her.
# If anything fails it rolls back to the version that was running and sends a phone alert.
# It also restarts Lulu if she stops answering, and puts aside edits made on the server itself.
# It never updates while Lulu is in the middle of a task, and never touches data/.
set -uo pipefail

cd "$(dirname "${BASH_SOURCE[0]}")/.."
VENV="${VENV:-$HOME/.venvs/lulu}"
PY="$VENV/bin/python"
log() { echo "[lulu-update] $*"; }
notify() { "$PY" -m lulu notify "$1" "${2:-default}" >/dev/null 2>&1 || true; }

# Keep Lulu private: only the owner's Tailscale devices may reach her. If public access (Tailscale
# Funnel) is on and data/private.yaml doesn't say `access: public`, switch it off. Runs every time.
ensure_private() {
  command -v tailscale >/dev/null || return 0
  local want
  want="$("$PY" -c "from lulu import persona; print(persona._load().get('access', 'private'))" 2>/dev/null || echo private)"
  [ "$want" = "public" ] && return 0
  if tailscale serve status --json 2>/dev/null | "$PY" -c \
       "import json,sys; d=json.load(sys.stdin); sys.exit(0 if any((d.get('AllowFunnel') or {}).values()) else 1)"; then
    log "Public access (Funnel) is on; switching Lulu back to private-only."
    tailscale funnel --https=443 off >/dev/null 2>&1 || true
    tailscale serve --bg --https=443 http://127.0.0.1:8765 >/dev/null 2>&1 \
      && notify "Lulu is private again: only your Tailscale devices can reach her. Keep Tailscale on (VPN On Demand) on your phone." high \
      || notify "Couldn't switch Lulu to private-only. Run: tailscale funnel --https=443 off" high
  fi
}
ensure_private

# Keep Lulu answering: the service restarts itself if it crashes, but not if it hangs. Two runs in a
# row (5+ minutes) without a reply from the web page and she is restarted; nobody needs to be there.
HEALTH="data/.health_fails"
health_ok() { [ "$(curl -s -o /dev/null -m 10 -w '%{http_code}' http://127.0.0.1:8765/)" = "200" ]; }
if health_ok; then rm -f "$HEALTH"
else
  n=$(( $(cat "$HEALTH" 2>/dev/null || echo 0) + 1 )); mkdir -p data; echo "$n" > "$HEALTH"
  if [ "$n" -ge 2 ]; then
    log "Lulu hasn't answered for $n checks; restarting her."
    sudo -n systemctl restart lulu.service || true
    sleep 15
    if health_ok; then rm -f "$HEALTH"; notify "Lulu stopped answering, so she was restarted. She's back." default
    elif [ "$n" -eq 2 ]; then notify "Lulu stopped answering and a restart didn't help. See 'journalctl -u lulu -n 50' on the server." high
    fi
  fi
fi

git fetch -q origin main || { log "Couldn't reach GitHub; will try again later."; exit 0; }
HERE="$(git rev-parse HEAD)"
NEW="$(git rev-parse origin/main)"
# What Lulu was last built from and restarted with. A `git pull` by hand moves the code, not this.
BUILT_FILE="data/.built_version"
BUILT="$(cat "$BUILT_FILE" 2>/dev/null || true)"
git cat-file -e "${BUILT:-none}^{commit}" 2>/dev/null || BUILT=""
if [ "$HERE" = "$NEW" ] && [ "$BUILT" = "$NEW" ]; then
  bash server/claude-now.sh || true      # up to date: new instructions from the owner start Claude now
  exit 0
fi
OLD="${BUILT:-$HERE}"

# Remember problem versions so a broken commit is tried, and reported, only once.
STATE="data/.update_state"; mkdir -p data
seen_before() { grep -qx "$1:$NEW" "$STATE" 2>/dev/null; }
remember() { echo "$1:$NEW" >> "$STATE"; }
if seen_before bad; then exit 0; fi   # waiting for a newer commit that fixes it

# GitHub is the source of truth: the owner pushes from another computer. Edits or commits made
# only on this copy are put aside, never lost (a git stash / a backup branch), and the update goes on.
if [ -n "$(git status --porcelain --untracked-files=no)" ]; then
  git stash push -q -m "lulu-update $(date '+%F %H:%M'): edits found on the server" \
    || { log "Couldn't put the server's edits aside; not updating."; seen_before skipped || { notify "Lulu update stuck: couldn't put aside edits on the server." high; remember skipped; }; exit 0; }
  log "Put the server's uncommitted edits aside (git stash list)."
  notify "Lulu update: found edits made on the server and put them aside (git stash list), then updated." default
fi
if ! git merge-base --is-ancestor "$HERE" "$NEW"; then
  KEEP="server-local-$(date +%Y%m%d-%H%M)"
  git branch -f "$KEEP" "$HERE"
  git reset -q --hard "$NEW"
  log "This copy had commits GitHub doesn't; kept them on branch $KEEP and followed GitHub."
  notify "Lulu update: the server had its own commits; kept them on branch $KEEP and switched to GitHub's version." high
fi

# Don't restart Lulu in the middle of a task; the next run (5 min) tries again. But never wait
# longer than MAX_BUSY_WAIT (30 min): a long job application or a stuck task mustn't hold updates
# back for hours, so after that it updates anyway (the task is interrupted; the chat is saved).
TOKEN_FILE="data/.runtime_token"
BUSY_SINCE="data/.update_busy_since"
MAX_BUSY_WAIT="${MAX_BUSY_WAIT:-1800}"
if [ -f "$TOKEN_FILE" ] && curl -fs -m 5 -H "X-Lulu-Token: $(cat "$TOKEN_FILE")" \
     http://127.0.0.1:8765/api/state | grep -qE '"(busy|applying)": true'; then
  [ -f "$BUSY_SINCE" ] || date +%s > "$BUSY_SINCE"
  waited=$(( $(date +%s) - $(cat "$BUSY_SINCE" 2>/dev/null || date +%s) ))
  if [ "$waited" -lt "$MAX_BUSY_WAIT" ]; then
    log "Lulu is busy; will update on a later run (waited $((waited / 60)) of $((MAX_BUSY_WAIT / 60)) min)."
    exit 0
  fi
  log "Lulu has been busy for $((waited / 60)) min; updating anyway."
  notify "Lulu stopped a task that ran over $((MAX_BUSY_WAIT / 60)) minutes to install an update. Ask her to go on with it." low
fi
rm -f "$BUSY_SINCE"

# Night practice and style training live and die with lulu.service: a restart would throw the whole
# night away (it did on 2026-12-25), so an update waits for them, up to MAX_TRAIN_WAIT (6 hours).
TRAIN_SINCE="data/.update_train_since"
if pgrep -f -- "-m lulu gym" >/dev/null || pgrep -f "ml/style/retrain.py" >/dev/null; then
  [ -f "$TRAIN_SINCE" ] || date +%s > "$TRAIN_SINCE"
  if [ $(( $(date +%s) - $(cat "$TRAIN_SINCE") )) -lt "${MAX_TRAIN_WAIT:-21600}" ]; then
    log "Night training is running; will update once it's done."
    exit 0
  fi
fi
rm -f "$TRAIN_SINCE"

# The web build needs Node 20+. setup_ubuntu.sh accepts an nvm-installed Node 22, which this
# service doesn't load (it gets the system's, often Ubuntu's Node 18): use nvm's newest if needed.
node_ok() { command -v node >/dev/null && node -v | grep -qE '^v(2[0-9]|[3-9][0-9])'; }
if ! node_ok; then
  NVM_NODE="$(ls -d "$HOME"/.nvm/versions/node/v*/bin 2>/dev/null | sort -V | tail -1)"
  [ -n "$NVM_NODE" ] && export PATH="$NVM_NODE:$PATH"
fi

CHANGED="$(git diff --name-only "$OLD" "$NEW")"
[ -n "$BUILT" ] || CHANGED="$CHANGED
$(git ls-files requirements.txt web)"     # not known what is running: build it all once
changed() { grep -qE "$1" <<<"$CHANGED"; }

# The names the owner sees: v1, v2 ... from VERSIONS.md (scripts/version.py), never a commit's id.
name_of() { git show "$1:VERSIONS.md" 2>/dev/null | sed -n 's/^- \*\*\(v[0-9][0-9]*\)\*\*.*/\1/p' | head -1; }
news_of() { git show "$1:VERSIONS.md" 2>/dev/null | sed -n 's/^- \*\*v[0-9][0-9]*\*\* ([^)]*): //p' | head -1; }
OLD_V="$(name_of "$OLD")"; NEW_V="$(name_of "$NEW")"

build() {   # rebuild whatever the change touched; returns non-zero on failure
  if changed '^requirements\.txt$'; then "$VENV/bin/pip" install -q -r requirements.txt || return 1; fi
  if changed '^web/'; then
    (cd web && { if changed '^web/package(-lock)?\.json$'; then npm ci --no-audit --no-fund; fi; } \
       && npm run build) || return 1
  fi
  "$PY" -c "import lulu.server, lulu.chat, lulu.vault, lulu.__main__" || return 1
  "$PY" -m tests.test_vault >/dev/null || return 1
}

rollback() {
  log "Rolling back to ${OLD:0:7}: $1"
  git reset -q --hard "$OLD"
  remember bad
  build >/dev/null 2>&1 && echo "$OLD" > "$BUILT_FILE"
  sudo -n systemctl restart lulu.service || true
  notify "Lulu ${NEW_V:-update} didn't install ($1). She keeps running ${OLD_V:-the version before}." high
  exit 1
}

log "Updating ${OLD:0:7} -> ${NEW:0:7}"
git merge -q --ff-only "$NEW" || rollback "merge failed"
build || rollback "build or checks failed"
sudo -n systemctl restart lulu.service || rollback "couldn't restart the service"
for _ in 1 2 3 4 5 6 7 8 9 10; do sleep 3; health_ok && break; done
systemctl is-active --quiet lulu.service && health_ok || rollback "Lulu didn't come back up"
rm -f "$HEALTH"
echo "$NEW" > "$BUILT_FILE"

if changed '^server/(lulu.*\.(service|timer)|setup_ubuntu\.sh)$'; then
  notify "Lulu is now ${NEW_V:-updated}. Server setup files changed: run 'bash server/setup_ubuntu.sh' on the server once." high
elif [ -n "$NEW_V" ] && [ "$NEW_V" != "$OLD_V" ]; then
  notify "Lulu is now $NEW_V: $(news_of "$NEW")" low
fi                                         # pushed without a new number (notes only): nothing to tell
log "Updated to ${NEW_V:-no number} (${NEW:0:7})."
# Cups_Y1106
