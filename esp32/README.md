# ESP32 presence sensor (Wi-Fi CSI)

Full design: `context.md` → "ESP32 build". This folder holds the firmware; `ml/presence/` holds the
collection and (later) training tools. Raw CSI stays in `data/csi/` (git-ignored).

## One-time setup (server)

```bash
bash esp32/setup_host.sh                 # udev rule (/dev/lulu-esp32), ESP-IDF v5.5, ml/.venv
bash esp32/presence/make_secrets.sh      # 2.4 GHz Wi-Fi name + password -> main/secrets.h (git-ignored)
```

## Build and flash

```bash
. ~/esp/esp-idf/export.sh
cd esp32/presence
idf.py build
idf.py -p /dev/lulu-esp32 -b 921600 flash
```

Rebuild and flash again after changing `secrets.h` or `model_data.cc`. After creating `secrets.h` the first time, run `touch main/wifi.c` first: the build doesn't notice a newly added header.

## Serial protocol (921600 baud, one line per message)

| Line | Meaning |
|---|---|
| `STATUS,<text>` | boot, Wi-Fi up/down, mode changes, every 30 s: fps and model state |
| `CSI,<ms>,<rssi>,<a0>,...,<a51>` | `MODE RAW` only: one frame, amplitudes of subcarriers -26..-1, 1..26 |
| `PRES,<ms>,<p_present>` | `MODE RUN` (default) with a model: about twice a second |

Send `MODE RAW`, `MODE RUN` or `STATUS`. Opening the port with DTR/RTS low (as `ml/presence/common.py`
does) doesn't reset the board.

## Milestone 1: check there's a signal

```bash
ml/.venv/bin/python -m ml.presence.monitor            # STATUS lines; wait for "wifi up"
ml/.venv/bin/python -m ml.presence.collect --check     # 10 s: frames per second, RSSI
ml/.venv/bin/python -m ml.presence.collect --label away --minutes 3
ml/.venv/bin/python -m ml.presence.collect --label present --minutes 3
ml/.venv/bin/python -m ml.presence.collect --label moving --minutes 3
ml/.venv/bin/python -m ml.presence.plot                # heatmaps -> data/csi/plots/
```

Expect about 80–100 fps. `variation` should be clearly higher for `moving` than `present`, and
`present` higher than `away`.
<!-- Cups_Y1106 -->
