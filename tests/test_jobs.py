"""Job boards, fit checks and headless applying (issue #8), against fake boards and a fake
application form on 127.0.0.1. No real site is contacted, nothing real is submitted.

  python -m tests.test_jobs
"""
import email
import json
import tempfile
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from unittest import mock

from lulu import apply, boards, jobs, store, ui

PROFILE = {"education": [{"degree": "M.S. Robotics"}], "work_authorization": {"us_person_itar_ear": "No"},
           "job_search": {"targets": ["robotics internships"], "locations": ["Anywhere in the US"], "avoid": []},
           "documents": {"resume_pdf": ""}}

POSTING = """<html><body><h1>Perception Intern</h1><p>Acme Robotics is hiring a perception intern.</p>
<a href="/apply">Apply now</a></body></html>"""
FORM = """<html><body><h1>Apply: Perception Intern</h1>
<form method="post" action="/submit" enctype="multipart/form-data">
<label for="n">Full name</label><input id="n" name="name" required>
<label for="e">Email</label><input id="e" name="email" type="email" required>
<label for="s">Do you need sponsorship?</label><select id="s" name="sponsor"><option></option><option>Yes</option><option>No</option></select>
<label for="r">Resume</label><input id="r" name="resume" type="file">
{extra}
<button type="submit">Submit application</button></form></body></html>"""


class FakeSite:
    def __init__(self, captcha=False):
        self.submitted = None
        site = self

        class H(BaseHTTPRequestHandler):
            def log_message(self, *a): pass

            def page(self, body, ctype="text/html"):
                b = body.encode() if isinstance(body, str) else body
                self.send_response(200); self.send_header("Content-Type", ctype)
                self.send_header("Content-Length", str(len(b))); self.end_headers(); self.wfile.write(b)

            def do_GET(self):
                if "missing" in self.path:
                    self.send_response(404); self.end_headers(); return
                if self.path == "/job":
                    return self.page(POSTING)
                if self.path == "/apply":
                    return self.page(FORM.format(extra='<div class="g-recaptcha"></div>' if captcha else ""))
                if self.path.startswith("/gh"):
                    return self.page(json.dumps({"jobs": [
                        {"title": "Perception Intern", "company_name": "Acme", "absolute_url": "https://x/1",
                         "location": {"name": "Boston, MA"}, "first_published": "2026-12-01", "content": "&lt;p&gt;SLAM&lt;/p&gt;"},
                        {"title": "Senior Perception Engineer", "company_name": "Acme", "absolute_url": "https://x/2",
                         "location": {"name": "Boston"}, "content": ""},
                        {"title": "Accountant", "company_name": "Acme", "absolute_url": "https://x/3",
                         "location": {"name": "Boston"}, "content": ""}]}), "application/json")
                if self.path.startswith("/lever"):
                    return self.page(json.dumps([{"text": "Robotics Software Intern", "hostedUrl": "https://y/1",
                                                  "categories": {"location": "Remote"}, "descriptionPlain": "ROS",
                                                  "lists": []}]), "application/json")
                if self.path.startswith("/ashby"):
                    return self.page(json.dumps({"jobs": [
                        {"title": "Computer Vision Intern", "jobUrl": "https://z/1", "location": "SF",
                         "publishedAt": "2026-12-10T00:00", "descriptionPlain": "", "isListed": True},
                        {"title": "Hidden Vision Intern", "jobUrl": "https://z/2", "isListed": False}]}), "application/json")
                self.send_response(404); self.end_headers()

            def do_POST(self):
                body = self.rfile.read(int(self.headers["Content-Length"]))
                msg = email.message_from_bytes(b"Content-Type: " + self.headers["Content-Type"].encode() + b"\r\n\r\n" + body)
                site.submitted = {part.get_param("name", header="content-disposition"):
                                  part.get_filename() or part.get_payload(decode=True).decode()
                                  for part in msg.get_payload()}
                self.page("<html><body><h1>Thank you! Your application was received.</h1></body></html>")

        self.srv = ThreadingHTTPServer(("127.0.0.1", 0), H)
        self.url = f"http://127.0.0.1:{self.srv.server_address[1]}"
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()


