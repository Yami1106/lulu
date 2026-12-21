"""Shared by collection, plots and (later) training. Window and preprocessing must match the
firmware (esp32/presence/main/presence.h and model.cc)."""
from __future__ import annotations

import os
import time
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
CSI_DIR = ROOT / "data" / "csi"          # git-ignored; raw CSI never leaves this folder
N_SUB = 52                               # LLTF subcarriers -26..-1, 1..26
WINDOW = 150                             # frames per model window (~1.5 s at 100 Hz)
HOP = 50                                 # ~0.5 s
LABELS = ("present", "away", "moving")
BAUD = 921600


def default_port() -> str:
    for p in ("/dev/lulu-esp32", "/dev/ttyUSB0"):
        if os.path.exists(p):
            return p
    return "/dev/lulu-esp32"


def open_serial(port: str | None = None):
    """Open the ESP32 without pulsing DTR/RTS (which would reset the board)."""
    import serial
    s = serial.Serial()
    s.port, s.baudrate, s.timeout = port or default_port(), BAUD, 0.5
    s.dtr = False
    s.rts = False
    s.open()
    return s


def parse_csi(line: str):
    """'CSI,<ms>,<rssi>,<a0>..<a51>' -> (ms, rssi, amps) or None."""
    if not line.startswith("CSI,"):
        return None
    parts = line.split(",")
    if len(parts) != 3 + N_SUB:
        return None
    try:
        return int(parts[1]), int(parts[2]), np.array(parts[3:], dtype=np.uint8)
    except ValueError:
        return None


def set_mode(ser, mode: str, wait: float = 5.0) -> bool:
    """Ask for MODE RAW / MODE RUN until the board confirms (it may have just reset)."""
    want = f"STATUS,mode={mode.lower()}"
    end = time.time() + wait
    while time.time() < end:
        ser.write(f"MODE {mode.upper()}\n".encode())
        t = time.time() + 1.0
        while time.time() < t:
            line = ser.readline().decode(errors="replace").strip()
            if line.startswith(want) or (mode.lower() == "raw" and line.startswith("CSI,")):
                return True
    return False


def preprocess(win: np.ndarray) -> np.ndarray:
    """[WINDOW, N_SUB] amplitudes -> normalized float32, same as the firmware."""
    w = win.astype(np.float64)
    return ((w - w.mean()) / (w.std() + 1e-3)).astype(np.float32)


def windows(amp: np.ndarray, window: int = WINDOW, hop: int = HOP) -> np.ndarray:
    """Cut one session's frames [N, N_SUB] into overlapping windows [M, window, N_SUB]."""
    if len(amp) < window:
        return np.empty((0, window, amp.shape[1]), dtype=amp.dtype)
    idx = np.arange(0, len(amp) - window + 1, hop)
    return np.stack([amp[i:i + window] for i in idx])


def load_sessions(label: str | None = None) -> list[dict]:
    out = []
    for f in sorted(CSI_DIR.glob("*/*.npz")):
        d = np.load(f, allow_pickle=False)
        s = {"path": f, "label": str(d["label"]), "day": f.parent.name,
             "t_ms": d["t_ms"], "rssi": d["rssi"], "amp": d["amp"]}
        if label is None or s["label"] == label:
            out.append(s)
    return out
# Cups_Y1106
