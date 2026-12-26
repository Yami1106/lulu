"""Lulu's encrypted vault: everything personal, safe to keep in a public repo.

Files (in vault/, committed to GitHub):
  lulu.vault.json   AES-256-GCM, key from your passphrase (PBKDF2-SHA256, 600k rounds).
                    Holds your profile, private settings, memory, resume, tracker, secrets,
                    and the private half of the inbox key.
  docs/*.bin        Your documents (transcripts, certificates, letters), each locked on its own
                    with a key kept inside lulu.vault.json (see lulu/library.py).
  inbox.pub.json    Public RSA-3072 key. Anyone (e.g. the scheduled cloud scans) can lock a
                    message for you with it; only your vault can unlock it.
  inbox/*.json      Locked messages: digests from the cloud, tasks queued for the laptop.
  seen.json         One-way hashes of jobs/papers already seen (reveal nothing).

The same format is read by the phone app with the browser's built-in WebCrypto.
"""
from __future__ import annotations

import base64
import getpass
import hashlib
import json
import os
import re
import secrets
import time
from pathlib import Path

from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import padding, rsa
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.pbkdf2 import PBKDF2HMAC

from .config import DATA, DIGESTS, JOB_TRACKER, MEMORY, PROFILE_FILE, RESUME_DIR, ROOT

VAULT_DIR = ROOT / "vault"
VAULT = VAULT_DIR / "lulu.vault.json"
PUBKEY = VAULT_DIR / "inbox.pub.json"
INBOX = VAULT_DIR / "inbox"
SEEN = VAULT_DIR / "seen.json"
STYLE_VAULT = VAULT_DIR / "style.vault.json"   # Lulu's writing-style training data, locked separately
STYLE_FILES = ["data/style/corpus.jsonl"]
QUEUE = DATA / "queue"
AAD = b"lulu-vault-v1"
ITERATIONS = 600_000
KEYRING = ("lulu-vault", "passphrase")


def b64(b: bytes) -> str:
    return base64.b64encode(b).decode()


def unb64(s: str) -> bytes:
    return base64.b64decode(s)


# ---------------------------------------------------------------- symmetric (passphrase)
def _derive(passphrase: str, salt: bytes, iterations: int = ITERATIONS) -> bytes:
    return PBKDF2HMAC(algorithm=hashes.SHA256(), length=32, salt=salt,
                      iterations=iterations).derive(passphrase.encode("utf-8"))


def seal(payload: dict, passphrase: str) -> dict:
    salt, iv = os.urandom(16), os.urandom(12)
    ct = AESGCM(_derive(passphrase, salt)).encrypt(iv, json.dumps(payload).encode(), AAD)
    return {"v": 1, "kdf": {"name": "PBKDF2", "hash": "SHA-256", "iterations": ITERATIONS,
                            "salt": b64(salt)},
            "alg": "AES-256-GCM", "iv": b64(iv), "ct": b64(ct), "updated": int(time.time())}


def unseal(blob: dict, passphrase: str) -> dict:
    key = _derive(passphrase, unb64(blob["kdf"]["salt"]), blob["kdf"]["iterations"])
    return json.loads(AESGCM(key).decrypt(unb64(blob["iv"]), unb64(blob["ct"]), AAD))


# ---------------------------------------------------------------- inbox (public-key)
def new_inbox_keys() -> tuple[str, str]:
    key = rsa.generate_private_key(public_exponent=65537, key_size=3072)
    priv = key.private_bytes(serialization.Encoding.DER, serialization.PrivateFormat.PKCS8,
                             serialization.NoEncryption())
    pub = key.public_key().public_bytes(serialization.Encoding.DER,
                                        serialization.PublicFormat.SubjectPublicKeyInfo)
    return b64(priv), b64(pub)


_OAEP = padding.OAEP(mgf=padding.MGF1(hashes.SHA256()), algorithm=hashes.SHA256(), label=None)


def lock_for_inbox(message: dict, pub_spki_b64: str) -> dict:
    """Encrypt a message so only the vault owner can read it (RSA-OAEP-256 + AES-256-GCM)."""
    pub = serialization.load_der_public_key(unb64(pub_spki_b64))
    key, iv = AESGCM.generate_key(256), os.urandom(12)
    return {"v": 1, "alg": "RSA-OAEP-256+A256GCM", "ek": b64(pub.encrypt(key, _OAEP)),
            "iv": b64(iv), "ct": b64(AESGCM(key).encrypt(iv, json.dumps(message).encode(), None))}


