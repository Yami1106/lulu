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
RESUMES = DOWNLOADS / "Resumes"
GRADES_DIR = DOWNLOADS / "Masters grades"
JOB_TRACKER = RESUMES / "Job_Applications_Tracker.csv"
PHD_TRACKER = DOWNLOADS / "PhD_Applications_Tracker.xlsx"

# Lulu never reads these, even though they are in Downloads.
BLOCKED_PATTERNS = ("ssn", "passport", "visa", "funds statement", "irs_", "student statement")

EDGE = Path(r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe")

MODEL = "claude-opus-5-5"
TIMEZONE = "America/New_York"

for d in (MEMORY, DIGESTS, RESUME_DIR, CAL_DIR, EXPORT):
    d.mkdir(parents=True, exist_ok=True)


def is_blocked(path: Path) -> bool:
    s = str(path).lower()
    return any(p in s for p in BLOCKED_PATTERNS)
# Cups_Y1106
