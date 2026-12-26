"""Paths and settings for Lulu."""
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"
MEMORY = DATA / "memory"          # what Lulu knows (JSON + notes)
DIGESTS = DATA / "digests"        # job and research digests
RESUME_DIR = DATA / "resume"      # Lulu's working copy of the resume
CAL_DIR = DATA / "calendar"       # generated .ics files
BROWSER_PROFILE = DATA / "browser_profile"  # keeps your job-site logins between runs
EXPORT = ROOT / "export" / "claude_project"  # files for the Claude iPhone app Project
PROFILE_FILE = DATA / "profile.yaml"

DOWNLOADS = Path.home() / "Downloads"


def find(p: Path | str, top: Path | None = None) -> Path:
    """This path, or where it went when the owner tidied Downloads: the same name (and folder) up to two
    folders deeper. Only names are looked at. Not found, or found twice: the path as it was."""
    p, top = Path(p).expanduser(), top or DOWNLOADS
    if p.exists() or not p.is_relative_to(top):
        return p
    rel = p.relative_to(top).as_posix()
    for deep in ("*/", "*/*/"):
        if hits := list(top.glob(deep + rel)):
            return hits[0] if len(hits) == 1 else p
    return p


RESUMES = find(DOWNLOADS / "Resumes")
GRADES_DIR = find(DOWNLOADS / "Masters grades")
JOB_TRACKER = RESUMES / "Job_Applications_Tracker.csv"
PHD_TRACKER = find(DOWNLOADS / "PhD_Applications_Tracker.xlsx")

# Lulu never reads these, even though they are in Downloads.
BLOCKED_PATTERNS = ("ssn", "passport", "visa", "funds statement", "irs_", "student statement",
                    "i-20", "i-94", "ds-160", "aadhaar", "certification-of-finances", "certification of finances")

def _find_browser() -> Path:
    """Edge on Windows; Chromium or Chrome on Linux (used to print PDFs and open the window)."""
    import os
    import shutil
    candidates = [r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
                  r"C:\Program Files\Microsoft\Edge\Application\msedge.exe"] if os.name == "nt" else []
    # Playwright's own Chromium first on Linux: Ubuntu's snap Chromium can't write to normal folders.
    candidates += sorted((str(p) for p in Path.home().glob(".cache/ms-playwright/chromium-*/chrome-linux*/chrome")),
                         reverse=True)
    candidates += [shutil.which(n) or "" for n in
                   ("google-chrome", "google-chrome-stable", "microsoft-edge", "chromium", "chromium-browser")]
    return next((Path(c) for c in candidates if c and Path(c).exists()), Path("browser-not-found"))


EDGE = _find_browser()          # kept under this name: it is Edge on Windows
PLAYWRIGHT_CHANNEL = "msedge" if EDGE.name.lower().startswith("msedge") else None

MODEL = "claude-opus-5-5"
TIMEZONE = "America/New_York"

for d in (MEMORY, DIGESTS, RESUME_DIR, CAL_DIR, EXPORT):
    d.mkdir(parents=True, exist_ok=True)


def is_blocked(path: Path) -> bool:
    s = str(path).lower()
    return any(p in s for p in BLOCKED_PATTERNS)
# Cups_Y1106