def unlock_inbox(item: dict, priv_pkcs8_b64: str) -> dict:
    priv = serialization.load_der_private_key(unb64(priv_pkcs8_b64), password=None)
    key = priv.decrypt(unb64(item["ek"]), _OAEP)
    return json.loads(AESGCM(key).decrypt(unb64(item["iv"]), unb64(item["ct"]), None))


def post_to_inbox(kind: str, message: dict) -> Path:
    """Drop a locked message in vault/inbox (used by the cloud scans and the laptop)."""
    INBOX.mkdir(parents=True, exist_ok=True)
    pub = json.loads(PUBKEY.read_text())["spki"]
    path = INBOX / f"{int(time.time())}-{kind}-{secrets.token_hex(3)}.json"
    path.write_text(json.dumps(lock_for_inbox({"kind": kind, **message}, pub)), encoding="utf-8")
    return path


# ---------------------------------------------------------------- passphrase handling
def passphrase(ask: bool = False) -> str:
    """Where the passphrase comes from, in order:
    1. systemd's protected credential (the always-on Linux server: readable only by Lulu's service),
    2. the OS keychain (Windows Credential Manager on the laptop),
    3. typing it in."""
    if not ask:
        cred_dir = os.environ.get("CREDENTIALS_DIRECTORY")
        if cred_dir and (Path(cred_dir) / "vault_passphrase").exists():
            return (Path(cred_dir) / "vault_passphrase").read_text(encoding="utf-8").strip()
        try:
            import keyring
            saved = keyring.get_password(*KEYRING)
            if saved:
                return saved
        except Exception:
            pass        # no keychain on a headless server
    return getpass.getpass("Lulu vault passphrase: ")


def strong_enough(p: str) -> str | None:
    if len(p) < 10:
        return "Use at least 10 characters."
    if len(set(p)) < 6:
        return "Too repetitive."
    return None


def strength_note(p: str) -> str | None:
    """A warning (not a block) for shorter passphrases, since the vault file is public."""
    kinds = sum(any(f(c) for c in p) for f in (str.islower, str.isupper, str.isdigit,
                                               lambda c: not c.isalnum()))
    if len(p) < 14 and kinds < 3:
        return ("Heads-up: the vault is in a public repo, so a short passphrase with only one or two "
                "kinds of characters is easier to guess offline. Mixing in numbers and symbols helps.")
    return None


# ---------------------------------------------------------------- what goes in the vault
def _read(p: Path) -> str | None:
    return p.read_text(encoding="utf-8") if p.exists() else None


def collect() -> dict:
    files = {}
    for p in [PROFILE_FILE, DATA / "private.yaml", DATA / "settings.yaml", MEMORY / "notes.md",
              RESUME_DIR / "resume.html"]:
        if (t := _read(p)) is not None:
            files[p.relative_to(ROOT).as_posix()] = t
    for p in sorted(MEMORY.glob("*.json")):
        files[p.relative_to(ROOT).as_posix()] = p.read_text(encoding="utf-8")
    for p in [DATA / "style" / "prompts.md", DATA / "style" / "lulu_prompts.jsonl"]:   # your prompts
        if (t := _read(p)) is not None:
            files[p.relative_to(ROOT).as_posix()] = t
    for p in sorted(DIGESTS.glob("*_latest.md")):
        files[p.relative_to(ROOT).as_posix()] = p.read_text(encoding="utf-8")
    if (t := _read(JOB_TRACKER)) is not None:
        files["tracker.csv"] = t
    return files


def keep_tracker(old: dict, new: dict) -> dict:
    """The job tracker lives among the owner's own files and may have been moved: that is no reason to drop it."""
    if "tracker.csv" in old and "tracker.csv" not in new:
        print(f"The job tracker isn't at {JOB_TRACKER}, so the vault keeps the copy it had.")
        new["tracker.csv"] = old["tracker.csv"]
    return new


def _api_key_from_this_pc() -> str:
    k = os.environ.get("ANTHROPIC_API_KEY", "")
    if not k and os.name == "nt":
        import winreg
        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, "Environment") as h:
                k = winreg.QueryValueEx(h, "ANTHROPIC_API_KEY")[0]
        except OSError:
            pass
    return k


