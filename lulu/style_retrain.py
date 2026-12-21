"""Nightly check, run inside Lulu's server: retrain the writing-style model when it's due.

Between 01:00 and 05:00 it asks ml/style/retrain.py whether enough new writing has come in
(see that file for the rule), and if so starts it in the background. No timers to install,
no sudo: it lives and dies with lulu.service. Only on a machine with the training setup
(ml/.venv); elsewhere it does nothing.
"""
from __future__ import annotations

import subprocess
import threading
import time
from datetime import datetime

from .config import DATA, ROOT

ML_PY = ROOT / "ml" / ".venv" / "bin" / "python"
SCRIPT = ROOT / "ml" / "style" / "retrain.py"
LOCK = DATA / "style" / "models" / ".training"
CHECK_EVERY = 20 * 60
NIGHT = range(1, 5)


def available() -> bool:
    return ML_PY.exists() and SCRIPT.exists()


def running() -> bool:
    from .ollama import training_now
    return training_now()


def check_once(now: datetime | None = None) -> str:
    """Start a retrain if it's night and one is due. Returns what it did (for logs and tests)."""
    now = now or datetime.now()
    if not available():
        return "no training setup"
    if now.hour not in NIGHT:
        return "not night"
    if running():
        return "already training"
    r = subprocess.run([str(ML_PY), str(SCRIPT), "--due"], cwd=ROOT, capture_output=True, text=True, timeout=120)
    if r.returncode != 0:
        return "not due: " + r.stdout.strip()
    subprocess.Popen([str(ML_PY), str(SCRIPT)], cwd=ROOT, stdout=subprocess.DEVNULL,
                     stderr=subprocess.DEVNULL, start_new_session=True)
    return "started: " + r.stdout.strip()


def _loop(log) -> None:
    time.sleep(120)                       # let the server settle after a (re)start
    while True:
        try:
            what = check_once()
            if what.startswith("started"):
                log(f"style retrain {what}")
        except Exception as e:
            log(f"style retrain check failed: {type(e).__name__}: {e}")
        time.sleep(CHECK_EVERY)


def start(log=print) -> None:
    if available():
        threading.Thread(target=_loop, args=(log,), daemon=True, name="style-retrain").start()
# Cups_Y1106
