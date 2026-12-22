"""Lulu learns the owner's writing style.

Sources (exported by the owner, or read when the owner runs the import):
  - Outlook: Sent Items via Microsoft Graph              `lulu style import-outlook` (after `lulu outlook connect`)
  - Outlook .pst: classic Outlook's export                `lulu style import-pst file.pst`
  - Gmail:   Google Takeout -> Mail -> .mbox            `lulu style import-mbox file.mbox --source gmail`
  - University/Outlook: .pst -> .mbox with `readpst`    `lulu style import-mbox file.mbox --source uni`
  - Overleaf: Menu -> Download -> Source (.zip)          `lulu style import-overleaf mine-paper.zip`
              name zips mine-*.zip (owner wrote it) or ai-*.zip (AI wrote it).

Privacy rules, enforced here:
  - Only messages SENT by the owner are kept (other people's words never enter the corpus).
  - Anything matching the protected keywords is skipped unless the owner says yes twice.
  - Sources marked local-only (university mail) are NEVER sent to an outside AI service:
    they're excluded from Claude prompts and used only by models running on the owner's server.
  - The corpus lives in data/style/ (git-ignored, not in the vault).

Stage 1 (works now): a measured style profile + similar past writing as examples + an
"AI tells" check, used when Lulu drafts anything.
Stage 2 (on the server's GPU): ml/style/ builds training data and fine-tunes a local model.
"""
from __future__ import annotations

import email
import hashlib
import html
import json
import math
import mailbox
import re
import zipfile
from collections import Counter
from email.header import decode_header, make_header
from email.utils import getaddresses, parseaddr, parsedate_to_datetime
from pathlib import Path

from . import confidential, persona, store
from .config import DATA

STYLE_DIR = DATA / "style"
CORPUS = STYLE_DIR / "corpus.jsonl"
PROFILE = STYLE_DIR / "profile.json"


# ---------------------------------------------------------------- settings from private.yaml
def _settings() -> dict:
    s = persona._load().get("style", {})
    addrs = [a.lower() for a in s.get("my_addresses", [])]
    me = (store.profile().get("personal", {}) or {}).get("email") if Path(DATA / "profile.yaml").exists() else None
    if me:
        addrs.append(me.lower())
    return {"my_addresses": sorted(set(addrs)),
            "local_only_sources": set(s.get("local_only_sources", ["uni"]))}


# ---------------------------------------------------------------- cleanup
_QUOTE_STARTS = [
    re.compile(r"^On .{5,200}(\n.{0,200})?wrote:\s*$", re.M),          # Gmail / Apple
    re.compile(r"^-{2,}\s*Original Message\s*-{2,}", re.M | re.I),     # Outlook
    re.compile(r"^-{5,} Forwarded message -{5,}", re.M | re.I),
    re.compile(r"^_{10,}\s*$", re.M),                                  # Outlook web divider
    re.compile(r"^[ \t]*\*?From:.+\n\s*\*?(Sent|Date):.+", re.M),        # Outlook reply header (blank lines between or not)
]
_SIGNOFF = re.compile(r"^(best|best regards|regards|kind regards|warm regards|thanks|thank you|"
                      r"thanks again|many thanks|cheers|sincerely|yours sincerely|respectfully)[,!.]?\s*$",
                      re.I | re.M)
_JUNK_LINES = re.compile(r"^(sent from my \w+|get outlook for \w+).*$", re.I | re.M)


def clean_email_body(text: str) -> str:
    text = text.replace("\r\n", "\n")
    cut = min([m.start() for rx in _QUOTE_STARTS if (m := rx.search(text))] + [len(text)])
    text = text[:cut]
    text = "\n".join(l for l in text.split("\n") if not l.lstrip().startswith(">"))
    if "\n-- \n" in text:                      # standard signature delimiter
        text = text.split("\n-- \n")[0]
    text = _JUNK_LINES.sub("", text)
    m = None
    for m in _SIGNOFF.finditer(text):
        pass
    if m:                                       # keep sign-off + name line, drop the signature block
        rest = text[m.end():].lstrip("\n").split("\n")
        text = text[:m.end()] + ("\n" + rest[0] if rest and rest[0].strip() else "")
    return re.sub(r"\n{3,}", "\n\n", text).strip()


def _html_to_text(h: str) -> str:
    h = re.sub(r"(?is)<(script|style).*?</\1>", "", h)
    h = re.sub(r"(?i)<br\s*/?>|</p>|</div>", "\n", h)
    return html.unescape(re.sub(r"<[^>]+>", "", h))


def _body(msg) -> str:
    plain, rich = None, None
    for part in msg.walk() if msg.is_multipart() else [msg]:
        ctype = part.get_content_type()
        if part.get_content_disposition() == "attachment":
            continue
        try:
            payload = part.get_payload(decode=True)
            charset = part.get_content_charset() or "utf-8"
            text = payload.decode(charset, "replace") if payload else ""
        except Exception:
            continue
        if ctype == "text/plain" and plain is None:
            plain = text
        elif ctype == "text/html" and rich is None:
            rich = _html_to_text(text)
    return plain if plain is not None else (rich or "")


def _hdr(v) -> str:
    try:
        return str(make_header(decode_header(v))) if v else ""
    except Exception:
        return str(v or "")


