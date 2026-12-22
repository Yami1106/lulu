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
