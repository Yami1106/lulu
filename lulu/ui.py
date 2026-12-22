"""How Lulu talks to you while a task runs: status lines and questions.

In the chat window, questions appear as buttons; in a terminal, as typed prompts.
With nobody there (scheduled daily run), every question is answered "no".
"""
from __future__ import annotations

import sys

_bridge = None   # set by the chat window server: has .emit(event) and .ask(event) -> answer


def use_window(bridge) -> None:
    global _bridge
    _bridge = bridge


def interactive() -> bool:
    return _bridge is not None or bool(sys.stdin and sys.stdin.isatty())


def say(text: str) -> None:
    if _bridge:
        _bridge.emit({"type": "info", "text": text})
    else:
        print(text)


def document(meta: dict, path) -> None:
    """Hand the owner a file: a card in the chat window, its location in a terminal."""
    if _bridge:
        _bridge.emit({"type": "document", "doc": meta})
    else:
        print(f"{meta['name']}: {path}")


def confirm(question: str, detail: str = "", yes: str = "Yes", no: str = "No", image: str = "") -> bool:
    """A yes/no question. Default (or nobody at the keyboard) is no.
    image: optional data: URL (e.g. a screenshot of a filled form) shown with the question."""
    if _bridge:
        return _bridge.ask({"kind": "yesno", "question": question, "detail": detail,
                            "yes": yes, "no": no, **({"image": image} if image else {})}) == "yes"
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
    if _bridge:
        ans = _bridge.ask({"kind": "multi", "question": question, "detail": detail,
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


def wait_for_you(message: str, button: str = "Done") -> None:
    """Pause until you've done something yourself (log in, fix a field...)."""
    if _bridge:
        _bridge.ask({"kind": "continue", "question": message, "yes": button})
    elif interactive():
        input(f"{message} Press Enter when done... ")
# Cups_Y1106