def latex_to_text(src: str) -> list[str]:
    """LaTeX source -> list of prose paragraphs (no preamble, math, citations or figures)."""
    from pylatexenc.latex2text import LatexNodes2Text
    src = re.sub(r"(?m)(?<!\\)%.*$", "", src)                                  # comments
    if "\\begin{document}" in src:
        src = src.split("\\begin{document}", 1)[1].split("\\end{document}", 1)[0]
    src = re.sub(r"\\begin\{(figure|table|equation|align|algorithm|tabular|lstlisting|verbatim)\*?\}"
                 r".*?\\end\{\1\*?\}", " ", src, flags=re.S)
    src = re.sub(r"\\(cite|citep|citet|ref|eqref|label|autoref|cref|Cref)\*?(\[[^\]]*\])?\{[^}]*\}", "", src)
    src = re.sub(r"\$\$.*?\$\$|\\\[.*?\\\]", " ", src, flags=re.S)
    src = re.sub(r"\$[^$]{1,200}\$", "X", src)                                   # inline math -> X
    src = re.sub(r"\\(bibliography|bibliographystyle|maketitle|tableofcontents)\b(\{[^}]*\})?", "", src)
    text = LatexNodes2Text().latex_to_text(src)
    paras = []
    for p in re.split(r"\n\s*\n", text):
        p = " ".join(l.strip() for l in p.split("\n") if l.strip() and not l.strip().startswith("§"))
        if len(p.split()) >= 25:
            paras.append(p)
    return paras


# ---------------------------------------------------------------- corpus
def _load_corpus() -> list[dict]:
    if not CORPUS.exists():
        return []
    return [json.loads(l) for l in CORPUS.read_text(encoding="utf-8").splitlines() if l.strip()]


def _save_corpus(items: list[dict]) -> None:
    from . import private_docs
    items = private_docs.keep(items)          # identity, immigration, finance, medical papers never stay
    STYLE_DIR.mkdir(parents=True, exist_ok=True)
    CORPUS.write_text("\n".join(json.dumps(i, ensure_ascii=False) for i in items) + "\n", encoding="utf-8")


LAPTOP_SOURCES = ("mail-pst", "downloads")      # imported on the laptop only, so its copy is the right one


def merge_from_laptop(text: str) -> int | None:
    """Take the laptop's mail and documents (from the corpus in the vault) into this machine's corpus,
    in place of earlier copies of the same. Chats and anything else this machine added stay.
    Filtered again here. Returns how many pieces came in, or None when nothing changed."""
    from . import private_docs
    new = [json.loads(l) for l in text.splitlines() if l.strip()]
    new = private_docs.keep([i for i in new if i["source"] in LAPTOP_SOURCES
                             and not confidential.is_confidential(i["subject"] + " " + i["text"])])
    items = _load_corpus()
    old = [i for i in items if i["source"] in LAPTOP_SOURCES]
    if not new or {(i["id"], i["label"]) for i in old} == {(i["id"], i["label"]) for i in new}:
        return None
    items = [i for i in items if i["source"] not in LAPTOP_SOURCES]
    added = _add(items, [{**i, "local_only": True} if i["kind"] == "email" else i for i in new])
    _save_corpus(items)
    build_profile()
    return added


def _audience(to: str, text: str) -> str:
    t = text[:200].lower()
    if re.search(r"\b(prof\.?|professor|dr\.)\s", t):
        return "professor"
    if re.search(r"\b(recruit|hiring|interview|position|application|role)\b", t):
        return "recruiter"
    return "academic" if to.endswith(".edu") else "general"


def _add(items: list[dict], new: list[dict]) -> int:
    have = {i["id"] for i in items}
    added = [n for n in new if n["id"] not in have]
    items.extend(added)
    return len(added)


def _protected_gate(found: list[dict], what: str) -> bool:
    if not found:
        return False
    print(f"{len(found)} {what} match your protected keywords and were left out.")
    return confidential.allow_read(f"{len(found)} protected {what}")


def _keep_emails(found, source: str, include_protected: bool, skipped: Counter) -> dict:
    """found: dicts with subject, to, date, text (raw body). Cleans, filters and adds them."""
    local_only = source in _settings()["local_only_sources"]
    kept, protected = [], []
    for m in found:
        text = clean_email_body(m["text"])
        words = len(text.split())
        if words < 12 or words > 1500:
            skipped["too short/long"] += 1
            continue
        subject, to = m["subject"], m["to"]
        item = {"id": hashlib.sha256(text.encode()).hexdigest()[:16], "source": source, "kind": "email",
                "label": "mine", "local_only": local_only, "audience": _audience(to, text),
                "subject": subject, "to_domain": to.split("@")[-1].split(",")[0] if "@" in to else "",
                "date": m["date"], "words": words, "text": text}
        if confidential.is_confidential(" ".join([subject, to, text])):
            protected.append(item)
        else:
            kept.append(item)
    if include_protected and _protected_gate(protected, "emails"):
        kept += protected
    elif protected and not include_protected:
        print(f"{len(protected)} emails matched your protected keywords and were left out.")
    items = _load_corpus()
    added = _add(items, kept)
    _save_corpus(items)
    return {"added": added, "skipped": dict(skipped), "protected_left_out": 0 if include_protected else len(protected),
            "local_only": local_only}


def import_mbox(path: str | Path, source: str = "gmail", include_protected: bool = False) -> dict:
    s = _settings()
    if not s["my_addresses"]:
        raise SystemExit("Add your email addresses under style.my_addresses in data/private.yaml first.")
    found, skipped = [], Counter()
    for msg in mailbox.mbox(str(path)):
        sender = parseaddr(msg.get("From", ""))[1].lower()
        if sender not in s["my_addresses"]:
            skipped["not sent by you"] += 1
            continue
        if msg.get_content_type() == "text/calendar" or "text/calendar" in str(msg.get("Content-Type", "")):
            skipped["calendar"] += 1
            continue
        try:
            date = parsedate_to_datetime(msg.get("Date")).date().isoformat()
        except Exception:
            date = ""
        found.append({"subject": _hdr(msg.get("Subject")), "date": date, "text": _body(msg),
                      "to": ", ".join(a for _, a in getaddresses([msg.get("To", ""), msg.get("Cc", "")]))})
    return _keep_emails(found, source, include_protected, skipped)


