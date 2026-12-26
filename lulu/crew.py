"""Lulu's crew: six specialists who work a form with her, compare notes, and learn from each other.

Each has one job on a real form, and one way of looking at a box nobody has a rule for:
  Doomking  reads:    finds every box and what its wording asks           (looks at: the words)
  Cupsy     facts:    fetches the owner's true answer                     (the box's type and technical name)
  Haba      choices:  matches an answer to the options on offer           (the options)
  Spirit    the way:  signs in or makes the account with the owner's saved login, finds the button that
                      moves the form on                                   (where the box sits, its hints)
  Mel       writing:  drafts open questions in the owner's words          (pieces of words, so odd spellings too)
  Lac       the end:  reads every filled box back, puts right what changed, goes over the answers with Lulu,
                      and presses Submit once the owner has said yes      (the most similar wording ever seen)
Lulu decides: she hears all six, acts when they agree, and asks the owner when they don't.

Why it is built this way (server: 6 GB of graphics memory). Six language models don't fit and would only
be six copies of the same opinion. So there is ONE language model, Lulu's, used one question at a time,
and each specialist is a small learner of its own in ordinary memory: all six answer in about a
millisecond and train side by side on the processor at night, on the same forms as Lulu.

How they learn from each other:
  - on every unclear box they talk: each says what it thinks, all six hear who said what and who was
    sure, and each thinks again. Both rounds count, because after talking they also copy each other.
    Each night's exam is sat with and without talking, and the better way is used.
  - what the owner teaches on a real form joins the next night's training of all six (lessons()).
  - at night (formgym.learn): each trains on the same practice boxes through its own view; then they are
    heard together on wordings none of them has seen. That gives each one's trust, and how strong an
    agreement must be before it counts. Kept only if it beats last night's crew.
  - on real forms: what the owner answers goes on a shared board all of them read first (what a wording
    meant, which option was right for a fact, how the owner words an essay), so one lesson serves all.

They only settle what a box is ASKING. The answer still comes from answers.answer, so facts are never
guessed, and what a wording means is never voted on for BANNED: legal, consent and identity questions.
"""
from __future__ import annotations

import hashlib
import json
import math
import re
import time
import zlib
from collections import Counter, defaultdict

from .config import DATA

FILE = DATA / "formgym" / "crew.json"          # what practice taught them (made-up applicant, and wordings from real forms: never an answer)
BOARD = DATA / "crew" / "board.json"           # what real forms taught them: private, stays on this machine

JOBS = {"Doomking": "reading", "Cupsy": "facts", "Haba": "choices", "Spirit": "signing in, the way", "Mel": "writing", "Lac": "check and Submit"}
VIEWS = {"Doomking": ("w:", "b:", "w0", "wn"), "Cupsy": ("n:", "a:", "k:", "w:"), "Haba": ("o:", "k:", "w:"), "Spirit": ("s:", "h:", "p:", "w:", "b:"), "Mel": ("c:",)}
BANNED = {"never", "blank_box", "noncompete", "export", "relatives", "code", "birth", "consent", "signature", "authorized", "sponsor", "no_sponsor", "citizen", "clearance",
          "marketing", "decoy", "open", "none", "", "file", "followup"}
AGREE = 5                                      # at least this many of the six, whatever the score says
_cache: dict = {"at": 0.0, "crew": None}


def _label(f: dict) -> str:
    from .answers import norm
    return norm(f.get("label") or f.get("placeholder") or "").lower().strip(" ?.!")


def _toks(s: str) -> frozenset:
    return frozenset(re.findall(r"[a-z0-9]+", s))


