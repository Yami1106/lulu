"""Keep the style model learning from what the owner writes, with nobody watching.

Every message the owner sends Lulu is logged (data/style/lulu_prompts.jsonl, protected-keyword
matches left out), and so are the owner's Claude Code chats on this machine. Lulu's server calls
this script every night; if anything new came in, it rebuilds the training data, trains (SFT,
then DPO), and swaps the new model into Ollama as `lulu-style`. Anything that fails leaves the previous model in place.

  ml/.venv/bin/python ml/style/retrain.py --due      # exit 0 if a retrain is due, 1 if not
  ml/.venv/bin/python ml/style/retrain.py            # retrain if due
  ml/.venv/bin/python ml/style/retrain.py --force    # retrain now
  ml/.venv/bin/python ml/style/retrain.py --export-only   # only (re)build lulu-style from the current adapter

Steps: `lulu style import-claude-history` -> prepare.py -> train_sft.py -> train_dpo.py ->
export_gguf.py (merge, our Q8_0 GGUF, Ollama import) -> a test draft -> settings: writing -> lulu-style.
While training, data/style/models/.training exists; the local backend then runs Ollama on the
CPU so a chat can't run the GPU out of memory mid-training.
Log: data/style/models/retrain.log. State: data/style/models/retrain_state.json.
Nothing leaves this machine.
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
import time
import urllib.request
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))   # prepare.py's REWRITE_INSTRUCTION

ROOT = Path(__file__).resolve().parents[2]
STYLE = ROOT / "data" / "style"
MODELS = STYLE / "models"
LOG = MODELS / "retrain.log"
STATE = MODELS / "retrain_state.json"
LOCK = MODELS / ".training"
PROMPT_LOG = STYLE / "lulu_prompts.jsonl"
CLAUDE_PROJECTS = Path.home() / ".claude" / "projects"   # Claude Code transcripts on this machine
LULU_PY = Path(os.environ.get("LULU_PY", Path.home() / ".venvs" / "lulu" / "bin" / "python"))
ML_PY = Path(sys.executable)
OLLAMA = os.environ.get("OLLAMA_URL", "http://127.0.0.1:11434")
NAME = "lulu-style"
BASE_4BIT = "unsloth/Qwen3-4B-Instruct-2507-unsloth-bnb-4bit"

# Owner's rule (2026-12-21): train every night on whatever chats exist, no minimum. A night is
# skipped only if nothing new came in at all (it would rebuild the same model).
MIN_NEW_PROMPTS = 1           # any new message since the last training
MIN_HOURS = 6                 # once a night (the window is 01:00-05:00, so never twice)
NEED_VRAM_MB = 4500


def log(msg: str) -> None:
    line = f"[{datetime.now():%Y-%m-%d %H:%M:%S}] {msg}"
    print(line, flush=True)
    MODELS.mkdir(parents=True, exist_ok=True)
    with LOG.open("a", encoding="utf-8") as f:
        f.write(line + "\n")


def state() -> dict:
    return json.loads(STATE.read_text(encoding="utf-8")) if STATE.exists() else {}


def save_state(**kw) -> None:
    s = state() | kw
    STATE.write_text(json.dumps(s, indent=1), encoding="utf-8")


def prompt_count() -> int:
    """Messages typed to Lulu, plus Claude Code chats on this machine (in prompts.md once imported,
    else counted straight from the transcripts)."""
    n = sum(1 for l in PROMPT_LOG.read_text(encoding="utf-8").splitlines() if l.strip()) \
        if PROMPT_LOG.exists() else 0
    return n + claude_prompt_count()


def claude_prompt_count() -> int:
    md = STYLE / "prompts.md"
    have = md.read_text(encoding="utf-8").count("\n### ") if md.exists() else 0
    new = 0      # typed since the last import: Claude Code lines written after prompts.md was
    since = md.stat().st_mtime if md.exists() else 0
    for f in CLAUDE_PROJECTS.glob("*/*.jsonl"):
        try:
            if f.stat().st_mtime < since:
                continue
            for line in f.open(encoding="utf-8", errors="replace"):
                if '"type":"user"' in line.replace(" ", "") and '"isMeta":true' not in line.replace(" ", "") \
                        and '"tool_result"' not in line and '"timestamp"' in line:
                    ts = json.loads(line).get("timestamp", "")
                    if ts and _ts(ts) > since:
                        new += 1
        except (OSError, json.JSONDecodeError):
            continue
    return have + new


def _ts(iso: str) -> float:
    from datetime import datetime
    try:
        return datetime.fromisoformat(iso.replace("Z", "+00:00")).timestamp()
    except ValueError:
        return 0.0


def ollama_models() -> list[str]:
    try:
        with urllib.request.urlopen(OLLAMA + "/api/tags", timeout=5) as r:
            return [m["name"] for m in json.loads(r.read()).get("models", [])]
    except Exception:
        return []


def has_style_model() -> bool:
    return any(m.split(":")[0] == NAME for m in ollama_models())


def writing_count() -> int:
    """Emails and document passages in the style corpus (new ones make a retrain due too)."""
    f = STYLE / "corpus.jsonl"
    if not f.exists():
        return 0
    items = (json.loads(l) for l in f.read_text(encoding="utf-8").splitlines() if l.strip())
    return sum(i["kind"] != "prompt" for i in items)


def due() -> tuple[bool, str]:
    s = state()
    if not has_style_model() and (MODELS / "dpo-adapter" / "adapter_config.json").exists():
        return True, "no lulu-style model in Ollama yet (export only)"
    new = prompt_count() - s.get("prompts_at_last_train", 0)
    days = (time.time() - s.get("last_train", 0)) / 86400
    since = f"{days:.0f} days since the last training" if s.get("last_train") else "never trained by this script"
    writing = writing_count()
    if writing != s.get("writing_at_last_train", 0) and days * 24 >= MIN_HOURS:
        return True, f"your emails/documents changed ({writing} pieces), {since}"
    if new >= MIN_NEW_PROMPTS and days * 24 >= MIN_HOURS:
        return True, f"{new} new messages, {since}"
    if new < MIN_NEW_PROMPTS:
        return False, f"no new messages since the last training ({since})"
    return False, f"{new} new messages; already trained in the last {MIN_HOURS} hours"


def run(*cmd, timeout: float | None = None) -> None:
    log("$ " + " ".join(map(str, cmd)))
    with LOG.open("a", encoding="utf-8") as f:
        subprocess.run(list(map(str, cmd)), cwd=ROOT, check=True, stdout=f, stderr=subprocess.STDOUT,
                       timeout=timeout)


def free_gpu() -> int:
    """Unload Ollama's models from the GPU; returns free VRAM in MB (or -1 if unknown)."""
    try:
        with urllib.request.urlopen(OLLAMA + "/api/ps", timeout=5) as r:
            for m in json.loads(r.read()).get("models", []):
                req = urllib.request.Request(OLLAMA + "/api/generate", method="POST",
                                             data=json.dumps({"model": m["name"], "keep_alive": 0}).encode())
                urllib.request.urlopen(req, timeout=30).read()
    except Exception:
        pass
    time.sleep(3)
    try:
        out = subprocess.run(["nvidia-smi", "--query-gpu=memory.free", "--format=csv,noheader,nounits"],
                             capture_output=True, text=True, check=True).stdout
        return int(out.split()[0])
    except Exception:
        return -1


