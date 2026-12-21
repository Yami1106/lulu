"""Serve the style-tuned model in Ollama as `lulu-style`: merge the LoRA adapter into the 16-bit
base, write it as a Q8_0 GGUF with our own converter (to_gguf.py), and `ollama create` it.

  python ml/style/export_gguf.py --create                  # DPO adapter if present, else SFT

1. Load the 16-bit base (Qwen/Qwen3-4B-Instruct-2507, ~8 GB, downloaded once into the Hugging
   Face cache) on the CPU, so the GPU stays free, and merge the adapter from
   data/style/models/<adapter>. The adapter was trained on Unsloth's 4-bit copy of the same
   weights, so it applies to the 16-bit ones.
2. to_gguf.py: Q8_0 GGUF (~4.3 GB), tokenizer and chat template copied from Ollama's own
   qwen3:4b-instruct-2507, so it behaves exactly like the base apart from the weights.
   (Ollama 0.40 can't import safetensors on Linux, it needs MLX, and has dropped LoRA adapters.)
3. Modelfile with drafting settings; `ollama create`; the merged folder and GGUF are deleted
   afterwards (Ollama keeps its own copy).
Everything stays on this machine (data/ is git-ignored).
"""
from __future__ import annotations

import argparse
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
MODELS = ROOT / "data" / "style" / "models"
OUT = MODELS / "gguf"
BASE16 = "Qwen/Qwen3-4B-Instruct-2507"
LIKE = "qwen3:4b-instruct-2507-q4_K_M"
HERE = Path(__file__).resolve().parent


def run(*cmd, **kw):
    print("+", " ".join(map(str, cmd)), flush=True)
    return subprocess.run(list(map(str, cmd)), check=True, **kw)


def merge(adapter: Path, out: Path) -> None:
    import torch
    from peft import PeftModel
    from transformers import AutoModelForCausalLM, AutoTokenizer
    print(f"Merging {adapter.name} into {BASE16} (CPU, bf16)...", flush=True)
    base = AutoModelForCausalLM.from_pretrained(BASE16, dtype=torch.bfloat16, device_map="cpu",
                                                low_cpu_mem_usage=True)
    model = PeftModel.from_pretrained(base, str(adapter)).merge_and_unload()
    model.save_pretrained(out, safe_serialization=True, max_shard_size="2GB")
    AutoTokenizer.from_pretrained(BASE16).save_pretrained(out)
    del model, base


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--adapter", help="folder in data/style/models (default: dpo-adapter, else sft-adapter)")
    ap.add_argument("--name", default="lulu-style")
    ap.add_argument("--create", action="store_true", help="run `ollama create` (else only write the Modelfile)")
    ap.add_argument("--fresh", action="store_true", help="re-merge even if a merged copy exists")
    ap.add_argument("--keep-merged", action="store_true", help="keep the merged folder and GGUF afterwards")
    a = ap.parse_args()

    name = a.adapter or ("dpo-adapter" if (MODELS / "dpo-adapter" / "adapter_config.json").exists() else "sft-adapter")
    adapter = MODELS / name
    if not (adapter / "adapter_config.json").exists():
        raise SystemExit(f"No adapter at {adapter}; train one first (ml/style/train_sft.py).")
    OUT.mkdir(parents=True, exist_ok=True)
    merged = OUT / "merged"
    if a.fresh or not (merged / "config.json").exists():
        shutil.rmtree(merged, ignore_errors=True)
        merge(adapter, merged)

    gguf = OUT / f"{a.name}-q8_0.gguf"
    if shutil.which("ollama") is None:
        raise SystemExit("Ollama isn't installed: run server/setup_ollama.sh first.")
    run(sys.executable, HERE / "to_gguf.py", merged, gguf, "--like", LIKE)
    modelfile = OUT / "Modelfile"
    modelfile.write_text(
        f"# {a.name}: Qwen3-4B-Instruct-2507 + the owner's style adapter ({name}), Q8_0\n"
        f"FROM ./{gguf.name}\n"
        "PARAMETER temperature 0.7\n"
        "PARAMETER top_p 0.8\n"
        "PARAMETER top_k 20\n"
        "PARAMETER repeat_penalty 1.05\n"
        "PARAMETER num_ctx 8192\n", encoding="utf-8")
    print(f"Wrote {modelfile}")
    if not a.create:
        print(f"Next: cd {OUT} && ollama create {a.name} -f Modelfile")
        return
    run("ollama", "create", a.name, "-f", "Modelfile", cwd=OUT)
    if not a.keep_merged:
        shutil.rmtree(merged, ignore_errors=True)
        gguf.unlink(missing_ok=True)
    print(f"Ready: ollama run {a.name}")


if __name__ == "__main__":
    main()
# Cups_Y1106
