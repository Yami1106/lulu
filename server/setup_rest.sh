#!/bin/bash
# Turn on Lulu's nightly rest: power off after the night's training, wake 3 hours later.
#   bash server/setup_rest.sh          install and turn on (asks for your sudo password)
#   bash server/setup_rest.sh --off    turn it off again
set -euo pipefail
LULU_DIR="$(cd "$(dirname "$0")/.." && pwd)"
RUN_USER="$(id -un)"; VENV="${VENV:-$HOME/.venvs/lulu}"
if [ "${1:-}" = "--off" ]; then
  sudo systemctl disable --now lulu-rest.timer || true
  sudo rtcwake -m disable >/dev/null 2>&1 || true
  echo "Nightly rest is off; the laptop stays on."; exit 0
fi
sudo install -m 755 -o root -g root "$LULU_DIR/server/lulu-poweroff.sh" /usr/local/sbin/lulu-poweroff
TMP="$(mktemp)"
echo "$RUN_USER ALL=(root) NOPASSWD: /usr/local/sbin/lulu-poweroff" > "$TMP"
sudo visudo -cf "$TMP" >/dev/null && sudo install -m 440 -o root -g root "$TMP" /etc/sudoers.d/lulu-rest
rm -f "$TMP"
sed -e "s|__USER__|$RUN_USER|g" -e "s|__DIR__|$LULU_DIR|g" -e "s|__VENV__|$VENV|g" -e "s|__HOME__|$HOME|g" \
  "$LULU_DIR/server/lulu-rest.service" | sudo tee /etc/systemd/system/lulu-rest.service >/dev/null
sudo install -m 644 "$LULU_DIR/server/lulu-rest.timer" /etc/systemd/system/lulu-rest.timer
sudo systemctl daemon-reload
sudo systemctl enable --now lulu-rest.timer
echo "Nightly rest is on. Right now it would:"; bash "$LULU_DIR/server/lulu-rest.sh" --dry-run
systemctl list-timers lulu-rest.timer --no-pager | head -2
# Cups_Y1106