def write_seen(payload: dict) -> None:
    """One-way hashes so cloud scans can skip what you've seen without reading your data."""
    def h(s: str) -> str:
        return hashlib.sha256(s.strip().lower().encode()).hexdigest()[:20]
    files = payload["files"]
    urls = json.loads(files.get("data/memory/jobs_seen.json", "[]"))
    papers = json.loads(files.get("data/memory/papers_seen.json", "[]"))
    tracked = []
    import csv, io
    for r in csv.DictReader(io.StringIO(files.get("tracker.csv", ""))):
        tracked += [h(r.get("Link", "")), h(f"{r.get('Company','')}|{r.get('Role','')}")]
    SEEN.write_text(json.dumps({"jobs": sorted({h(u) for u in urls} | set(tracked)),
                                "papers": sorted(h(p) for p in papers)}), encoding="utf-8")


# ---------------------------------------------------------------- commands
def init() -> None:
    import keyring
    if VAULT.exists():
        print("A vault already exists. Use `lulu vault push` to update it.")
        return
    print("Choose a passphrase for Lulu's vault. It locks everything personal.\n"
          "Nobody can recover it for you, so store it in your password manager.")
    while True:
        p1 = getpass.getpass("New passphrase: ")
        if (why := strong_enough(p1)):
            print(why); continue
        if getpass.getpass("Repeat it: ") != p1:
            print("They didn't match."); continue
        if (note := strength_note(p1)):
            print(note)
            if input("Use this passphrase anyway? (y/n): ").strip().lower() not in ("y", "yes"):
                continue
        break
    priv, pub = new_inbox_keys()
    payload = {"files": collect(), "inbox_private_key": priv,
               "secrets": {"anthropic_api_key": _api_key_from_this_pc(),
                           "github_token": ""}}
    VAULT_DIR.mkdir(exist_ok=True); INBOX.mkdir(exist_ok=True)
    PUBKEY.write_text(json.dumps({"alg": "RSA-OAEP-256", "spki": pub}), encoding="utf-8")
    VAULT.write_text(json.dumps(seal(payload, p1)), encoding="utf-8")
    write_seen(payload)
    keyring.set_password(*KEYRING, p1)
    print(f"Vault created ({len(payload['files'])} files locked). Passphrase saved in Windows Credential Manager.")


def open_vault(p: str | None = None) -> dict:
    return unseal(json.loads(VAULT.read_text()), p or passphrase())


def _docs_key(payload: dict, make: bool = False) -> bytes | None:
    k = payload["secrets"].get("docs_key")
    if not k and make:
        k = payload["secrets"]["docs_key"] = b64(os.urandom(32))
    return unb64(k) if k else None


# Built on the laptop only, so a newer vault copy may replace the one here.
LAPTOP_FILES = ("data/memory/academics.json", "data/memory/documents.json")


def _over(mine, new):
    """`new` on top of `mine`: what `new` leaves empty (null) keeps the value already here."""
    if isinstance(mine, dict) and isinstance(new, dict):
        return {k: _over(mine.get(k), new[k]) if k in new else mine[k] for k in [*new, *(k for k in mine if k not in new)]}
    return mine if new is None else new


def take_keywords(text: str) -> list[str]:
    """Add protected keywords the laptop has and this machine doesn't; nothing is ever taken away.
    The rest of private.yaml (this machine's own settings) stays as it is. Returns the new ones."""
    import yaml
    from . import confidential
    dest = DATA / "private.yaml"
    if not text or not dest.exists():
        return []
    theirs = (yaml.safe_load(text) or {}).get("protected") or {}
    old = dest.read_text(encoding="utf-8")
    mine = yaml.safe_load(old) or {}
    here = mine.setdefault("protected", {})
    new = [x for x in theirs.get("patterns") or [] if x not in (here.get("patterns") or [])]
    if not new:
        return []
    here["patterns"] = [*(here.get("patterns") or []), *new]
    quoted = ", ".join("'" + x.replace("'", "''") + "'" for x in new)
    edited = re.sub(r"(?m)^(\s+patterns:\s*\[)", lambda m: m.group(1) + quoted + ", ", old, count=1)      # keeps the comments
    try:
        ok = set(yaml.safe_load(edited)["protected"]["patterns"]) == set(here["patterns"])
    except Exception:
        ok = False
    dest.write_text(edited if ok else yaml.safe_dump(mine, allow_unicode=True, sort_keys=False), encoding="utf-8")
    confidential.reload()
    return new


