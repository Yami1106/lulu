#!/usr/bin/env bash
# Lulu always-on server setup for Ubuntu (22.04 / 24.04).
# Run from inside the cloned repo as your normal user:   bash server/setup_ubuntu.sh
# Safe to run again: every step checks what's already done.
set -euo pipefail

LULU_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
RUN_USER="$(id -un)"
VENV="$HOME/.venvs/lulu"
NEED_REBOOT=0

step() { printf '\n\033[1;35m== %s\033[0m\n' "$*"; }
note() { printf '\033[2m   %s\033[0m\n' "$*"; }

if [ "$(id -u)" -eq 0 ]; then echo "Run this as your normal user (it uses sudo when it needs to)."; exit 1; fi
. /etc/os-release
[ "${ID:-}" = "ubuntu" ] || echo "Warning: written for Ubuntu; you're on ${PRETTY_NAME:-unknown}."
sudo -v

step "1/9 System packages and automatic security updates"
sudo apt-get update -y
sudo apt-get install -y git curl ca-certificates python3 python3-venv python3-pip ufw unattended-upgrades
sudo dpkg-reconfigure -f noninteractive unattended-upgrades

step "2/9 NVIDIA driver (for local AI models later)"
if command -v nvidia-smi >/dev/null && nvidia-smi >/dev/null 2>&1; then
  note "NVIDIA driver already working: $(nvidia-smi --query-gpu=name,driver_version --format=csv,noheader)"
else
  sudo apt-get install -y ubuntu-drivers-common
  sudo ubuntu-drivers install
  NEED_REBOOT=1
  note "Driver installed; it starts working after a reboot."
fi

step "3/9 Stay awake with the lid closed, never sleep"
sudo mkdir -p /etc/systemd/logind.conf.d
printf '[Login]\nHandleLidSwitch=ignore\nHandleLidSwitchExternalPower=ignore\nHandleLidSwitchDocked=ignore\n' \
  | sudo tee /etc/systemd/logind.conf.d/10-lulu-lid.conf >/dev/null
sudo systemctl mask sleep.target suspend.target hibernate.target hybrid-sleep.target >/dev/null
note "Lid setting takes effect after the next reboot."

step "4/9 Tailscale (private network with your phone and laptop)"
if ! command -v tailscale >/dev/null; then
  curl -fsSL https://tailscale.com/install.sh | sh
fi
if ! tailscale status >/dev/null 2>&1; then
  note "Sign in with the SAME account you use on your phone and laptop:"
  sudo tailscale up
fi
sudo tailscale set --operator="$RUN_USER" || true

step "5/9 Firewall: nothing reachable except over Tailscale"
sudo ufw default deny incoming >/dev/null
sudo ufw default allow outgoing >/dev/null
sudo ufw allow in on tailscale0 >/dev/null
sudo ufw --force enable >/dev/null
note "$(sudo ufw status | head -1)"

step "6/9 Python environment and Lulu's packages"
[ -d "$VENV" ] || python3 -m venv "$VENV"
"$VENV/bin/pip" install -q --upgrade pip
"$VENV/bin/pip" install -q -r "$LULU_DIR/requirements.txt"
"$VENV/bin/python" -m playwright install --with-deps chromium
mkdir -p "$HOME/.local/bin"
cat > "$HOME/.local/bin/lulu" <<EOF
#!/usr/bin/env bash
cd "$LULU_DIR" && exec "$VENV/bin/python" -m lulu "\$@"
EOF
chmod +x "$HOME/.local/bin/lulu"
note "Command 'lulu' installed (open a new terminal if it isn't found)."

step "7/9 Build the app (Node.js 22)"
if ! (command -v node >/dev/null && node -v | grep -qE '^v(2[2-9]|[3-9][0-9])'); then
  curl -fsSL https://deb.nodesource.com/setup_22.x | sudo -E bash -
  sudo apt-get install -y nodejs
fi
(cd "$LULU_DIR/web" && npm ci --no-audit --no-fund && npm run build)

