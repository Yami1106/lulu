"""Fix plain spelling mistakes in text Lulu writes, without touching the owner's voice.

The style model learned from the owner's own messages, typos included ("enitrely"), so its drafts
can carry one now and then. This corrects those on the way out instead of cleaning the training
data. It runs on this machine only (aspell + the system dictionary), nothing goes to any AI.

What it changes: a lowercase word the dictionary doesn't know, whose best suggestion is one or two
keystrokes away, e.g. teh -> the, recieve -> receive, and the local model agrees.
What it leaves alone, on purpose:
  - casual forms the owner uses: "i", "dont", "im" (only the apostrophe or case would change);
  - names and anything capitalised (aspell would turn "Gajera" into "Camera"), acronyms, words
    with digits or underscores, code, URLs, emails, LaTeX;
  - words the owner's own documents and slides use (technical terms), and words in the request;
  - British spellings (colour, optimise): a word must be wrong in US and British English;
  - short words (4 letters or fewer) unless two letters are swapped ("teh"), so acronyms like
    "ekf" stay; and any fix that changes the first letter ("rosbag" -> "nosebag");
  - any fix the local model doesn't make on its own when asked to correct the phrase (aspell
    alone would turn "voxel" into "vowel"). Local only (private=True); without a local model
    nothing is changed.
Without aspell it does nothing.
"""
from __future__ import annotations

import re
import shutil
import subprocess
from functools import lru_cache

_WORD = re.compile(r"(?<![\w@/.\\-])[a-z]+(?:'[a-z]+)?(?![\w@/\\]|\.\w)")
_SKIP_SPANS = re.compile(r"`[^`]*`|https?://\S+|www\.\S+|\S+@\S+|\\[A-Za-z]+(\{[^}]*\})?|\$[^$]*\$")


def available() -> bool:
    return shutil.which("aspell") is not None


def _distance(a: str, b: str) -> int:
    """Damerau-Levenshtein (adjacent swaps count once: teh -> the is 1)."""
    d = [[0] * (len(b) + 1) for _ in range(len(a) + 1)]
    for i in range(len(a) + 1):
        d[i][0] = i
    for j in range(len(b) + 1):
        d[0][j] = j
    for i in range(1, len(a) + 1):
        for j in range(1, len(b) + 1):
            cost = a[i - 1] != b[j - 1]
            d[i][j] = min(d[i - 1][j] + 1, d[i][j - 1] + 1, d[i - 1][j - 1] + cost)
            if i > 1 and j > 1 and a[i - 1] == b[j - 2] and a[i - 2] == b[j - 1]:
                d[i][j] = min(d[i][j], d[i - 2][j - 2] + 1)
    return d[-1][-1]


@lru_cache(maxsize=1)
def _own_vocabulary() -> frozenset:
    """Words in the owner's documents and slides (twice or more): their technical vocabulary.
    Not their chat messages, which is where the typos come from."""
    try:
        from . import style
        items = style._load_corpus()
    except Exception:
        return frozenset()
    from collections import Counter
    c = Counter(w.lower() for it in items if it.get("kind") in ("document", "slides")
                for w in re.findall(r"[A-Za-z']+", it.get("text", "")))
    return frozenset(w for w, n in c.items() if n >= 2)


def _suggestions(words: list[str]) -> dict[str, list[str]]:
    """Words wrong in both US and British English, with aspell's US suggestions."""
    us = _aspell(words, "en_US")
    gb = _aspell(list(us), "en_GB") if us else {}
    return {w: s for w, s in us.items() if w in gb}


def _aspell(words: list[str], lang: str) -> dict[str, list[str]]:
    """aspell's pipe mode: '&' lines carry suggestions, '*' is correct, '#' has none."""
    if not words:
        return {}
    try:
        out = subprocess.run(["aspell", "-a", f"--lang={lang}", "--sug-mode=normal"],
                             input="".join(f"^{w}\n" for w in words), capture_output=True,
                             text=True, timeout=20).stdout
    except (OSError, subprocess.SubprocessError):
        return {}
    res = {}
    for line in out.splitlines():
        if line.startswith("& "):
            head, _, sugg = line.partition(": ")
            res[head.split()[1]] = [s.strip() for s in sugg.split(",")]
        elif line.startswith("# "):
            res[line.split()[1]] = []
    return res


