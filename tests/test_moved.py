"""Files the owner moved inside Downloads are found again, and the vault never drops the job tracker.

  python -m tests.test_moved
"""
import tempfile
from pathlib import Path

from lulu import config, vault


def main():
    d = Path(tempfile.mkdtemp())
    (d / "Career" / "Resumes").mkdir(parents=True)
    (d / "Career" / "Resumes" / "cv.pdf").write_text("x")
    (d / "A" / "B" / "Grades").mkdir(parents=True)
    assert config.find(d / "Resumes", d) == d / "Career" / "Resumes"
    assert config.find(d / "Resumes" / "cv.pdf", d) == d / "Career" / "Resumes" / "cv.pdf"
    assert config.find(d / "Grades", d) == d / "A" / "B" / "Grades"
    assert config.find(d / "none.txt", d) == d / "none.txt"
    (d / "Old" / "Resumes").mkdir(parents=True)
    assert config.find(d / "Resumes", d) == d / "Resumes", "two of them: don't guess"
    (d / "Resumes").mkdir()
    assert config.find(d / "Resumes", d) == d / "Resumes", "where it belongs comes first"
    assert config.find("/elsewhere/x", d) == Path("/elsewhere/x")
    assert vault.keep_tracker({"tracker.csv": "a"}, {"b": "c"}) == {"b": "c", "tracker.csv": "a"}
    assert vault.keep_tracker({"tracker.csv": "a"}, {"tracker.csv": "new"}) == {"tracker.csv": "new"}
    print("moved files ok: found where the owner put them, never guessed between two, tracker never dropped")


if __name__ == "__main__":
    main()

# Cups_Y1106
