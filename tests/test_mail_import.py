"""Mail import filtering with made-up messages (no real mail). Run: python -m tests.test_mail_import"""
import re

from lulu import confidential, mail_import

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
    assert labels == {"Lab meeting": "reference", "Planner update": "mine"}, labels
    assert bwhy == {"newsletter / automated / no-reply": 1, "too short / too long": 1}, bwhy
    mine = next(i for i in items if i["label"] == "mine")
    assert "[phone]" in mine["text"] and "[email]" in mine["text"]
    assert "555-0123" not in mine["text"] and "gmail.com" not in mine["text"]
    assert all(i["local_only"] and i["source"] == mail_import.SOURCE for i in items)
    assert all("secretclient" not in (i["text"] + i["subject"]).lower() for i in items)
    print("mail import ok: keyword/people/domain/thread layers, shared domains spared, newsletters and "
          "short mail dropped, sent = mine, inbox = reference, addresses/phones redacted, local-only")


if __name__ == "__main__":
    main()
# Cups_Y1106