step "8/9 Unlock Lulu's vault on this machine"
if ! sudo test -f /etc/lulu/vault_passphrase; then
  read -rsp "Lulu vault passphrase (input hidden): " PASS; echo
  sudo install -d -m 700 -o root -g root /etc/lulu
  printf '%s' "$PASS" | sudo tee /etc/lulu/vault_passphrase >/dev/null
  sudo chmod 600 /etc/lulu/vault_passphrase
  unset PASS
  note "Saved where only root and Lulu's service can read it."
fi
if [ -f "$LULU_DIR/vault/lulu.vault.json" ]; then
  TMP="$(mktemp -d)"; chmod 700 "$TMP"
  sudo cat /etc/lulu/vault_passphrase > "$TMP/vault_passphrase"
  (cd "$LULU_DIR" && CREDENTIALS_DIRECTORY="$TMP" "$VENV/bin/python" -m lulu vault restore) \
    || note "Couldn't unlock the vault. Wrong passphrase? Fix with: sudo rm /etc/lulu/vault_passphrase, then rerun."
  shred -u "$TMP/vault_passphrase" 2>/dev/null || rm -f "$TMP/vault_passphrase"
  rmdir "$TMP"
else
  note "No vault in the repo yet. On your laptop run 'lulu.cmd vault init' and push it, then 'git pull' here and rerun."
fi

step "9/9 Start Lulu now and on every boot"
render() { sed -e "s|__USER__|$RUN_USER|g" -e "s|__DIR__|$LULU_DIR|g" -e "s|__VENV__|$VENV|g" -e "s|__HOME__|$HOME|g" "$1"; }
render "$LULU_DIR/server/lulu.service"       | sudo tee /etc/systemd/system/lulu.service >/dev/null
render "$LULU_DIR/server/lulu-daily.service" | sudo tee /etc/systemd/system/lulu-daily.service >/dev/null
sudo cp "$LULU_DIR/server/lulu-daily.timer" /etc/systemd/system/lulu-daily.timer
render "$LULU_DIR/server/lulu-update.service" | sudo tee /etc/systemd/system/lulu-update.service >/dev/null
sudo cp "$LULU_DIR/server/lulu-update.timer" /etc/systemd/system/lulu-update.timer
# Auto-update may restart Lulu's service and nothing else.
SUDOERS_TMP="$(mktemp)"
echo "$RUN_USER ALL=(root) NOPASSWD: /usr/bin/systemctl restart lulu.service" > "$SUDOERS_TMP"
if sudo visudo -cf "$SUDOERS_TMP" >/dev/null; then
  sudo install -m 440 -o root -g root "$SUDOERS_TMP" /etc/sudoers.d/lulu-update
fi
rm -f "$SUDOERS_TMP"
sudo systemctl daemon-reload
sudo systemctl enable --now lulu.service lulu-daily.timer lulu-update.timer
note "Auto-update is on: Lulu pulls new versions from GitHub every 5 minutes."
sleep 3
systemctl is-active --quiet lulu.service && note "Lulu is running." || note "Lulu didn't start: see 'journalctl -u lulu -n 50'."
# Private only: Lulu is shared over HTTPS with the owner's own Tailscale devices, never the internet.
# (Public access via Funnel was tried and switched off on the owner's request, 2026-12-21.)
tailscale funnel --https=443 off >/dev/null 2>&1 || true
tailscale serve --bg --https=443 http://127.0.0.1:8765 || \
  note "If Tailscale asks you to enable Serve/HTTPS, open the link it printed, then rerun this script."
HOST="$(tailscale status --json | python3 -c 'import sys,json; print(json.load(sys.stdin)["Self"]["DNSName"].rstrip("."))')"

printf '\n\033[1;32mDone.\033[0m Lulu: https://%s/\n' "$HOST"
echo "Next:"
[ "$NEED_REBOOT" -eq 1 ] && echo "  - Reboot once (sudo reboot) so the NVIDIA driver and lid setting take effect."
echo "  - Pair your phone:  lulu pair"
echo "  - In the BIOS, turn on 'power on when AC is connected' so Lulu returns after a power cut."
echo "  - Logs: journalctl -u lulu -f     Updates: journalctl -u lulu-update -n 30"
# Cups_Y1106
