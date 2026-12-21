"""Stage 2a: teach a small open model the owner's writing style (QLoRA with Unsloth).

Run on the always-on server (RTX 4050, 6 GB VRAM), inside ml/.venv:
  pip install unsloth          # follow https://docs.unsloth.ai for the CUDA-matching install
  python ml/style/train_sft.py --model <4-bit base model id> [--epochs 2]

Pick a 3-4B instruct model as the base (it fits 6 GB comfortably; 7-8B only barely, with
--max-len 1024). Check Unsloth's current model list for 4-bit "bnb" variants.
Output: data/style/models/sft-adapter/ (a small LoRA adapter; the base model is unchanged).

NOTE for the agent running this: Unsloth/TRL argument names change between versions.
If something here doesn't match the installed version, check its docs and adjust; keep the
data paths, the held-out validation, and the "never upload the data or model" rule.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
TRAIN = ROOT / "data" / "style" / "train"
OUT = ROOT / "data" / "style" / "models" / "sft-adapter"


def load(name: str) -> list[dict]:
    p = TRAIN / f"{name}.jsonl"
    return [json.loads(l) for l in p.read_text(encoding="utf-8").splitlines() if l.strip()] if p.exists() else []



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
    ap.add_argument("--model", required=True, help="4-bit instruct base model id")
    ap.add_argument("--epochs", type=float, default=2)
    ap.add_argument("--max-len", type=int, default=2048)
    ap.add_argument("--lr", type=float, default=2e-4)
    ap.add_argument("--rank", type=int, default=16)
    ap.add_argument("--with-domain", type=int, default=0, metavar="N",
                    help="also mix in up to N reference passages as plain text (research vocabulary)")
    a = ap.parse_args()

    from unsloth import FastLanguageModel   # must be imported before trl/transformers
    from datasets import Dataset
    from trl import SFTConfig, SFTTrainer

    model, tok = FastLanguageModel.from_pretrained(a.model, max_seq_length=a.max_len, load_in_4bit=True)
    official_template(tok)
    model = FastLanguageModel.get_peft_model(
        model, r=a.rank, lora_alpha=a.rank, lora_dropout=0,
        target_modules=["q_proj", "k_proj", "v_proj", "o_proj", "gate_proj", "up_proj", "down_proj"],
        use_gradient_checkpointing="unsloth")

    def fmt(rows):
        return [tok.apply_chat_template([{"role": "user", "content": r["instruction"]},
                                         {"role": "assistant", "content": r["output"]}], tokenize=False)
                for r in rows]
    train, val = load("sft_train"), load("sft_val")
    if not train:
        raise SystemExit("Run ml/style/prepare.py first.")
    texts = fmt(train)
    if a.with_domain:   # plain continuation text: teaches vocabulary, not the owner's voice
        dom = load("domain")[: a.with_domain]
        texts += [d["text"] + tok.eos_token for d in dom]
        print(f"Mixed in {len(dom)} reference passages.")
    ds = Dataset.from_dict({"text": texts})
    vds = Dataset.from_dict({"text": fmt(val)}) if val else None

    trainer = SFTTrainer(
        model=model, processing_class=tok, train_dataset=ds, eval_dataset=vds,
        args=SFTConfig(output_dir=str(OUT.parent / "sft-run"), dataset_text_field="text",
                       max_length=a.max_len, num_train_epochs=a.epochs, learning_rate=a.lr,
                       per_device_train_batch_size=2, gradient_accumulation_steps=8,
                       eval_strategy="epoch" if vds else "no", logging_steps=10,
                       save_strategy="no", report_to="none", seed=7))
    trainer.train()
    OUT.mkdir(parents=True, exist_ok=True)
    model.save_pretrained(str(OUT))
    tok.save_pretrained(str(OUT))
    (OUT / "base_model.txt").write_text(a.model, encoding="utf-8")
    print(f"Saved the style adapter to {OUT}. Next: python ml/style/train_dpo.py, then compare.py")


if __name__ == "__main__":
    main()
# Cups_Y1106
