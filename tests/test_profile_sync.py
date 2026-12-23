"""The laptop's profile and protected keywords reach the server, and forms use the new details.
Made-up data in a temp folder. Run: python -m tests.test_profile_sync"""
import json
import os
import sys
import tempfile
from pathlib import Path
from unittest import mock

import yaml

from lulu import answers as A, confidential, persona, store, style, vault
from tests import practice as P

OLD = "# mine\npersonal: {full_name: Alex Doe, pronouns: null, date_of_birth: null, nickname: Al}\neeo: {gender: Woman}\nlinks: {github: old}\n"
NEW = "# from the laptop\npersonal: {full_name: Alex Doe, pronouns: they/them, date_of_birth: null}\neeo: {gender: null}\nlinks: {github: new}\nexperience: [{title: Intern, company: Acme}]\n"
PRIVATE = "# this machine\nllm: {local: {model: tiny}}\nprotected:\n  label: secret   # a comment\n  patterns: ['alpha']\n"


def test_server_takes_them():
    tmp = Path(tempfile.mkdtemp())
    (tmp / "vault_passphrase").write_text("x")
    prof, priv, corpus = tmp / "profile.yaml", tmp / "private.yaml", tmp / "corpus.jsonl"
    prof.write_text(OLD), priv.write_text(PRIVATE)
    piece = lambda i, t: {"id": i, "label": "mine", "source": "chat", "kind": "prompt", "subject": "", "text": t}
    corpus.write_text("\n".join(json.dumps(piece(i, t)) for i, t in enumerate(["about robots", "the Beta  Project plan"])) + "\n")
    laptop = {"files": {"data/profile.yaml": NEW, "data/private.yaml": "llm: {local: {model: laptop}}\nprotected: {patterns: ['alpha', 'beta\\s+project', \"it''s\"]}\n"}, "secrets": {}}
    sealed, log = tmp / "vault.json", []
    sealed.write_text(json.dumps(vault.seal(laptop, "correct horse battery staple")))
    try:
        with mock.patch.multiple(vault, DATA=tmp, PROFILE_FILE=prof, VAULT=sealed, STYLE_VAULT=tmp / "none", passphrase=lambda: "correct horse battery staple"), \
                mock.patch.object(vault, "LAPTOP_FILES", ()), mock.patch.object(persona, "PRIVATE", priv), \
                mock.patch.multiple(style, STYLE_DIR=tmp, CORPUS=corpus, build_profile=lambda: None), mock.patch.dict(os.environ, {"CREDENTIALS_DIRECTORY": str(tmp)}):
            vault.catch_up(log.append)
            assert not any("failed" in x for x in log), log
            p = yaml.safe_load(prof.read_text())
            assert p["links"]["github"] == "new" and p["personal"]["pronouns"] == "they/them" and p["experience"]
            assert p["eeo"]["gender"] == "Woman" and p["personal"]["nickname"] == "Al", "answers only the server had are kept"
            assert (tmp / "profile.before_vault.yaml").read_text() == OLD
            mine = yaml.safe_load(priv.read_text())
            assert set(mine["protected"]["patterns"]) == {"alpha", r"beta\s+project", "it''s"} and mine["llm"]["local"]["model"] == "tiny"
            assert "# a comment" in priv.read_text() and confidential.is_confidential("our BETA project"), "in force at once, comments kept"
            assert "robots" in corpus.read_text() and "Beta" not in corpus.read_text()
            prof.write_text("personal: {full_name: Edited Here}\n")
            log.clear()
            vault.catch_up(log.append)                 # same vault again: this machine's edit stays
            assert "Edited Here" in prof.read_text() and not log, log
    finally:
        confidential.reload()


def test_forms_use_them():
    me = {**P.PROFILE, "skills": ["C++", "ROS2"], "personal": {**P.PROFILE["personal"], "languages": ["English", "Hindi"], "pronouns": "He/him", "date_of_birth": "2001-02-03", "relatives_at_employer": "None"},
          "eeo": {"gender": "Male", "race_ethnicity": "Asian", "disability": "No"}, "job_search": {"internship_start": "now", "full_time_start": "May 2027"}}
    with P.applicant(), mock.patch.object(store, "profile", lambda: me):
        F = A.facts()
        fld = lambda label, options=(), kind=None, required=True, **k: {"label": label, "options": list(options), "kind": kind or ("select" if options else "text"),
                                                                       "required": required, "name": "", "section": "", **k}
        q = lambda *a, **k: A.answer(fld(*a, **k), F, {"company": "Acme"})
        assert q("What languages do you speak?").value == "English, Hindi" and q("Skills").value == "C++, ROS2"
        assert q("Languages", ["Hindi", "French", "English"], "checks").value == ["Hindi", "English"]
        assert q("Which programming languages do you know?").value == "C++, ROS2" and q("Skills", kind="combo", required=False) is A.SKIP
        dis = ["Yes, I have a disability, or have had one in the past", "No, I do not have a disability and have not had one in the past", "I do not want to answer"]
        for label, opts, want in [("Gender", ["Male", "Female", "Decline"], 0), ("Race", ["White", "Asian (Not Hispanic or Latino)", "Decline"], 1), ("Disability status", dis, 1), ("Pronouns", ["She/Her", "He/Him/His"], 1)]:
            assert (a := q(label, opts)).value == want or A.choose(a.value, opts) == want, (label, a)
        assert q("Are you Hispanic or Latino?", ["Yes", "No"]) is A.ASK, "not said, so asked"
        # date of birth only where required; relatives answered only when asked plainly
        assert q("Date of birth").value == "02/03/2001" and q("Date of birth", kind="date").value == "2001-02-03" and q("Date of birth", required=False) is A.SKIP
        yn = ["Yes", "No"]
        assert q("Do you have any relatives employed here?", yn).value == "No" and q("List any family members who work at Acme").value == "None"
        for label in ("Do you have friends or relatives here?", "I confirm I have no relatives at Acme", "Is a family member a government official?", "Are you subject to a non-compete?", "Do you have any conflicts of interest?"):
            assert q(label, yn) is A.ASK, label
        # start dates: offered for the kind of job, never sent unasked
        start = lambda role, **k: A.suggestion(fld("When can you start?", **k), role)
        assert q("When can you start?") is A.ASK and start("Robotics Intern Internship") == "Immediately" and start("Robotics Engineer Full-time") == "May 2027"
        assert start("Robotics Intern", kind="date") == "2026-12-22" and start("Robotics Intern", placeholder="mm/dd/yyyy") == "12/22/2026"
        assert A.suggestion(fld("Preferred end date for the internship"), "Robotics Intern") == ""
        # only the year is known: used for a year, never turned into a month
        for f, want in [({"label": "From (Year)", "kind": "text"}, "2021"), ({"label": "Month", "kind": "select"}, ""), ({"label": "Start", "kind": "date"}, ""), ({"label": "MM/YYYY", "kind": "text"}, "")]:
            assert A.as_date("2021", f) == want, f


if __name__ == "__main__":
    test_server_takes_them()
    test_forms_use_them()
    print("ok: profile and keywords reach the server; forms use languages, skills, start dates and voluntary answers")
# Cups_Y1106
