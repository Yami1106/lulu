"""Serve the style-tuned model in Ollama: merge the LoRA adapter, convert to GGUF, quantize,
write a Modelfile, and (with --create) register it as `lulu-style`.

  python ml/style/export_gguf.py                  # DPO adapter if present, else SFT
  python ml/style/export_gguf.py --adapter sft-adapter --quant Q5_K_M --create

Steps (all on this machine, nothing uploaded):
1. Load the 16-bit base (Qwen/Qwen3-4B-Instruct-2507, ~8 GB download once, on the CPU so the
   GPU stays free) and merge the adapter from data/style/models/<adapter> into it. The adapter
   was trained on Unsloth's 4-bit copy of the same weights, so it applies to the 16-bit ones.
2. llama.cpp's convert_hf_to_gguf.py -> f16 GGUF, then llama-quantize -> Q4_K_M (~2.5 GB).
   llama.cpp is cloned and built into data/style/llama.cpp the first time (needs cmake, g++).
3. Modelfile: FROM the GGUF, the chat template copied from Ollama's own Qwen3 instruct model
   (same template the adapter was trained with), and sampling settings for drafting.
Output: data/style/models/gguf/ (git-ignored, like all of data/).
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
LLAMA = ROOT / "data" / "style" / "llama.cpp"
BASE16 = "Qwen/Qwen3-4B-Instruct-2507"
TEMPLATE_FROM = "qwen3:4b-instruct-2507-q4_K_M"


def run(*cmd, **kw):
    print("+", " ".join(map(str, cmd)))
    return subprocess.run(list(map(str, cmd)), check=True, **kw)


def merge(adapter: Path, out: Path) -> None:
    import torch
    from peft import PeftModel
    from transformers import AutoModelForCausalLM, AutoTokenizer
    print(f"Merging {adapter.name} into {BASE16} (CPU, bf16)...")
    base = AutoModelForCausalLM.from_pretrained(BASE16, torch_dtype=torch.bfloat16, device_map="cpu")
    model = PeftModel.from_pretrained(base, str(adapter)).merge_and_unload()
    model.save_pretrained(out, safe_serialization=True)
    tok = AutoTokenizer.from_pretrained(str(adapter) if (adapter / "tokenizer.json").exists() else BASE16)
    tok.save_pretrained(out)


def llama_cpp() -> tuple[Path, Path]:
    if not (LLAMA / "convert_hf_to_gguf.py").exists():
        run("git", "clone", "--depth", "1", "https://github.com/ggml-org/llama.cpp", LLAMA)
    quant = LLAMA / "build" / "bin" / "llama-quantize"
    if not quant.exists():
        run("cmake", "-S", LLAMA, "-B", LLAMA / "build", "-DGGML_CUDA=OFF", "-DLLAMA_CURL=OFF")
        run("cmake", "--build", LLAMA / "build", "--target", "llama-quantize", "-j")
    run(sys.executable, "-m", "pip", "install", "-q", "-r", LLAMA / "requirements" / "requirements-convert_hf_to_gguf.txt")
    return LLAMA / "convert_hf_to_gguf.py", quant


def template() -> str:
    """Ollama's Go template for Qwen3 instruct (supports tools); pulled if missing."""
    if shutil.which("ollama") is None:
        raise SystemExit("Ollama isn't installed: run server/setup_ollama.sh first.")
    try:
        t = subprocess.run(["ollama", "show", "--template", TEMPLATE_FROM], check=True,
                           capture_output=True, text=True).stdout
    except subprocess.CalledProcessError:
        run("ollama", "pull", TEMPLATE_FROM)
        t = subprocess.run(["ollama", "show", "--template", TEMPLATE_FROM], check=True,
                           capture_output=True, text=True).stdout
    return t.strip()


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--adapter", help="folder in data/style/models (default: dpo-adapter, else sft-adapter)")
    ap.add_argument("--quant", default="Q4_K_M", help="Q4_K_M (~2.5 GB) or Q5_K_M (~2.9 GB) fit 6 GB")
    ap.add_argument("--name", default="lulu-style")
    ap.add_argument("--create", action="store_true", help="also run `ollama create`")
    a = ap.parse_args()

    name = a.adapter or ("dpo-adapter" if (MODELS / "dpo-adapter").exists() else "sft-adapter")
    adapter = MODELS / name
    if not (adapter / "adapter_config.json").exists():
        raise SystemExit(f"No adapter at {adapter}; train one first (ml/style/train_sft.py).")
    OUT.mkdir(parents=True, exist_ok=True)
    merged = OUT / f"{name}-merged"
    f16 = OUT / f"{a.name}-f16.gguf"
    final = OUT / f"{a.name}-{a.quant.lower()}.gguf"

    if not (merged / "config.json").exists():
        merge(adapter, merged)
    convert, quant = llama_cpp()
    if not f16.exists():
        run(sys.executable, convert, merged, "--outtype", "f16", "--outfile", f16)
    if not final.exists():
        run(quant, f16, final, a.quant)

    modelfile = OUT / "Modelfile"
    modelfile.write_text(
        f"# {a.name}: Qwen3-4B-Instruct-2507 + the owner's style adapter ({name}), {a.quant}\n"
        f"FROM ./{final.name}\n"
        f'TEMPLATE """{template()}"""\n'
        "PARAMETER stop <|im_end|>\n"
        "PARAMETER stop <|im_start|>\n"
        "PARAMETER temperature 0.7\n"
        "PARAMETER top_p 0.8\n"
        "PARAMETER top_k 20\n"
        "PARAMETER repeat_penalty 1.05\n"
        "PARAMETER num_ctx 8192\n", encoding="utf-8")
    print(f"Wrote {modelfile}")
    if a.create:
        run("ollama", "create", a.name, "-f", modelfile, cwd=OUT)
        print(f"Ready: ollama run {a.name}   (route it: llm.tasks.writing in data/private.yaml)")
    else:
        print(f"Next: cd {OUT} && ollama create {a.name} -f Modelfile")
    print(f"You can delete {merged} and {f16} to save space; keep {final.name}.")


if __name__ == "__main__":
    main()
# Cups_Y1106
