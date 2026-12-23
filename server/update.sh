#!/usr/bin/env bash
# Lulu auto-update (run every 5 minutes by lulu-update.timer).
# Pulls new commits from GitHub, rebuilds what changed, checks Lulu still works, restarts her.
# If anything fails it rolls back to the version that was running and sends a phone alert.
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

git fetch -q origin main || { log "Couldn't reach GitHub; will try again later."; exit 0; }
HERE="$(git rev-parse HEAD)"
NEW="$(git rev-parse origin/main)"
# What Lulu was last built from and restarted with. A `git pull` by hand moves the code, not this.
BUILT_FILE="data/.built_version"
BUILT="$(cat "$BUILT_FILE" 2>/dev/null || true)"
git cat-file -e "${BUILT:-none}^{commit}" 2>/dev/null || BUILT=""
[ "$HERE" = "$NEW" ] && [ "$BUILT" = "$NEW" ] && exit 0
OLD="${BUILT:-$HERE}"

# Remember problem versions so a broken commit is tried, and reported, only once.
STATE="data/.update_state"; mkdir -p data
seen_before() { grep -qx "$1:$NEW" "$STATE" 2>/dev/null; }
remember() { echo "$1:$NEW" >> "$STATE"; }
if seen_before bad; then exit 0; fi   # waiting for a newer commit that fixes it

if [ -n "$(git status --porcelain --untracked-files=no)" ]; then
  log "This copy has uncommitted edits; not updating."
  seen_before skipped || { notify "Lulu update skipped: the server's copy has uncommitted edits." low; remember skipped; }
  exit 0
fi
if ! git merge-base --is-ancestor "$HERE" "$NEW"; then
  log "GitHub's main isn't a fast-forward of this copy; not updating."
  seen_before diverged || { notify "Lulu update skipped: the server's copy and GitHub have diverged." high; remember diverged; }
  exit 0
fi

# Don't restart Lulu in the middle of a task; the next run (5 min) tries again. But never wait
# longer than MAX_BUSY_WAIT (30 min): a long job application or a stuck task mustn't hold updates
# back for hours, so after that it updates anyway (the task is interrupted; the chat is saved).
TOKEN_FILE="data/.runtime_token"
BUSY_SINCE="data/.update_busy_since"
MAX_BUSY_WAIT="${MAX_BUSY_WAIT:-1800}"
if [ -f "$TOKEN_FILE" ] && curl -fs -m 5 -H "X-Lulu-Token: $(cat "$TOKEN_FILE")" \
     http://127.0.0.1:8765/api/state | grep -q '"busy": true'; then
  [ -f "$BUSY_SINCE" ] || date +%s > "$BUSY_SINCE"
  waited=$(( $(date +%s) - $(cat "$BUSY_SINCE" 2>/dev/null || date +%s) ))
  if [ "$waited" -lt "$MAX_BUSY_WAIT" ]; then
    log "Lulu is busy; will update on a later run (waited $((waited / 60)) of $((MAX_BUSY_WAIT / 60)) min)."
    exit 0
  fi
  log "Lulu has been busy for $((waited / 60)) min; updating anyway."
  notify "Lulu updated while busy (a task ran over $((MAX_BUSY_WAIT / 60)) min and was interrupted)." low
fi
rm -f "$BUSY_SINCE"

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
  notify "Lulu update ${NEW:0:7} failed ($1). Kept the previous version ${OLD:0:7}." high
  exit 1
}

log "Updating ${OLD:0:7} -> ${NEW:0:7}"
git merge -q --ff-only "$NEW" || rollback "merge failed"
build || rollback "build or checks failed"
sudo -n systemctl restart lulu.service || rollback "couldn't restart the service"
sleep 6
systemctl is-active --quiet lulu.service || rollback "Lulu didn't come back up"
echo "$NEW" > "$BUILT_FILE"

if changed '^server/(lulu.*\.(service|timer)|setup_ubuntu\.sh)$'; then
  notify "Lulu updated to ${NEW:0:7}. Server setup files changed: run 'bash server/setup_ubuntu.sh' on the server once." high
else
  notify "Lulu updated to ${NEW:0:7}." low
fi
log "Updated to ${NEW:0:7}."
# Cups_Y1106
