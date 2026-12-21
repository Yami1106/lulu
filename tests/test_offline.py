"""Offline checks for Lulu: no Claude API calls. Run: python -m tests.test_offline"""
import json
from pathlib import Path

from lulu import calendar_tool, export, grades, llm
from lulu.apply import FIELDS_JS, FillPlan, Plan, _fill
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
    for m in (Plan, FillPlan, Openings, Digest, EditPlan, calendar_tool.Events):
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


def test_form_fill():
    from playwright.sync_api import sync_playwright
    form = Path(__file__).with_name("sample_form.html").resolve()
    with sync_playwright() as p:
        b = p.chromium.launch(channel="msedge", headless=True)
        page = b.new_page()
        page.goto(form.as_uri())
        fields = page.evaluate(FIELDS_JS)
        labels = {f["id"]: f["label"] for f in fields}
        byname = {f["name"]: f["id"] for f in fields}
        plan = FillPlan(is_application_form=True, ask_user=[], values=[
            {"id": byname["name"], "action": "fill", "value": "Test Person", "label": "Name"},
            {"id": byname["auth"], "action": "select", "value": "Yes", "label": "Authorized"},
            {"id": byname["resume"], "action": "upload_resume", "value": "", "label": "Resume"},
        ])
        report = _fill(page, plan, Path(__file__), Path(__file__))
        assert page.input_value('[name="name"]') == "Test Person"
        assert page.input_value('[name="auth"]') == "yes"
        assert all("✓" in r for r in report), report
        assert "Full name" in labels[byname["name"]]
        b.close()
    print("form fill ok:", len(fields), "fields found")


if __name__ == "__main__":
    test_grades(); test_schemas(); test_calendar(); test_export(); test_form_fill()
    print("ALL OFFLINE TESTS PASSED")
# Cups_Y1106
