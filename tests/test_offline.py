"""Offline checks for Lulu: no Claude API calls. Run: python -m tests.test_offline"""
import json

from lulu import calendar_tool, export, grades, llm
from lulu.apply import Draft, Plan
from lulu.chat import TOOLS
from lulu.jobs import Openings
from lulu.research import Digest
from lulu.resume import EditPlan


def test_grades():
    d = grades.refresh()
    assert d["gpa"] == d["computed_cumulative_gpa"], d["issues"]
    assert grades.trunc2(31 / 8) == 3.87
    # the server has no Downloads folder of transcripts: the longest one among the documents, never a broken or missing file
    import tempfile
    from pathlib import Path
    from unittest import mock
    from lulu import library
    tmp = Path(tempfile.mkdtemp())
    for i in "abd":
        (tmp / i).write_bytes(b"x")
    docs = [{"id": i, "title": t, "kind": k} for i, t, k in [("b", "Unofficial transcript (sem 3)", "masters"), ("a", "Unofficial transcript (sem 1)", "masters"),
                                                            ("c", "Transcript, file missing", "masters"), ("d", "Broken transcript", "masters"), ("a", "Transcript", "school")]]
    size = {"a": 2, "b": 5}
    with mock.patch.object(grades, "GRADES_DIR", tmp / "none"), mock.patch.object(library, "FILES", tmp), mock.patch.object(library, "listing", lambda: docs), \
         mock.patch.object(grades, "parse", lambda p: {"semesters": [{"courses": [0] * size[p.name]}]}):
        assert grades.latest_transcript() == tmp / "b"
    print("grades ok:", d["gpa"], f"{len(d['semesters'])} semesters")


def test_schemas():
    for m in (Plan, Draft, Openings, Digest, EditPlan, calendar_tool.Events):
        s = llm._inline(m.model_json_schema())
        assert "$ref" not in json.dumps(s)
        assert s["additionalProperties"] is False
    ev = llm._inline(calendar_tool.Events.model_json_schema())
    assert "title" in ev["properties"]["events"]["items"]["required"]
    for t in TOOLS:
        assert "name" in t
    print("schemas ok")


def test_calendar():
    e = calendar_tool.Event(title="Advisor meeting", start="2026-12-22T15:00",
                            end="2026-12-22T16:00", location="Unity Hall", notes="")
    assert "20261222T200000Z" in calendar_tool.google_link(e)
    assert "outlook.office.com" in calendar_tool.outlook_link(e)
    p = calendar_tool.write_ics([e])
    assert "DTSTART:20261222T200000Z" in p.read_text()
    p.unlink()
    print("calendar ok")


def test_export():
    files = export.run()
    assert all(f.read_text(encoding="utf-8").strip() for f in files)
    print("export ok:", len(files), "files")


if __name__ == "__main__":
    test_grades(); test_schemas(); test_calendar(); test_export();
    print("ALL OFFLINE TESTS PASSED")
# Cups_Y1106
