"""A screen for the browser on a server without one (Xvfb), so sites get an ordinary browser window
that the owner can see and use from the app (takeover.py) instead of a hidden one nobody can help with."""
from __future__ import annotations

import os
import shutil
import subprocess
import sys
from contextlib import contextmanager


@contextmanager
def screen():
    """Yields the display name (":99"), or None where there is no Xvfb: then the browser stays hidden."""
    xvfb = shutil.which("Xvfb") if sys.platform.startswith("linux") else None
    if not xvfb:
        yield None
        return
    proc = None
    try:
        os.makedirs("/tmp/.X11-unix", mode=0o1777, exist_ok=True)      # the service has its own empty /tmp
        r, w = os.pipe()
        proc = subprocess.Popen([xvfb, "-displayfd", str(w), "-screen", "0", "1366x1000x24", "-nolisten", "tcp"],
                                pass_fds=(w,), stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        os.close(w)
        import select
        name = os.read(r, 16).decode().strip() if select.select([r], [], [], 10)[0] else ""
        os.close(r)
    except OSError:
        name = ""
    try:
        yield f":{name}" if name.isdigit() else None
    finally:
        if proc:
            proc.terminate()
            try:
                proc.wait(5)
            except subprocess.TimeoutExpired:
                proc.kill()


# Cups_Y1106
