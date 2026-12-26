"""A resume made for one job: true facts only, one page, readable by hiring systems. Made-up person and postings.
Run: python -m tests.test_tailor"""
import re
import tempfile
from contextlib import ExitStack
from pathlib import Path
from unittest import mock

from lulu import apply, confidential, resume, router, store, tailor as T

ME = {"personal": {"full_name": "Alex Chen"}, "education": [{"school": "Example University (EU)", "degree": "M.S. Robotics (thesis)", "end": "May 2027 (expected)"}],
      "work_authorization": {"requires_sponsorship_now_or_future": "Yes, later"}, "skills": ["C++", "Nav2", "SecretClient tools"]}
GRADES = {"semesters": [{"courses": [{"title": "Reinforcement Learning", "grade": "A"}, {"title": "Computer Networks and Kubernetes", "grade": "W"}]}], "gpa": 3.91}
PROJ = '<div class="proj"><b>{n}</b> ({t})\n<ul><li>{d}</li></ul></div>\n'
BULLET = "Built and tested the whole thing over 12 weeks with a team of 4, wrote the docs, and measured a 31% faster run on the test set. " * 3
HTML = """<!doctype html><html><head><style>@page { size: Letter; margin: .4in } body { font: 10pt Arial } .row { display:flex; justify-content:space-between }</style></head><body>
<h1>Alex Chen</h1><div class="contact">Springfield, MA | (555) 010-4477 | <a href="mailto:alex@school.edu">alex@school.edu</a></div>
<h2>Education</h2>
<div class="row"><span><b>Example University</b> M.S. in Robotics, GPA 3.80/4.00</span><span>Expected May 2027</span></div>
<h2>Technical Skills</h2>
<div class="skills">
<p><b>Languages:</b> C++ (primary), Python, Bash; data structures &amp; algorithms</p>
<p><b>Robotics:</b> ROS2, MoveIt, Gazebo; motion planning (RRT*, PRM*)</p>
<p><b>Perception:</b> OpenCV, camera calibration, SLAM, Kalman filtering</p>
<p><b>ML &amp; Tools:</b> TensorFlow, PyTorch, Docker, Git, Linux &middot; <b>Certified:</b> RHCSA</p>
</div>
<h2>Experience</h2>
<div class="row"><span><b>Lab</b> Assistant</span><span>Jun 2025</span></div><ul><li>Ran tests on 3 robots with ROS2.</li></ul>
<div class="row"><span><b>SecretClient</b> Engineer</span><span>Jan 2026</span></div><ul><li>Private things with Verilog.</li></ul>
<h2>Projects</h2>
""" + PROJ.format(n="Web Shop", t="JavaScript", d=BULLET) + PROJ.format(n="Arm Planner", t="C++, OMPL", d="Motion planning. " + BULLET) + PROJ.format(n="Visual SLAM Rover", t="C++, ROS2", d="SLAM and sensor fusion. " + BULLET) \
    + "".join(PROJ.format(n=f"Filler {i}", t="Bash", d=BULLET) for i in "ABCDEFGHIJ") + "</body></html>"
POST = """Perception Engineer Intern
Zenith
What you'll do
Develop SLAM and sensor fusion in C++ with ROS 2
Minimum qualifications
Python, PyTorch, deep learning, Kalman filters
Nav2 and reinforcement learning
LiDAR and Kubernetes
Preferred qualifications
GTSAM, Verilog
Benefits
Free Docker shirts, MATLAB classes
"""


def setting(cm, tmp, mem):
    for t, n, v in [(resume, "html", lambda: HTML), (T, "OUT", tmp), (store, "profile", lambda: ME), (store, "load", lambda n, default=None: mem.get(n, default)),
                    (store, "save", lambda n, o: mem.__setitem__(n, o)), (confidential, "_RE", re.compile("secretclient", re.I)), (confidential, "RESUME_MARKERS", re.compile("SecretClient"))]:
        cm.enter_context(mock.patch.object(t, n, v))