def take_profile(text: str) -> bool:
    """Put the laptop's profile.yaml here, once per version, so edits made on this machine later stay.
    Answers only this machine has are kept; the profile it replaces is saved next to it."""
    import yaml
    stamp, digest = DATA / ".profile_from_vault", hashlib.sha256((text or "").encode()).hexdigest()
    if not text or _read(stamp) == digest:
        return False
    new, old = yaml.safe_load(text), _read(PROFILE_FILE)
    if not isinstance(new, dict):
        return False
    changed = old != text
    if changed:
        merged = _over(yaml.safe_load(old) or {}, new) if old else new
        if old:
            PROFILE_FILE.with_name("profile.before_vault.yaml").write_text(old, encoding="utf-8")
        PROFILE_FILE.write_text(text if merged == new else yaml.safe_dump(merged, allow_unicode=True, sort_keys=False), encoding="utf-8")
    stamp.write_text(digest, encoding="utf-8")
    return changed


def catch_up(log=print) -> None:
    """On the always-on server, at every start (so after each auto-update): take the laptop's profile,
    protected keywords, academic records and documents from the vault, and drop private papers from the style data. Needs no
    one there: it runs only where systemd hands over the passphrase, and touches nothing else.
    Also merges the laptop's mail and documents (style.merge_from_laptop) into the style corpus."""
    cred = os.environ.get("CREDENTIALS_DIRECTORY")
    if not cred or not (Path(cred) / "vault_passphrase").exists() or not VAULT.exists():
        return
    try:
        blob = json.loads(VAULT.read_text())
        payload = unseal(blob, passphrase())
        from . import confidential, style
        if new := take_keywords(payload["files"].get("data/private.yaml", "")):        # first: everything after is filtered by them
            log(f"vault: {len(new)} new protected keyword(s)")
            rx = re.compile("|".join(new), re.I)
            items = style._load_corpus()
            keep = [i for i in items if not rx.search(f"{i.get('subject', '')} {i.get('text', '')}")]
            if len(keep) < len(items):
                style._save_corpus(keep)
                if any(i["label"] == "mine" for i in keep):
                    style.build_profile()
                log(f"style data: removed {len(items) - len(keep)} protected piece(s)")
        if take_profile(payload["files"].get("data/profile.yaml", "")):
            log("vault: updated the profile")
        for rel in LAPTOP_FILES:
            text, dest = payload["files"].get(rel), ROOT / rel
            if text and (not dest.exists() or (_read(dest) != text and blob.get("updated", 0) > dest.stat().st_mtime)):
                dest.write_text(text, encoding="utf-8")
                log(f"vault: updated {rel}")
        from . import library, private_docs
        key = _docs_key(payload)
        if key and (n := library.unlock_missing(key)):
            log(f"vault: unlocked {n} documents")
        items = style._load_corpus()
        if len(private_docs.keep(items)) < len(items):
            style._save_corpus(items)
            log("style data: removed identity/immigration/finance/medical papers")
        if STYLE_VAULT.exists():                 # its mail and documents only; this machine's chats stay
            corpus = unseal(json.loads(STYLE_VAULT.read_text()), passphrase())["files"].get(STYLE_FILES[0], "")
            if (n := style.merge_from_laptop(corpus)) is not None:
                log(f"style data: {n} emails and document passages merged from the vault")
        cache = style.STYLE_DIR / "train" / "neutral_cache.json"      # rewrites of pieces that are gone go too
        if cache.exists():
            ids, old = {str(i["id"]) for i in style._load_corpus()}, json.loads(cache.read_text(encoding="utf-8"))
            new = {k: v for k, v in old.items() if k in ids}
            if len(new) < len(old):
                cache.write_text(json.dumps(new, ensure_ascii=False), encoding="utf-8")
    except Exception as e:
        log(f"vault catch-up failed: {type(e).__name__}: {e}")


def push() -> None:
    """Re-lock the vault with the laptop's current memory (keeps secrets and keys)."""
    p = passphrase()
    payload = open_vault(p)
    payload["files"] = keep_tracker(payload["files"], collect())
    if not payload["secrets"].get("anthropic_api_key"):
        payload["secrets"]["anthropic_api_key"] = _api_key_from_this_pc()
    from . import library
    if library.listing():
        n = library.lock_all(_docs_key(payload, make=True))
        print(f"Documents: {len(library.listing())} in the vault, {n} newly locked.")
    VAULT.write_text(json.dumps(seal(payload, p)), encoding="utf-8")
    write_seen(payload)
    print(f"Vault updated: {len(payload['files'])} files locked.")
    push_style(p)