def _pick(word: str, sugg: list[str]) -> str | None:
    bare = word.replace("'", "")
    if any(s.replace("'", "").lower() == bare for s in sugg[:6]):
        return None                        # "dont" -> "don't", "im" -> "I'm": the owner's casual form
    for s in sugg[:3]:
        if s.lower() != s or " " in s or "-" in s:
            continue                       # a name or a split word: not a typo fix
        if word.startswith(s.replace("'", "")):
            return None                    # run-together words ("algorithmto", "wheni"): dropping the
                                           # end would drop a word, so leave it
        if len(word) <= 4:                 # short words are mostly acronyms (ekf, imu): only swaps
            swapped = len(s) == len(word) and sorted(s) == sorted(word) and _distance(word, s) == 1
            return s if swapped else None
        if s[0] == word[0] and _distance(word, s) <= 2:   # typos almost never hit the first letter
            return s
        return None                        # best suggestion is far off: probably a real word aspell lacks
    return None


def _context(text: str, word: str, around: int = 6) -> str:
    """The flagged word with a few whole words either side."""
    words = text.split()
    for n, w in enumerate(words):
        if re.sub(r"[^\w']", "", w) == word:
            return " ".join(words[max(0, n - around): n + around + 1])
    return word


def _confirm(text: str, changes: dict[str, str]) -> dict[str, str]:
    """Second opinion from the local model: it corrects the phrase on its own, and a fix is kept only
    if it made the same change. (Asked yes/no, a 4B model is unreliable; asked to correct, it got
    15 of 15 typos and technical terms right in testing.) Local only: private=True."""
    from . import llm
    if not llm.local_configured():
        return {}
    ok = {}
    for w, r in changes.items():
        # one doubtful word per question: the others are shown already corrected (several typos
        # in one phrase make a small model skip some)
        others = [k for k in changes if k != w]
        shown = re.sub(r"\b(" + "|".join(map(re.escape, others)) + r")\b", lambda m: changes[m.group(1)],
                       text) if others else text
        for around in (3, 7):              # a short and a longer view; either one agreeing is enough
            try:
                out = llm.ask("chat", "Fix only spelling mistakes in this text. Keep technical terms, "
                              "names, lowercase and slang exactly as written. Return only the text.\n\n"
                              + _context(shown, w, around), effort="low", max_tokens=80, private=True,
                              temperature=0)
            except Exception:
                break                       # can't check: leave the word as written
            words = set(re.findall(r"[a-z']+", out.lower()))
            if r.lower() in words and w not in words:
                ok[w] = r
                break
    return ok


def fix(text: str, keep: str = "", confirm: bool = True) -> tuple[str, list[tuple[str, str]]]:
    """Return (corrected text, [(wrong, right), ...]). `keep`: extra text whose words are
    accepted as they are (the request, the examples). confirm=False skips the model check."""
    if not text or not available():
        return text, []
    masked = _SKIP_SPANS.sub(lambda m: " " * len(m.group(0)), text)
    found = {m.group(0) for m in _WORD.finditer(masked) if len(m.group(0)) >= 3}
    allowed = _own_vocabulary() | {w.lower() for w in re.findall(r"[A-Za-z']+", keep)}
    found = sorted(w for w in found if w not in allowed)
    changes = {}
    for w, sugg in _suggestions(found).items():
        if (s := _pick(w, sugg)):
            changes[w] = s
    if changes and confirm:
        changes = _confirm(text, changes)
    if not changes:
        return text, []
    out, done = [], []
    pos = 0
    for m in _WORD.finditer(masked):
        w = m.group(0)
        if w in changes:
            out.append(text[pos:m.start()])
            out.append(changes[w])
            pos = m.end()
            if (w, changes[w]) not in done:
                done.append((w, changes[w]))
    out.append(text[pos:])
    return "".join(out), done

# Cups_Y1106