class Similar:
    """Lac's view: the known wording that shares the most telling words."""

    def __init__(self, known: list[list[str]]):
        self.known = known
        self.sets = [(_toks(w), k) for w, k in known]
        df = Counter(t for s, _ in self.sets for t in s)
        n = len(self.sets) + 1
        self.idf = {t: math.log(1 + n / (1 + c)) for t, c in df.items()}
        self.other = math.log(1 + n)
        self.by = defaultdict(list)
        for i, (s, _) in enumerate(self.sets):
            for t in s:
                self.by[t].append(i)
        self.norm = [math.sqrt(sum(self.idf[t] for t in s)) or 1 for s, _ in self.sets]

    def guess(self, f: dict) -> tuple[str, float]:
        t = _toks(_label(f))
        me = math.sqrt(sum(self.idf.get(x, self.other) for x in t)) or 1
        hit: dict = defaultdict(float)
        for x in t:
            for i in self.by.get(x, ()):
                hit[i] += self.idf[x]
        best: dict = defaultdict(float)
        for i, v in hit.items():
            k = self.sets[i][1]
            best[k] = max(best[k], v / (me * self.norm[i]))
        top = sorted(best.items(), key=lambda kv: -kv[1])[:2]
        return (top[0][0], top[0][1] - (top[1][1] if len(top) > 1 else 0.0)) if top else ("", 0.0)


def _view(name: str, feats: list[str]) -> list[str]:
    return [x for x in feats if x.startswith(VIEWS[name])]


def _solo(args) -> dict:
    """One learner's training, in a process of its own: (what it sees of each box, the right key)."""
    from . import fieldnet
    data, epochs = args
    return fieldnet.train_feats(data, epochs=epochs).w


def _top(sc: dict) -> tuple[str, float]:
    t = sorted(sc.items(), key=lambda kv: -kv[1])[:2]
    return (t[0][0], t[0][1] - (t[1][1] if len(t) > 1 else 0.0)) if t else ("", 0.0)


def _first(nets: dict, similar: Similar, f: dict, feats: list[str]) -> dict[str, tuple[str, float]]:
    """Round one: each on its own."""
    return {**{n: _top(net.scores(_view(n, feats))) for n, net in nets.items()}, "Lac": similar.guess(f)}


def _told(says: dict, mid: dict) -> list[str]:
    """What everyone hears before round two: who said what, and who was sure."""
    out = []
    for n, (k, m) in says.items():
        if k:
            out += [f"t:{n}={k}", f"t:any={k}"] + ([f"t:{n}!={k}"] if m >= mid.get(n, 0.0) else [])
    return out