def lock() -> bool:
    if LOCK.exists():
        try:
            pid = json.loads(LOCK.read_text())["pid"]
            os.kill(pid, 0)
            return False                      # another run is alive
        except (OSError, ValueError, KeyError):
            pass                              # stale lock from a killed run
    LOCK.write_text(json.dumps({"pid": os.getpid(), "since": time.time()}))
    return True


def backup(names: list[str]) -> None:
    for n in names:
        src, dst = MODELS / n, MODELS / f"{n}.prev"
        if src.exists():
            shutil.rmtree(dst, ignore_errors=True)
            shutil.copytree(src, dst)


def restore(names: list[str]) -> None:
    for n in names:
        src, dst = MODELS / f"{n}.prev", MODELS / n
        if src.exists():
            shutil.rmtree(dst, ignore_errors=True)
            shutil.copytree(src, dst)


def _ask_style(prompt: str, keep_alive=0) -> str:
    body = {"model": NAME, "stream": False, "keep_alive": keep_alive,
            "options": {"num_predict": 200, "temperature": 0.3},
            "messages": [{"role": "user", "content": prompt}]}
    req = urllib.request.Request(OLLAMA + "/api/chat", data=json.dumps(body).encode(), method="POST")
    with urllib.request.urlopen(req, timeout=600) as r:
        return json.loads(r.read())["message"]["content"].strip()


def test_draft() -> str:
    return _ask_style("Write a short email to a professor. Subject: Question about the reading for next week",
                      keep_alive="1m")


REWRITE_CHECKS = [   # (text, facts the rewrite must keep)
    ("Hi team, the meeting is moved to 3pm Thursday in room 204. Please bring your progress slides.",
     ["3", "thursday", "204", "slides"]),
    ("I would like to request a one-week extension for the assignment due on Friday because I have been unwell.",
     ["extension", "friday", "unwell"]),
]