def import_pst(path: str | Path, source: str = "uni", include_protected: bool = False) -> dict:
    """An Outlook .pst export (classic Outlook: File > Open & Export > Import/Export > Export to a
    file). Converted with readpst (apt install pst-utils); every folder is read, and as with .mbox
    only mail sent from style.my_addresses is kept."""
    import shutil
    import subprocess
    import tempfile
    if not Path(path).is_file():
        raise SystemExit(f"No such file: {path}")
    if not shutil.which("readpst"):
        raise SystemExit("readpst isn't installed: sudo apt install pst-utils")
    total: dict = {"added": 0, "skipped": Counter(), "protected_left_out": 0, "folders": 0}
    with tempfile.TemporaryDirectory() as tmp:
        r = subprocess.run(["readpst", "-q", "-r", "-o", tmp, str(path)], capture_output=True, text=True)
        if r.returncode:
            raise SystemExit(f"readpst couldn't read {path}: {(r.stderr or r.stdout).strip()[:300]}")
        for box in sorted(p for p in Path(tmp).rglob("*") if p.is_file() and p.stat().st_size):
            res = import_mbox(box, source, include_protected)
            total["folders"] += 1
            total["added"] += res["added"]
            total["protected_left_out"] += res["protected_left_out"]
            total["skipped"].update(res["skipped"])
            total["local_only"] = res["local_only"]
    total["skipped"] = dict(total["skipped"])
    return total


def import_outlook(limit: int = 2000, source: str = "uni", include_protected: bool = False) -> dict:
    """Sent Items straight from Outlook (Microsoft Graph, read-only). University mail by default,
    so it stays local-only: used as examples only by the model on the owner's server."""
    from . import outlook
    return _keep_emails(outlook.sent_messages(limit), source, include_protected, Counter())


def import_overleaf(path: str | Path, label: str | None = None, include_protected: bool = False) -> dict:
    path = Path(path)
    label = label or ("ai" if path.name.lower().startswith("ai-") else
                      "mine" if path.name.lower().startswith("mine-") else None)
    if label not in ("mine", "ai"):
        raise SystemExit("Say who wrote it: name the zip mine-*.zip / ai-*.zip, or pass --label mine|ai.")
    paras, protected = [], []
    with zipfile.ZipFile(path) as z:
        for name in z.namelist():
            if name.lower().endswith(".tex"):
                for p in latex_to_text(z.read(name).decode("utf-8", "replace")):
                    (protected if confidential.is_confidential(p) else paras).append(p)
    if include_protected and protected and _protected_gate([{}] * len(protected), "paragraphs"):
        paras += protected
    new = [{"id": hashlib.sha256(p.encode()).hexdigest()[:16], "source": "overleaf", "kind": "document",
            "label": label, "local_only": False, "audience": "academic", "subject": path.stem,
            "date": "", "words": len(p.split()), "text": p} for p in paras]
    items = _load_corpus()
    added = _add(items, new)
    _save_corpus(items)
    return {"added": added, "label": label, "protected_left_out": 0 if include_protected else len(protected)}


# ---------------------------------------------------------------- profile
_WORD = re.compile(r"[A-Za-z']+")
_SENT = re.compile(r"(?<=[.!?])\s+(?=[A-Z])")


def _tokens(t: str) -> list[str]:
    return [w.lower() for w in _WORD.findall(t)]


def _rate(items: list[dict], pattern: str) -> float:
    words = sum(i["words"] for i in items) or 1
    return round(sum(len(re.findall(pattern, i["text"])) for i in items) * 1000 / words, 2)