def push_style(p: str) -> None:
    """Lock the style training data into its own file, only when it changed (keeps git small)."""
    files = {rel: (ROOT / rel).read_text(encoding="utf-8") for rel in STYLE_FILES if (ROOT / rel).exists()}
    if not files:
        return
    digest = hashlib.sha256(json.dumps(files, sort_keys=True).encode()).hexdigest()
    if STYLE_VAULT.exists():
        try:
            if unseal(json.loads(STYLE_VAULT.read_text()), p).get("digest") == digest:
                print("Style data unchanged.")
                return
        except Exception:
            pass
    STYLE_VAULT.write_text(json.dumps(seal({"digest": digest, "files": files}, p)), encoding="utf-8")
    print(f"Style data locked: {sum(len(v) for v in files.values()) // 1024} KB.")


def restore(force: bool = False, only: list[str] | None = None) -> None:
    """Write the vault's files back onto this machine (used when setting up the server).
    Existing files are kept unless force=True; `only` limits it to those paths (e.g. data/private.yaml)."""
    payload = open_vault()
    if STYLE_VAULT.exists():                   # the separately locked style training data
        payload["files"].update(unseal(json.loads(STYLE_VAULT.read_text()), passphrase())["files"])
    wrote = 0
    for rel, text in payload["files"].items():
        if only and rel not in only:
            continue
        dest = JOB_TRACKER if rel == "tracker.csv" else ROOT / rel
        if dest.exists() and not force:
            continue
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_text(text, encoding="utf-8")
        wrote += 1
    if not only and (key := _docs_key(payload)):
        from . import library
        print(f"Unlocked {library.unlock_missing(key)} document(s).")
    total = len(only) if only else len(payload["files"])
    print(f"Restored {wrote} file(s) from the vault ({total - wrote} kept as they were).")


def set_secret(name: str) -> None:
    p = passphrase()
    payload = open_vault(p)
    payload["secrets"][name] = getpass.getpass(f"{name} (input hidden): ").strip()
    VAULT.write_text(json.dumps(seal(payload, p)), encoding="utf-8")
    print(f"Saved {name} in the vault.")


def set_secret_value(name: str, value: str) -> None:
    """Store a secret the server made itself (no prompt), and commit the re-locked vault."""
    p = passphrase()
    payload = open_vault(p)
    payload["secrets"][name] = value
    VAULT.write_text(json.dumps(seal(payload, p)), encoding="utf-8")
    commit_vault(f"Vault: {name}")


def commit_vault(message: str) -> None:
    """The encrypted vault is tracked in git; commit it so auto-update isn't paused by the change."""
    import subprocess
    run = lambda *c: subprocess.run(["git", *c], cwd=ROOT, capture_output=True, timeout=60, check=True)
    try:
        run("add", "vault/lulu.vault.json")
        run("commit", "-m", message + "\n\nCo-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>")
        run("push", "-q", "origin", "HEAD:main")
    except Exception as e:
        print(f"[vault] couldn't commit the vault: {e}")


def pull_inbox() -> list[dict]:
    """Unlock messages from the cloud / phone and file them; returns what arrived."""
    if not INBOX.exists():
        return []
    payload = open_vault()
    got = []
    for f in sorted(INBOX.glob("*.json")):
        msg = unlock_inbox(json.loads(f.read_text()), payload["inbox_private_key"])
        kind = msg.get("kind")
        if kind in ("jobs_digest", "research_digest") and msg.get("markdown"):
            (DIGESTS / f"{'jobs' if kind == 'jobs_digest' else 'research'}_latest.md").write_text(
                msg["markdown"], encoding="utf-8")
        elif kind == "laptop_task":
            QUEUE.mkdir(parents=True, exist_ok=True)
            (QUEUE / f.name).write_text(json.dumps(msg, indent=2), encoding="utf-8")
        got.append(msg)
        f.unlink()
    return got


def notify(text: str, title: str = "Lulu", priority: str = "default", url: str = "") -> None:
    """Alert the owner's phone through Lulu's own push notifications (see push.py). No third party."""
    from . import push
    if not push.send(text, title=title, priority=priority, **({"url": url} if url else {})):
        print(f"[notify] no phone got this alert (turn on notifications in the app): {title}")
# Cups_Y1106
