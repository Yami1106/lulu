"""Give the next push its version number (v1, v2, v3 ...). One push = one version, whichever computer it comes from.

  python scripts/version.py "Type a site's code on the new Codes page"

Run it last, after merging or rebasing on origin/main and before the push. It counts on from the newest version on GitHub, so
the server and the Windows laptop never use the same number. Run it again after a conflict in VERSIONS.md or when the push
was refused: it takes GitHub's list and puts this push on top. The sentence is what the owner reads on their phone: plain
words, nothing private (this repository is public)."""
from __future__ import annotations

import datetime
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from lulu import version  # noqa: E402

HEAD = """# Versions

What the owner sees as "Lulu is now v2". Newest first. Written by `scripts/version.py`, not by hand: run it before every push.

"""


def merged(theirs: str, what: str, day: str) -> tuple[int, str]:
    """(this push's number, the whole file): what GitHub has, with this push on top."""
    old = version.lines(theirs)
    n = (old[0][0] if old else 0) + 1
    return n, HEAD + "\n".join(f"- **v{a}** ({b}): {c}" for a, b, c in [(n, day, what), *old]) + "\n"


def main() -> None:
    what = " ".join(" ".join(sys.argv[1:]).split())
    if not 5 <= len(what) <= 160:
        sys.exit('Say in one plain sentence what is new (5 to 160 characters): python scripts/version.py "..."')
    run = lambda *a: subprocess.run(["git", *a], cwd=ROOT, capture_output=True, text=True, encoding="utf-8")
    if run("fetch", "-q", "origin", "main").returncode:
        sys.exit("Can't reach GitHub, so the next number isn't known. Try again when it answers.")
    n, text = merged(run("show", "origin/main:VERSIONS.md").stdout, what, datetime.date.today().isoformat())
    version.FILE.write_text(text, encoding="utf-8", newline="\n")
    print(f"v{n}: {what}\nNow: git add VERSIONS.md, commit it with your change, push.")


if __name__ == "__main__":
    main()
# Cups_Y1106
