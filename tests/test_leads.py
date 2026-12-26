"""Today's job links (lulu/leads.py) with made-up lists: which jobs get in, in what order, and applying to several.

  python -m tests.test_leads
"""
import tempfile
import time
from pathlib import Path
from unittest import mock

from lulu import apply, boards, confidential, leads, router, store, ui

PROFILE = {"education": [{"degree": "M.S. Robotics"}], "work_authorization": {"us_person_itar_ear": "No", "requires_sponsorship_now_or_future": "Yes"}, "job_search": {}}


def row(title, company="Acme", place="Boston, MA", url="", days=1, **k):
    return {"title": title, "company_name": company, "locations": [place], "url": url or f"https://jobs.example.com/{company}/{title}".replace(" ", "-"),
            "date_posted": time.time() - days * 86400, "active": True, "is_visible": True, "sponsorship": "Other", "degrees": [], **k}


ROWS = [row("Machine Learning Intern", "Beta"), row("Perception Intern", url="https://job-boards.greenhouse.io/acme/jobs/1?utm_source=Simplify&ref=Simplify"),
        row("Perception Intern", "Closed", active=False), row("Perception Intern", "Old", days=90), row("Perception Intern", "Abroad", "Toronto, ON, Canada"),
        row("Perception Intern", "Citizens", sponsorship="U.S. Citizenship is Required"), row("Perception Intern", "Doctors", degrees=["PhD"]), row("PhD Robotics Intern", "Phd"),
        row("Senior Robotics Engineer", "Senior"), row("Accounting Intern", "Money"), row("Robotics Intern", "Past", terms=["Summer 2026"]), row("Robotics Intern", "Next", terms=["Summer 2027"]),
        row("Robotics Intern", "LinkedIn Only", url="https://www.linkedin.com/jobs/view/1"), row("Robotics Intern", "Zebra"), row("Robotics Intern", "Shield AI"),
        {"title": "broken"}, *[row(f"Robotics Intern {n}", "Many") for n in range(9)]]
BOARD = [{"company": "Acme", "role": "Perception Intern", "location": "Boston", "url": "https://boards.greenhouse.io/acme/jobs/1", "posted": "2026-12-20", "text": ""},
         {"company": "Gamma", "role": "SLAM Engineer", "location": "Remote", "url": "https://jobs.lever.co/gamma/1", "posted": "", "text": "We are unable to sponsor visas."}]


