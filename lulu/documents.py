"""Word documents, PDFs and slides from Downloads as training data.

Two steps, so the owner stays in control:
  1. `lulu style inventory-downloads` looks only at file names, folders and document metadata
     (author/title), never the contents, and writes data/style/downloads_inventory.csv with a
     guessed label per file:
       mine       the owner wrote it          -> teaches Lulu the owner's voice
       reference  papers, slides, handouts    -> teaches research vocabulary (kept apart from the voice)
       review     unclear, or might be client/other people's work -> left out until the owner says so
       skip       IDs, finances, transcripts, other people's resumes/letters, protected work
     The owner can edit the `label` column (and `include` yes/no) before importing.
  2. `lulu style import-documents` extracts text from rows with include=yes and adds them to the
     style corpus. Protected-keyword paragraphs are dropped (counted, never shown).
"""
from __future__ import annotations

import csv
import hashlib
import re
from collections import Counter
from pathlib import Path

import logging

from . import confidential, persona, style

logging.getLogger("pypdf").setLevel(logging.ERROR)     # malformed-font warnings are harmless noise
from .config import DOWNLOADS, is_blocked

INVENTORY = style.STYLE_DIR / "downloads_inventory.csv"
TYPES = {".pdf", ".docx", ".pptx"}
DEV_DIRS = re.compile(r"[\\/](node_modules|\.git|\.venv|venv|site-packages|__pycache__|build|dist|"
                      r"\.next|\.cache|_temp_matlab\w*|MathWorks)[\\/]", re.I)
SKIP_NAMES = re.compile(r"transcript|grades?\b|marksheet|(bank|student|funds|account)\W*statement|passport|visa|i-?20|ds-?160|ssn|"
                        r"\birs\b|tax|w-?2|1098|invoice|receipt|bank|funds|offer.?letter|lease|insurance|"
                        r"medical|prescription|ticket|boarding|proof.?of|address|aadha+r|pan.?card|id.?card|"
                        r"licen[cs]e|certificate|hackerrank|coursera|nptel|mooc|log.?book|acceptance.?form|"
                        r"\bform\b|attendance|admit.?card|fee|payment|plan.?of.?study|signed|\bpan\b|attested|template", re.I)
NO_PROSE_DIRS = re.compile(r"(^|[\\/])(certificates?|masters grades|grades|transcripts?)([\\/]|$)", re.I)
OTHERS_LETTERS = re.compile(r"\blor\b|_lor|lor_|recommendation|reference.?letter", re.I)
RESUME = re.compile(r"resume|\bcv\b|_cv|cv_|curriculum", re.I)
CLIENTISH = re.compile(r"\bllc\b|\binc\b|client|business|shop|store|restaurant|salon|clinic|"
                       r"\bform\(|registration", re.I)
REFERENCE_HINTS = re.compile(r"lecture|slides?|chapter|handout|syllabus|lab\d|homework|hw\d|assignment|"
                             r"exam|midterm|final|project.?\d|phase|manual|datasheet|tutorial|"
                             r"\d{4}\.\d{4,5}|arxiv|paper|survey|ieee|proceedings", re.I)
MINE_HINTS = re.compile(r"\bsop\b|statement.?of.?purpose|personal.?statement|research.?statement|"
                        r"cover.?letter|report|writeup|essay|proposal|reflection", re.I)


def _owner_tokens() -> list[str]:
    o = persona.owner()
    toks = {t.lower() for t in re.split(r"[\s_]+", o["name"]) if len(t) > 2}
    if o["github_user"]:
        toks.add(o["github_user"].lower())
    toks |= {str(i).lower() for i in persona._load().get("style", {}).get("my_ids", [])}   # e.g. student IDs
    return sorted(toks)


def _folder_rules() -> dict[str, str]:
    """Owner's per-folder decisions from data/private.yaml: style.folder_labels {folder: label}."""
    return {k.lower(): v for k, v in (persona._load().get("style", {}).get("folder_labels") or {}).items()}


def _other_ids() -> list[str]:
    return [str(i).lower() for i in persona._load().get("style", {}).get("other_ids", [])]


def _meta(path: Path) -> dict:
    """Author/title/pages from document properties (no body text is read)."""
    try:
        if path.suffix == ".pdf":
            from pypdf import PdfReader
            r = PdfReader(str(path))
            m = r.metadata or {}
            return {"author": str(m.get("/Author") or ""), "title": str(m.get("/Title") or ""),
                    "pages": len(r.pages)}
        if path.suffix == ".docx":
            import docx
            p = docx.Document(str(path)).core_properties
            return {"author": p.author or "", "title": p.title or "", "pages": ""}
        if path.suffix == ".pptx":
            import pptx
            d = pptx.Presentation(str(path))
            return {"author": d.core_properties.author or "", "title": d.core_properties.title or "",
                    "pages": len(d.slides)}
    except Exception as e:
        return {"author": "", "title": "", "pages": "", "error": type(e).__name__}
    return {"author": "", "title": "", "pages": ""}


