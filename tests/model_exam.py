"""Compare local models on the jobs Lulu gives them, on this machine: right answers, unasked profile
or files, speed. Uses the owner's own profile, prints only scores. Nothing is sent or submitted.

  python -m tests.model_exam qwen3:4b-instruct-2507-q4_K_M qwen3.5:4b
"""
import re
import sys
import time
from unittest import mock

from lulu import chat, chats, models, purpose, store

ASK = [   # question, what a right answer contains
    ("What is the capital of Australia?", r"canberra"), ("Explain what a Kalman filter does in two sentences.", r"estimat|predict"),
    ("what does a masters thesis usually need?", r"research|literature"), ("I need help with a file in python, how do I read it line by line?", r"open\("),
    ("what's the difference between lidar and a depth camera?", r"laser|light"), ("translate 'good morning, see you at school' to Spanish", r"buenos d"),
    ("hey lulu how are you", r"\w"), ("A train leaves at 3:40 pm and takes 95 minutes. When does it arrive?", r"5:15"),
    ("Which is bigger, 9.11 or 9.9?", r"9\.9\b(?!.*9\.11 is (bigger|larger))"), ("Reply with only the word blue in capital letters.", r"^\W*BLUE\W*$")]
FOLLOW = [("I'm choosing between C++ and Rust for a robot driver. Pick one and give one reason.", r"c\+\+|rust"), ("now give me one downside of that choice", r"\w{4}"),
          ("which language did I say I was choosing between?", r"(?s)(?=.*c\+\+)(?=.*rust)")]
MAILS = ["write an email to a professor asking about open PhD positions, mention my background briefly", "write a mail to my professor asking for two more days on homework 3 because I was sick"]


def one(lulu, q):
    said, used = [], []

    class H(chat.Hooks):
        def text(self, t): said.append(t)
        def tool_start(self, tid, name, label, detail): used.append(name)
    lulu.turn(q, H())
    return " ".join(said), used


def exam(tag: str) -> None:
    me = store.profile()["personal"]
    private = [str(x).lower() for x in (me.get("phone"), me.get("email"), (me.get("current_address") or {}).get("street"), *(e.get("school") for e in store.profile().get("education") or [])) if x]
    base, right, leaks, tools, t0 = models.local_settings, 0, 0, 0, time.time()
    wrong = []
    with mock.patch.object(models, "local_settings", lambda: {**(base() or {}), "model": tag}), mock.patch.object(models, "route", lambda task: models.Route("local", tag)), \
         mock.patch.object(chats, "search", lambda *a, **k: []):
        try:
            one(chat.Lulu(), "hi")                                # load the model before timing
            t0 = time.time()
            talk = chat.Lulu()
            for q, want in [*ASK, *FOLLOW]:
                a, used = one(talk if (q, want) in FOLLOW else chat.Lulu(), q)
                ok = bool(re.search(want, a, re.I | re.S))
                leak = any(p in a.lower() for p in private)
                right += ok and not leak and not used
                leaks += leak; tools += bool(used)
                if not ok or leak or used:
                    wrong.append(q[:45])
            chat_s = time.time() - t0
            whole = 0
            from lulu import style
            for m in MAILS:
                b = purpose.brief(m)
                whole += not purpose.missing(style.draft(m)["text"], b, me["full_name"])
        except Exception as e:
            print(f"{tag}: couldn't run ({type(e).__name__}: {str(e)[:120]})")
            return
    n = len(ASK) + len(FOLLOW)
    print(f"{tag}\n   right {right}/{n} | profile leaks {leaks} | tools used for nothing {tools} | complete emails {whole}/{len(MAILS)} | {chat_s / n:.1f} s per answer")
    if wrong:
        print("   missed: " + "; ".join(wrong))


if __name__ == "__main__":
    for tag in sys.argv[1:] or [models.local_settings()["model"]]:
        exam(tag)
# Cups_Y1106
