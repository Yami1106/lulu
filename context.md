# Lulu: context and server setup

Read this first when setting Lulu up on a new machine (written for the always-on Ubuntu laptop).

## What Lulu is

A personal career and research agent:

- finds jobs and PhD openings and ranks them for you
- prepares applications and submits **only after you approve**
- keeps your resume current from GitHub and grades
- tracks your grades exactly from transcript PDFs
- sends a daily research digest (newest arXiv papers + project ideas)
- adds calendar events you describe

It runs Claude through the Anthropic API. The interface is one React app used on desktop and phone.

## Privacy model (important)

| What | Where it lives |
|---|---|
| Code | This public repo (all rights reserved, see `LICENSE`). Contains **no personal details**. |
| Personal data: profile, private settings, grades, memory, resume, tracker, API key | `vault/lulu.vault.json`, encrypted with AES-256-GCM. The key comes from **your passphrase** (PBKDF2, 600k rounds). Safe to keep in a public repo **only if the passphrase is strong**. |
| Unlocked copy on a machine | `data/` (git-ignored, never committed) |
| Protected/confidential work | Keywords in `data/private.yaml` (inside the vault). Lulu asks twice before reading anything that matches, and never puts it in applications. |

**Never commit `data/`, `export/`, or any plain-text personal file.** If unsure, run `git status` before pushing.

## Layout

```
lulu/            Python agent + server
  server.py      app server (127.0.0.1:8765). Desktop token, phone pairing, event stream
  chat.py        Claude tool loop (approvals pause it)
  vault.py       encrypted vault, inbox, notifications (ntfy)
  persona.py     reads data/private.yaml (owner details; nothing personal in code)
  confidential.py   protected-work rules
  jobs.py research.py resume.py grades.py apply.py calendar_tool.py github_sync.py
web/             React + Tailwind app (Vite). `npm run build` -> lulu/webdist/
  src/rb/        React Bits components (their own license)
server/          Ubuntu setup script + systemd units
scripts/         Windows helpers (shortcuts, Tailscale phone link)
vault/           encrypted vault (appears after `lulu vault init` on the main laptop)
```

## Before you start (on the main Windows laptop, once)

The server gets your data from the vault, so the vault has to exist and be pushed first:

1. In the Lulu folder: `.\lulu.cmd vault init`. Choose a strong passphrase (16+ characters,
   e.g. 4–5 random words) and save it in a password manager. It can't be recovered.
2. `.\lulu.cmd vault push`, then commit and push `vault/` to GitHub.

## Server setup (Ubuntu)

Requirements: Ubuntu 22.04 or 24.04, internet, your sudo password, your vault passphrase,
and the Tailscale account you already use on the phone and laptop.

```bash
sudo apt-get update && sudo apt-get install -y git
git clone https://github.com/Yami1106/lulu.git ~/lulu
cd ~/lulu
bash server/setup_ubuntu.sh
```

What the script does (each step is safe to rerun):

1. System packages + automatic security updates
2. NVIDIA driver (for local AI models later). **Reboot once** afterwards.
3. Keeps the laptop awake with the lid closed (never sleeps)
4. Tailscale. Sign in with the **same account** as your phone and laptop.
5. Firewall: blocks everything except your Tailscale devices
6. Python environment, Lulu's packages, Playwright Chromium, and a `lulu` command
7. Node.js 22 + builds the app
8. Asks for your **vault passphrase**. Stores it in `/etc/lulu/vault_passphrase` (root-only,
   handed privately to Lulu's service), then restores your data into `data/`.
9. Installs and starts `lulu.service` (always on, restarts itself) and `lulu-daily.timer`
   (7:30 every morning), and shares Lulu over Tailscale HTTPS.

Then:

```bash
sudo reboot          # only if the script said so (NVIDIA driver / lid setting)
lulu pair            # prints a QR code + 6-digit code; scan with your phone
```

On the phone: scan, then **Share → Add to Home Screen**, open Lulu from the Home Screen and
enter the code. Your main laptop can use the same address in a browser and pair the same way.

### BIOS (manual, recommended)

- **Power on when AC power is restored** (often "AC Recovery" or "Restore on AC Power Loss"),
  so Lulu comes back after a power cut.
- If your laptop supports a **battery charge limit** (60–80%), turn it on; a laptop that's
  always plugged in lasts longer that way.

### Full-disk encryption

If Ubuntu was installed without disk encryption, the unlocked `data/` folder and the passphrase
file are readable by anyone who takes the disk out. Reinstalling with encryption (LUKS) fixes
that, but then the machine needs the disk passphrase at every boot unless TPM unlock is set up.

## Everyday commands (on the server)

| Command | What it does |
|---|---|
| `lulu pair` | Pair a new phone or computer |
| `journalctl -u lulu -f` | Live logs |
| `sudo systemctl restart lulu` | Restart Lulu |
| `systemctl list-timers lulu-daily.timer` | When the next daily run is |
| `cd ~/lulu && git pull && bash server/setup_ubuntu.sh` | Update Lulu to the latest code |
| `lulu vault push` | Lock this machine's latest memory into the vault (then commit + push `vault/`) |
| `lulu model jobs haiku` | Change which Claude model a task uses |

## What runs where

- **Server (always on):** chat, job radar, research digest, grades/resume suggestions,
  calendar links, phone access.
- **Main laptop:** submitting applications (needs your browser logins and a screen). On the
  server Lulu prepares the cover letter and answers, then tells you to submit from the laptop.

## Troubleshooting

- **Phone says "reconnecting":** server off or asleep, or Tailscale off on the phone.
  On the server, check `systemctl status lulu` and `tailscale status`.
- **"Couldn't unlock the vault":** wrong passphrase. Run `sudo rm /etc/lulu/vault_passphrase` and rerun the script.
- **`tailscale serve` asks to enable HTTPS:** open the printed link, click Enable, rerun the script.
- **`lulu: command not found`:** open a new terminal, or run `~/.local/bin/lulu`.

## Planned next

- Local open-source model (Ollama) on the RTX 4060, routed per task alongside Claude
- Self-hosted search (SearXNG) for the local model
- Search over your documents (synced with Syncthing, protected folders excluded)
- Writing-style learning (style guide + retrieval first, then QLoRA fine-tuning with Unsloth)
- ESP32 (classic DevKit): Wi-Fi presence sensing. Collect Wi-Fi CSI on the ESP32, train a small model on the RTX 4060, run it on the ESP32, and tell Lulu (over MQTT) whether you are in the room
<!-- Cups_Y1106 -->
