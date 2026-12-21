#!/usr/bin/env bash
# Local open-source models for Lulu: Ollama on the server's RTX 4050 (6 GB).
# Run as your normal user from the repo:   bash server/setup_ollama.sh [--vision] [--style]
#   --vision  also pull a small vision model (attached images are described locally)
#   --style   also build "lulu-style" from the fine-tuned adapter (see ml/style/export_gguf.py)
# Safe to run again. Ollama listens on 127.0.0.1:11434 only; never expose it (no Funnel, no ufw rule).
set -euo pipefail

LULU_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
MODEL="${LULU_LOCAL_MODEL:-qwen3:4b-instruct-2507-q4_K_M}"   # ~2.5 GB, tools, 256k ctx (we use 8k)
VISION="${LULU_VISION_MODEL:-qwen2.5vl:3b}"                   # ~3.2 GB, only loaded when an image arrives
WANT_VISION=0; WANT_STYLE=0
for a in "$@"; do
  case "$a" in --vision) WANT_VISION=1 ;; --style) WANT_STYLE=1 ;; *) echo "Unknown option $a"; exit 1 ;; esac
done

step() { printf '\n\033[1;35m== %s\033[0m\n' "$*"; }
note() { printf '\033[2m   %s\033[0m\n' "$*"; }

if [ "$(id -u)" -eq 0 ]; then echo "Run this as your normal user (it uses sudo when it needs to)."; exit 1; fi
command -v nvidia-smi >/dev/null && nvidia-smi >/dev/null 2>&1 \
  || { echo "NVIDIA driver not working yet: run server/setup_ubuntu.sh and reboot first."; exit 1; }

step "1/4 Install Ollama"
if command -v ollama >/dev/null; then
  note "Already installed: $(ollama --version 2>/dev/null | tail -1)"
else
  # Official installer: puts the binary in /usr/local, creates the 'ollama' user and ollama.service.
  curl -fsSL https://ollama.com/install.sh | sh
fi

step "2/4 Settings for a 6 GB GPU shared with Lulu"
sudo mkdir -p /etc/systemd/system/ollama.service.d
sudo tee /etc/systemd/system/ollama.service.d/10-lulu.conf >/dev/null <<'EOF'
[Service]
# Only this machine can talk to it; Lulu calls it on 127.0.0.1.
Environment="OLLAMA_HOST=127.0.0.1:11434"
# One model in VRAM at a time, one request at a time: 6 GB doesn't fit more.
Environment="OLLAMA_MAX_LOADED_MODELS=1"
Environment="OLLAMA_NUM_PARALLEL=1"
# Smaller KV cache: flash attention + 8-bit cache roughly halve context memory.
Environment="OLLAMA_FLASH_ATTENTION=1"
Environment="OLLAMA_KV_CACHE_TYPE=q8_0"
Environment="OLLAMA_CONTEXT_LENGTH=16384"
# Free the GPU 10 minutes after the last request (training jobs need it too).
Environment="OLLAMA_KEEP_ALIVE=10m"
EOF
sudo systemctl daemon-reload
sudo systemctl enable --now ollama
sudo systemctl restart ollama
for _ in $(seq 1 30); do curl -fsS http://127.0.0.1:11434/api/tags >/dev/null 2>&1 && break; sleep 1; done
curl -fsS http://127.0.0.1:11434/api/tags >/dev/null || { echo "Ollama didn't start: journalctl -u ollama -n 50"; exit 1; }
note "ollama.service is running on 127.0.0.1:11434"

step "3/4 Pull models"
ollama pull "$MODEL"
[ "$WANT_VISION" = 1 ] && ollama pull "$VISION"
if [ "$WANT_STYLE" = 1 ]; then
  if [ -x "$LULU_DIR/ml/.venv/bin/python" ]; then
    "$LULU_DIR/ml/.venv/bin/python" "$LULU_DIR/ml/style/export_gguf.py" --create
  else
    note "ml/.venv not found: set up training first (context.md, 'Fine-tune a local model')."
  fi
fi
ollama list

step "4/4 Quick check"
curl -fsS http://127.0.0.1:11434/api/chat -d "{\"model\":\"$MODEL\",\"stream\":false,\
\"messages\":[{\"role\":\"user\",\"content\":\"Reply with one word: ready\"}]}" \
  | python3 -c 'import json,sys; print("   model says:", json.load(sys.stdin)["message"]["content"].strip()[:80])'
nvidia-smi --query-gpu=memory.used,memory.total --format=csv,noheader | sed 's/^/   GPU memory: /'

cat <<EOF

Done. Lulu uses it by default. Optional settings for data/private.yaml (then: lulu vault push, restart lulu):

  llm:
    local:
      url: http://127.0.0.1:11434
      model: $MODEL
$( [ "$WANT_VISION" = 1 ] && echo "      vision_model: $VISION" )
      num_ctx: 16384
    tasks:                      # optional; tasks not listed keep their Claude model
$( [ "$WANT_STYLE" = 1 ] && echo "      writing: {backend: local, model: lulu-style}" || echo "      writing: {backend: local}" )

Protected work and the style corpus only go to the local model.
Or move a single task:  lulu model calendar local
EOF
# Cups_Y1106