def test_make():
    tmp, mem = Path(tempfile.mkdtemp()), {"grades": GRADES}
    with ExitStack() as cm:
        setting(cm, tmp, mem)
        t = T.make(POST, "Zenith", "Perception Engineer Intern (R-9917)", "https://x")
        text, pages = T.pdf_text(t.pdf)
        flat = " ".join(text.split())
        assert pages == 1 and t.problems == [] and t.after > t.before, (pages, t)
        assert {"Nav2", "reinforcement learning", "deep learning"} <= set(t.added), t.added                      # profile, a finished course, shown by PyTorch
        assert set(t.missing) == {"LiDAR", "Kubernetes", "GTSAM", "Verilog"}, t.missing                          # a dropped course and protected work don't count
        for no in ("LiDAR", "Kubernetes", "GTSAM", "Verilog", "SecretClient", "MATLAB", "9917"):
            assert no.lower() not in flat.lower(), no
        assert "GPA 3.91/4.00" in flat and "3.80" not in flat, "the transcript's GPA"
        assert "ROS 2" in flat and "ROS2" not in flat and "RRT*, PRM*" in flat and "data structures & algorithms" in flat and "RHCSA" in flat, flat[:1500]
        assert flat.index("Visual SLAM Rover") < flat.index("Arm Planner") and "Web Shop" not in flat or flat.index("Visual SLAM Rover") < flat.index("Web Shop"), "most relevant first"
        assert t.dropped and "Visual SLAM Rover" not in t.dropped and BULLET[:60] in flat, t.dropped
        assert "M.S. Robotics student at Example University (graduating May 2027), applying for Perception Engineer Intern." in flat, flat[:500]
        assert T.file(t.id)[1] == t.pdf and T.file("tailored-nothing") is None and mem["tailored"][0]["after"] == t.after
        # the job's title, quoted in the summary, is not a skill the owner has (2026-12-25: a real posting scored 29% for it)
        r = T.make("Requirements\nVerilog and FPGA\nLiDAR and Python", "Zenith", "Verilog Engineer")
        assert "applying for Verilog Engineer." in " ".join(T.pdf_text(r.pdf)[0].split()) and "Verilog" in r.missing and r.after == r.before, r
        # the owner's own word, both ways
        T.confirm(["LiDAR"], ["Nav2"])
        t = T.make(POST, "Zenith", "Perception Engineer Intern")
        assert "LiDAR" in t.added and "Nav2" in t.missing, t
        assert T.make("We need a friendly person who likes Python.", "Shop", "Cashier") is None
    print("resume ok: one page, true words added, untrue ones reported and left out, protected work gone")


def test_honest():
    want = T.wanted(POST)
    with mock.patch.object(store, "profile", lambda: ME):
        for bad in ("I know C++ and Kubernetes", "C++ made it 45% faster"):
            try:
                T._honest("C++ made it 31% faster", bad, "", want, "Engineer")
                raise AssertionError(bad)
            except ValueError:
                pass
        T._honest("C++ made it 31% faster with ROS2", "C++ 31% ROS 2", "", want, "Engineer")
    print("honest ok: a skill or number that isn't the owner's stops it")


def test_knockouts():
    for text, n in [("We are unable to sponsor visas for this role.", 1), ("Must be authorized to work without the need for sponsorship.", 1), ("We sponsor visas.", 0), ("Visa sponsorship is available.", 0), ("Sponsorship is not available", 1),
                    ("5+ years of professional experience", 1), ("0-2 years of experience", 0), ("1+ years of experience in C++", 0), ("Currently pursuing a PhD in Robotics", 1), ("Currently pursuing a PhD or MS", 0), ("Pursuing an MS or PhD", 0),
                    # wordings real postings used on 2026-12-26: three good jobs would have been skipped, and three PhD ones weren't
                    ("Currently pursuing a Ph.D. or M.S. in Robotics", 0), ("Preferred Qualifications\n\nCurrently enrolled in a Doctorate degree program", 0), ("A group with 90 years' experience in medicine", 0),
                    ("If you do not require work authorization sponsorship please select Not Applicable", 0), ("You can choose not to accept, or opt out of cookies", 0),
                    ("Research Scientist Intern, Robotics (PhD)\nMenlo Park", 1), ("Currently has or is in the process of obtaining a Ph.D. degree in Robotics", 1), ("Currently pursuing a PhD in Vision Science, Psychology", 1)]:
        assert len(T.knockouts(text, ME)) == n, (text, T.knockouts(text, ME))
    assert not T.knockouts("We are unable to sponsor visas.", {**ME, "work_authorization": {"requires_sponsorship_now_or_future": "No"}})
    print("knockouts ok: visa, years and degree are said first")