def test_boards():
    site = FakeSite()
    with mock.patch.dict(boards.URLS, {"greenhouse": site.url + "/gh/{}", "lever": site.url + "/lever/{}",
                                       "ashby": site.url + "/ashby/{}"}), \
         mock.patch.object(boards, "BOARDS", ["greenhouse:acme", "lever:acme", "ashby:acme", "greenhouse:missing"]):
        found, failed = boards.search(skip=lambda j: j["url"] == "https://y/1")
    roles = [j["role"] for j in found]
    assert roles == ["Computer Vision Intern", "Perception Intern"], roles     # newest first; senior/off-topic/hidden/seen out
    assert found[1]["text"] == "SLAM" and failed == ["greenhouse:missing"]
    site.srv.shutdown()

    with mock.patch.object(store, "profile", return_value=PROFILE):
        f, cap = jobs.checks({"role": "2027 Research Intern - PhD - Planning", "text": ""}, "Internship")
        assert f == ["for PhD students only"] and cap == 4
        assert jobs.checks({"role": "2027 Summer Intern, MS/PhD, Perception", "text": ""}, "Internship") == ([], 10)
        f, cap = jobs.checks({"role": "ML Engineer", "text": "Must be a U.S. citizen with an active security clearance."}, "Full-time")
        assert cap == 3 and "citizenship" in f[0]
        f, cap = jobs.checks({"role": "ML Engineer", "text": "This role is subject to ITAR."}, "Full-time")
        assert cap == 10 and "export" in f[0]
        phd = {**PROFILE, "education": [{"degree": "Ph.D. Robotics"}]}
    with mock.patch.object(store, "profile", return_value=phd):
        assert jobs.checks({"role": "Research Intern (PhD)", "text": ""}, "Internship") == ([], 10)
    print("boards ok: Greenhouse/Lever/Ashby read, senior/off-topic/hidden/seen skipped, failed boards reported, "
          "PhD-only and citizenship flags")


def _apply(site, answers="", fill=None, approve=True):
    tmp = Path(tempfile.mkdtemp())
    resume = tmp / "resume.pdf"
    resume.write_bytes(b"%PDF-1.4 fake resume")
    plan = apply.Plan(company="Acme Robotics", role="Perception Intern", kind="Internship", fit_summary="Good fit.",
                      concerns=[], cover_letter="Dear team,\n\nI'd like to join.", should_apply=True)
    asked, rows = [], []
    def confirm(q, detail="", yes="Yes", no="No", image=""):
        asked.append({"q": q, "detail": detail, "image": image})
        return approve or not q.startswith("Submit")
    def fake_fill(fields, plan_, answers_=""):
        ids = {f["name"]: f["id"] for f in fields}
        if not {"name", "email", "sponsor", "resume"} <= set(ids):
            return apply.FillPlan(values=[], ask_user=[], is_application_form=False)
        vals = [apply.FieldValue(id=ids["name"], action="fill", value="Test Applicant", label="Full name"),
                apply.FieldValue(id=ids["email"], action="fill", value="applicant@example.test", label="Email"),
                apply.FieldValue(id=ids["resume"], action="upload_resume", value="", label="Resume")]
        qs = []
        if "sponsorship: no" in answers_.lower():
            vals.append(apply.FieldValue(id=ids["sponsor"], action="select", value="No", label="Sponsorship"))
        else:
            qs.append(apply.Question(id=ids["sponsor"], label="Do you need sponsorship?", why="not in the profile"))
        return apply.FillPlan(values=vals, ask_user=qs, is_application_form=True)
    with mock.patch.object(apply, "BROWSER_PROFILE", tmp / "profile"), mock.patch.object(apply, "RESUMES", tmp), \
         mock.patch.object(apply, "has_screen", return_value=False), \
         mock.patch.object(apply, "make_plan", return_value=plan), \
         mock.patch.object(apply, "make_fill_plan", side_effect=fill or fake_fill), \
         mock.patch.object(store, "profile", return_value={**PROFILE, "documents": {"resume_pdf": str(resume)}}), \
         mock.patch.object(store, "tracker_add", side_effect=rows.append), \
         mock.patch.object(ui, "confirm", side_effect=confirm), mock.patch.object(ui, "say"):
        out = apply.run(site.url + "/job", answers)
    return out, asked, rows


def test_apply():
    site = FakeSite()
    out, asked, rows = _apply(site)                               # 1. a question it can't answer: stops
    assert out.startswith("Stopped before submitting") and "sponsorship" in out and site.submitted is None
    assert rows[0]["Status"].startswith("Not submitted") and "needs you" in rows[0]["Status"]

    out, asked, rows = _apply(site, answers="Sponsorship: No", approve=False)   # 2. declined at the screenshot
    sub = asked[-1]
    assert sub["q"].startswith("Submit") and sub["image"].startswith("data:image/jpeg;base64,")
    assert "Test Applicant" in sub["detail"] and "resume.pdf" in sub["detail"]
    assert out.startswith("Not submitted") and site.submitted is None

    out, asked, rows = _apply(site, answers="Sponsorship: No")    # 3. approved: submits once, confirmed
    assert out.startswith("Submitted") and rows[-1]["Status"].startswith("Submitted")
    assert site.submitted == {"name": "Test Applicant", "email": "applicant@example.test", "sponsor": "No",
                              "resume": "resume.pdf"}, site.submitted
    site.srv.shutdown()

    cap = FakeSite(captcha=True)                                   # 4. CAPTCHA: never touched, handed over
    out, asked, rows = _apply(cap, answers="Sponsorship: No")
    assert "CAPTCHA" in out and cap.submitted is None and not any(a["q"].startswith("Submit") for a in asked)
    cap.srv.shutdown()
    print("apply ok: headless, stops for open questions, retries with the owner's answers, screenshot approval, "
          "declined = nothing sent, approved = submitted once, CAPTCHA handed to the owner")


if __name__ == "__main__":
    test_boards()
    test_apply()
# Cups_Y1106
