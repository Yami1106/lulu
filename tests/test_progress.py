"""The Progress page's numbers and the application dates, from made-up records.

  python -m tests.test_progress
"""
import json
import tempfile
from pathlib import Path
from unittest import mock

from lulu import crew, doors, formgym, progress, store

SIX = {n: .8 for n in crew.JOBS}
NIGHT = {"night": "2030-01-02 00:06", "quick": False, "before": {"boxes": 1000, "right": 70, "unread": 10}, "drilled_forms": 400, "exam_rules_only": {"right": 75.0},
         "after": {"boxes": 100, "right": 80.0, "wrong": 5, "asked": 10, "blank": 5, "robot": 0, "unread": 0, "worst": [["gpa", 9], ["brand_new", 2]]},
         "learn": {"rows": 900, "kept": True, "crew": {"wordings": 50, "alone": {**SIX, "Haba": .9}, "talked": SIX, "together": .92, "answers_share": .7, "precision": .98, "talk": False, "kept": True}},
         "doors": {"buttons": 120, "exam": 40, "right": .9}, "fill": {"kinds": {"radio": [50.0, 10], "text": [100.0, 5]}},
         "portals": {"portals": 4, "got_in": 3, "sent": 3, "all_right": 2, "misses": ["secret page"]}, "sites": {"sites": {"workday": {"forms": 2, "sent": 0, "right": 1, "boxes": 9}}}, "walk": {"forms": 5, "sent": 4}}
LOG = """[2030-01-01 01:00:00] Start (train + export): 3 new messages
SFT: 100 train / 10 val examples; AI-written examples: 0
{'eval_loss': '1.9'}
[2030-01-01 01:30:00] Start (train + export): 3 new messages
SFT: 120 train / 12 val examples; AI-written examples: 0
{'eval_loss': '1.8', 'epoch': '1'}{'eval_loss': '1.7', 'epoch': '2'}
[2030-01-01 04:00:00] Test draft from lulu-style:
Dear Private Person
[2030-01-01 04:01:00] Rewrite check: 'private words' (facts kept)
[2030-01-01 04:01:00] Rewrite check: 'private words' (missing ['unwell'])
[2030-01-01 04:02:00] Done in 150 min.
[2030-01-02 01:00:00] Start (train + export): 1 new messages
[2030-01-02 01:10:00] FAILED: RuntimeError: no memory (kept the previous model)
"""


def main():
    tmp = Path(tempfile.mkdtemp())
    (tmp / "nights.jsonl").write_text(json.dumps(NIGHT) + "\n" + json.dumps({**NIGHT, "quick": True}) + "\n")
    (tmp / "log").write_text(LOG)
    (tmp / "board.json").write_text(json.dumps({"means": {"Private label": "gpa"}, "picks": {"a|b": ["Private pick"]}, "essays": [{"q": "q", "a": "Private essay"}]}))
    with mock.patch.object(formgym, "NIGHTS", tmp / "nights.jsonl"), mock.patch.object(formgym, "WORDINGS", tmp / "none"), mock.patch.object(progress, "STYLE_LOG", tmp / "log"), \
         mock.patch.object(crew, "BOARD", tmp / "board.json"):
        o = progress.overview()
        assert not any(w in json.dumps(o) for w in ("Private", "private words", "secret page")), "only numbers leave here"
        n, = o["nights"]                                         # a quick try is not a night
        assert n["outcome"] == {"boxes": 100, "right": 80, "asked": 10, "blank": 5, "wrong": 5} and n["hardest"][1]["name"] == "brand new" and n["sites"] == [{"name": "Workday", "forms": 2, "sent": 0}]
        c = {m["name"]: m for m in o["crew"]["members"]}
        assert list(c) == list(crew.JOBS) and c["Haba"]["score"] == 90 and c["Haba"]["own"][0]["right"] == 5 and c["Haba"]["own"][0]["of"] == 10 and c["Mel"]["own"] == [] and c["Haba"]["talked"] is None
        assert c["Doomking"]["own"][0]["right"] == 990 and c["Spirit"]["own"][0]["of"] == 4 and c["Lac"]["own"][0]["right"] == 2 and o["crew"]["learned"] == {"wordings": 1, "choices": 1, "essays": 1}
        a, b = o["style"]["nights"]                              # the cut-off start isn't one
        assert (a["examples"], a["off"], a["facts"], a["checks"], a["minutes"], a["ok"]) == (120, 1.7, 1, 2, 150, True) and not b["ok"] and b["off"] is None
    with mock.patch.object(formgym, "NIGHTS", tmp / "none"), mock.patch.object(formgym, "WORDINGS", tmp / "none"), mock.patch.object(progress, "STYLE_LOG", tmp / "none"), mock.patch.object(crew, "BOARD", tmp / "none"):
        o = progress.overview()                                  # a new computer: nothing yet, no error
        assert o["nights"] == [] and o["crew"]["night"] == "" and o["style"]["nights"] == []

    d = store.tracker_dates
    assert d({"Status": "Submitted 2030-01-02", "Notes": "Applied via Lulu; cover letter 2030-01-01_x. Sent without asking: all six"}) == {"Sent": "2030-01-02", "Date": "2030-01-02", "By": "alone"}
    assert d({"Status": "Rejected 2030-02-01", "Notes": "Applied via Lulu; was: Submitted 2030-01-02"}) == {"Sent": "2030-01-02", "Date": "2030-02-01", "By": "lulu"}
    assert d({"Status": "Not submitted 2030-01-03 (needs you: x)", "Notes": None}) == {"Sent": "", "Date": "2030-01-03", "By": ""}
    assert d({"Status": "Online test 2030-01-04, due 2030-01-09", "Notes": "was: Submitted 2030-01-02"})["Date"] == "2030-01-04"
    assert d({"Status": "Your call", "Notes": "posted 2029-11-01"}) == {"Sent": "", "Date": "", "By": ""}

    b = lambda t: {"text": t, "section": "Experience", "submit": False, "link": False}
    assert all(doors.wordless(b(t)) and doors.meaning(b(t)) == "" for t in ("📅", "✎", "⋮", "+", "")) and not any(doors.wordless(b(t)) for t in ("→", "Next", "下一步", "»"))
    print("progress ok: nights, the six, style training and application dates; only numbers, and pictures are never the way on")


if __name__ == "__main__":
    main()
# Cups_Y1106
