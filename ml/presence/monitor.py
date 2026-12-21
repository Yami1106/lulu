"""Show what the ESP32 prints (STATUS / PRES lines; CSI lines summarized). Ctrl-C to stop.

  python -m ml.presence.monitor [--raw]
"""
from __future__ import annotations

import argparse
import time

from .common import default_port, open_serial, set_mode


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", default=default_port())
    ap.add_argument("--raw", action="store_true", help="switch to MODE RAW and count CSI frames")
    a = ap.parse_args()
    ser = open_serial(a.port)
    if a.raw:
        set_mode(ser, "raw")
    else:
        ser.write(b"STATUS\n")
    n, t0 = 0, time.time()
    try:
        while True:
            line = ser.readline().decode(errors="replace").strip()
            if line.startswith("CSI,"):
                n += 1
                if time.time() - t0 >= 2:
                    print(f"CSI ~{n / (time.time() - t0):.0f} fps  (last: {line[:60]}...)")
                    n, t0 = 0, time.time()
            elif line:
                print(line)
    except KeyboardInterrupt:
        pass
    finally:
        if a.raw:
            set_mode(ser, "run", wait=2)
        ser.close()


if __name__ == "__main__":
    main()
# Cups_Y1106
