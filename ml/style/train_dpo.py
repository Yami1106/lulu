"""Stage 2b: push the style model away from generic AI writing (DPO).

Pairs, all built on this machine:
  chosen   = the owner's real text for an instruction
  rejected = the untuned BASE model's answer to the same instruction (generic AI writing),
             plus the owner's AI-written Overleaf paragraphs where an instruction matches.
Run after train_sft.py:
  python ml/style/train_dpo.py [--pairs 300] [--beta 0.1]
Output: data/style/models/dpo-adapter/

NOTE for the agent running this: TRL's DPOTrainer arguments change between versions; check
the installed version's docs and adjust. Keep data and models on this machine.
"""
from __future__ import annotations

import argparse
import json
import random
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
TRAIN = ROOT / "data" / "style" / "train"
MODELS = ROOT / "data" / "style" / "models"



def official_template(tok) -> None:
    """Unsloth's copy of the tokenizer carries the hybrid Qwen3 chat template, which wraps every
    answer in an empty <think></think>; the model then learns to write those tags. 2507 Instruct
    doesn't think, so train with its own template (from the Hugging Face cache)."""
    from transformers import AutoTokenizer
    try:
        tok.chat_template = AutoTokenizer.from_pretrained("Qwen/Qwen3-4B-Instruct-2507").chat_template
    except Exception as e:
        print(f"Couldn't load Qwen's own chat template ({e}); keeping the tokenizer's.")

def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--pairs", type=int, default=300)
    ap.add_argument("--beta", type=float, default=0.1)
    ap.add_argument("--max-len", type=int, default=1536)
    a = ap.parse_args()

    from unsloth import FastLanguageModel, PatchDPOTrainer   # must be imported before trl/transformers
    from datasets import Dataset
    from trl import DPOConfig, DPOTrainer
    PatchDPOTrainer()

    base_id = (MODELS / "sft-adapter" / "base_model.txt").read_text().strip()
    rows = [json.loads(l) for l in (TRAIN / "sft_train.jsonl").read_text(encoding="utf-8").splitlines() if l.strip()]
    random.Random(7).shuffle(rows)
    rows = rows[: a.pairs]

    # 1) Generic answers from the untuned base model = "rejected".
    base, tok = FastLanguageModel.from_pretrained(base_id, max_seq_length=a.max_len, load_in_4bit=True)
    official_template(tok)
    FastLanguageModel.for_inference(base)
    rejected = []
    for r in rows:
        ids = tok.apply_chat_template([{"role": "user", "content": r["instruction"]}],
                                      add_generation_prompt=True, return_tensors="pt").to(base.device)
        out = base.generate(input_ids=ids, max_new_tokens=400, do_sample=True, temperature=0.7)
        rejected.append(tok.decode(out[0][ids.shape[1]:], skip_special_tokens=True).strip())
    del base

    def pair(prompt: str, chosen: str, rej: str) -> dict:   # chat format, so TRL applies the model's template
        return {"prompt": [{"role": "user", "content": prompt}],
                "chosen": [{"role": "assistant", "content": chosen}],
                "rejected": [{"role": "assistant", "content": rej}]}
    pairs = [pair(r["instruction"], r["output"], rj) for r, rj in zip(rows, rejected)]
    ai_path = TRAIN / "ai_rejected.jsonl"
    if ai_path.exists():   # owner's own AI-written paragraphs, paired with an owner paragraph of the same kind
        docs = [r for r in rows if r["instruction"].startswith("Write a") and "paragraph" in r["instruction"]]
        for j, l in enumerate(ai_path.read_text(encoding="utf-8").splitlines()):
            if docs and l.strip():
                ai = json.loads(l)
                d = docs[j % len(docs)]
                pairs.append(pair(d["instruction"], d["output"], ai["rejected"]))

    # 2) DPO on top of the SFT adapter.
    model, tok = FastLanguageModel.from_pretrained(str(MODELS / "sft-adapter"), max_seq_length=a.max_len,
                                                   load_in_4bit=True)
    official_template(tok)
    trainer = DPOTrainer(
        model=model, ref_model=None, processing_class=tok, train_dataset=Dataset.from_list(pairs),
        args=DPOConfig(output_dir=str(MODELS / "dpo-run"), beta=a.beta, learning_rate=5e-6,
                       num_train_epochs=1, per_device_train_batch_size=1, gradient_accumulation_steps=8,
                       max_length=a.max_len, logging_steps=10,
                       save_strategy="no", report_to="none", seed=7))
    trainer.train()
    out = MODELS / "dpo-adapter"
    out.mkdir(parents=True, exist_ok=True)
    model.save_pretrained(str(out))
    tok.save_pretrained(str(out))
    print(f"Saved to {out} ({len(pairs)} preference pairs). Next: python ml/style/compare.py")


if __name__ == "__main__":
    main()
# Cups_Y1106
