"""Mail import filtering with made-up messages (no real mail). Run: python -m tests.test_mail_import"""
import json
import re
import tempfile
from pathlib import Path

from lulu import confidential, mail_import, style

ME = {"alex@example.edu"}
BODY = ("Thanks for the notes from today, I went through all of them and updated the planner so the "
        "robot replans when the gripper slips. Can we go over it on Thursday after the lab meeting?")


def msg(subject, sender, recips, body=BODY, thread="", topic="", headers="", folder="/Inbox"):
    return {"folder": folder, "subject": subject, "topic": topic or subject.lower(), "thread": thread,
            "sender": sender, "sender_name": "", "recipients": recips, "names": "", "headers": headers,
            "date": "2026-11-02", "body": body}


def main():
    confidential._RE = re.compile("secretclient", re.I)        # stand-in protected keyword
    mail_import.persona._load = lambda: {"style": {"common_domains": ["example.edu"]}}
    msgs = [
        msg("SecretClient kickoff", "alex@example.edu", ["owner@acme-bakery.com"], thread="t1", folder="/Sent Items"),
        msg("Menu photos", "owner@acme-bakery.com", ["alex@example.edu"], thread="t9"),           # same org
        msg("Re: photos for the site", "pat@example.edu", ["alex@example.edu"], thread="t1"),     # same thread
        msg("Invoice", "billing@acme-bakery.com", ["alex@example.edu"], thread="t7"),             # same domain
        msg("Lab meeting", "pat@example.edu", ["alex@example.edu"], thread="t2"),                 # normal
        msg("Planner update", "alex@example.edu", ["prof@example.edu"], thread="t3", folder="/Sent Items",
            body=BODY + " Call me at 212-555-0123 or write to alex.personal@gmail.com.\n\nBest,\nAlex"),
        msg("Your weekly digest", "news@service.com", ["alex@example.edu"], headers="List-Unsubscribe: <x>"),
        msg("ok", "alex@example.edu", ["pat@example.edu"], body="ok thanks", folder="/Sent Items"),
    ]
    prot, why = mail_import.protected_filter(msgs, ME)
    assert prot[:4] == [True, True, True, True] and prot[4:] == [False] * 4, prot
    assert why == {"protected: keyword": 1, "protected: same people/organisation": 2,
                   "protected: same conversation": 1}, why
    # a big shared domain (the owner's university) never makes everyone protected
    assert not prot[4] and "example.edu" not in {d for d in [mail_import._domain(a) for a in ME]} - {"example.edu"}

    items, bwhy = mail_import.build_items(msgs, prot, ME)
    labels = {i["subject"]: i["label"] for i in items}
    assert labels == {"Lab meeting": "human", "Planner update": "mine"}, labels
    assert bwhy == {"newsletter / automated / no-reply": 1, "too short / too long": 1}, bwhy
    mine = next(i for i in items if i["label"] == "mine")
    assert "[phone]" in mine["text"] and "[email]" in mine["text"]
    assert "555-0123" not in mine["text"] and "gmail.com" not in mine["text"]
    assert all(i["local_only"] and i["source"] == mail_import.SOURCE for i in items)
    assert all("secretclient" not in (i["text"] + i["subject"]).lower() for i in items)
    # quoted messages go to whoever wrote them, with Outlook's blank lines in the header or not
    q = ("Sounds good, see you Thursday then.\n\n{f}\n\nSent: Monday, November 2, 2026 9:00 AM\n\nTo: Kim <kim@example.edu>\n\n"
         "Subject: Robot arm\n\nCould you hold the arm for me until noon? I need it for the demo.")
    conv = [msg("Re: Robot arm", "kim@example.edu", ["alex@example.edu"], body=q.format(f="From: Alex <alex@example.edu>")),
            msg("Re: Robot arm", "alex@example.edu", ["kim@example.edu"], body=q.format(f="From: Sam <sam@example.edu>").replace("\n\nSent", "\nSent")),
            msg("Re: Robot arm", "alex@example.edu", ["kim@example.edu"], body=q.format(f="From: Owner <owner@acme-bakery.com>"))]
    got = mail_import.split_quoted([*msgs, *conv], [*prot, False, False, False], ME)
    assert [g["sender"] for g in got] == ["alex@example.edu", "sam@example.edu"], got     # the protected client's quote is skipped
    assert all("Sounds good" not in g["body"] and "hold the arm" in g["body"] for g in got)
    outer, _ = mail_import.build_items(conv, [False] * 3, ME)
    assert outer and all("hold the arm" not in i["text"] and "From:" not in i["text"] for i in outer)
    # the server's merge: replaces old mail only, filters again, is a no-op the second time
    with tempfile.TemporaryDirectory() as d:
        saved = style.STYLE_DIR, style.CORPUS, style.PROFILE
        style.STYLE_DIR, style.CORPUS, style.PROFILE = Path(d), Path(d) / "corpus.jsonl", Path(d) / "profile.json"
        try:
            it = lambda id, label, text, source=mail_import.SOURCE, kind="email": {
                "id": id, "label": label, "text": text, "source": source, "kind": kind, "subject": "Hi", "words": 9,
                "local_only": True, "audience": "general", "date": ""}
            style._save_corpus([it("p", "mine", "server prompt", "prompts", "prompt"), it("old", "mine", "stale copy"), it("odoc", "mine", "stale page", "downloads", "document")])
            sent = "\n".join(json.dumps(x) for x in [it("a", "mine", "my own mail"), it("b", "human", "their mail"),
                              it("c", "mine", "about SecretClient"), it("d", "mine", "my passport number is here"),
                              it("doc", "mine", "my report", "downloads", "document"), it("lp", "mine", "laptop chat", "prompts", "prompt")])
            assert style.merge_from_laptop(sent) == 3 and style.merge_from_laptop(sent) is None
            assert {i["id"] for i in style._load_corpus()} == {"p", "a", "b", "doc"}
            assert style.profile()["samples"]["emails"] == 1                 # human tone isn't the owner's voice
        finally:
            style.STYLE_DIR, style.CORPUS, style.PROFILE = saved
    print("mail import ok: keyword/people/domain/thread layers, shared domains spared, newsletters and "
          "short mail dropped, sent = mine, inbox = human tone, addresses/phones redacted, local-only")


if __name__ == "__main__":
    main()
# Cups_Y1106
