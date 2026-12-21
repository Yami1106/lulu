"""Record labeled Wi-Fi CSI from the ESP32 into data/csi/ (git-ignored).

  python -m ml.presence.collect --check                       # 10 s signal check, saves nothing
  python -m ml.presence.collect --label away --minutes 3 [--note "door closed"]

Each recording is one session file: data/csi/<YYYY-MM-DD>/<label>-<HHMMSS>.npz
(t_ms, rssi, amp[N, 52]); sessions.csv lists them. Windows are cut at training time, by day,
so windows from one session never end up in both train and test.
"""
from __future__ import annotations

import argparse
import csv
import datetime as dt
import sys
import time

import numpy as np

from .common import CSI_DIR, LABELS, N_SUB, default_port, open_serial, parse_csi, set_mode


def countdown(seconds: int, label: str) -> None:
    hint = {"away": "leave the room now (nobody else inside)",
            "present": "sit at the desk and work normally",
            "moving": "walk around the room"}.get(label, "")
    for s in range(seconds, 0, -1):
        print(f"\rRecording '{label}' in {s:2d} s: {hint}   ", end="", flush=True)
        time.sleep(1)
    print("\r" + " " * 80 + "\r", end="")


def record(ser, seconds: float, quiet: bool = False):
    ts, rs, amps = [], [], []
    start = last = time.time()
    try:
        while time.time() - start < seconds:
            line = ser.readline().decode(errors="replace").strip()
            f = parse_csi(line)
            if f:
                ts.append(f[0]); rs.append(f[1]); amps.append(f[2])
            elif line.startswith("STATUS,") and "mode=run" not in line:
                print(f"\n  board: {line[7:]}")
                if "ready" in line:      # the board reset: ask for RAW again
                    set_mode(ser, "raw")
            if not quiet and time.time() - last >= 10:
                el = time.time() - start
                print(f"  {el:5.0f}/{seconds:.0f} s  frames={len(ts)}  ~{len(ts) / el:.0f} fps", flush=True)
                last = time.time()
    except KeyboardInterrupt:
        print("\nStopped early; keeping what was recorded.")
    return (np.array(ts, dtype=np.uint32), np.array(rs, dtype=np.int8),
            np.array(amps, dtype=np.uint8).reshape(-1, N_SUB))


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--label", choices=LABELS)
    ap.add_argument("--minutes", type=float, default=3.0)
    ap.add_argument("--delay", type=int, default=15, help="seconds to get into position first")
    ap.add_argument("--note", default="", help="anything unusual (others in the room, router moved)")
    ap.add_argument("--port", default=default_port())
    ap.add_argument("--check", action="store_true", help="10 s signal check, nothing saved")
    a = ap.parse_args()
    if not a.check and not a.label:
        ap.error("--label is required (or use --check)")

    ser = open_serial(a.port)
    try:
        if not set_mode(ser, "raw", wait=10):
            print("The ESP32 didn't answer. Is it flashed and on", a.port, "?")
            return 1
        if a.check:
            t, r, amp = record(ser, 10, quiet=True)
            if len(t) == 0:
                print("No CSI frames in 10 s. Check Wi-Fi: python -m ml.presence.monitor")
                return 1
            fps = len(t) / ((t[-1] - t[0]) / 1000 or 1)
            print(f"OK: {len(t)} frames, ~{fps:.0f} fps, RSSI {int(r.mean())} dBm, "
                  f"mean amplitude {amp.mean():.1f}, temporal variation {amp.std(axis=0).mean():.2f}")
            return 0

        countdown(a.delay, a.label)
        print(f"Recording '{a.label}' for {a.minutes:g} min. Ctrl-C stops early and keeps what was recorded.")
        started = dt.datetime.now()
        t, r, amp = record(ser, a.minutes * 60)
        if len(t) < 150:
            print("Too few frames to save.")
            return 1
        day = CSI_DIR / started.strftime("%Y-%m-%d")
        day.mkdir(parents=True, exist_ok=True)
        path = day / f"{a.label}-{started:%H%M%S}.npz"
        np.savez_compressed(path, t_ms=t, rssi=r, amp=amp, label=a.label, started=started.isoformat())
        fps = len(t) / ((t[-1] - t[0]) / 1000 or 1)
        index = CSI_DIR / "sessions.csv"
        new = not index.exists()
        with index.open("a", newline="") as fh:
            w = csv.writer(fh)
            if new:
                w.writerow(["file", "label", "started", "frames", "fps", "note"])
            w.writerow([path.relative_to(CSI_DIR), a.label, started.isoformat(timespec="seconds"),
                        len(t), f"{fps:.0f}", a.note])
        if a.note:
            with (CSI_DIR / "notes.md").open("a") as fh:
                fh.write(f"- {started:%Y-%m-%d %H:%M} {a.label}: {a.note}\n")
        print(f"Saved {len(t)} frames (~{fps:.0f} fps) to {path}")
        return 0
    finally:
        try:
            set_mode(ser, "run", wait=2)
        finally:
            ser.close()


if __name__ == "__main__":
    sys.exit(main())
# Cups_Y1106
