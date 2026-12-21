#!/usr/bin/env bash
# One-time host setup for the ESP32 presence sensor (Ubuntu server). Safe to rerun.
#  - stable /dev/lulu-esp32 name for the ESP32 DevKit (CP210x) + serial access
#  - ESP-IDF v5.5 toolchain in ~/esp/esp-idf
#  - Python venv ml/.venv for CSI collection and plots
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
IDF_VERSION="${IDF_VERSION:-v5.5.7}"

echo "== udev rule for /dev/lulu-esp32"
sudo install -m 644 "$ROOT/esp32/99-lulu-esp32.rules" /etc/udev/rules.d/99-lulu-esp32.rules
sudo udevadm control --reload-rules && sudo udevadm trigger --subsystem-match=tty
id -nG | grep -qw dialout || { sudo usermod -aG dialout "$USER"; echo "Added you to 'dialout': log out and back in."; }

echo "== ESP-IDF $IDF_VERSION"
if [ ! -d "$HOME/esp/esp-idf" ]; then
  mkdir -p "$HOME/esp"
  git clone -b "$IDF_VERSION" --depth 1 --recursive --shallow-submodules https://github.com/espressif/esp-idf "$HOME/esp/esp-idf"
fi
"$HOME/esp/esp-idf/install.sh" esp32 >/dev/null

echo "== Python venv for CSI tools (ml/.venv)"
[ -d "$ROOT/ml/.venv" ] || python3 -m venv "$ROOT/ml/.venv"
"$ROOT/ml/.venv/bin/pip" install -q -r "$ROOT/ml/presence/requirements.txt"
echo "Done. Next: bash esp32/presence/make_secrets.sh, then build and flash (see esp32/README.md)."
# Cups_Y1106
