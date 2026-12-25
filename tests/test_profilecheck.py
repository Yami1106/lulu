"""The private profile check: finds what's missing, and never shows, saves or sends an answer.

  python -m tests.test_profilecheck
"""
import contextlib
import copy
import io
import tempfile
from pathlib import Path
from unittest import mock

from lulu import profilecheck, store, vault

FULL = {
    "personal": {"full_name": "Zorblax Quimbleton", "preferred_name": "Zorb", "email": "zorblax@quimble.test", "phone": "555-010-9911", "citizenship": "Freedonia",
                 "current_address": {"street": "77 Wibble Way, Apt 9", "city": "Fooville", "state": "TX", "zip": "73301", "country": "United States"},
                 "date_of_birth": "1999-09-09", "relatives_at_employer": "None", "languages": ["Klingon"], "pronouns": "ze/zir"},
    "work_authorization": {"us_visa": "J-1 scholar", "authorized_to_work_in_us": "Yes, on a J-1", "requires_sponsorship_now_or_future": "Yes, later",
                           "us_person_itar_ear": "No", "willing_to_relocate": True},
    "eeo": {"gender": "Female", "race_ethnicity": "Asian", "veteran_status": "I am not a protected veteran", "disability": "No"},
    "links": {"linkedin": "https://www.linkedin.com/in/zorblaxq", "github": "https://github.com/zorblaxq", "portfolio": "https://zorblaxq.test"},
    "tests": {"gre": "not taken", "toefl_ielts": "TOEFL 113"}, "skills": ["Basketweaving"], "job_search": {"graduation_date": "May 2031"},
    "education": [{"degree": "M.S. in Wobbling", "school": "Wobble University", "gpa": "3.14/4.0", "start": "Aug 2029", "end": "May 2031 (expected)"}],
    "experience": [{"company": "Gizmonic", "title": "Tinkerer", "location": "Fooville, TX", "start": "Jan 2028", "end": "Mar 2028", "description": "Tinkered."}]}
SECRETS = ["zorb", "quimble", "9911", "freedonia", "wibble", "fooville", "73301", "1999", "klingon", "ze/zir", "j-1", "female", "asian,", "113", "basketweaving",
           "wobbl", "3.14", "2031", "gizmonic", "tinker"]


def run(profile, tmp, memory=None):
    """One night's check and one by hand; returns the findings and everything that came out anywhere."""
    sent, said = [], io.StringIO()
    with mock.patch.object(store, "profile", lambda: copy.deepcopy(profile)), mock.patch.object(store, "load", lambda name, default=None: (memory or {}) if name == "answers" else default), \
            mock.patch.object(profilecheck, "STATE", tmp / "check.json"), mock.patch.object(vault, "notify", lambda *a, **k: sent.append(" ".join(a))), \
            contextlib.redirect_stdout(said), contextlib.redirect_stderr(said):
        profilecheck.main(["--nightly"])
        profilecheck.main([])
        found = profilecheck.look()
    out = "\n".join([said.getvalue(), *sent, *(f.read_text(encoding="utf-8") for f in tmp.iterdir())]).lower()
    assert not [s for s in SECRETS if s in out], [s for s in SECRETS if s in out]
    return found, sent


def main():
    new = lambda: Path(tempfile.mkdtemp())
    tmp = new()
    found, sent = run(FULL, tmp)
    assert not found["missing"] and not found["unclear"] and found["once"] == ["Hispanic or Latino"], found
    assert not sent, "a full profile is no news on the first night"

    p = copy.deepcopy(FULL)
    p["tests"]["toefl_ielts"] = None
    p["education"][0]["start"] = "2029"
    p["personal"]["phone"] = None
    p["links"]["github"] = "zorblaxq"
    p["eeo"]["gender"] = None
    p["job_search"]["graduation_date"] = "May 2032"
    found, sent = run(p, tmp)
    assert set(found["missing"]) == {"phone number", 'TOEFL or IELTS score (or "not taken")', "master's: start month"}, found
    assert set(found["unclear"]) == {"GitHub link", "graduation year (two different ones in the profile)"}, found
    assert "gender" in found["once"] and len(sent) == 1, (found, sent)
    assert not run(p, tmp)[1], "the same list isn't sent twice"
    assert "gender" not in run(p, tmp, {"keys": {"gender": "Female"}})[0]["once"], "an answer she remembers counts"
    assert len(run(FULL, tmp)[1]) == 1, "filled in: said once"

    empty, _ = run({"personal": {}}, new())                      # an empty profile is a list, not a crash
    assert len(empty["missing"]) > 20, empty

    err = io.StringIO()                                          # an error must not quote the profile
    with mock.patch.object(profilecheck, "look", side_effect=ValueError("Zorblax 1999-09-09")), contextlib.redirect_stdout(err), contextlib.redirect_stderr(err):
        try:
            profilecheck.main([])
            raise AssertionError("should have stopped")
        except SystemExit as e:
            assert "ValueError" in str(e) and "Zorblax" not in str(e) + err.getvalue()
    print("profile check ok: finds the gaps, tells once, and no answer is shown, saved or sent")


if __name__ == "__main__":
    main()
# Cups_Y1106
