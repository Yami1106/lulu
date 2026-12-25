"""What a form box asks for, learned from practice (lulu/formgym.py), for wordings no rule in
answers.py knows. A small averaged perceptron over the words and letter groups of the box's label,
placeholder, name, options and section: pure Python, trains in seconds, a few MB on disk.

answers.key_of asks it only when every rule has passed, and takes its answer only when it is
sure (a margin chosen each night so that the guesses it accepts were right 99% of the time on
forms it had not seen). It never decides a declaration or anything only the owner may answer:
those keys still go to the owner, because answers.answer handles a key the same way however it
was found.
"""
from __future__ import annotations

import json
import random
import re
import time
from collections import defaultdict

from .config import DATA

FILE = DATA / "formgym" / "fieldnet.json"
_cache: dict = {"at": 0.0, "net": None}


def _words(s: str) -> list[str]:
    s = re.sub(r"([a-z])([A-Z])", r"\1 \2", s or "")
    return re.findall(r"[a-z0-9]+|[^\sa-z0-9]", s.lower().replace("_", " "))


def features(f: dict) -> list[str]:
    from .answers import norm
    label = norm(f.get("label", "")).lower()
    w = [x for x in _words(label) if x.isalnum()]
    out = [f"k:{f.get('kind', '')}"] + [f"w:{x}" for x in w] + [f"b:{a}_{b}" for a, b in zip(w, w[1:])]
    if w:
        out += [f"w0:{w[0]}", f"wn:{len(w) // 4}"]
    s = f" {' '.join(w)} "
    out += [f"c:{s[i:i + 4]}" for i in range(len(s) - 3)]
    out += [f"p:{x}" for x in _words(f.get("placeholder", "")) if x.isalnum()]
    out += [f"n:{x}" for x in _words(f.get("name", "")) if x.isalpha() and len(x) > 2]
    out += [f"h:{x}" for x in _words(f.get("help", ""))[:12] if x.isalnum()]
    out += [f"s:{x}" for x in _words(f.get("section", ""))[:6] if x.isalnum()]
    for o in (f.get("options") or [])[:8]:
        out += [f"o:{x}" for x in _words(o)[:4] if x.isalnum()]
    if f.get("auto"):
        out.append(f"a:{f['auto']}")
    return out


class Net:
    def __init__(self, w: dict | None = None, margin: float = 1e9, classes: list[str] | None = None):
        self.w = w or {}
        self.margin, self.classes = margin, classes or []

    def scores(self, feats: list[str]) -> dict[str, float]:
        sc: dict[str, float] = defaultdict(float)
        for x in feats:
            for c, v in (self.w.get(x) or {}).items():
                sc[c] += v
        return sc

    def guess(self, f: dict) -> tuple[str, float]:
        sc = self.scores(features(f))
        if not sc:
            return "", 0.0
        top = sorted(sc.items(), key=lambda kv: -kv[1])
        return top[0][0], top[0][1] - (top[1][1] if len(top) > 1 else 0.0)


def train(rows: list[tuple[dict, str]], epochs: int = 6, seed: int = 0) -> Net:
    """rows: (field as Lulu read it, the key it really asks for). Averaged perceptron."""
    return train_feats([(features(f), k) for f, k in rows], epochs, seed)


def train_feats(data: list[tuple[list[str], str]], epochs: int = 6, seed: int = 0) -> Net:
    data, rnd = list(data), random.Random(seed)
    classes = sorted({k for _, k in data})
    w: dict = defaultdict(lambda: defaultdict(float))
    tot: dict = defaultdict(lambda: defaultdict(float))
    stamp: dict = defaultdict(lambda: defaultdict(int))
    step = 0

    def bump(x, c, v):
        tot[x][c] += (step - stamp[x][c]) * w[x][c]
        stamp[x][c] = step
        w[x][c] += v

    for _ in range(epochs):
        rnd.shuffle(data)
        for feats, k in data:
            step += 1
            sc: dict = defaultdict(float)
            for x in feats:
                for c, v in w[x].items():
                    sc[c] += v
            got = max(sc, key=sc.get) if sc else ""
            if got != k:
                for x in feats:
                    bump(x, k, 1.0)
                    if got:
                        bump(x, got, -1.0)
    avg = {}
    for x, cs in w.items():
        row = {}
        for c, v in cs.items():
            a = (tot[x][c] + (step - stamp[x][c]) * v) / step
            if abs(a) > 1e-3:
                row[c] = round(a, 4)
        if row:
            avg[x] = row
    return Net(avg, classes=classes)


def calibrate(net: Net, rows: list[tuple[dict, str]], want: float = 0.99) -> tuple[float, float, float]:
    """The smallest margin at which accepted guesses on unseen rows were right `want` of the time.
    Returns (margin, precision there, share of rows it answers)."""
    g = sorted(((m, k == got) for f, k in rows for got, m in [net.guess(f)]), key=lambda x: -x[0])
    best, right = (1e9, 1.0, 0.0), 0
    for i, (m, ok) in enumerate(g, 1):
        right += ok
        if right / i >= want:
            best = (m, right / i, i / len(g))
    net.margin = best[0]
    return best


def save(net: Net, meta: dict) -> None:
    FILE.parent.mkdir(parents=True, exist_ok=True)
    tmp = FILE.with_suffix(".tmp")
    tmp.write_text(json.dumps({"w": net.w, "margin": net.margin, "classes": net.classes, "meta": meta}, separators=(",", ":")))
    tmp.replace(FILE)


def load() -> Net | None:
    try:
        at = FILE.stat().st_mtime
    except OSError:
        return None
    if _cache["at"] != at:
        try:
            d = json.loads(FILE.read_text())
            _cache.update(at=at, net=Net(d["w"], d["margin"], d.get("classes")))
        except (OSError, ValueError, KeyError):
            _cache.update(at=at, net=None)
    return _cache["net"]


def key(f: dict, net: Net | None = None) -> str:
    """The learned key for a box, or "" when the net isn't sure (or there is none yet)."""
    net = net or load()
    if not net:
        return ""
    k, m = net.guess(f)
    return k if k and k not in ("none", "decoy", "open") and m >= net.margin else ""


def info() -> dict:
    try:
        d = json.loads(FILE.read_text())
        return {**d.get("meta", {}), "margin": d["margin"], "size_kb": FILE.stat().st_size // 1024, "trained": time.ctime(FILE.stat().st_mtime)}
    except (OSError, ValueError, KeyError):
        return {}
# Cups_Y1106
