"""Build training data for the owner's writing style from Lulu's style corpus.

Runs entirely on the owner's machine; no outside AI service is used.
  python ml/style/prepare.py                 -> data/style/train/{sft_train,sft_val}.jsonl, ai_rejected.jsonl

SFT: each of the owner's emails/paragraphs becomes (instruction -> their exact text). The
instruction is built from metadata only (kind, audience, subject, length), so the model learns
to go from "what to write" to how the owner writes it.
Rewrite pairs (issue #4): plain local Qwen writes a neutral version of a piece of the owner's
writing, and the pair (REWRITE_INSTRUCTION + neutral -> the owner's original) teaches the model to
keep the content and change only the voice. Neutral versions are cached
(data/style/train/neutral_cache.json); at most --new-neutral are made per run, so the nightly
retrain fits its window and coverage grows night by night.
DPO: train_dpo.py pairs the owner's text (chosen) with the base model's generic version of
the same instruction (rejected). Overleaf documents labeled "ai" are saved separately as extra
rejected-style examples.
"""
from __future__ import annotations

import argparse
import json
import random
import sys
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
CORPUS = ROOT / "data" / "style" / "corpus.jsonl"
OUT = ROOT / "data" / "style" / "train"
OLLAMA = "http://127.0.0.1:11434"
NEUTRAL_MODEL = "qwen3:4b-instruct-2507-q4_K_M"
# Must match lulu/style.py REWRITE_INSTRUCTION: the model is asked exactly this at rewrite time.
REWRITE_INSTRUCTION = "Rewrite this the way you would write it. Keep every fact, name, date and number.\n\n"
NEUTRAL_PROMPT = ("Rewrite the text below in plain, neutral, standard English, the way a generic assistant "
                  "would: full sentences, standard capitalisation, punctuation and spelling, and your own "
                  "wording, so the result reads differently from the original. Keep every fact, name, date "
                  "and number and the same language; don't add, drop or answer anything. Return only the "
                  "rewritten text.\n\n")


EMAIL_SHARE, MAX_COPIES = 0.2, 6       # emails are few next to chat prompts: repeat them up to this share
EMAIL_ASKS = ["Write a {size} email to {who}. Subject: {subject}",
              "Draft a {size} email to {who} about: {subject}",
              "I need a {size} email to {who}. It's about {subject}.",
              "Email {who}. Subject: {subject}. Keep it {size}.",
              "Write {who} a {size} email, subject \"{subject}\".",
              "Help me write a {size} email to {who} regarding {subject}."]

# Other people's emails (label "human"): how people write, kept apart from how the owner writes.
HUMAN_ASK = "Write a {size} email the way a person naturally would (not in the owner's own voice). Subject: {subject}"

HUMAN_DOC_ASK = "Write a {size} paragraph the way a person naturally would (not in the owner's own voice). Document: {subject}"
HUMAN_MAX_WORDS, HUMAN_MAX_LINKS = 400, 4      # longer or link-heavy ones are announcements, not how people talk


def human_tone(i: dict) -> bool:
    return i["label"] == "human" and i["words"] <= HUMAN_MAX_WORDS and i["text"].count("http") <= HUMAN_MAX_LINKS


def instruction(item: dict, ask: int = 0) -> str:
    size = "short" if item["words"] < 80 else "medium-length" if item["words"] < 250 else "long"
    if item["kind"] == "prompt":
        return f"Write a {size} message to your AI assistant."
    if item["kind"] == "slides":
        return f"Write the text for one presentation slide titled \"{item['subject']}\"."
    if item["label"] == "human" and item["kind"] != "email":
        return HUMAN_DOC_ASK.format(size=size, subject=item["subject"])
    if item["label"] == "human":
        return HUMAN_ASK.format(size=size, subject=item["subject"] or "(none)")
    if item["kind"] == "email":
        who = {"professor": "a professor", "recruiter": "a recruiter or hiring manager",
               "academic": "someone at a university"}.get(item["audience"], "someone")
        return EMAIL_ASKS[ask % len(EMAIL_ASKS)].format(size=size, who=who, subject=item["subject"] or "(none)")
    return f"Write a {size} paragraph for an academic document titled \"{item['subject']}\"."


def neutral(text: str) -> str | None:
    """A neutral version of text, or None when the model gave it back unchanged.
    Raises OSError when Ollama can't be reached."""
    body = {"model": NEUTRAL_MODEL, "stream": False, "keep_alive": "5m",
            "options": {"temperature": 0.3, "num_predict": 700, "num_ctx": 4096},
            "messages": [{"role": "user", "content": NEUTRAL_PROMPT + text}]}
    req = urllib.request.Request(OLLAMA + "/api/chat", data=json.dumps(body).encode(),
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=180) as r:
        out = json.loads(r.read())["message"]["content"].strip()
    return out if out and out.strip() != text.strip() else None


