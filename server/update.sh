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

git fetch -q origin main || { log "Couldn't reach GitHub; will try again later."; exit 0; }
OLD="$(git rev-parse HEAD)"
NEW="$(git rev-parse origin/main)"
[ "$OLD" = "$NEW" ] && exit 0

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
if ! git merge-base --is-ancestor "$OLD" "$NEW"; then
  log "GitHub's main isn't a fast-forward of this copy; not updating."
  seen_before diverged || { notify "Lulu update skipped: the server's copy and GitHub have diverged." high; remember diverged; }
  exit 0
fi

# Don't restart Lulu in the middle of a task; the next run (5 min) tries again.
TOKEN_FILE="data/.runtime_token"
if [ -f "$TOKEN_FILE" ] && curl -fs -m 5 -H "X-Lulu-Token: $(cat "$TOKEN_FILE")" \
     http://127.0.0.1:8765/api/state | grep -q '"busy": true'; then
  log "Lulu is busy; will update on a later run."
  exit 0
fi

# The web build needs Node 20+. setup_ubuntu.sh accepts an nvm-installed Node 22, which this
# service doesn't load (it gets the system's, often Ubuntu's Node 18): use nvm's newest if needed.
node_ok() { command -v node >/dev/null && node -v | grep -qE '^v(2[0-9]|[3-9][0-9])'; }
if ! node_ok; then
  NVM_NODE="$(ls -d "$HOME"/.nvm/versions/node/v*/bin 2>/dev/null | sort -V | tail -1)"
  [ -n "$NVM_NODE" ] && export PATH="$NVM_NODE:$PATH"
fi

CHANGED="$(git diff --name-only "$OLD" "$NEW")"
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
  build >/dev/null 2>&1 || true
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

if changed '^server/(lulu.*\.(service|timer)|setup_ubuntu\.sh)$'; then
  notify "Lulu updated to ${NEW:0:7}. Server setup files changed: run 'bash server/setup_ubuntu.sh' on the server once." high
else
  notify "Lulu updated to ${NEW:0:7}." low
fi
log "Updated to ${NEW:0:7}."
# Cups_Y1106
