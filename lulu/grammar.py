"""Spelling and grammar checks on the emails and documents Lulu writes. Rule-based, no AI.

Two passes, in this order, on every draft_in_my_style / rewrite_in_my_style result:
  1. spelling (lulu/spelling.py): aspell proposes a fix, and it is applied only when
     LanguageTool's own dictionary makes the same correction (two dictionaries must agree);
  2. grammar (this module): LanguageTool's hand-written rules, limited to clear mistakes:
     agreement, a/an, confused words (their/there), doubled words, a lowercase "i", sentence
     capitals and punctuation slips. Style, wordiness, formality and tone rules are never used,
     so the owner's voice stays as it is.
A change is made only when the rule offers exactly one replacement; anything else is reported
back ("grammar_left") instead of guessed. Code, URLs, email addresses and LaTeX are not touched,
and neither are words from the request (names, terms).

LanguageTool runs as a local Java program on this machine (installed by language_tool_python
into ~/.cache/language_tool_python); its public web service is never used, so text never leaves
the machine. It starts on first use and stops after 10 idle minutes to give the memory back.
Without Java or the package, nothing is changed.
"""
from __future__ import annotations

import re
import threading
import time

IDLE_SECONDS = 600
LANGUAGE = "en-US"

# What the grammar pass may fix. Categories are LanguageTool's; STYLE, REDUNDANCY,
# PLAIN_ENGLISH, COLLOQUIALISMS, TYPOGRAPHY (quotes, dashes) and the like are left out on purpose.
FIX_CATEGORIES = {"GRAMMAR", "CONFUSED_WORDS", "CASING", "PUNCTUATION", "MISC"}
FIX_RULES = {"I_LOWERCASE", "COMMA_PARENTHESIS_WHITESPACE", "DOUBLE_PUNCTUATION"}
NEVER_RULES = {"WHITESPACE_RULE", "EN_QUOTES", "DASH_RULE", "PUNCTUATION_PARAGRAPH_END",
               "EN_UNPAIRED_BRACKETS", "EN_UNPAIRED_QUOTES"}
NEVER_ISSUE_TYPES = {"style", "locale-violation", "register", "inconsistency"}   # British spellings stay

# Spans no check may touch: fenced and inline code, LaTeX, URLs, email addresses.
SKIP = re.compile(r"```.*?```|`[^`]*`|\$\$.*?\$\$|\$[^$\n]*\$|\\\(.*?\\\)|\\\[.*?\\\]"
                  r"|\\[A-Za-z]+(\{[^}]*\})?|https?://\S+|www\.\S+|\S+@\S+", re.S)

_lock = threading.Lock()
_tool = None
_last_use = 0.0
_reaper = None


def available() -> bool:
    try:
        import language_tool_python  # noqa: F401
    except ImportError:
        return False
    import shutil
    return shutil.which("java") is not None


def _get():
    """The local LanguageTool, started on first use (a few seconds). Call with _lock held."""
    global _tool, _last_use, _reaper
    if _tool is None:
        import language_tool_python
        _tool = language_tool_python.LanguageTool(LANGUAGE)     # local server, never remote_server
        if _reaper is None:
            _reaper = threading.Thread(target=_reap, name="languagetool-idle", daemon=True)
            _reaper.start()
    _last_use = time.time()
    return _tool


def _reap():
    global _tool
    while True:
        time.sleep(60)
        with _lock:
            if _tool is not None and time.time() - _last_use > IDLE_SECONDS:
                try:
                    _tool.close()
                except Exception:
                    pass
                _tool = None


def matches(text: str) -> list:
    """All LanguageTool matches for text ([] if it can't run)."""
    if not text.strip() or not available():
        return []
    try:
        with _lock:
            return _get().check(text)
    except Exception:
        return []


def _skipped(text: str) -> list[tuple[int, int]]:
    return [m.span() for m in SKIP.finditer(text)]


def _inside(spans, a: int, b: int) -> bool:
    return any(s < b and a < e for s, e in spans)


def _wanted(m) -> bool:
    if m.rule_id in NEVER_RULES or m.rule_id.startswith("MORFOLOGIK_RULE"):
        return False                       # spelling is the first pass's job
    if (m.rule_issue_type or "") in NEVER_ISSUE_TYPES:
        return False
    return m.rule_id in FIX_RULES or m.category in FIX_CATEGORIES


def _one_pass(text: str, keep: set) -> tuple[str, list[tuple[str, str]], list[str]]:
    found = [m for m in matches(text) if _wanted(m)]
    spans = _skipped(text) if found else []
    edits, left = [], []
    for m in found:
        a, b = m.offset, m.offset + m.error_length
        bad = text[a:b]
        if _inside(spans, a, b):
            continue
        if m.category == "CASING" and bad.lower() in keep and bad.lower() != "i":
            continue                       # a name or term written this way in the request
        repl = [r for r in m.replacements if r != bad]
        if len(repl) == 1:
            edits.append((a, b, repl[0]))
        else:
            hint = f" ({' / '.join(repl[:3])}?)" if repl else ""
            left.append(f"\"{bad.strip()}\": {m.message}{hint}")
    out, end, done = text, len(text) + 1, []
    for a, b, r in sorted(edits, reverse=True):          # from the end so offsets stay right
        if b > end:
            continue                                     # overlaps a fix already made
        done.append((text[a:b], r))
        out = out[:a] + r + out[b:]
        end = a
    return out, list(reversed(done)), left


def fix(text: str, keep: str = "") -> tuple[str, list[str], list[str]]:
    """Grammar pass. Returns (text, fixed, left): fixed like '"a" -> "an"' (with a count when it
    happened more than once); left are mistakes with no single clear fix (reported, not changed).
    A second round runs on the result, because one fix can expose another ("i has" -> "I has"
    -> "I have")."""
    kept = {w.lower() for w in re.findall(r"[A-Za-z']+", keep)}
    done, left = [], []
    for _ in range(2):
        text, step, left = _one_pass(text, kept)
        done += step
        if not step:
            break
    from collections import Counter
    c = Counter(done)
    fixed = [f"\"{a}\" -> \"{b}\"" + (f" (x{n})" if n > 1 else "")
             for (a, b), n in c.items()]
    return text, fixed, left[:6]


def proofread(text: str, keep: str = "") -> dict:
    """Both checks, spelling then grammar. keep: the request/original (its words are accepted)."""
    from . import spelling
    text, spelled, unsure = spelling.check(text, keep=keep)
    text, fixed, left = fix(text, keep=keep)
    return {"text": text, "spelling_fixed": [f"{a} -> {b}" for a, b in spelled],
            "spelling_unsure": unsure, "grammar_fixed": fixed, "grammar_left": left}


def summary(d: dict) -> str:
    """One line for the chat: what the checks changed or flagged."""
    parts = []
    if d.get("spelling_fixed"):
        parts.append("spelling fixed: " + ", ".join(d["spelling_fixed"]))
    if d.get("grammar_fixed"):
        parts.append("grammar fixed: " + "; ".join(d["grammar_fixed"]))
    if d.get("spelling_unsure"):
        parts.append("check spelling: " + ", ".join(d["spelling_unsure"]))
    if d.get("grammar_left"):
        parts.append("check grammar: " + "; ".join(d["grammar_left"]))
    return ("(Spelling and grammar check: " + " | ".join(parts) + ")") if parts else ""

# Cups_Y1106