class Crew:
    def __init__(self, nets: dict, known: list, trust: dict | None = None, cut: float = 1e9, maybe: float = 1e9, meta: dict | None = None,
                 talk: dict | None = None, mid: dict | None = None):
        from . import fieldnet
        self.nets = {n: fieldnet.Net(w) for n, w in nets.items()}
        self.talk, self.mid = {n: fieldnet.Net(w) for n, w in (talk or {}).items()}, mid or {}      # round two
        self.similar, self.trust, self.cut, self.maybe, self.meta = Similar(known), trust or {}, cut, maybe, meta or {}

    def says(self, f: dict) -> dict[str, tuple[str, float]]:
        """What each of the six thinks the box asks for, and how sure it is. "Mel" is Mel alone,
        "Mel+" is Mel after hearing the others."""
        from . import fieldnet
        feats = fieldnet.features(f)
        out = _first(self.nets, self.similar, f, feats)
        if self.talk:
            told = _told(out, self.mid)
            out |= {f"{n}+": _top(net.scores((_view(n, feats) if n in VIEWS else []) + told)) for n, net in self.talk.items()}
        return out

    def weigh(self, says: dict) -> list[tuple[str, float, list[str]]]:
        """The candidates, best first: (key, lead over the next, who is for it). Both rounds count:
        after talking they are each better, but they also copy each other, so round one keeps them honest."""
        votes, who = defaultdict(float), defaultdict(list)
        second = any(n.endswith("+") for n in says)
        for n, (k, m) in says.items():
            if not k:
                continue
            t = self.trust.get(n) or {"mid": 0.0, "hi": 0.6, "lo": 0.3}
            p = min(.98, max(.05, t["hi"] if m >= t["mid"] else t["lo"]))
            votes[k] += max(0.0, math.log(p / (1 - p) * 30))
            if n.endswith("+") == second:
                who[k].append(n.rstrip("+"))
        s = sorted(votes.items(), key=lambda kv: -kv[1])
        return [(k, v - (s[i + 1][1] if i + 1 < len(s) else 0.0), who[k]) for i, (k, v) in enumerate(s)]

    # -- learning how far to trust each other, on wordings none has seen
    def calibrate(self, rows: list[tuple[dict, str]], want: float = 0.98) -> dict:
        """rows: unseen boxes. Counted by distinct wording: 50 boxes with one wording are one lesson."""
        uniq = {(_label(f), k): (f, k) for f, k in rows}
        seen = [(self.says(f), k, zlib.crc32(_label(f).encode()) % 2) for f, k in uniq.values()]

        def trust(part):
            out = {}
            for n in (seen[0][0] if seen else JOBS):
                ms = sorted(s[n][1] for s, _, _ in part)
                mid = ms[len(ms) // 2] if ms else 0.0
                hi, lo = [s[n][0] == k for s, k, _ in part if s[n][1] >= mid], [s[n][0] == k for s, k, _ in part if s[n][1] < mid]
                out[n] = {"mid": mid, "hi": round((sum(hi) + 1) / (len(hi) + 2), 3), "lo": round((sum(lo) + 1) / (len(lo) + 2), 3)}
            return out

        def scored(part):
            out = []
            for s, k, _ in part:
                c = self.weigh(s)
                out.append((c[0][1] if c and len(c[0][2]) >= AGREE else -1.0, bool(c) and c[0][0] == k))
            return sorted(out, key=lambda x: -x[0])

        def cut(g, at):
            best, ok = 1e9, 0
            for i, (m, right) in enumerate(g, 1):
                if m < 0:
                    break
                ok += right
                if ok / i >= at and (i == len(g) or g[i][0] < m):      # never between two equal scores
                    best = m
            return best
        # an honest exam: trust and the bar are set on one half, marked on the other, both ways round
        said = right = total = 0
        for a in (0, 1):
            fit, exam = [r for r in seen if r[2] == a], [r for r in seen if r[2] != a]
            self.trust = trust(fit)
            bar = cut(scored(fit), want)
            g = scored(exam)
            said += sum(m >= bar for m, _ in g)
            right += sum(ok for m, ok in g if m >= bar)
            total += len(g)
        self.trust = trust(seen)
        g = scored(seen)
        self.cut, self.maybe = cut(g, want), cut(g, 0.85)
        return {"wordings": total, "answers_share": round(said / max(1, total), 4), "precision": round(right / said, 4) if said else 1.0,
                "alone": {n: round(sum(s[n][0] == k for s, k, _ in seen) / max(1, len(seen)), 3) for n in JOBS},
                "talked": {n: round(sum(s[f"{n}+"][0] == k for s, k, _ in seen) / max(1, len(seen)), 3) for n in JOBS} if self.talk else {},
                "together": round(sum(ok for _, ok in g) / max(1, len(g)), 3)}


FOLDS = 3


def train(rows: list[tuple[dict, str]], unseen: list[tuple[dict, str]], workers: int = 4, most: int = 60_000) -> tuple[Crew, dict]:
    """All six learn at once, each in its own process; then they learn to listen to each other; then
    they are heard together on `unseen`. For the listening, each box is first judged by learners that
    never saw its wording: hearing answers learned by heart would teach them to trust the wrong things."""
    import random
    from concurrent.futures import ProcessPoolExecutor

    from . import fieldnet
    rows = [(f, "none" if k in ("decoy", "open") else k) for f, k in rows]
    known = sorted({(_label(f), k) for f, k in rows if _label(f)})
    if len(rows) > most:
        rows = random.Random(0).sample(rows, most)
    feats = [fieldnet.features(f) for f, _ in rows]
    fold = [zlib.crc32(_label(f).encode()) % FOLDS for f, _ in rows]
    names = list(VIEWS)
    with ProcessPoolExecutor(max_workers=max(1, workers)) as ex:
        ws = list(ex.map(_solo, [([(_view(n, x), k) for x, (_, k), q in zip(feats, rows, fold) if q != h], 5 if h == FOLDS else 4)
                                 for h in range(FOLDS + 1) for n in names]))
        nets = [{n: fieldnet.Net(ws[h * len(names) + i]) for i, n in enumerate(names)} for h in range(FOLDS + 1)]
        sims = [Similar([list(x) for x in known if zlib.crc32(x[0].encode()) % FOLDS != h]) for h in range(FOLDS)]
        heard_, memo = [], {}
        for x, (f, _), q in zip(feats, rows, fold):
            at = (q, tuple(x))
            if at not in memo:
                memo[at] = _first(nets[q], sims[q], f, x)
            heard_.append(memo[at])
        mid = {n: sorted(s[n][1] for s in heard_)[len(heard_) // 2] for n in JOBS} if heard_ else {}
        told = [_told(s, mid) for s in heard_]
        talk = dict(zip(JOBS, ex.map(_solo, [([((_view(n, x) if n in VIEWS else []) + t, k) for x, t, (_, k) in zip(feats, told, rows)], 4) for n in JOBS])))
    c = Crew({n: net.w for n, net in nets[FOLDS].items()}, [list(x) for x in known], talk=talk, mid=mid)
    have = {w for w, _ in known}
    fresh = [(f, "none" if k in ("decoy", "open") else k) for f, k in unseen if _label(f) not in have]
    # talking isn't always a gain (with few wordings they only learn to copy): sit the exam both ways, keep the better
    m = c.calibrate(fresh)
    alone = Crew({}, [], mid=mid)
    alone.nets, alone.similar = c.nets, c.similar
    v = alone.calibrate(fresh)
    m["without_talking"], v["talked"] = v["together"], m["talked"]
    if (m["together"], m["answers_share"]) >= (v["together"], v["answers_share"]) and m["precision"] >= min(0.95, v["precision"]):
        return c, {**m, "talk": True}
    return alone, {**v, "without_talking": v["together"], "talk": False}


def lessons() -> list[tuple[dict, str]]:
    """What the owner taught on real forms, as practice boxes for all six: tonight they learn the
    wording itself, so it also helps with wordings like it. Only the box's label, never the answer."""
    return [({"label": lab, "kind": "text", "options": [], "name": "", "placeholder": "", "help": "", "section": "", "auto": ""}, k)
            for lab, k in board()["means"].items() if k not in BANNED]


def save(c: Crew, meta: dict) -> None:
    FILE.parent.mkdir(parents=True, exist_ok=True)
    tmp = FILE.with_suffix(".tmp")
    tmp.write_text(json.dumps({"nets": {n: net.w for n, net in c.nets.items()}, "known": c.similar.known, "talk": {n: net.w for n, net in c.talk.items()}, "mid": c.mid, "trust": c.trust, "cut": c.cut, "maybe": c.maybe, "meta": meta},
                              separators=(",", ":")), encoding="utf-8")
    tmp.replace(FILE)


def load() -> Crew | None:
    try:
        at = FILE.stat().st_mtime
    except OSError:
        return None
    if _cache["at"] != at:
        try:
            d = json.loads(FILE.read_text(encoding="utf-8"))
            _cache.update(at=at, crew=Crew(d["nets"], d["known"], d["trust"], d["cut"], d["maybe"], d.get("meta"), d.get("talk"), d.get("mid")))
        except (OSError, ValueError, KeyError, TypeError):
            _cache.update(at=at, crew=None)
    return _cache["crew"]


# ---------------------------------------------------------------- the board they share
def board() -> dict:
    try:
        b = json.loads(BOARD.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        b = {}
    return {"means": b.get("means") or {}, "picks": b.get("picks") or {}, "essays": b.get("essays") or [], "notes": b.get("notes") or []}


def _write(b: dict, who: str, note: str) -> None:
    b["notes"] = (b["notes"] + [{"at": time.strftime("%Y-%m-%d %H:%M"), "who": who, "note": note[:160]}])[-200:]
    b["means"] = dict(list(b["means"].items())[-2000:])
    b["essays"] = b["essays"][-100:]
    BOARD.parent.mkdir(parents=True, exist_ok=True)
    tmp = BOARD.with_suffix(".tmp")
    tmp.write_text(json.dumps(b, ensure_ascii=False), encoding="utf-8")
    tmp.replace(BOARD)


def _hash(v) -> str:
    return hashlib.sha256(str(v).strip().lower().encode()).hexdigest()[:16]


def key(f: dict) -> str:
    """What a box asks for when no rule knows: the board, then the six (what Lulu learned alone only until they have trained). "" = not sure."""
    if (k := board()["means"].get(_label(f))) and k not in BANNED:
        return k
    if (c := load()):
        s = c.weigh(c.says(f))
        if s and s[0][1] >= c.cut and len(s[0][2]) >= AGREE:
            return "" if s[0][0] in BANNED else s[0][0]
        return ""
    from . import fieldnet
    k = fieldnet.key(f)
    return "" if k in BANNED else k


def huddle(f: dict, F: dict) -> tuple[str, list[str]]:
    """They lean one way but aren't sure: Lulu reads the question herself, without being told what they
    think. Returns (key, who agreed) only when her reading is theirs. One short question to the shared model."""
    c = load()
    s = c.weigh(c.says(f)) if c else []
    if not s or s[0][0] in BANNED or s[0][1] < c.maybe or len(s[0][2]) < 3:
        return "", []
    from pydantic import BaseModel
    from . import formgen, llm

    class Reading(BaseModel):
        number: int

    cands = sorted({k for k, _, _ in s[:4] if k in formgen.WORDS})
    if s[0][0] not in cands:
        return "", []
    listing = "\n".join(f"{i}. {formgen.WORDS[k][0].replace('{p}', '')} (also asked as: {'; '.join(w.replace('{p}', '') for w in formgen.WORDS[k][1:4])})" for i, k in enumerate(cands, 1))
    opts = f"\nIts options: {', '.join(f['options'][:8])}" if f.get("options") else ""
    prompt = f"""A job application form has a box labelled: "{f.get('label', '')[:300]}"{opts}
It sits under: "{(f.get('section') or 'no heading')[:80]}"

Which of these does the box ask for?
{listing}
0. none of these, or it can't be told

Answer with the number."""
    try:
        r = llm.ask_json("apply", prompt, Reading, effort="low", max_tokens=200, private=True)
    except Exception:
        return "", []
    ok = 0 < r.number <= len(cands) and cands[r.number - 1] == s[0][0]
    return (s[0][0], s[0][2]) if ok else ("", [])


# ---------------------------------------------------------------- Haba: options
def picked(k: str, fact, options: list[str]) -> str:
    """The option the owner chose for this same fact before, if it's offered again."""
    if k in BANNED or not k or fact in (None, ""):
        return ""
    mine = board()["picks"].get(f"{k}|{_hash(fact)}") or []
    low = {o.strip().lower(): o for o in options}
    return next((low[o.lower()] for o in reversed(mine) if o.lower() in low), "")


# ---------------------------------------------------------------- Mel: the owner's own words
def essay_like(question: str) -> str:
    """The owner's earlier answer to the most similar open question, or ""."""
    t, best = _toks(question.lower()), (0.0, "")
    for e in board()["essays"]:
        o = _toks(e["q"].lower())
        s = len(t & o) / max(1, len(t | o))
        if s > best[0]:
            best = (s, e["a"])
    return best[1] if best[0] >= 0.34 else ""


# ---------------------------------------------------------------- Lac: does it fit?
def misfit(f: dict, value) -> str:
    """Why this answer can't be right for this box, or ""."""
    v, kind, lab = str(value or "").strip(), f.get("kind"), _label(f)
    if not v or isinstance(value, list) or f.get("options"):
        return ""
    if kind == "email" and not re.fullmatch(r"[^@\s]+@[^@\s]+\.\w+", v):
        return "that isn't an email address"
    if kind == "url" and not re.match(r"(https?://)?[\w-]+(\.[\w-]+)+", v):
        return "that isn't a web address"
    if kind == "number" and not re.fullmatch(r"-?[\d,]*\.?\d+", v):
        return "the box takes a number"
    if kind == "tel" and len(re.sub(r"\D", "", v)) < 7:
        return "that isn't a phone number"
    if "@" in v and kind == "text" and re.search(r"\b(name|city|school|phone|address line|zip)\b", lab) and "mail" not in lab:
        return "an email address in the wrong box"
    if re.match(r"when (will|did|do|does|can|could|are|is|would) ", lab) and not re.search(r"\d|\b(now|immediate(ly)?|asap|flexible|any ?time|available|soon|once|after|upon|spring|summer|fall|winter)\b", v, re.I):
        return "it asks when, and that isn't a time"
    if LEFTOVER.search(v) and not re.search(r"\b(suffix|middle|gpa|gre)\b", lab):
        return "unfinished text"
    return ""


LEFTOVER = re.compile(r"\[(your|insert|company|name|role|position)\b[^\]]*\]|\{\{|\bundefined\b|\blorem ipsum\b|^(null|none|nan|n/a|select( one)?|choose)$", re.I)


FITS = """Question: Town -> Answer: Riverton : fits
Question: Town -> Answer: Dana Wood : wrong box (a person's name, not a town)
Question: Mobile -> Answer: Wood : wrong box (a name, not a phone number)
Question: Are you over 21? -> Answer: No : fits (whether it is true doesn't matter)
Question: Blog -> Answer: Yes : wrong box (not a link)
Question: Blog -> Answer: https://dana.example : fits
Question: Sex -> Answer: Prefer not to say : fits (a personal question may be declined)
Question: Town -> Answer: Prefer not to say : wrong box (this one asks for a town)
Question: Where did you see this job? -> Answer: A friend : fits
Question: College -> Answer: 3 March 2020 : wrong box (a date, not a college)
Question: Hired on -> Answer: 3 March 2020 : fits
Question: Sign here -> Answer: Dana Wood : fits (people sign with their name)
Question: Surname -> Answer: Wood : fits
Question: Which permit do you have? -> Answer: J-1 : fits
Question: Unit number -> Answer: Unit 9 : fits"""


def second_look(rows: list[tuple[str, str]], job: str, sure: bool = False) -> list[tuple[int, str]]:
    """Lac takes the finished answers to Lulu: does each one answer its question? Returns (row, what is
    odd) for the owner to look at. Nothing is changed on her word. Local model only; [] if it's away.
    sure: raise instead when it's away, so that "not looked at" is never taken for "nothing odd".
    One box at a time (about 0.4 s each): given the whole list, the 4B model missed 4 wrong boxes in 10
    (2026-12-25). Measure any change to the wording: scripts/look_bench.py."""
    from pydantic import BaseModel
    from . import llm

    class Look(BaseModel):
        fits: bool

    class Read(BaseModel):                                       # filled in this order (the alphabet's): first what it says, then the verdict
        about: str
        company_wanted: str
        fits: bool

    unfilled = re.compile(r"\[[A-Za-z][^\]\d]{2,60}\]|\{\{|<(your|company|insert)\b", re.I)
    odd = []
    always_same = {"temperature": 0} if llm.local_configured() else {}
    words = lambda t: set(re.findall(r"[a-z0-9]{3,}", t.lower()))
    for i, (q, a) in enumerate(rows):
        if len(a) <= 60:
            shape, prompt = Look, f"""Boxes of a job application form, and what was typed in each. Sometimes an answer ended up in the wrong box. An answer fits when it is the kind of thing its question asks for; whether it is true doesn't matter. Examples:
{FITS}

Now this one:
Question: {q[:160]} -> Answer: {a}
fits: true or false."""
        else:
            shape, prompt = Read, f"""One question of a job application, and the written answer.
Question: {q[:160]}
Answer: {a[:400]}

about: what the answer talks about, in 3-8 words.
company_wanted: the company the answer says the writer wants to join, copied from the answer, or "none".
fits: true when an answer about that can be a reply to this question, false when it replies to some other question. Don't judge whether it is true or well written."""
        try:
            r = llm.ask_json("apply", prompt, shape, effort="low", max_tokens=300, private=True, **always_same)
        except Exception:
            if sure:
                raise
            return []
        other = words(getattr(r, "company_wanted", "")) & words(a) - {"none", "the", "company", "team", "and"}
        if not r.fits or unfilled.search(a) or other and not other & words(job):
            odd.append((i, f"“{a[:70]}” may not answer this"))
    return odd[:6]


# ---------------------------------------------------------------- learning from the owner
SIMPLE = ("first_name", "last_name", "full_name", "preferred_name", "email", "phone", "phone_type", "street", "street2", "city", "state", "zip", "country", "location", "linkedin",
          "github", "portfolio", "visa_type", "citizenship", "veteran", "source", "languages", "skills")


def heard(f: dict, k: str, value, F: dict, essay: bool = False) -> None:
    """The owner answered a box: put on the board what that teaches the six."""
    from . import answers, confidential
    if not isinstance(value, str) or not value.strip() or f.get("kind") in ("password", "file", "check", "checks") or confidential.is_confidential(f"{f.get('label')} {value}"):
        return
    b, lab, opts = board(), _label(f), f.get("options") or []
    if essay:
        if len(value) > 60 and k not in BANNED - {""}:
            b["essays"] = [e for e in b["essays"] if e["q"].lower() != lab] + [{"q": lab, "a": value[:3000]}]
            _write(b, "Mel", f"kept how the owner answered: {lab}")
        return
    if k in BANNED - {""} or not lab or len(lab.split()) > 14:
        return
    if not k:
        if re.match(r"\s*(yes|no|none|n/?a|not applicable|true|false)\b", value, re.I):
            return                                                # "No" fits a hundred questions: it doesn't tell what this one asks
        same = [x for x in SIMPLE if isinstance(F.get(x), str) and F[x] and answers.same_answer(F[x], value)]
        if len(same) > 1 and (c := load()):                       # first and preferred name can be the same word: ask the six which
            s = [x for x, _, _ in c.weigh(c.says(f)) if x in same]
            same = s[:1]
        if len(same) == 1:
            b["means"][lab] = same[0]
            _write(b, "Doomking", f"'{lab}' asks for: {same[0]}")
        return
    fact = F.get(k)
    if opts and value in opts and k not in answers.VARIES and isinstance(fact, str) and fact and answers.choose(fact, opts) is None:
        at = f"{k}|{_hash(fact)}"
        b["picks"][at] = ([o for o in b["picks"].get(at, []) if o != value] + [value])[-20:]
        _write(b, "Haba", f"for {k}, the owner picks: {value}")


def report() -> str:
    """How the six are doing (lulu crew)."""
    c, b = load(), board()
    m = (c.meta if c else {}) or {}
    lines = []
    if m:
        lines.append(f"Last trained {m.get('night', '?')} on {m.get('rows', 0):,} practice boxes, then tested on {m.get('wordings', 0)} wordings none of them had seen:")
        lines += [f"  {n:<9} {JOBS[n]:<16} {100 * m.get('alone', {}).get(n, 0):.0f}% right alone" + (f", {100 * m['talked'][n]:.0f}% after hearing the others" if m.get("talk") else "") for n in JOBS]
        lines.append(f"  Together  {100 * m.get('together', 0):.0f}% right; sure enough to act on {100 * m.get('answers_share', 0):.0f}% of them, and right {100 * m.get('precision', 0):.1f}% of the time there")
    else:
        lines.append("The six haven't trained yet: they do at the next form practice (00:05), or now with `lulu gym`.")
    lines.append(f"Learned from you on real forms: {len(b['means'])} wordings, {sum(map(len, b['picks'].values()))} choices, {len(b['essays'])} written answers.")
    return "\n".join(lines)
# Cups_Y1106
