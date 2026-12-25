#!/bin/bash
# Optional: have the laptop log itself in after it starts, then lock the screen straight away.
# Lulu doesn't need this (she runs before anyone logs in); desktop apps such as Claude do.
#   bash server/setup_autologin.sh          log in by itself, then lock (your password still opens it)
#   bash server/setup_autologin.sh --open   log in by itself and stay open: anyone at the laptop can use it
#   bash server/setup_autologin.sh --off    back to asking for the password
# Asks for your sudo password once: only GDM's own settings file is changed (a copy is kept beside it).
set -euo pipefail
LULU_DIR="$(cd "$(dirname "$0")/.." && pwd)"
CONF="${GDM_CONF:-/etc/gdm3/custom.conf}"
SUDO="${SUDO-sudo}"
AUTO="$HOME/.config/autostart/lulu-lock.desktop"
MODE="${1:---lock}"
case "$MODE" in --lock|--open|--off) ;; *) sed -n 2,7p "$0"; exit 1;; esac
NEW="$(mktemp)"; trap 'rm -f "$NEW"' EXIT
ON=$([ "$MODE" = "--off" ] && echo false || echo true)
awk -v on="$ON" -v who="$(id -un)" '
  /^[ \t]*AutomaticLogin(Enable)?[ \t]*=/ { next }
  { print }
  /^\[daemon\]/ && !done { print "AutomaticLoginEnable=" on; if (on == "true") print "AutomaticLogin=" who; done = 1 }' "$CONF" > "$NEW"
grep -q "^AutomaticLoginEnable=$ON" "$NEW" || { echo "Couldn't find [daemon] in $CONF; nothing changed."; exit 1; }
if [ "$MODE" = "--lock" ]; then                       # the lock goes in first: never a login without it
  mkdir -p "$(dirname "$AUTO")"
  printf '[Desktop Entry]\nType=Application\nName=Lock after automatic login\nExec=/bin/bash "%s/server/lock-on-login.sh"\nX-GNOME-Autostart-enabled=true\n' "$LULU_DIR" > "$AUTO"
else rm -f "$AUTO"; fi
[ -e "$CONF.before-lulu" ] || $SUDO cp "$CONF" "$CONF.before-lulu"
$SUDO install -m 644 "$NEW" "$CONF"
case "$MODE" in
  --lock) echo "From the next start: logged in by itself, then locked within a few seconds.";;
  --open) echo "From the next start: logged in by itself and left open. Anyone at the laptop can use it.";;
  --off)  echo "From the next start: it asks for your password again.";;
esac
# Cups_Y1106
