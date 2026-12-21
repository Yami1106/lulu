"""Write a merged Qwen3 model (Hugging Face safetensors) as a Q8_0 GGUF file for Ollama.

Our own small converter, so no third-party conversion code runs on the server. Everything that
isn't a weight (architecture settings, the tokenizer, chat template, tensor names and shapes) is copied from the
Qwen3 model Ollama already has, through its API (`/api/show`), so it matches exactly what Ollama
runs. Weights come from the merged folder: 2-D weights as Q8_0 (8-bit, ~4.3 GB for 4B, near
lossless), norms as F32.

  python ml/style/to_gguf.py MERGED_DIR OUT.gguf [--like qwen3:4b-instruct-2507-q4_K_M]
"""
from __future__ import annotations

import argparse
import json
import struct
import urllib.request
from pathlib import Path

import numpy as np

OLLAMA = "http://127.0.0.1:11434"
ALIGN = 32
GGML_F32, GGML_Q8_0 = 0, 8
FTYPE_Q8_0 = 7
# GGUF metadata value types
U32, I32, F32V, BOOL, STR, ARR, U64 = 4, 5, 6, 7, 8, 9, 10

HF_TO_GGUF = {
    "input_layernorm": "attn_norm", "post_attention_layernorm": "ffn_norm",
    "self_attn.q_proj": "attn_q", "self_attn.k_proj": "attn_k", "self_attn.v_proj": "attn_v",
    "self_attn.o_proj": "attn_output", "self_attn.q_norm": "attn_q_norm", "self_attn.k_norm": "attn_k_norm",
    "mlp.gate_proj": "ffn_gate", "mlp.up_proj": "ffn_up", "mlp.down_proj": "ffn_down",
}
# Which GGUF value type each metadata key gets (Ollama's JSON loses the types).
FLOATS = {"qwen3.attention.layer_norm_rms_epsilon", "qwen3.rope.freq_base"}
U64_KEYS = {"general.parameter_count"}


def gguf_name(hf: str) -> str:
    if hf == "model.embed_tokens.weight":
        return "token_embd.weight"
    if hf == "model.norm.weight":
        return "output_norm.weight"
    if hf == "lm_head.weight":
        return "output.weight"
    _, _, n, rest = hf.split(".", 3)                       # model.layers.N.<rest>
    part, _, suffix = rest.rpartition(".")
    return f"blk.{n}.{HF_TO_GGUF[part]}.{suffix}"


# ---------------------------------------------------------------- writing GGUF values
def s(b: bytearray, text: str) -> None:
    raw = text.encode("utf-8")
    b += struct.pack("<Q", len(raw)) + raw


def kv(b: bytearray, key: str, value) -> None:
    s(b, key)
    if isinstance(value, bool):
        b += struct.pack("<IB", BOOL, value)
    elif isinstance(value, str):
        b += struct.pack("<I", STR); s(b, value)
    elif isinstance(value, float) or key in FLOATS:
        b += struct.pack("<If", F32V, float(value))
    elif isinstance(value, int):
        b += struct.pack("<IQ", U64, value) if key in U64_KEYS else struct.pack("<II", U32, value)
    elif isinstance(value, list):
        b += struct.pack("<I", ARR)
        if value and isinstance(value[0], str):
            b += struct.pack("<IQ", STR, len(value))
            for v in value:
                s(b, v)
        else:
            b += struct.pack("<IQ", I32, len(value)) + np.asarray(value, dtype="<i4").tobytes()
    else:
        raise TypeError(f"{key}: {type(value)}")


def q8_0(x: np.ndarray) -> bytes:
    """ggml Q8_0: blocks of 32 values -> f16 scale + 32 int8."""
    blocks = x.astype(np.float32).reshape(-1, 32)
    d = np.abs(blocks).max(axis=1) / 127.0
    inv = np.divide(1.0, d, out=np.zeros_like(d), where=d > 0)
    q = np.clip(np.rint(blocks * inv[:, None]), -127, 127).astype(np.int8)
    out = np.empty(len(blocks), dtype=[("d", "<f2"), ("q", "i1", 32)])
    out["d"], out["q"] = d.astype(np.float16), q
    return out.tobytes()


def nbytes(shape: list[int], kind: int) -> int:
    n = int(np.prod(shape))
    return n // 32 * 34 if kind == GGML_Q8_0 else n * 4


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("merged")
    ap.add_argument("out")
    ap.add_argument("--like", default="qwen3:4b-instruct-2507-q4_K_M")
    a = ap.parse_args()

    from safetensors import safe_open
    req = urllib.request.Request(OLLAMA + "/api/show", method="POST",
                                 data=json.dumps({"model": a.like, "verbose": True}).encode())
    ref = json.loads(urllib.request.urlopen(req, timeout=60).read())
    meta = dict(ref["model_info"])
    if meta.get("general.architecture") != "qwen3":
        raise SystemExit("This converter only knows Qwen3.")
    meta["general.file_type"] = FTYPE_Q8_0
    meta["general.name"] = "lulu-style"
    if ref.get("template_source") == "gguf_chat_template" and ref.get("template"):
        meta["tokenizer.chat_template"] = ref["template"]      # Ollama renders this Jinja template itself
    shapes = {t["name"]: t["shape"] for t in ref["tensors"]}

    merged = Path(a.merged)
    index = json.loads((merged / "model.safetensors.index.json").read_text())["weight_map"]
    names = {gguf_name(h): h for h in index if gguf_name(h) in shapes}
    missing = set(shapes) - set(names)
    extra = {h for h in index if gguf_name(h) not in shapes and h != "lm_head.weight"}  # tied embeddings
    if missing or extra:
        raise SystemExit(f"Tensor mismatch with {a.like}: missing {sorted(missing)[:5]}, extra {sorted(extra)[:5]}")

    order = sorted(shapes)
    kinds = {n: (GGML_F32 if len(shapes[n]) == 1 else GGML_Q8_0) for n in order}
    head = bytearray(b"GGUF" + struct.pack("<IQQ", 3, len(order), len(meta) + 1))
    for k, v in meta.items():
        kv(head, k, v)
    kv(head, "general.alignment", ALIGN)
    offset = 0
    for n in order:
        s(head, n)
        dims = shapes[n]
        head += struct.pack("<I", len(dims)) + struct.pack(f"<{len(dims)}Q", *dims)
        head += struct.pack("<IQ", kinds[n], offset)
        offset += -(-nbytes(dims, kinds[n]) // ALIGN) * ALIGN
    head += b"\0" * (-len(head) % ALIGN)

    handles: dict[str, object] = {}
    with open(a.out, "wb") as f:
        f.write(head)
        for i, n in enumerate(order):
            h = names[n]
            fh = handles.setdefault(index[h], safe_open(str(merged / index[h]), framework="pt"))
            t = fh.get_tensor(h).float().numpy()
            if list(t.shape[::-1]) != shapes[n]:
                raise SystemExit(f"{n}: shape {list(t.shape[::-1])} != {shapes[n]}")
            data = t.astype("<f4").tobytes() if kinds[n] == GGML_F32 else q8_0(t)
            f.write(data + b"\0" * (-len(data) % ALIGN))
            if i % 40 == 0:
                print(f"  {i + 1}/{len(order)} {n}", flush=True)
    print(f"Wrote {a.out} ({Path(a.out).stat().st_size / 2**30:.2f} GB)")


if __name__ == "__main__":
    main()
# Cups_Y1106
