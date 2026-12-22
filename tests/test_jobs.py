"""Job boards and fit checks (issue #8), against fake boards on 127.0.0.1. No real site is contacted.
Applying itself: tests/test_apply.py.

  python -m tests.test_jobs
"""
import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from unittest import mock

from lulu import boards, jobs, store

PROFILE = {"education": [{"degree": "M.S. Robotics"}], "work_authorization": {"us_person_itar_ear": "No"},
           "job_search": {"targets": ["robotics internships"], "locations": ["Anywhere in the US"], "avoid": []},
           "documents": {"resume_pdf": ""}}


class FakeSite:
    def __init__(self):

        class H(BaseHTTPRequestHandler):
            def log_message(self, *a): pass

            def page(self, body, ctype="text/html"):
                b = body.encode() if isinstance(body, str) else body
                self.send_response(200); self.send_header("Content-Type", ctype)
                self.send_header("Content-Length", str(len(b))); self.end_headers(); self.wfile.write(b)

            def do_GET(self):
                if "missing" in self.path:
                    self.send_response(404); self.end_headers(); return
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


if __name__ == "__main__":
    test_boards()
# Cups_Y1106
