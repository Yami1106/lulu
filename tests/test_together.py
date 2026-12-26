"""The laptop's features and the server's, in one go: a list of links -> a resume made for each job -> Spirit at the door ->
the form -> Lac's review -> the owner's yes. Each has its own tests; this is the join.

  python -m tests.test_together
"""
import json
import re
import tempfile
from contextlib import ExitStack
from pathlib import Path
from unittest import mock

from lulu import apply, confidential, leads, resume, store, tailor, ui
from tests import practice as P
from tests import test_tailor as TT

REAL = (tailor.for_job, tailor.knockouts)     # the practice applicant switches these off
JOB = "".join(f"<p>{x}</p>" for x in TT.POST.strip().splitlines()[2:])


def site(name, extra=JOB):
    s = P.Site(name)
    s.first = s.first.replace("in Boston.</p>", "in Boston.</p>" + extra)
    return s


def links(cm, sites):
    rows = [{"company": f"Acme {i}", "role": "Perception Intern", "location": "Boston", "url": s.url, "posted": "", "score": 5} for i, s in enumerate(sites)]
    store.save("job_links", {"date": store.today(), "links": rows, "done": [], "failed": []})
    cm.enter_context(mock.patch.object(leads, "DIGESTS", Path(tempfile.mkdtemp())))
    cm.enter_context(mock.patch.object(ui, "stopped", lambda: False))
    cm.enter_context(mock.patch.object(ui, "document", lambda *a: None))


def tailoring(cm, tmp):
    for t, n, v in [(tailor, "for_job", REAL[0]), (tailor, "knockouts", REAL[1]), (tailor, "OUT", tmp), (resume, "html", lambda: TT.HTML),
                    (confidential, "_RE", re.compile("secretclient", re.I)), (confidential, "RESUME_MARKERS", re.compile("SecretClient"))]:
        cm.enter_context(mock.patch.object(t, n, v))


def test_batch():
    """Two jobs with a login each and one that would reject the owner anyway."""
    sites = [site("workday"), site("greenhouse"), site("greenhouse", JOB + "<p>We are unable to sponsor visas for this role.</p>")]
    tmp = Path(tempfile.mkdtemp())
    with P.applicant() as log, ExitStack() as cm:
        tailoring(cm, tmp); links(cm, sites)
        out = leads.apply("all")
        left = store.load("job_links")["links"]
    assert out.startswith("2 of 3 submitted.") and "sponsor" in out, out
    assert [len(s.sent) for s in sites] == [1, 1, 0] and not left, (out, left)
    asked = [c["q"] for c in log["confirm"]]
    assert asked[0].startswith("Prepare 3") and sum(q.startswith("Submit") for q in asked) == 2, asked      # one yes for the list, one for each form
    assert [q for q in asked[1:] if not q.startswith("Submit")] == ["Use your job-site login on 127.0.0.1?"], asked             # and one before the login goes to a new site
    for s in sites[:2]:
        ok, wrong = P.score({k: tailor.file_name("Acme") if k == "resume" else v for k, v in s.key.items()}, s.sent[0])
        assert not wrong, wrong                                                         # the made resume went, and every other box is still right
    final = [c["detail"] for c in log["confirm"] if c["q"].startswith("Submit")]
    assert all("Lac read" in d and "Resume for this job: covers" in d for d in final), final[0][:600]
    assert all("resume made for this job" in r["Notes"] for r in log["rows"]), log["rows"]
    assert P.LOGIN["password"] not in json.dumps([log["confirm"], log["said"], log["rows"]]), "a password was shown"
    pdf = tailor.pdf_text(next(tmp.glob("*/*.pdf")))[0]
    assert "SecretClient" not in pdf and "LiDAR" not in pdf


def test_no():
    """A yes to the list is not a yes to sending."""
    s = site("greenhouse")
    with P.applicant(approve=False) as log, ExitStack() as cm:
        tailoring(cm, Path(tempfile.mkdtemp())); links(cm, [s])
        out = leads.apply("1")
    assert out.startswith("0 of 1 submitted.") and not s.sent, out


def test_wrong_password():
    """Spirit still tells the phone when a password is wrong in the middle of a list, and the next job goes on."""
    bad, good = site("icims"), site("greenhouse")
    bad.accounts = {P.LOGIN["email"]: "Something-Else-9"}
    with P.applicant() as log, ExitStack() as cm:
        tailoring(cm, Path(tempfile.mkdtemp())); links(cm, [bad, good])
        out = leads.apply("1-2")
        left = [x["url"] for x in store.load("job_links")["links"]]
    assert out.startswith("1 of 2 submitted.") and "password is wrong" in out and len(log["notified"]) == 1, (out, log["notified"])
    assert not bad.sent and len(good.sent) == 1 and left == [bad.url], "the job that needs the owner stays on the list"


def main():
    test_batch()
    test_no()
    test_wrong_password()
    print("together ok: a list of links, resumes made for each job, sign-in, Lac's review; one yes for the list and one for each form")


if __name__ == "__main__":
    main()
# Cups_Y1106