def main():
    tmp = Path(tempfile.mkdtemp())
    with mock.patch.object(store, "MEMORY", tmp), mock.patch.object(leads, "DIGESTS", tmp), mock.patch.object(store, "today", return_value="2026-12-25"), \
         mock.patch.object(store, "profile", return_value=PROFILE), mock.patch.object(leads, "LISTS", {"a": "u"}), mock.patch.object(leads, "_download", return_value=ROWS), \
         mock.patch.object(boards, "search", return_value=(BOARD, [])), mock.patch.object(store, "tracker_rows", return_value=[]) as tracked, \
         mock.patch.object(confidential, "is_confidential", lambda t: "zebra" in t.lower()), mock.patch.object(ui, "say"):
        got = leads.refresh()["links"]
        who = [x["company"] for x in got]
        assert sorted(who) == sorted(["Acme", "Next", "Many", "Many", "Many", "Beta", "Shield AI"]), who     # each of the others has one reason to be out
        assert who.index("Beta") > who.index("Next") and who[-1] == "Shield AI", who                          # robotics first, defense last
        assert "utm_" not in repr(got) and "linkedin.com" not in repr(got) and all(x["new"] for x in got)
        text = leads.report()
        assert "**7 open jobs for you** (7 new)" in text and "1. [" in text
        assert not any(x["new"] for x in leads.refresh()["links"])
        assert leads.pick("links 1-3, 5", 7) == [0, 1, 2, 4] and leads.pick("top 2", 7) == [0, 1] and leads.pick("all the links", 3) == [0, 1, 2] and leads.pick("9", 7) == []

        # one yes for the named jobs; a crash or a site that needs the owner doesn't end the batch
        first = leads.today()["links"][:4]
        outs = [f"Submitted: {first[0]['company']}; confirmed", "Stopped before finishing: a CAPTCHA", RuntimeError("boom"), "Skipped x: no visas"]
        with mock.patch.object(ui, "confirm", return_value=True) as ask, mock.patch.object(apply, "run", side_effect=outs) as run, mock.patch.object(ui, "stopped", return_value=False):
            r = leads.apply("1-4")
        assert ask.call_count == 1 and all(x["company"] in ask.call_args.kwargs["detail"] for x in first) and apply.sending_rule() in ask.call_args.kwargs["detail"]
        assert [c.args[0] for c in run.call_args_list] == [x["url"] for x in first] and [c.kwargs for c in run.call_args_list] == [{"prepare": True, "title": x["role"], "company": x["company"]} for x in first]
        assert r.startswith("1 of 4 submitted.") and "CAPTCHA" in r and "boom" in r, r
        left = [x["url"] for x in leads.today()["links"]]
        assert first[0]["url"] not in left and first[3]["url"] not in left and first[1]["url"] in left       # done ones leave, unfinished ones stay
        assert first[0]["url"] not in [x["url"] for x in leads.refresh()["links"]], "and don't come back"
        with mock.patch.object(ui, "confirm", return_value=False), mock.patch.object(apply, "run", side_effect=AssertionError("declined")):
            assert "declined" in leads.apply("1")
        with mock.patch.object(ui, "confirm", return_value=True), mock.patch.object(ui, "stopped", return_value=True), mock.patch.object(apply, "run", side_effect=AssertionError("stopped")):
            assert "Stopped by you" in leads.apply("all links")
        tracked.return_value = [{"Company": "Next", "Role": "Robotics Intern", "Link": ""}]
        assert "Next" not in [x["company"] for x in leads.refresh()["links"]], "already applied"
        with mock.patch.object(leads, "_download", side_effect=OSError), mock.patch.object(boards, "search", return_value=([], [])):
            assert leads.refresh()["links"] and leads.refresh()["failed"], "sources down: the last list stays"

    for q, w in [("apply to links 1-10", [*range(10)]), ("ok apply to the top 5", [*range(5)]), ("apply to all the links", [*range(60)]), ("apply to jobs 2, 4 and 7", [1, 3, 6]), ("apply to today's links 3 to 5", [2, 3, 4]),
                 ("start the first 3 jobs", [0, 1, 2])]:
        name, args = router.job_links(q) or ("", {"which": ""})
        assert name == "apply_to_links" and leads.pick(args["which"], 60) == w, (q, name, args)
    for q in ("show me today's job links", "give me job links", "any links to apply to?"):
        assert router.job_links(q) == ("job_links", {}), q
    # every field the owner named gets places, however many robotics jobs there are; empty places go to the best of the rest
    many = [row(t, f"{t}{n}") for t in ("Robotics Intern", "Deep Learning Intern", "Software Engineer Intern") for n in range(40)]
    with mock.patch.object(store, "MEMORY", Path(tempfile.mkdtemp())), mock.patch.object(leads, "DIGESTS", tmp), mock.patch.object(store, "profile", return_value=PROFILE), \
         mock.patch.object(store, "tracker_rows", return_value=[]), mock.patch.object(leads, "LISTS", {"a": "u"}), mock.patch.object(boards, "search", return_value=([], [])):
        for rows, want in ((many, [30, 18, 12]), (many[80:] + many[:5], [5, 0, 40])):
            with mock.patch.object(leads, "_download", return_value=rows):
                got = [leads.field(x["role"]) for x in leads.refresh()["links"]]
            assert [got.count(f) for f in leads.SHARE] == want and got == sorted(got, key=list(leads.SHARE).index), got
        assert not leads._fits("Senior Software Engineer", "A", "https://a.example/1") and leads._fits("Data Scientist, New Grad", "A", "https://a.example/1")
    for q in ("don't apply to links 1-10", "should I apply to job 3?", "apply to https://x.example/jobs/1", "apply to it", "apply to all jobs at Acme that you like", "fix the link in my resume", "try again", "prepare 2 emails"):
        assert (router.job_links(q) or ("",))[0] != "apply_to_links", q
    print("job links ok: only fitting open jobs, best first, no LinkedIn, one yes for a batch, finished ones leave the list")


if __name__ == "__main__":
    main()

# Cups_Y1106