def guess(path: Path, meta: dict, owner: list[str]) -> tuple[str, str]:
    rel = str(path.relative_to(DOWNLOADS)) if DOWNLOADS in path.parents else path.name
    low = rel.lower()
    by_name = any(t in low for t in owner)
    by_author = any(t in (meta.get("author") or "").lower() for t in owner)
    top = rel.replace("/", "\\").split("\\")[0].lower()
    if (rule := _folder_rules().get(top)):
        return rule, f"your rule for folder '{top}'"
    if SKIP_NAMES.search(path.name) or NO_PROSE_DIRS.search(rel):
        return "skip", "personal record or no prose (ID, finance, grades, certificate, form, ...)"
    if any(i in low for i in _other_ids()):
        return "skip", "someone else's work (their ID in the name)"
    if OTHERS_LETTERS.search(path.name):
        return "skip", "letter written by someone else (or a draft of one)"
    if RESUME.search(path.name) and not (by_name or by_author):
        return "skip", "someone else's resume"
    if CLIENTISH.search(rel):
        return "review", "might be client or other people's work; check before including"
    if by_author or (by_name and (MINE_HINTS.search(low) or RESUME.search(low))):
        return "mine", "authored by you" if by_author else "your name in the file name"
    if by_name:
        return "mine", "your name or ID in the file name (coursework / your document)"
    if MINE_HINTS.search(low):
        return "review", "looks like something you'd write, but no name/author match"
    if REFERENCE_HINTS.search(low) or (meta.get("pages") and int(meta["pages"] or 0) > 8 and path.suffix == ".pdf"):
        return "reference", "paper / course material"
    return "review", "unclear who wrote it"


def _first_page(path: Path) -> str:
    """Opening text of a file, read locally only to decide its label (never stored or shown)."""
    try:
        if path.suffix == ".pdf":
            from pypdf import PdfReader
            r = PdfReader(str(path))
            return (r.pages[0].extract_text() or "")[:3000] if r.pages else ""
        if path.suffix == ".docx":
            import docx
            return " ".join(p.text for p in docx.Document(str(path)).paragraphs[:40])[:3000]
        if path.suffix == ".pptx":
            import pptx
            s = pptx.Presentation(str(path)).slides
            return " ".join(sh.text_frame.text for sh in (s[0].shapes if len(s) else [])
                            if getattr(sh, "has_text_frame", False))[:3000]
    except Exception:
        return ""
    return ""


PAPER = re.compile(r"\babstract\b", re.I)
PAPER_MARKS = re.compile(r"et al\.|\[\d+\]|doi|arxiv|ieee|proceedings|keywords|index terms|university", re.I)


def second_look(path: Path, owner: list[str]) -> tuple[str, str] | None:
    """For unclear files: decide from the first page. Returns None if still unclear."""
    text = _first_page(path)
    if not text:
        return None
    if confidential.is_confidential(text):
        return "skip", "protected content on the first page"
    low = text.lower()
    if any(t in low for t in owner if len(t) > 4) and not CLIENTISH.search(str(path)):
        return "mine", "your name/ID on the first page"
    if PAPER.search(text) and len(PAPER_MARKS.findall(text)) >= 2:
        return "reference", "research paper (abstract + citations on the first page)"
    return None


def inventory(root: Path = DOWNLOADS) -> dict:
    owner = _owner_tokens()
    rows, counts = [], Counter()
    for p in sorted(root.rglob("*")):
        if p.suffix.lower() not in TYPES or not p.is_file() or DEV_DIRS.search(str(p)) or p.name.startswith("._"):
            continue
        if is_blocked(p):
            counts["blocked (never opened)"] += 1
            continue
        if confidential.is_confidential(str(p.relative_to(root))):
            counts["protected (never opened)"] += 1
            continue
        meta = _meta(p)
        label, why = guess(p, meta, owner)
        if label == "review" and not why.startswith("might be client"):
            label, why = second_look(p, owner) or (label, why)
        if label == "review" and not why.startswith("might be client"):
            default = persona._load().get("style", {}).get("unclear_default")
            if default in ("mine", "reference", "skip"):
                label, why = default, f"unclear; your default ({default})"
        counts[label] += 1
        rows.append({"include": "yes" if label in ("mine", "reference") else "no", "label": label,
                     "path": str(p.relative_to(root)), "type": p.suffix.lower()[1:],
                     "pages": meta.get("pages", ""), "author": (meta.get("author") or "")[:60],
                     "reason": why})
    style.STYLE_DIR.mkdir(parents=True, exist_ok=True)
    with INVENTORY.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]) if rows else ["include", "label", "path"])
        w.writeheader()
        w.writerows(rows)
    return {"files": len(rows), "by_label": dict(counts), "inventory": str(INVENTORY)}


# ---------------------------------------------------------------- text extraction
_REFS = re.compile(r"^\s*(references|bibliography|acknowledg(e)?ments)\s*$", re.I | re.M)


