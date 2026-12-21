"""Build training data for the owner's writing style from Lulu's style corpus.

Runs entirely on the owner's machine; no outside AI service is used.
  python ml/style/prepare.py                 -> data/style/train/{sft_train,sft_val}.jsonl, ai_rejected.jsonl

SFT: each of the owner's emails/paragraphs becomes (instruction -> their exact text). The
instruction is built from metadata only (kind, audience, subject, length), so the model learns
to go from "what to write" to how the owner writes it.
DPO: train_dpo.py pairs the owner's text (chosen) with the base model's generic version of
the same instruction (rejected). Overleaf documents labeled "ai" are saved separately as extra
rejected-style examples.
"""
from __future__ import annotations

import json
import random
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
CORPUS = ROOT / "data" / "style" / "corpus.jsonl"
OUT = ROOT / "data" / "style" / "train"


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


def main(seed: int = 7, corpus: Path = CORPUS, out: Path = OUT) -> None:
    if not corpus.exists():
        sys.exit("No corpus yet. Import writing with `lulu style import-mbox` / `import-overleaf` first.")
    items = [json.loads(l) for l in corpus.read_text(encoding="utf-8").splitlines() if l.strip()]
    mine = [i for i in items if i["label"] == "mine"]
    ai = [i for i in items if i["label"] == "ai"]
    reference = [i for i in items if i["label"] == "reference"]
    rows = [{"instruction": instruction(i), "output": i["text"], "source": i["source"], "id": i["id"]}
            for i in mine]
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
    main()
# Cups_Y1106
