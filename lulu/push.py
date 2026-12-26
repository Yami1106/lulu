"""Lulu's own phone notifications (Web Push to the home-screen app), with no third-party app.

The phone's browser gives Lulu a subscription: an Apple/Google push address plus encryption keys.
Lulu encrypts each alert for that phone (RFC 8291), so the push service only carries scrambled text.
The server's signing keys (VAPID) live in the vault. Subscriptions are kept in data/push.json.
"""
from __future__ import annotations

import base64
import json
import threading
import time

from .config import DATA

SUBS = DATA / "push.json"
_lock = threading.Lock()
_keys = None


def _b64(b: bytes) -> str:
    return base64.urlsafe_b64encode(b).rstrip(b"=").decode()


def _load_keys(create: bool) -> tuple[str, str] | None:
    """(private PEM, public key for the browser); creates and stores them in the vault if asked."""
    global _keys
    if _keys:
        return _keys
    from . import vault
    sec = vault.open_vault()["secrets"]
    if not sec.get("vapid_private_pem"):
        if not create:
            return None
        from cryptography.hazmat.primitives import serialization
        from cryptography.hazmat.primitives.asymmetric import ec
        key = ec.generate_private_key(ec.SECP256R1())
        pem = key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
                                serialization.NoEncryption()).decode()
        vault.set_secret_value("vapid_private_pem", pem)
        sec = {"vapid_private_pem": pem}
    from cryptography.hazmat.primitives import serialization
    key = serialization.load_pem_private_key(sec["vapid_private_pem"].encode(), password=None)
    pub = key.public_key().public_bytes(serialization.Encoding.X962,
                                        serialization.PublicFormat.UncompressedPoint)
    _keys = (sec["vapid_private_pem"], _b64(pub))
    return _keys


def public_key() -> str:
    return _load_keys(create=True)[1]


def _subs() -> list[dict]:
    try:
        return json.loads(SUBS.read_text())["subs"]
    except (OSError, ValueError, KeyError):
        return []


def _save(subs: list[dict]) -> None:
    SUBS.write_text(json.dumps({"subs": subs}, indent=1))
    SUBS.chmod(0o600)


def subscribe(sub: dict, host: str, device: str) -> None:
    if not (isinstance(sub, dict) and str(sub.get("endpoint", "")).startswith("https://")
            and isinstance(sub.get("keys"), dict)):
        raise ValueError("not a push subscription")
    with _lock:
        subs = [s for s in _subs() if s["sub"]["endpoint"] != sub["endpoint"]]
        subs.append({"sub": {"endpoint": sub["endpoint"], "keys": sub["keys"]},
                     "host": host, "device": device, "added": int(time.time())})
        _save(subs)


def unsubscribe_device(device: str) -> None:
    """Drop a device's subscriptions (called when the device is unpaired)."""
    with _lock:
        _save([s for s in _subs() if s.get("device") != device])


def send(text: str, title: str = "Lulu", priority: str = "default", url: str = "") -> int:
    """Push to every subscribed phone; returns how many accepted it. Dead subscriptions are dropped."""
    subs = _subs()
    if not subs:
        return 0
    keys = _load_keys(create=False)
    if not keys:
        return 0
    from py_vapid import Vapid
    from pywebpush import WebPushException, webpush
    signer = Vapid.from_pem(keys[0].encode())
    payload = json.dumps({"title": title, "body": text, **({"url": url} if url else {})})      # url: the page a tap opens
    sent, dead = 0, []
    for s in subs:
        try:
            webpush(s["sub"], payload, vapid_private_key=signer,
                    vapid_claims={"sub": f"https://{s['host']}"}, ttl=24 * 3600,
                    headers={"Urgency": "high" if priority in ("high", "urgent") else "normal"},
                    timeout=15)
            sent += 1
        except WebPushException as e:
            code = getattr(e.response, "status_code", None)
            if code in (404, 410):          # the phone dropped this subscription
                dead.append(s["sub"]["endpoint"])
            else:
                print(f"[push] {code}: {e}")
        except Exception as e:
            print(f"[push] {type(e).__name__}: {e}")
    if dead:
        with _lock:
            _save([s for s in _subs() if s["sub"]["endpoint"] not in dead])
    return sent
# Cups_Y1106