def _chunks(text: str, target: int = 140) -> list[str]:
    """Split running text into ~target-word passages at sentence boundaries."""
    text = re.sub(r"-\n(?=[a-z])", "", text)                  # re-join hyphenated line breaks
    text = re.sub(r"\s*\n\s*", " ", text)
    sents = re.split(r"(?<=[.!?])\s+(?=[A-Z(])", text)
    out, cur = [], []
    for s in sents:
        cur.append(s)
        if sum(len(x.split()) for x in cur) >= target:
            out.append(" ".join(cur)); cur = []
    if cur and sum(len(x.split()) for x in cur) >= 25:
        out.append(" ".join(cur))
    return [c for c in out if _prose(c)]


CODE_CHARS = re.compile(r"[=(){}\[\]_<>;#]|\b(def|import|return|for|in|self|print)\b")
CAPTIONS = re.compile(r"\b(Figure|Fig\.|Table)\s+\d", re.I)


def _prose(t: str) -> bool:
    """Real sentences only: not code, tables of contents, or runs of figure/table captions."""
    words = t.split()
    if len(words) < 25:
        return False
    alpha = sum(w.strip(".,;:!?'\"()").isalpha() for w in words) / len(words)
    if alpha < 0.65 or re.search(r"(\S+\s+){0,3}\.{5,}", t):
        return False
    if len(CODE_CHARS.findall(t)) / len(words) > 0.12:
        return False
    return len(CAPTIONS.findall(t)) < 2


def extract(path: Path, max_pages: int = 60) -> list[str]:
    suf = path.suffix.lower()
    if suf == ".pdf":
        from pypdf import PdfReader
        r = PdfReader(str(path))
        if len(r.pages) > max_pages:
            return []                                           # books/manuals: skip
        text = "\n".join((pg.extract_text() or "") for pg in r.pages)
        if (m := _REFS.search(text)) and m.start() > len(text) * 0.5:
            text = text[:m.start()]
        return _chunks(text)
    if suf == ".docx":
        import docx
        d = docx.Document(str(path))
        paras = [p.text.strip() for p in d.paragraphs if p.text.strip()]
        out, buf = [], []
        for p in paras:                                          # merge short lines into passages
            buf.append(p)
            if sum(len(x.split()) for x in buf) >= 60:
                out.append(" ".join(buf)); buf = []
        if buf:
            out.append(" ".join(buf))
        return [o for o in out if _prose(o)]
    if suf == ".pptx":
        import pptx
        out = []
        for slide in pptx.Presentation(str(path)).slides:
            bits = [sh.text_frame.text.strip() for sh in slide.shapes
                    if getattr(sh, "has_text_frame", False) and sh.text_frame.text.strip()]
            t = ". ".join(b.replace("\n", ". ") for b in bits)
            if len(t.split()) >= 15:
                out.append(t)
        return out
    return []


def _shingles(t: str) -> set[str]:
    w = re.findall(r"\w+", t.lower())
    return {" ".join(w[k:k + 6]) for k in range(max(1, len(w) - 5))}


THIRD_PARTY = re.compile(r"(^|[\\/])(third_party|external|vendor)[\\/]", re.I)


def import_documents(min_label_rows: bool = True) -> dict:
    if not INVENTORY.exists():
        raise SystemExit("Run `lulu style inventory-downloads` first, then review the CSV.")
    rows = list(csv.DictReader(INVENTORY.open(encoding="utf-8")))
    items = [i for i in style._load_corpus() if i.get("source") != "downloads"]   # rebuilt each time
    counts, protected, failed = Counter(), 0, 0
    seen_text: set[str] = set()                    # drafts and copies of one report count once, the owner's first
    rows.sort(key=lambda r: r["label"] != "mine")
    for r in rows:
        if r["include"].strip().lower() != "yes" or r["label"] not in ("mine", "human", "reference", "ai"):
            continue
        if r["label"] == "mine" and THIRD_PARTY.search(r["path"]):
            r["label"] = "human"                       # bundled with other people's software: not the owner's writing
        p = DOWNLOADS / r["path"]                      # (an absolute path stays as it is)
        if is_blocked(p) or confidential.is_confidential(r["path"]):
            continue
        try:
            passages = extract(p, max_pages=60 if r["label"] == "reference" else 150)     # own reports run long
        except Exception:
            failed += 1
            continue
        for t in passages:
            if confidential.is_confidential(t):
                protected += 1
                continue
            s = _shingles(t)
            if len(s & seen_text) > 0.6 * len(s):
                counts["near-duplicate, skipped"] += 1
                continue
            seen_text |= s
            items.append({"id": hashlib.sha256(t.encode()).hexdigest()[:16], "source": "downloads",
                          "kind": "slides" if p.suffix == ".pptx" else "document", "label": r["label"],
                          "local_only": False, "audience": "academic", "subject": p.stem, "date": "",
                          "words": len(t.split()), "text": t})
            counts[r["label"]] += 1
    seen, unique = set(), []
    for i in items:
        if i["id"] not in seen:
            seen.add(i["id"]); unique.append(i)
    style._save_corpus(unique)
    return {"passages": dict(counts), "protected_dropped": protected, "unreadable_files": failed}
# Cups_Y1106
