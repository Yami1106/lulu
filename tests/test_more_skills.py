"""The owner's longer skill list counts when matching a posting and ticking boxes, but isn't typed into a Skills box.

  python -m tests.test_more_skills
"""
from unittest import mock

from lulu import answers as A, store, tailor
from tests import practice as P


def main():
    me = {**P.PROFILE, "skills": ["C++"], "skills_more": {"tools": ["Tableau", "PDDL"], "empty": None}}
    with P.applicant(), mock.patch.object(store, "profile", lambda: me):
        assert store.more_skills() == ["Tableau", "PDDL"] and "Tableau" in tailor._elsewhere()
        F = A.facts()
        box = {"label": "Skills", "kind": "checks", "options": ["C++", "Tableau", "Rust"], "required": True, "name": "", "section": ""}
        assert A.answer(box, F, {}).value == ["C++", "Tableau"], "never one that isn't theirs"
        assert A.answer({**box, "kind": "text", "options": []}, F, {}).value == "C++"
    with P.applicant():
        assert store.more_skills() == []
    print("more skills ok: matched and ticked, never typed out, nothing added that isn't the owner's")


if __name__ == "__main__":
    main()

# Cups_Y1106
