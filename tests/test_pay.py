"""Start date and pay, filled without asking once the owner allows it; asked in every unclear case.

  python -m tests.test_pay
"""
import copy
from unittest import mock

from lulu import answers as A
from lulu import store
from tests import practice

INTERN, FULL = "Perception Intern Internship", "Robotics Engineer Full-time"


def main():
    p = copy.deepcopy(practice.PROFILE)
    p["job_search"] = {"internship_start": "now", "full_time_start": "May 2027", "start_date_ok": True, "pay": {"internship_hourly": 30, "full_time_yearly": 90000}}
    p["eeo"]["hispanic_latino"] = "No"

    def q(label, role=INTERN, posting="", kind="text", options=(), required=True):
        f = {"label": label, "kind": kind, "options": list(options), "required": required, "section": "", "name": "", "placeholder": ""}
        a = A.answer(f, A.facts(), {"company": "Acme", "country": "", "role": role, "posting": posting})
        return a.value if isinstance(a, A.Answer) else "ASK" if a is A.ASK else "SKIP" if a is A.SKIP else None

    with mock.patch.object(store, "profile", lambda: p), mock.patch.object(store, "load", lambda n, d=None: d), mock.patch.object(store, "today", lambda: "2026-12-22"):
        # pay
        assert q("Salary expectations") == "$30 per hour, flexible"
        assert q("Desired salary", FULL) == "$90,000 per year, flexible"
        assert q("Desired hourly rate", kind="number") == "30"
        assert q("Desired salary (USD)", FULL) == "90000"
        assert q("Salary expectations", posting="The hourly rate for our interns is 40 USD - 94 USD.") == "$40 per hour, flexible"
        assert q("Salary expectations", posting="Pay: $20.50 - $25/hr. We raised $150 million.") == "$25 per hour, flexible"
        assert q("Salary expectations", posting="Pay is $20-$71 an hour") == "$30 per hour, flexible"
        assert q("Desired salary", FULL, "Base salary $110K - $140K plus equity") == "$110,000 per year, flexible"
        assert q("Desired salary", FULL, "Base salary: $60,000 to $80,000. $500 stipend.") == "$80,000 per year, flexible"
        assert q("Expected compensation", kind="select", options=["$10 - $25", "$26 - $35", "$36 - $50"]) == "$26 - $35"
        assert q("Salary expectations", required=False) == "SKIP", "never offered where the form doesn't insist"
        three = [("Desired Compensation - Currency", ["USD - $", "AUD - $", "EUR - €"]), ("Desired Compensation - Frequency", ["Yearly", "Hourly"])]
        assert [q(l, r, kind="select", options=o) for r in (INTERN, FULL) for l, o in three] == ["USD - $", "Hourly", "USD - $", "Yearly"]
        assert q("Desired Compensation - Amount", kind="number") == "30" and q("Desired Compensation - Amount", FULL, kind="number") == "90000"
        assert q("Desired Compensation - Currency", kind="select", options=["CAD", "EUR"]) == "ASK" and q("Current salary - Frequency", kind="select", options=["Yearly", "Hourly"]) == "ASK"
        for label, role, posting in [("Current salary", INTERN, ""), ("Expected annual salary", INTERN, ""), ("Desired hourly rate", FULL, ""), ("Salary expectations", "PhD position PhD", ""),
                                     ("Salary expectations", INTERN, "Pay: 25-30 CAD per hour"), ("Expected salary in EUR", FULL, ""), ("Is the salary range acceptable to you?", INTERN, ""),
                                     ("Minimum salary you would accept", FULL, ""), ("Salary expectations", "", ""), ("Desired pay", "Engineer Contract", "")]:
            assert q(label, role, posting) == "ASK", (label, role, posting, q(label, role, posting))
        # start
        assert q("Earliest start date") == "Immediately"
        assert q("Earliest start date", kind="date") == "2026-12-22"
        assert q("Earliest start date", "Perception Intern, Summer 2027 Internship", kind="date") == "2027-06-15"
        assert q("When can you start?", FULL) == "May 2027"
        for label, role in [("Internship end date", INTERN), ("Can you start on June 1?", INTERN), ("Earliest start date", "PhD position PhD")]:
            assert q(label, role) in ("ASK", None), (label, q(label, role))   # None: no rule, so the owner sees it
        assert q("Start date", required=False) == "SKIP"
        # ethnicity
        assert q("Are you Hispanic or Latino?", kind="select", options=["Yes", "No", "Decline to self-identify"]) == "No"
        # no permission in the profile: asked, as before
        del p["job_search"]["pay"], p["job_search"]["start_date_ok"]
        assert q("Salary expectations") == "ASK" and q("Earliest start date") == "ASK"
        # legal questions stay the owner's whatever the profile says
        for label in ["Have you ever been convicted of a felony?", "Do you consent to a background check?", "Are you subject to a non-compete agreement?"]:
            assert q(label, kind="radio", options=["Yes", "No"]) == "ASK", label
    print("pay and start date ok: filled where a form insists, inside the posted range, asked when unclear")


if __name__ == "__main__":
    main()
# Cups_Y1106