def test_said():
    for q in ("tailor my resume for https://boards.greenhouse.io/x/jobs/1", "make me a resume for this job https://x.com/j", "can you optimize my resume for this role " + "word " * 70):
        assert router.resume_job(q)["posting"], q
    assert router.resume_job("create a resume for a robotics job") == {}
    for q in ("write a cover letter and resume email", "apply to https://x.com/jobs/1 with my resume", "what's on my resume?", "update my resume", "give me my resume"):
        assert router.resume_job(q) is None, (q, router.resume_job(q))
    assert router.skills_said("I know Kubernetes and GTSAM") == {"have": ["GTSAM", "Kubernetes"]}, router.skills_said("I know Kubernetes and GTSAM")
    assert router.skills_said("I don't know Nav2") == {"not_have": ["Nav2"]} and router.skills_said("i have used LiDAR") == {"have": ["LiDAR"]}
    for q in ("I know Python but how do decorators work", "I know that Docker is slow", "do I know C++?", "I know a good restaurant", "I know"):
        assert router.skills_said(q) is None, q
    print("chat ok")


def test_application():
    """A failure never stops an application, and the owner's attached resume is never swapped."""
    with mock.patch.object(T, "make", side_effect=RuntimeError("no browser")), mock.patch("lulu.ui.say") as say:
        assert T.file_name("Valley National Bank, Inc.").endswith("_ValleyNationalBank.pdf") and T.file_name("Acme").count("_") == 1
        assert T.for_job("x", "y", "z") is None and "usual resume" in say.call_args[0][0]
    import inspect
    assert "a.resume, a.tailor = pdf, not own" in inspect.getsource(apply._run)
    print("application ok: the usual resume goes if the new one can't be made")


def test_uploaded():
    """A whole made-up application: the resume for this job is what the company gets, and the owner sees what's on it first."""
    from tests import practice
    tmp = Path(tempfile.mkdtemp()) / "Made_For_This_Job.pdf"
    tmp.write_bytes(b"%PDF-1.4")
    made = T.Tailored(tmp, 60, 85, ["C++"], ["deep learning"], ["Kubernetes"], [], [], "tailored-x")
    site, asked = practice.Site("greenhouse"), []
    with practice.applicant() as log, mock.patch.object(T, "for_job", lambda *a: made), mock.patch.object(T, "knockouts", lambda *a: ["They don't sponsor visas"]), mock.patch.object(T, "show"):
        yes = apply.ui.confirm
        with mock.patch.object(apply.ui, "confirm", lambda q, *a, **k: asked.append((q, k.get("detail", ""))) or yes(q, *a, **k)):
            out = apply.run(site.url)
    assert out.startswith("Submitted") and site.sent[0]["resume"] == "Made_For_This_Job.pdf", (out, site.sent)
    last = asked[-1]
    assert last[0].startswith("Submit") and "covers 85%" in last[1] and "Kubernetes" in last[1], last
    assert any("sponsor" in x for x in log["said"]) and "resume made for this job (85% of its skills)" in log["rows"][-1]["Notes"], log["rows"]
    print("upload ok: the company gets the resume made for its job, after the owner saw what's on it")


def main():
    test_honest(); test_knockouts(); test_said(); test_application(); test_make(); test_uploaded()
    print("ALL TAILOR TESTS PASSED")


if __name__ == "__main__":
    main()
# Cups_Y1106
