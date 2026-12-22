"""Nightly style retraining: scheduling, the "is it due" rule, and CPU fallback while training.
Made-up data in a temp folder; trains nothing. Run: python -m tests.test_style_retrain"""
import importlib.util
import json
import os
import sys
import tempfile
import time
from datetime import datetime
from pathlib import Path
from unittest import mock

from lulu import ollama, style_retrain
from tests.test_llm_backends import Config, FakeOllama

ROOT = Path(__file__).resolve().parents[1]


def _retrain_module(tmp: Path):
    spec = importlib.util.spec_from_file_location("retrain", ROOT / "ml" / "style" / "retrain.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    m.STYLE, m.MODELS = tmp, tmp / "models"
    m.LOG, m.STATE, m.LOCK = m.MODELS / "retrain.log", m.MODELS / "retrain_state.json", m.MODELS / ".training"
    m.PROMPT_LOG = tmp / "lulu_prompts.jsonl"
    m.CLAUDE_PROJECTS = tmp / "claude-projects"
    m.MODELS.mkdir(parents=True)
    return m


def test_due_rule():
    with tempfile.TemporaryDirectory() as d:
        r = _retrain_module(Path(d))
        with mock.patch.object(r, "ollama_models", lambda: ["lulu-style:latest"]):
            assert r.due()[0] is False                                   # nothing logged yet
            r.PROMPT_LOG.write_text("".join(json.dumps({"text": f"msg {i}"}) + "\n" for i in range(45)))
            r.save_state(last_train=time.time() - 20 * 3600, prompts_at_last_train=44)
            assert r.due()[0] is True                                    # every night, even 1 new message
            r.save_state(last_train=time.time() - 3 * 3600)
            assert r.due()[0] is False                                   # already trained tonight
            r.save_state(last_train=time.time() - 3 * 86400, prompts_at_last_train=45)
            assert r.due()[0] is False                                   # nothing new: same model, skip
            # Claude Code chats count too: imported ones (prompts.md) and ones typed since
            n = r.prompt_count()
            (r.STYLE / "prompts.md").write_text("# prompts\n\n### a\nfirst\n\n### b\nsecond\n")
            proj = r.CLAUDE_PROJECTS / "some-project"
            proj.mkdir(parents=True)
            later = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(time.time() + 60))
            (proj / "s.jsonl").write_text(json.dumps({"type": "user", "timestamp": later,
                                                      "message": {"content": "a new chat"}}) + "\n")
            assert r.prompt_count() == n + 3, r.prompt_count()
        with mock.patch.object(r, "ollama_models", lambda: []):
            (r.MODELS / "dpo-adapter").mkdir()
            (r.MODELS / "dpo-adapter" / "adapter_config.json").write_text("{}")
            ok, why = r.due()
            assert ok and why.endswith("(export only)")                  # first time: just serve it
    print("retrain due rule ok")


def test_lock():
    with tempfile.TemporaryDirectory() as d:
        r = _retrain_module(Path(d))
        assert r.lock() and not r.lock()                                 # our own live pid holds it
        r.LOCK.write_text(json.dumps({"pid": 999999999}))
        assert r.lock()                                                  # stale lock is taken over
    print("retrain lock ok")


def test_scheduler():
    calls = []

    class Done:
        def __init__(self, code, out):
            self.returncode, self.stdout = code, out

    with mock.patch.object(style_retrain, "available", lambda: True), \
            mock.patch.object(style_retrain, "running", lambda: False), \
            mock.patch.object(style_retrain.subprocess, "Popen", lambda *a, **k: calls.append(a)):
        assert style_retrain.check_once(datetime(2026, 12, 22, 14, 0)) == "not night"
        with mock.patch.object(style_retrain.subprocess, "run", lambda *a, **k: Done(1, "3 new messages")):
            assert style_retrain.check_once(datetime(2026, 12, 22, 2, 0)).startswith("not due")
        with mock.patch.object(style_retrain.subprocess, "run", lambda *a, **k: Done(0, "45 new messages")):
            assert style_retrain.check_once(datetime(2026, 12, 22, 2, 0)).startswith("started")
        assert len(calls) == 1 and str(calls[0][0][-1]).endswith("retrain.py")
    with mock.patch.object(style_retrain, "available", lambda: True), \
            mock.patch.object(style_retrain, "running", lambda: True):
        assert style_retrain.check_once(datetime(2026, 12, 22, 2, 0)) == "already training"
    print("nightly scheduler ok")


def test_cpu_while_training():
    fake = FakeOllama()
    try:
        with tempfile.TemporaryDirectory() as d, \
                Config({"local": {"url": fake.url, "model": "fake"}}), \
                mock.patch("lulu.config.DATA", Path(d)):
            from lulu import llm
            lock = Path(d) / "style" / "models" / ".training"
            lock.parent.mkdir(parents=True)
            llm.ask("chat", "hi")
            assert "num_gpu" not in fake.requests[-1]["options"]
            lock.write_text(json.dumps({"pid": os.getpid()}))
            assert ollama.training_now()
            llm.ask("chat", "hi")
            assert fake.requests[-1]["options"]["num_gpu"] == 0
            lock.write_text(json.dumps({"pid": 999999999}))               # dead run: back to the GPU
            llm.ask("chat", "hi")
            assert "num_gpu" not in fake.requests[-1]["options"]
    finally:
        fake.close()
    print("local model uses the CPU while training ok")


if __name__ == "__main__":
    test_due_rule(); test_lock(); test_scheduler(); test_cpu_while_training()
    print("ALL RETRAIN TESTS PASSED")
# Cups_Y1106