def build_profile() -> dict:
    items = _load_corpus()
    mine = [i for i in items if i["label"] == "mine"]
    ai = [i for i in items if i["label"] == "ai"]
    if not mine:
        raise SystemExit("No writing of yours imported yet.")
    sents = [s for i in mine for s in _SENT.split(i["text"]) if s.strip()]
    lens = sorted(len(s.split()) for s in sents)
    first_lines = Counter(re.sub(r"[^\w ]", "", i["text"].split("\n")[0].split(",")[0]).strip().lower()
                          for i in mine if i["kind"] == "email")
    signoffs = Counter(m.group(1).lower() for i in mine if i["kind"] == "email"
                       for m in [list(_SIGNOFF.finditer(i["text"]))[-1] if list(_SIGNOFF.finditer(i["text"])) else None] if m)
    # Words you rarely use but the AI-written docs lean on: data-driven "AI tells".
    cm, ca = Counter(w for i in mine for w in _tokens(i["text"])), Counter(w for i in ai for w in _tokens(i["text"]))
    nm, na = sum(cm.values()) or 1, sum(ca.values()) or 1
    ai_markers = sorted((w for w in ca if ca[w] >= 3 and len(w) > 3 and
                         (ca[w] / na) / ((cm[w] + 0.5) / nm) > 6), key=lambda w: -ca[w])[:40]
    prof = {
        "samples": {"emails": sum(i["kind"] == "email" for i in mine),
                    "documents": sum(i["kind"] == "document" for i in mine), "ai_documents": len(ai)},
        "sentence_words": {"median": lens[len(lens) // 2] if lens else 0,
                           "p90": lens[int(len(lens) * .9)] if lens else 0},
        "per_1000_words": {"em_dash": _rate(mine, "—"), "semicolon": _rate(mine, ";"),
                           "exclamation": _rate(mine, "!"), "contractions": _rate(mine, r"\b\w+'(t|re|ve|ll|m|s|d)\b"),
                           "parentheses": _rate(mine, r"\(")},
        "greetings": [g for g, _ in first_lines.most_common(6) if g and len(g.split()) <= 3],
        "signoffs": [s for s, _ in signoffs.most_common(5)],
        "ai_markers_from_your_ai_docs": ai_markers,
    }
    STYLE_DIR.mkdir(parents=True, exist_ok=True)
    PROFILE.write_text(json.dumps(prof, indent=2), encoding="utf-8")
    return prof


def profile() -> dict:
    return json.loads(PROFILE.read_text(encoding="utf-8")) if PROFILE.exists() else build_profile()


# ---------------------------------------------------------------- similar examples (small TF-IDF)
def similar(query: str, k: int = 4, allow_local_only: bool = False, kind: str | None = None) -> list[dict]:
    items = [i for i in _load_corpus() if i["label"] == "mine"
             and (allow_local_only or not i["local_only"]) and (kind is None or i["kind"] == kind)]
    if not items:
        return []
    docs = [Counter(_tokens(i["subject"] + " " + i["text"])) for i in items]
    df = Counter(w for d in docs for w in d)
    n = len(docs)
    idf = {w: math.log((n + 1) / (c + 1)) + 1 for w, c in df.items()}

    def vec(c):
        v = {w: (1 + math.log(f)) * idf.get(w, 1.0) for w, f in c.items()}
        norm = math.sqrt(sum(x * x for x in v.values())) or 1
        return {w: x / norm for w, x in v.items()}
    q = vec(Counter(_tokens(query)))
    scored = sorted(((sum(q.get(w, 0) * x for w, x in vec(d).items()), i) for d, i in zip(docs, items)),
                    key=lambda t: -t[0])
    return [i for s, i in scored[:k] if s > 0] or [i for _, i in scored[:k]]


# ---------------------------------------------------------------- AI tells
AI_PHRASES = [
    r"\bdelve\b", r"\btapestry\b", r"\bin today's (fast-paced|rapidly)", r"i hope this (email|message) finds you well",
    r"\bit is worth noting\b", r"\bplays? a (crucial|pivotal|vital) role\b", r"\bnavigat\w+ the complexit",
    r"\bseamless(ly)?\b", r"\bshowcas\w+", r"\bunderscor\w+", r"\bpivotal\b", r"\brealm\b", r"\bfoster\w*\b",
    r"\bembark\w*\b", r"\btestament to\b", r"\bi am writing to express\b", r"\bunwavering\b",
    r"\bcutting-edge\b", r"\bgame[- ]chang\w+", r"^(certainly|absolutely|great question)[!,.]", r"\bmoreover\b",
    r"\bfurthermore\b", r"\bin conclusion\b", r"\bnot only\b.{1,80}\bbut also\b", r"\bleverag\w+",
    r"\bresonat\w+", r"\bmeticulous\w*", r"\bintricac\w+", r"\bever-evolving\b", r"\bholistic\b",
]


# Stock email lines: grammatical, but templated, and AI detectors score them high. Flagged (and
# the writer is asked to rephrase them) unless the owner's own text already had them.
STOCK_PHRASES = [
    r"it'?s been (a while|too long|ages) since (we )?(last )?(connected|spoke|talked|caught up)",
    r"\blooking forward to hearing from you\b", r"\bi look forward to (hearing from you|your reply|your response)\b",
    r"\blet me know if (that|this) works( for you)?\b", r"\bi hope (you'?re|you are) (doing )?well\b",
    r"\bhope (this|it) finds you well\b", r"\b(please )?(don'?t|do not) hesitate to\b",
    r"\bfeel free to (reach out|contact|let me know)\b", r"\bi wanted to (reach out|touch base|follow up)\b",
    r"\btouch(ing)? base\b", r"\bcircle back\b", r"\bthank you for your (time and )?consideration\b",
    r"\bat your (earliest )?convenience\b", r"\bshould you have any (questions|concerns)\b",
    r"\bi trust this (email|message)\b", r"\bjust a (quick|friendly) (reminder|note)\b",
    r"\bplease let me know your (thoughts|availability)\b", r"\bi'?d love to (catch up|connect|hear)\b",
    r"\bthank you in advance\b", r"\bi appreciate your (time|help|understanding)\b",
]


def lint(text: str, allow: str = "") -> list[str]:
    """Things in a draft that read as AI-written or unlike the owner. Empty list = clean.
    allow: the owner's own text (what they asked to rewrite); phrases already in it aren't flagged."""
    issues = []
    low = text.lower().replace("\u2019", "'")
    mine = allow.lower().replace("\u2019", "'")
    for rx in AI_PHRASES:
        if (m := re.search(rx, low, re.M)):
            issues.append(f"AI-sounding phrase: \"{m.group(0)}\"")
    for rx in STOCK_PHRASES:
        if (m := re.search(rx, low)) and not re.search(rx, mine):
            issues.append(f"Stock phrase that reads as AI: \"{m.group(0)}\" (say it the way you would)")
    try:
        prof = profile()
    except SystemExit:
        prof = None
    words = len(text.split()) or 1
    dash = text.count("—") * 1000 / words
    if prof:
        if dash > max(2.0, prof["per_1000_words"]["em_dash"] * 3):
            issues.append(f"Too many em dashes for your style ({text.count('—')}).")
        for w in prof.get("ai_markers_from_your_ai_docs", []):
            if re.search(rf"\b{re.escape(w)}\b", low):
                issues.append(f"Word your AI-written docs overuse and you don't: \"{w}\"")
        lens = [len(s.split()) for s in _SENT.split(text) if s.strip()]
        if lens and sorted(lens)[len(lens) // 2] > prof["sentence_words"]["p90"]:
            issues.append("Sentences are much longer than you usually write.")
    elif dash > 2.0:
        issues.append(f"Lots of em dashes ({text.count('—')}).")
    if len(re.findall(r"\b\w+, \w+,? and \w+\b", text)) >= 3:
        issues.append("Several lists of three (a common AI rhythm).")
    return issues


# ---------------------------------------------------------------- drafting in the owner's voice
def _style_brief(prof: dict) -> str:
    p = prof["per_1000_words"]
    return (f"Median sentence length {prof['sentence_words']['median']} words. "
            f"Per 1000 words: em dashes {p['em_dash']}, semicolons {p['semicolon']}, exclamations "
            f"{p['exclamation']}, contractions {p['contractions']}. Usual greetings: "
            f"{', '.join(prof['greetings']) or 'n/a'}. Usual sign-offs: {', '.join(prof['signoffs']) or 'n/a'}.")


_MORE = re.compile(r"\b(?:over|at least|more than|minimum( of)?|min\.?)\s+(\d+)\s+words\b", re.I)
_LESS = re.compile(r"\b(?:under|at most|less than|fewer than|max(?:imum)?(?: of)?|no more than|within)\s+(\d+)\s+words\b", re.I)


def length_target(instruction: str) -> tuple[int | None, int | None]:
    """(at least, at most) words asked for in an instruction, e.g. 'over 50 words' -> (51, None)."""
    lo = _MORE.search(instruction or "")
    hi = _LESS.search(instruction or "")
    return ((int(lo.group(2)) + (1 if lo.group(0).lower().startswith(("over", "more")) else 0)) if lo else None,
            int(hi.group(1)) if hi else None)


def _invented(new: str, source: str) -> list[str]:
    """Numbers, times and names in `new` that `source` doesn't have (made-up facts)."""
    have = source.lower()
    toks = set(re.findall(r"\d[\d:.,]*(?:\s?[ap]\.?m\.?)?|\b\d+(?:st|nd|rd|th)\b", new, re.I))
    toks |= {w.lower() for w in re.findall(r"\b(noon|midday|midnight|morning|afternoon|evening|tonight|"
                                            r"tomorrow|monday|tuesday|wednesday|thursday|friday|saturday|sunday|"
                                            r"weekend|lunch|dinner|breakfast|brunch)\b", new, re.I)}
    for sent in _SENT.split(new):            # capitalised words not at a sentence or line start
        for line in sent.splitlines():
            words = re.findall(r"[A-Za-z][\w'’-]*", line)
            toks |= {w for w in words[1:] if w[0].isupper() and w.lower() not in ("i", "i'm", "i’m", "i'll", "i’ll", "i've", "i’ve", "i'd", "i’d")}
    return sorted(t for t in toks if t.lower().strip(".,") not in have)


def _fit_length(text: str, instruction: str, redo, source: str = "") -> tuple[str, str | None]:
    """The small model often ignores 'over 50 words': count, and ask once more with the numbers.
    A longer version that adds numbers, times or names the owner didn't give is thrown away.
    Returns (text, note for the owner or None)."""
    lo, hi = length_target(instruction)
    n = len(text.split())
    if lo and n < lo:
        new = redo(f"This has {n} words; it must have at least {lo}. Say the same things in a little more "
                   f"detail: no new facts, times, places or names, no stock phrases. Return only the text.\n\n{text}")
        made_up = _invented(new, source + " " + text)
        if made_up:
            return text, (f"Kept it at {n} words: the longer version made things up ({', '.join(made_up[:4])}). "
                          f"Tell me a detail to add (a time, the place) and I'll lengthen it.")
        m = len(new.split())
        return new, (None if m >= lo else f"It came out at {m} words, short of {lo}.")
    if hi and n > hi:
        new = redo(f"This has {n} words; it must have at most {hi}. Shorten it, keeping every fact. "
                   f"Return only the text.\n\n{text}")
        return new, (None if len(new.split()) <= hi else f"It came out at {len(new.split())} words, over {hi}.")
    return text, None


def _in_my_voice(task: str, match_on: str, kind: str, keep: str, model_task: str = "writing",
                 instruction: str = "", request: str = "") -> dict:
    """Shared by draft() and rewrite(): examples of the owner's writing + their measured style go
    to the writing model (lulu-style, local only), then the AI-tells check and the spelling fix."""
    from . import grammar, llm, purpose
    prof = profile()
    # Corpus examples go only to a local model once one is configured (llm.py privacy route);
    # then local-only sources (university mail) can be used as examples too.
    local = llm.local_configured()
    examples = similar(match_on, k=4, allow_local_only=local, kind=kind if kind in ("email", "document") else None)
    from_docs = False
    if not examples and kind != "document":
        # No emails imported yet: the owner's own documents still show their vocabulary and register.
        # Never their chat prompts (typed to an assistant: far more casual than anything they send).
        examples, from_docs = similar(match_on, k=4, allow_local_only=local, kind="document"), True
    me = persona.owner()["name"]
    b = purpose.brief(request, examples) if request and kind == "email" else None
    if b:                                      # what the email is for, in what order, with real facts
        task = f"{task}\n\n{purpose.plan(b, me)}"
        keep += "\n" + b.facts
        examples = [{**e, "text": re.sub(r"^\s*(dear|hi|hello|hey)\b[^\n]{0,60}$", r"\1 [name],", e["text"], count=1, flags=re.I | re.M)}
                    for e in examples]
        note_voice = "\n(For their voice only: never reuse the people, topics or facts in these.)"
    else:
        note_voice = ""
    shots = "\n\n".join(f"<example subject=\"{e['subject']}\" audience=\"{e['audience']}\">\n{e['text'][:1500]}\n</example>"
                        for e in examples)
    avoid = ", ".join(prof.get("ai_markers_from_your_ai_docs", [])[:20])
    system = (f"You write as {persona.owner()['name']}, in their own voice. Match the examples' tone, "
              "sentence length, greetings and sign-offs. Write like a person, not an assistant: no stock "
              "phrases, no filler, no lists of three for rhythm, no em dashes unless the examples use them. "
              "Keep the register of the request: a professional email stays professional and polite, a "
              "friendly one stays warm; never more casual, clipped or curt than the original. Every "
              "sentence must be grammatical and say exactly what the original says. "
              "Use only facts given in the request or examples. " + confidential.RULE_FOR_CLAUDE)
    note = ("\n(These are from their documents, not emails: take their word choice and sentence style, "
            f"but write a normal {kind} with a greeting and sign-off.)" if from_docs and examples else "")
    prompt = (f"Their measured style: {_style_brief(prof)}\nWords to avoid (their AI-written docs overuse "
              f"them): {avoid or 'n/a'}\n\nThings they actually wrote:{note}{note_voice}\n{shots or '(none matched)'}\n\n{task}")
    text = llm.ask(model_task, prompt, system=system, effort="medium", private=True)
    issues = lint(text, allow=keep)
    if issues:
        text = llm.ask(model_task, f"Revise this {kind} to fix these issues while keeping the same voice "
                       f"and content. Return only the revised text.\nIssues:\n- " + "\n- ".join(issues)
                       + f"\n\n{text}", system=system, effort="low", private=True)
        issues = lint(text, allow=keep)
    if any("em dash" in i for i in issues):        # the model often keeps them even when asked not to
        text = re.sub(r"\s*—\s*", ", ", text)
        issues = lint(text, allow=keep)
    # length last: the clean-up above can shorten the text again
    text, length_note = _fit_length(text, instruction or match_on, lambda ask: llm.ask(
        model_task, ask, system=system, effort="low", private=True), source=keep)
    if length_note is None and instruction and length_target(instruction) != (None, None):
        issues = lint(text, allow=keep)
        if any("em dash" in i for i in issues):
            text = re.sub(r"\s*—\s*", ", ", text)
            issues = lint(text, allow=keep)
    if b:                                      # last: every step above can drop the point of the email
        for _ in range(2):
            gaps = purpose.missing(text, b, me)
            if not gaps:
                break
            new = llm.ask(model_task, f"This email was requested: {request}\n\nThe draft below has these problems:\n- "
                          + "\n- ".join(gaps.values()) + "\nWrite the whole email again with them fixed, keeping what is "
                          f"already good. Return only the email.\n\n{purpose.plan(b, me)}\n\n<draft>\n{text}\n</draft>",
                          system=system, effort="low", private=True)
            if len(purpose.missing(new, b, me)) < len(gaps):
                text = re.sub(r"\s*—\s*", ", ", new)
        text = purpose.patch(text, b, me)
        issues = lint(text, allow=keep) + [v for k, v in purpose.missing(text, b, me).items() if k in ("leak", "numbers", "student")]
    if length_note:
        issues.append(length_note)
    if kind == "email" and not prof["samples"]["emails"]:
        issues.append("No sent emails imported yet, so this is guessed from your documents. "
                      "Import your sent mail (lulu style import-outlook) for a closer match.")
    # The style model learned the owner's typos along with their voice: spelling, then grammar
    # (lulu/grammar.py: rule-based, no AI; clear mistakes only, tone untouched).
    checked = grammar.proofread(text, keep=keep)
    confidential.assert_clean(checked["text"], "The draft")
    return {**checked, "issues_left": issues, "examples_used": [e["subject"] for e in examples]}


def draft(request: str, kind: str = "email") -> dict:
    """Write something the way the owner would. Never sends anything."""
    return _in_my_voice(f"Write this {kind}: {request}\nReturn only the {kind} text.", request, kind, request,
                        instruction=request, request=request)


def rewrite(text: str, how: str = "", kind: str = "email") -> dict:
    """_rewrite, checked: an email that asked for something must still ask for it afterwards."""
    from . import purpose
    d = _rewrite(text, how, kind)
    if kind == "email" and (gone := purpose.lost(d["text"], text)):
        again = _rewrite(text, (how.strip() + ". " if how.strip() else "") + f"Keep {' and '.join(gone)}", kind)
        if len(purpose.lost(again["text"], text)) < len(gone):
            d = again
        if (gone := purpose.lost(d["text"], text)):
            d["issues_left"] = [*d["issues_left"], f"This version dropped {' and '.join(gone)}: add it back before sending."]
    return d


def _rewrite(text: str, how: str = "", kind: str = "email") -> dict:
    """Rewrite the owner's (or anyone's) text the way the owner writes: same meaning, names, numbers
    and facts; only the voice changes. `how`: optional extra instruction ("shorter", "more formal")."""
    task = (f"Rewrite the text below the way they would write it. Keep its meaning, every fact, name, "
            f"date and number, and its language; don't add new content or answer it. Write complete, "
            f"natural sentences, as they would in a real {kind}: keep a greeting and sign-off if the "
            f"original has one, and keep roughly the same length unless told otherwise. "
            f"{('Also: ' + how.strip() + '. ') if how.strip() else ''}Return only the rewritten text."
            f"\n\n<text>\n{text}\n</text>")
    if rewrite_trained():
        # lulu-style was trained on rewrite pairs (ml/style/prepare.py) and passed the fact check:
        # ask it exactly the way it was trained, then the usual checks.
        from . import grammar, llm
        out = llm.ask("writing", REWRITE_INSTRUCTION + text
                      + (f"\n\n(Also: {how.strip()}.)" if how.strip() else ""), effort="medium", private=True)
        out, length_note = _fit_length(out, how, lambda ask: llm.ask("writing", ask, effort="low", private=True),
                                       source=text + " " + how)
        checked = grammar.proofread(out, keep=text + " " + how)
        confidential.assert_clean(checked["text"], "The draft")
        return {**checked, "issues_left": lint(checked["text"], allow=text + " " + how) + ([length_note] if length_note else []),
                "examples_used": []}
    # Until then the plain local model rewrites (it keeps the facts), guided by the owner's examples.
    # The first lulu-style invented names and dates when asked to rewrite.
    return _in_my_voice(task, text, kind, text + " " + how, "chat", instruction=how)


# Must match ml/style/prepare.py REWRITE_INSTRUCTION (what the model was trained on).
REWRITE_INSTRUCTION = "Rewrite this the way you would write it. Keep every fact, name, date and number.\n\n"


def rewrite_trained() -> bool:
    """Set by ml/style/retrain.py once a lulu-style trained with rewrite pairs is in Ollama."""
    try:
        return bool(json.loads((STYLE_DIR / "models" / "retrain_state.json").read_text()).get("rewrite_pairs"))
    except (OSError, ValueError):
        return False


# ---------------------------------------------------------------- the owner's prompts (to Claude and to Lulu)
PROMPTS_MD = STYLE_DIR / "prompts.md"           # everything the owner typed to Claude Code (readable, small)
LULU_LOG = STYLE_DIR / "lulu_prompts.jsonl"     # what the owner types to Lulu from now on
_SKIP_START = ("<", "[", "Caveat:", "This session is being continued", "Base directory for this skill",
               "Tool loaded.", "Continue from where you left off",
               "Task (from the session that started this one)",          # briefs Claude wrote for new sessions
               "Background (from the session that started this one)")


_LOGLINE = re.compile(r"^\s*(\w+(Error|Exception|Warning):|\[|>>>|\$ |PS [A-Z]:|Traceback|File \"|at [\w.$]+\(|={3,}|-{3,}|\*{3,}|#include|"
                      r"import |from \S+ import|def |class |return |\w+@\w+:|[A-Za-z]:\\\\)")
_CODECH = re.compile(r"[=(){}\[\];<>_#|\\/]")
_CODELINE = re.compile(r"^(%|//|/\*|\*/|end\b|else\b|elif\b|elseif\b|endif\b|end;|for\s+\w+\s*=|while\s|if\s.*[=<>]|"
                       r"case\s|switch\s|function\s|\w+\s*=\s*[\w\[(\-\d.'\"]+.*;?$)")


def typed_part(text: str) -> str:
    """Keep only what a person typed: drop code blocks, logs, stack traces and pasted output lines."""
    text = re.sub(r"(?s)```.*?```", "", text)
    keep = []
    for line in text.split("\n"):
        s = line.strip()
        if not s:
            keep.append("")
            continue
        words = s.split()
        if _LOGLINE.match(line) or (len(_CODECH.findall(s)) / max(1, len(words)) > 0.5 and len(words) > 2):
            continue
        if _CODELINE.match(s):                                        # MATLAB/C/Python statements, comments
            continue
        if sum(any(ch.isdigit() for ch in w) or "=" in w for w in words) / len(words) > 0.35:   # numbers/key=value logs
            continue
        if line.startswith(("    ", "\t")) and _CODECH.search(s):          # indented code
            continue
        keep.append(line.rstrip())
    return re.sub(r"\n{3,}", "\n\n", "\n".join(keep)).strip()


def _clean_prompt(text: str) -> str:
    text = re.sub(r"(?s)<system-reminder>.*?</system-reminder>", "", text)
    text = re.sub(r"(?s)<pasted_content[^>]*>.*?</pasted_content[^>]*>", "", text)   # pasted = not their writing
    return typed_part(text)


def _custom_answers(result: dict) -> list[str]:
    """Answers the owner typed to Claude's questions (not the option buttons they clicked)."""
    labels = {o.get("label", "") for q in result.get("questions", []) for o in q.get("options", [])}
    out = []
    for ans in (result.get("answers") or {}).values():
        ans = str(ans).strip()
        if ans and not all(part.strip() in labels for part in ans.split(",")):
            out.append(ans)
    return out


def extract_claude_history(projects_dir: Path | None = None) -> dict:
    """Collect what the owner typed to Claude Code on this machine into data/style/prompts.md."""
    projects_dir = projects_dir or Path.home() / ".claude" / "projects"
    found, skipped = _existing_prompts(), Counter()   # merge: keep prompts collected elsewhere
    for f in sorted(projects_dir.glob("*/*.jsonl")):
        if confidential.is_confidential(f.parent.name):
            skipped["protected project (not opened)"] += 1
            continue
        for line in f.open(encoding="utf-8", errors="replace"):
            if '"user"' not in line and "queued_command" not in line:
                continue
            try:
                o = json.loads(line)
            except json.JSONDecodeError:
                continue
            texts = []
            if o.get("type") == "user" and not o.get("isMeta") and not o.get("isSidechain"):
                c = o.get("message", {}).get("content")
                if isinstance(c, str):
                    texts.append(c)
                elif isinstance(c, list):
                    texts += [b.get("text", "") for b in c if b.get("type") == "text"]
                if isinstance(o.get("toolUseResult"), dict) and "answers" in o["toolUseResult"]:
                    texts += _custom_answers(o["toolUseResult"])
            elif o.get("type") == "attachment":
                a = o.get("attachment") or {}
                if a.get("type") == "queued_command" and (a.get("origin") or {}).get("kind") == "human":
                    texts.append(str(a.get("prompt", "")))
            for t in texts:
                t = _clean_prompt(t)
                if not t or t.startswith(_SKIP_START):
                    continue
                if confidential.is_confidential(t):
                    skipped["protected prompt"] += 1
                    continue
                key = " ".join(t.lower().split())
                if key not in found:
                    found[key] = (o.get("timestamp", ""), t)
    rows = _write_prompts(found)
    return {"prompts": len(rows), "words": sum(len(t.split()) for _, t in rows),
            "skipped": dict(skipped), "file": str(PROMPTS_MD)}


def _existing_prompts() -> dict:
    found = {}
    if PROMPTS_MD.exists():
        for block in PROMPTS_MD.read_text(encoding="utf-8").split("\n### ")[1:]:
            head, _, body = block.partition("\n")
            if body.strip():
                found[" ".join(body.strip().lower().split())] = (head.strip().replace(" ", "T"), body.strip())
    return found


def _write_prompts(found: dict) -> list:
    rows = sorted(found.values())
    STYLE_DIR.mkdir(parents=True, exist_ok=True)
    md = ["# Prompts written by the owner", "",
          "Everything the owner typed to Claude (Claude Code on this machine and claude.ai), oldest first.",
          "Pasted text, code, logs, system notes and protected material are left out. Lulu adds new",
          "prompts typed to her in data/style/lulu_prompts.jsonl. Private: never commit this file.", ""]
    for ts, t in rows:
        md += [f"### {ts[:16].replace('T', ' ')}", "", t, ""]
    PROMPTS_MD.write_text("\n".join(md), encoding="utf-8")
    return rows


def import_claude_export(path: str | Path) -> dict:
    """claude.ai data export (.zip or conversations.json): keep only what the owner typed."""
    path = Path(path)
    if path.suffix == ".zip":
        with zipfile.ZipFile(path) as z:
            name = next(n for n in z.namelist() if n.endswith("conversations.json"))
            convs = json.loads(z.read(name))
    else:
        convs = json.loads(path.read_text(encoding="utf-8"))
    found, skipped = _existing_prompts(), Counter()
    before = len(found)
    for c in convs:
        if confidential.is_confidential(f"{c.get('name', '')} {c.get('summary', '')}"):
            skipped["protected chat (not read)"] += 1
            continue
        for m in c.get("chat_messages", []):
            if m.get("sender") != "human":
                continue                     # Claude's replies are not the owner's writing (and not for training)
            raw = m.get("text") or "\n".join(b.get("text", "") for b in m.get("content", []) if b.get("type") == "text")
            t = _clean_prompt(raw)          # attachments/files are never used: they're pasted, not typed
            if len(t.split()) < 3:
                skipped["empty after removing pasted/code text"] += 1
                continue
            if confidential.is_confidential(t):
                skipped["protected prompt"] += 1
                continue
            key = " ".join(t.lower().split())
            found.setdefault(key, (m.get("created_at", ""), t))
    rows = _write_prompts(found)
    return {"chats": len(convs), "new_prompts": len(found) - before, "total_prompts": len(rows),
            "skipped": dict(skipped)}


def log_prompt(text: str, source: str = "lulu") -> None:
    """Called for every message the owner sends Lulu, so she keeps learning how they write."""
    t = text.strip()
    if not t or confidential.is_confidential(t):
        return
    STYLE_DIR.mkdir(parents=True, exist_ok=True)
    with LULU_LOG.open("a", encoding="utf-8") as f:
        f.write(json.dumps({"ts": store.today(), "source": source, "text": t}, ensure_ascii=False) + "\n")


def _spellfixed(texts: list[str]) -> tuple[list[str], int]:
    """Spelling-only fixes (lulu/spelling.py) for the training copy of the owner's prompts.
    prompts.md and lulu_prompts.jsonl, the originals, are never changed. Cached, so each prompt is
    checked once; a prompt that can't be checked goes in as written."""
    from . import spelling
    SPELL_CACHE = STYLE_DIR / "spelling_cache.json"     # original prompt hash -> spell-fixed text
    cache = json.loads(SPELL_CACHE.read_text(encoding="utf-8")) if SPELL_CACHE.exists() else {}
    out, fixed, dirty = [], 0, False
    for i, t in enumerate(texts):
        h = hashlib.sha256(t.encode()).hexdigest()[:16]
        if h not in cache:
            try:
                new, changes = spelling.fix(t)
            except Exception:
                out.append(t)
                continue
            cache[h] = {"text": new, "fixed": [f"{a} -> {b}" for a, b in changes]}
            dirty = True
            if dirty and i % 50 == 0:
                SPELL_CACHE.write_text(json.dumps(cache, ensure_ascii=False), encoding="utf-8")
        c = cache[h]
        fixed += bool(c["fixed"])
        out.append(c["text"])
    if dirty:
        SPELL_CACHE.write_text(json.dumps(cache, ensure_ascii=False), encoding="utf-8")
    return out, fixed


def import_prompts() -> dict:
    """Add prompts.md + Lulu's prompt log to the style corpus (kind "prompt"), spelling-fixed."""
    texts = []
    if PROMPTS_MD.exists():
        for block in PROMPTS_MD.read_text(encoding="utf-8").split("\n### ")[1:]:
            body = block.split("\n", 1)[1].strip() if "\n" in block else ""
            if body:
                texts.append(body)
    if LULU_LOG.exists():
        texts += [json.loads(l)["text"] for l in LULU_LOG.read_text(encoding="utf-8").splitlines() if l.strip()]
    texts = [t for t in texts if len(t.split()) >= 3 and not confidential.is_confidential(t)]
    checked, nfixed = _spellfixed(texts)
    new = [{"id": hashlib.sha256(t.encode()).hexdigest()[:16], "source": "prompts", "kind": "prompt",
            "label": "mine", "local_only": False, "audience": "assistant", "subject": "message to an AI assistant",
            "date": "", "words": len(c.split()), "text": c}
           for t, c in zip(texts, checked)]
    items = [i for i in _load_corpus() if i["kind"] != "prompt"]   # prompts are rebuilt from the sources each time
    _add(items, new)
    _save_corpus(items)
    return {"total_prompts": len({n["id"] for n in new}), "spelling_fixed_in": nfixed}


def stats() -> dict:
    items = _load_corpus()
    c = Counter((i["source"], i["label"]) for i in items)
    return {"total": len(items), "by_source_label": {f"{s}/{l}": n for (s, l), n in sorted(c.items())},
            "local_only": sum(i["local_only"] for i in items),
            "words_mine": sum(i["words"] for i in items if i["label"] == "mine")}
# Cups_Y1106
