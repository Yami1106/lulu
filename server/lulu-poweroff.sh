#!/bin/bash
# Root's only part of Lulu's nightly rest: set the clock alarm, then power off.
#   lulu-poweroff SECONDS    switch back on that many seconds from now (1-12 hours)
# Installed root-owned at /usr/local/sbin/lulu-poweroff; sudoers lets the owner run just this.
set -eu
n="${1:-}"
[[ "$n" =~ ^[0-9]+$ ]] && [ "$n" -ge 3600 ] && [ "$n" -le 43200 ] || { echo "usage: lulu-poweroff SECONDS (3600-43200)" >&2; exit 2; }
/usr/sbin/rtcwake -m no -s "$n" || { echo "couldn't set the wake alarm; staying on" >&2; exit 1; }
sync
exec /usr/bin/systemctl poweroff
# Cups_Y1106
