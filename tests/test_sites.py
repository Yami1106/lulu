"""Copies of today's career sites (lulu/sitegen.py), applied to end to end by the made-up applicant:
every job in its own block (Add, Add Another, pop-ups), dates in each site's style, the current job
left without an end date, descriptions within the box's limit, nothing asked that the profile knows.

  python -m tests.test_sites            all of them
  python -m tests.test_sites paycor     one kind of site
"""
import sys

from lulu import formgym, sitegen

CASES = [("workday", 2), ("greenhouse", 3), ("smartrec", 7), ("successf", 4), ("icims", 5), ("taleo", 6), ("paycor", 1), ("paycor", 6), ("embedded", 1), ("sapdoor", 1), ("sapdoor", 2), ("adpdoor", 1)]


def main():
    assert sitegen.desc_ok("Built a demo.", "Built a demo. Then more.", 20) and not sitegen.desc_ok("Built a de", "Built a demo. Then more.", 10)
    assert all(len(j := sitegen.jobs_for(s)) >= 1 and all(sitegen._ym(x["start"]) for x in j) for s in range(50))
    for fam, seed in [c for c in CASES if c[0] in (sys.argv[1:] or [c[0]])]:
        site = sitegen.Site(seed, fam)
        sent, err = formgym.apply_site(site)
        bad = [f"{w}: sent {h!r}" for w, ok, h in site.check(sent or {}) if not ok]
        assert sent is not None and not bad, (fam, err, bad)
        print(f"{fam:11} {len(site.jobs)} jobs, {len(site.checks)} checks right")
    print("sites ok: every job, date and description where each site wants it")


if __name__ == "__main__":
    main()
# Cups_Y1106
