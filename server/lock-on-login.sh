#!/bin/bash
# Right after the laptop starts and logs itself in: lock the screen (server/setup_autologin.sh).
# A login later on is somebody typing the password, so it's left alone.
[ "$(cut -d. -f1 /proc/uptime)" -lt 600 ] || exit 0
S="${XDG_SESSION_ID:-$(loginctl show-user "$(id -u)" -p Display --value)}"
for _ in $(seq 1 60); do                              # the desktop may not be ready to lock yet
  loginctl lock-session "$S"
  sleep 1
  [ "$(loginctl show-session "$S" -p LockedHint --value)" = "yes" ] && exit 0
done
notify-send -u critical "Lulu" "The screen couldn't be locked after the automatic login."
# Cups_Y1106
