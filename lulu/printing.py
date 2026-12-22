"""Print Lulu's own HTML (resume, cover letter) to PDF.

Uses Playwright, the browser that also fills the forms: starting Chromium directly fails on
Ubuntu 24.04 (its sandbox is blocked), so the server could never make the resume to upload.
"""
from __future__ import annotations

import threading
from pathlib import Path

from .config import PLAYWRIGHT_CHANNEL


def pdf(html: str, out: Path) -> Path:
    """Write `html` to `out` as a PDF. Scripts and the network are off: these are our own pages."""
    failed: list[BaseException] = []

    def work():                       # its own thread: Playwright can't be started twice in one
        try:
            from playwright.sync_api import sync_playwright
            with sync_playwright() as p:
                b = p.chromium.launch(channel=PLAYWRIGHT_CHANNEL, headless=True)
                try:
                    page = b.new_context(java_script_enabled=False, offline=True).new_page()
                    page.set_content(html, wait_until="load", timeout=30000)
                    data = page.pdf(prefer_css_page_size=True, print_background=True, format="Letter")
                finally:
                    b.close()
            if not data.startswith(b"%PDF"):
                raise RuntimeError("the browser returned no PDF")
            out.parent.mkdir(parents=True, exist_ok=True)
            tmp = out.with_suffix(".part")
            tmp.write_bytes(data)
            tmp.replace(out)          # never a half-written file
        except BaseException as e:
            failed.append(e)
    t = threading.Thread(target=work, name="print-pdf")
    t.start()
    t.join()
    if failed:
        raise RuntimeError(f"couldn't make {out.name}: {str(failed[0]).strip().splitlines()[0][:200]}") from failed[0]
    return out


# Cups_Y1106
