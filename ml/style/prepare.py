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


def instruction(item: dict) -> str:
    size = "short" if item["words"] < 80 else "medium-length" if item["words"] < 250 else "long"
    if item["kind"] == "prompt":
        return f"Write a {size} message to your AI assistant."
    if item["kind"] == "slides":
        return f"Write the text for one presentation slide titled \"{item['subject']}\"."
    if item["kind"] == "email":
        who = {"professor": "a professor", "recruiter": "a recruiter or hiring manager",
               "academic": "someone at a university"}.get(item["audience"], "someone")
        return f"Write a {size} email to {who}. Subject: {item['subject'] or '(none)'}"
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
    reference = [i for i in items if i["label"] == "reference"]
    rows = [{"instruction": instruction(i), "output": i["text"], "source": i["source"], "id": i["id"]}
            for i in mine]
    out.mkdir(parents=True, exist_ok=True)
    pairs = rewrite_pairs(mine, out, new_neutral, seed) if new_neutral >= 0 else []
    rows += pairs
    (out / "rewrite_count.txt").write_text(str(len(pairs)), encoding="utf-8")
    random.Random(seed).shuffle(rows)
    n_val = max(1, len(rows) // 10) if len(rows) >= 10 else 0
    out.mkdir(parents=True, exist_ok=True)
    for name, part in (("sft_train", rows[n_val:]), ("sft_val", rows[:n_val])):
        (out / f"{name}.jsonl").write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in part),
                                           encoding="utf-8")
    (out / "ai_rejected.jsonl").write_text(
        "".join(json.dumps({"instruction": instruction(i), "rejected": i["text"]}, ensure_ascii=False) + "\n"
                for i in ai), encoding="utf-8")
    # Research vocabulary: plain text only, never formatted as the owner's voice.
    (out / "domain.jsonl").write_text("".join(json.dumps({"text": i["text"]}, ensure_ascii=False) + "\n"
                                              for i in reference), encoding="utf-8")
    print(f"SFT: {len(rows) - n_val} train / {n_val} val examples; AI-written examples: {len(ai)}; "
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
