"""Snapshot your GitHub repos and find what changed since the last sync."""
from __future__ import annotations

import base64
import json
import shutil
import subprocess
import urllib.request

from . import confidential, store
from . import persona


def _get(path: str):
    """GitHub REST GET, through the gh CLI when it's signed in (private repos too)."""
    if shutil.which("gh"):
        out = subprocess.run(["gh", "api", path], capture_output=True, text=True,
                             encoding="utf-8")
        if out.returncode == 0:
            return json.loads(out.stdout)
    req = urllib.request.Request(f"https://api.github.com/{path}",
                                 headers={"User-Agent": "lulu-agent"})
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.loads(r.read())


def _readme(full_name: str) -> str:
    try:
        d = _get(f"repos/{full_name}/readme")
        return base64.b64decode(d["content"]).decode("utf-8", "replace")[:4000]
    except Exception:
        return ""


def sync(include_private: bool = True) -> dict:
    """Returns {"repos": [...], "changed": [...names]} and saves the snapshot."""
    path = "user/repos?per_page=100&sort=pushed&affiliation=owner" if include_private \
        else f"users/{persona.owner()['github_user']}/repos?per_page=100&sort=pushed"
    try:
        raw = _get(path)
    except Exception:
        raw = _get(f"users/{persona.owner()['github_user']}/repos?per_page=100&sort=pushed")
    old = {r["name"]: r for r in (store.load("github") or {}).get("repos", [])}
    repos, changed = [], []
    # Protected repos: not read or stored unless the owner says yes twice, every sync.
    secret = [r for r in raw if not r.get("fork") and confidential.is_confidential(
        f"{r['name']} {r.get('description') or ''}")]
    allowed = bool(secret) and confidential.allow_read(
        "GitHub repos " + ", ".join(r["name"] for r in secret))
    skip = set() if allowed else {r["name"] for r in secret}
    for r in raw:
        if r.get("fork") or r["name"] in skip:
            continue
        item = {"name": r["name"], "full_name": r["full_name"], "private": r["private"],
                "description": r.get("description") or "", "language": r.get("language"),
                "topics": r.get("topics", []), "url": r["html_url"],
                "pushed_at": r["pushed_at"], "stars": r.get("stargazers_count", 0)}
        prev = old.get(r["name"])
        if not prev or prev.get("pushed_at") != item["pushed_at"]:
            item["readme"] = _readme(r["full_name"])
            changed.append(item["name"])
        else:
            item["readme"] = prev.get("readme", "")
        repos.append(item)
    snap = {"synced": store.today(), "repos": repos, "changed": changed}
    store.save("github", snap)
    return snap
# Cups_Y1106
