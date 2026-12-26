"""How Lulu talks to you while a task runs: status lines and questions.

In the chat window, questions appear as buttons; in a terminal, as typed prompts.
With nobody there (scheduled daily run), every question is answered "no".
"""
from __future__ import annotations

import sys
import threading
from contextlib import contextmanager

_default = None   # set by the chat window server: has .emit(event) and .ask(event) -> answer
_mine = threading.local()   # the chat whose task runs on this thread (several can run at once)


def use_window(bridge) -> None:
    global _default
    _default = bridge


def use_here(bridge) -> None:
    """Questions and messages from this thread go to this chat."""
    _mine.bridge = bridge


@contextmanager
def alone():
    """Work on this thread with nobody there: no question reaches a chat, and every one is answered "no"."""
    _mine.alone = True
    try:
        yield
    finally:
        _mine.alone = False


def carried(work):
    """`work`, for another thread: it belongs to the same chat, and is as alone, as this one."""
    bridge, by_itself = getattr(_mine, "bridge", None), is_alone()
    def run(*a, **k):
        _mine.bridge, _mine.alone = bridge, by_itself
        return work(*a, **k)
    return run


def is_alone() -> bool:
    return getattr(_mine, "alone", False)


def _window():
    return None if is_alone() else getattr(_mine, "bridge", None) or _default


def interactive() -> bool:
    return not is_alone() and (_window() is not None or bool(sys.stdin and sys.stdin.isatty()))


@contextmanager
def patience(first: float, then: float):
    """In a list of jobs, a question waits `first` seconds, not for ever; once one went unanswered the next wait
    `then`, until the owner answers again. Yields {"missed": how many went unanswered}."""
    w = _window()
    state = {"first": first, "then": then, "missed": 0, "away": False}
    if w:
        w.patience = state
    try:
        yield state
    finally:
        if w:
            w.patience = None


def unanswered() -> bool:
    """The last question ran out of time (patience): nobody said no."""
    p = getattr(_window(), "patience", None)
    return bool(p and p["away"])


def say(text: str) -> None:
    if is_alone():                              # the server's log is no place for the owner's answers
        return
    if _window():
        _window().emit({"type": "info", "text": text})
    else:
        print(text)


def preview(update: dict, picture: bytes = b"") -> None:
    """Show an application as it is being filled: `update` changes the live card with that id
    (status, page, one answer...), `picture` is the page right now (JPEG, never saved)."""
    if _window():
        _window().preview(update, picture)
    elif update.get("status") and not is_alone():
        print(update["status"])


def stopped() -> bool:
    """The owner pressed Stop in this chat."""
    w = _window()
    return bool(w and getattr(w, "stop", None) and w.stop.is_set())


def document(meta: dict, path) -> None:
    """Hand the owner a file: a card in the chat window, its location in a terminal."""
    if _window():
        _window().emit({"type": "document", "doc": meta})
    elif not is_alone():
        print(f"{meta['name']}: {path}")


def confirm(question: str, detail: str = "", yes: str = "Yes", no: str = "No", image: str = "", browser: str = "", tick=None) -> bool:
    """A yes/no question. Default (or nobody at the keyboard) is no.
    image: optional data: URL (e.g. a screenshot of a filled form) shown with the question."""
    if _window():
        return _window().ask({"kind": "yesno", "question": question, "detail": detail,
                            "yes": yes, "no": no, **({"image": image} if image else {}), **({"browser": browser} if browser else {})}, tick=tick) == "yes"
    if not interactive():
        return False
    if detail:
        print(detail)
    if image:
        import base64, tempfile
        f = tempfile.NamedTemporaryFile(suffix=".jpg", delete=False)
        f.write(base64.b64decode(image.split(",", 1)[1]))
        print(f"(Screenshot: {f.name})")
    return input(f"{question} (yes/no): ").strip().lower() in ("y", "yes")


def choose(question: str, options: list[str], detail: str = "") -> list[int]:
    """Pick any number of options; returns their indexes (empty = none)."""
    if _window():
        ans = _window().ask({"kind": "multi", "question": question, "detail": detail,
                           "options": options})
        return [i for i in ans if isinstance(i, int) and 0 <= i < len(options)] \
            if isinstance(ans, list) else []
    if not interactive():
        return []
    if detail:
        print(detail)
    for i, o in enumerate(options, 1):
        print(f"[{i}] {o}")
    ans = input(f"{question} (e.g. 1,3 / all / none): ").strip().lower()
    if ans in ("all", "a"):
        return list(range(len(options)))
    return [int(x) - 1 for x in ans.replace(" ", "").split(",")
            if x.isdigit() and 0 < int(x) <= len(options)]


def form(question: str, fields: list[dict], detail: str = "", send: str = "Use these answers", browser: str = "", tick=None, about: dict | None = None) -> dict | None:
    """Several questions at once. fields: {id, label, kind: text|long|select|multi, options, value, why, required}.
    Returns {id: answer}, or None if declined / nobody is there."""
    if _window():
        ans = _window().ask({"kind": "form", "question": question, "detail": detail, "fields": fields, "yes": send, "no": "Stop here",
                             **({"browser": browser} if browser else {}), **({"about": about} if about else {})}, tick=tick)
        if not isinstance(ans, dict):
            return None
        ok = {f["id"] for f in fields}
        return {k: v for k, v in ans.items() if k in ok and (isinstance(v, str) or isinstance(v, list) and all(isinstance(x, str) for x in v))}
    if not interactive():
        return None
    print(question)
    out = {}
    for f in fields:
        if f.get("options"):
            print("  options: " + " / ".join(f["options"][:30]))
        a = input(f"  {f['label']}" + (f" [{f['value']}]" if f.get("value") else "") + ": ").strip() or f.get("value") or ""
        out[f["id"]] = [x.strip() for x in a.split("|")] if f["kind"] == "multi" and a else a
    return out


def can_show_browser() -> bool:
    """The owner is in the app, where Lulu's browser can be shown and used."""
    return _window() is not None


def your_turn(message: str, pid: str, tick, detail: str = "") -> bool:
    """Show Lulu's browser in the app until the owner has done a step in it. `tick` keeps it live.
    Returns False if they can't or stopped."""
    return _window().ask({"kind": "browser", "question": message, "detail": detail, "browser": pid,
                          "yes": "Done, Lulu can go on", "no": "Stop here"}, tick=tick) == "yes"


def wait_for_you(message: str, button: str = "Done") -> None:
    """Pause until you've done something yourself (log in, fix a field...)."""
    if _window():
        _window().ask({"kind": "continue", "question": message, "yes": button})
    elif interactive():
        input(f"{message} Press Enter when done... ")
# Cups_Y1106