def test_rewrite() -> bool:
    """Does the new model keep the facts when it rewrites? If not, Lulu keeps rewriting with the
    plain local model (lulu/style.py rewrite_trained())."""
    from prepare import REWRITE_INSTRUCTION      # ml/style/prepare.py, same folder
    for text, facts in REWRITE_CHECKS:
        out = _ask_style(REWRITE_INSTRUCTION + text, keep_alive="1m").lower()
        missing = [f for f in facts if f not in out]
        log(f"Rewrite check: {out[:200]!r}" + (f" (missing {missing})" if missing else " (facts kept)"))
        if missing:
            return False
    return True


def route_writing() -> None:
    """Point `writing` at lulu-style, unless the owner chose something else than the plain local model."""
    code = ("from lulu import models; cur = models.load()['writing'];\n"
            "print(cur)\n"
            "if cur in ('local', 'local:' + models.local_settings()['model']):\n"
            f"    models.set_model('writing', 'local:{NAME}'); print('-> local:{NAME}')")
    run(LULU_PY, "-c", code)


def export() -> None:
    adapter = "dpo-adapter" if (MODELS / "dpo-adapter" / "adapter_config.json").exists() else "sft-adapter"
    run(ML_PY, ROOT / "ml" / "style" / "export_gguf.py", "--adapter", adapter, "--create", "--fresh", timeout=3 * 3600)
    sample = test_draft()
    if len(sample.split()) < 5:
        raise RuntimeError(f"the new model's test draft is empty or broken: {sample!r}")
    log("Test draft from lulu-style:\n" + sample[:800])
    route_writing()


def train() -> None:
    # Claude Code chats on this machine -> prompts.md, then those + Lulu's log -> corpus (spell-fixed copy)
    run(LULU_PY, "-m", "lulu", "style", "import-claude-history", timeout=3 * 3600)
    run(ML_PY, ROOT / "ml" / "style" / "prepare.py")
    mb = free_gpu()
    if 0 <= mb < NEED_VRAM_MB:
        raise RuntimeError(f"only {mb} MB of GPU memory free (needs {NEED_VRAM_MB}); something else is using it")
    domain = 1500 if (STYLE / "train" / "domain.jsonl").exists() else 0
    run(ML_PY, ROOT / "ml" / "style" / "train_sft.py", "--model", BASE_4BIT, "--with-domain", domain,
        timeout=4 * 3600)
    free_gpu()
    run(ML_PY, ROOT / "ml" / "style" / "train_dpo.py", "--pairs", 1000, timeout=4 * 3600)


def notify(text: str, priority: str = "low") -> None:
    try:
        subprocess.run([str(LULU_PY), "-m", "lulu", "notify", text, priority], cwd=ROOT, timeout=60,
                       capture_output=True)
    except Exception:
        pass


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--due", action="store_true", help="only say whether a retrain is due")
    ap.add_argument("--force", action="store_true")
    ap.add_argument("--export-only", action="store_true")
    a = ap.parse_args()

    is_due, why = due()
    if a.due:
        print(why)
        return 0 if is_due else 1
    if not (a.force or a.export_only or is_due):
        log(f"Not due: {why}")
        return 0
    if not lock():
        log("Another retrain is running; skipping.")
        return 0
    export_only = a.export_only or (not a.force and why.endswith("(export only)"))
    adapters = ["sft-adapter", "dpo-adapter"]
    started, count, writing = time.time(), prompt_count(), writing_count()
    try:
        log(f"Start ({'export only' if export_only else 'train + export'}): {why if not a.force else 'forced'}")
        if not export_only:
            backup(adapters)
            try:
                train()
            except Exception:
                restore(adapters)
                raise
            save_state(last_train=started, prompts_at_last_train=count, writing_at_last_train=writing)
        export()
        save_state(last_export=time.time(), last_error="")
        if not export_only:                        # was it trained on rewrite pairs, and does it keep facts?
            pairs = STYLE / "train" / "rewrite_count.txt"
            trained = pairs.exists() and int(pairs.read_text() or 0) > 0
            save_state(rewrite_pairs=trained and test_rewrite())
        mins = (time.time() - started) / 60
        log(f"Done in {mins:.0f} min.")
        notify(f"Lulu's writing-style model was {'rebuilt' if export_only else 'retrained'} "
               f"({count} of your messages so far, {mins:.0f} min).")
        return 0
    except Exception as e:
        msg = f"{type(e).__name__}: {e}"
        log("FAILED: " + msg + " (kept the previous model)")
        save_state(last_error=msg, last_error_at=time.time())
        notify(f"Lulu's style retraining failed: {msg[:200]}. The previous model is still in use.", "default")
        return 2
    finally:
        LOCK.unlink(missing_ok=True)


if __name__ == "__main__":
    sys.exit(main())
# Cups_Y1106