def rewrite_pairs(mine: list[dict], out: Path, new_limit: int, seed: int) -> list[dict]:
    """(neutral version -> owner's text) for pieces of 12-350 words; makes at most new_limit new
    neutral versions this run (cached, keyed by corpus id)."""
    cache_path = out / "neutral_cache.json"
    cache = json.loads(cache_path.read_text(encoding="utf-8")) if cache_path.exists() else {}
    fit = [i for i in mine if 12 <= i["words"] <= 350]
    random.Random(seed).shuffle(fit)
    fit.sort(key=lambda i: i["kind"] != "email")         # emails get their neutral versions first
    made = errors = 0
    for i in fit:
        if i["id"] in cache or made >= new_limit:
            continue
        try:
            n = neutral(i["text"])
            errors = 0
        except (OSError, ValueError, KeyError):
            errors += 1
            if errors >= 3:                # Ollama down: skip the rest this run
                print("Ollama unreachable: no more neutral versions this run.")
                break
            continue
        if n is None:                      # given back unchanged: skip just this piece
            continue
        cache[i["id"]] = n
        made += 1
        if made % 50 == 0:
            cache_path.write_text(json.dumps(cache, ensure_ascii=False), encoding="utf-8")
    cache_path.write_text(json.dumps(cache, ensure_ascii=False), encoding="utf-8")
    rows = [{"instruction": REWRITE_INSTRUCTION + cache[i["id"]], "output": i["text"],
             "source": i["source"], "id": i["id"] + "-rw"} for i in fit if i["id"] in cache]
    print(f"Rewrite pairs: {len(rows)} ({made} new neutral versions this run).")
    return rows


def main(seed: int = 7, corpus: Path = CORPUS, out: Path = OUT, new_neutral: int = 600) -> None:
    if not corpus.exists():
        sys.exit("No corpus yet. Import writing with `lulu style import-mbox` / `import-overleaf` first.")
    items = [json.loads(l) for l in corpus.read_text(encoding="utf-8").splitlines() if l.strip()]
    mine = [i for i in items if i["label"] == "mine"]
    ai = [i for i in items if i["label"] == "ai"]
    reference = [i for i in items if i["label"] == "reference" or (i["label"] == "human" and not human_tone(i))]
    rows = [{"instruction": instruction(i), "output": i["text"], "source": i["source"], "id": i["id"]}
            for i in [*mine, *(i for i in items if human_tone(i))]]
    out.mkdir(parents=True, exist_ok=True)
    pairs = rewrite_pairs(mine, out, new_neutral, seed) if new_neutral >= 0 else []
    rows += pairs
    (out / "rewrite_count.txt").write_text(str(len(pairs)), encoding="utf-8")
    # Validation is split by piece, so no copy or rewrite of a validation piece is trained on.
    n_val = max(1, len(rows) // 10) if len(rows) >= 10 else 0
    random.Random(seed).shuffle(rows)
    val_ids = {r["id"].removesuffix("-rw") for r in rows[:n_val]} if n_val else set()
    val = [r for r in rows if r["id"].removesuffix("-rw") in val_ids]
    train = [r for r in rows if r["id"].removesuffix("-rw") not in val_ids]
    # Emails are a small part of what the owner wrote but most of what Lulu writes for them.
    emails = {i["id"]: i for i in mine if i["kind"] == "email"}
    mail_rows = [r for r in train if r["id"].removesuffix("-rw") in emails]
    print(f"General human tone (other people's writing): {sum(map(human_tone, items))} pieces.")
    if mail_rows:
        others = len(train) - len(mail_rows)
        copies = max(1, min(MAX_COPIES, round(EMAIL_SHARE / (1 - EMAIL_SHARE) * others / len(mail_rows))))
        for n in range(1, copies):
            train += [{**r, "instruction": r["instruction"] if r["id"].endswith("-rw") else instruction(emails[r["id"]], n)}
                      for r in mail_rows]
        random.Random(seed).shuffle(train)
        print(f"Emails: {len(emails)} pieces, {copies}x in training "
              f"({len(mail_rows) * copies * 100 // len(train)}% of it).")
    out.mkdir(parents=True, exist_ok=True)
    for name, part in (("sft_train", train), ("sft_val", val)):
        (out / f"{name}.jsonl").write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in part),
                                           encoding="utf-8")
    (out / "ai_rejected.jsonl").write_text(
        "".join(json.dumps({"instruction": instruction(i), "rejected": i["text"]}, ensure_ascii=False) + "\n"
                for i in ai), encoding="utf-8")
    # Research vocabulary: plain text only, never formatted as the owner's voice.
    (out / "domain.jsonl").write_text("".join(json.dumps({"text": i["text"]}, ensure_ascii=False) + "\n"
                                              for i in reference), encoding="utf-8")
    print(f"SFT: {len(train)} train / {len(val)} val examples; AI-written examples: {len(ai)}; "
          f"reference passages: {len(reference)}. "
          f"Saved in {out}")
    if len(rows) < 150:
        print("Tip: fewer than ~150 examples. Style training works best with a few hundred or more.")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--new-neutral", type=int, default=600,
                    help="new neutral versions to make with the local model this run (-1: no rewrite pairs)")
    main(new_neutral=ap.parse_args().new_neutral)
# Cups_Y1106
