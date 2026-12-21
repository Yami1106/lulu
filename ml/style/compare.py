"""Blind test: can the owner tell their own writing from the style model's?

For held-out instructions, shows two texts in random order: the owner's real one and the
model's. The owner picks which one they wrote (or "can't tell"). Results go to
data/style/compare_results.jsonl. Around 50% correct guesses = the model is hard to tell apart.
  python ml/style/compare.py [--adapter dpo-adapter|sft-adapter] [--n 20]
"""
from __future__ import annotations

import argparse
import json
import random
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
TRAIN = ROOT / "data" / "style" / "train"
MODELS = ROOT / "data" / "style" / "models"


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--adapter", default="dpo-adapter")
    ap.add_argument("--n", type=int, default=20)
    a = ap.parse_args()
    from unsloth import FastLanguageModel
    model, tok = FastLanguageModel.from_pretrained(str(MODELS / a.adapter), max_seq_length=2048, load_in_4bit=True)
    FastLanguageModel.for_inference(model)
    rows = [json.loads(l) for l in (TRAIN / "sft_val.jsonl").read_text(encoding="utf-8").splitlines() if l.strip()]
    rng = random.Random()
    rng.shuffle(rows)
    right = told = 0
    log = (ROOT / "data" / "style" / "compare_results.jsonl").open("a", encoding="utf-8")
    for r in rows[: a.n]:
        ids = tok.apply_chat_template([{"role": "user", "content": r["instruction"]}],
                                      add_generation_prompt=True, return_tensors="pt").to(model.device)
        out = model.generate(input_ids=ids, max_new_tokens=500, do_sample=True, temperature=0.7)
        gen = tok.decode(out[0][ids.shape[1]:], skip_special_tokens=True).strip()
        pair = [("you", r["output"]), ("model", gen)]
        rng.shuffle(pair)
        print("\n" + "=" * 70 + f"\n{r['instruction']}\n\n[A]\n{pair[0][1]}\n\n[B]\n{pair[1][1]}\n")
        pick = input("Which did YOU write? (a/b/?): ").strip().lower()
        if pick in ("a", "b"):
            told += 1
            right += pair[0 if pick == "a" else 1][0] == "you"
        log.write(json.dumps({"instruction": r["instruction"], "pick": pick, "order": [p[0] for p in pair]}) + "\n")
    if told:
        print(f"\nYou picked your own text {right}/{told} times ({100 * right / told:.0f}%). "
              "Near 50% means the model's writing is hard to tell from yours.")


if __name__ == "__main__":
    main()
# Cups_Y1106
