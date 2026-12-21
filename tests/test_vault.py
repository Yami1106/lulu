"""Vault crypto checks with throwaway data. Run: python -m tests.test_vault"""
import json
import sys
from pathlib import Path

from cryptography.exceptions import InvalidTag

from lulu import vault


def main(out_dir: str | None = None):
    payload = {"files": {"data/profile.yaml": "name: Test Person\n"}, "secrets": {"k": "v"}}
    blob = vault.seal(payload, "correct horse battery staple")
    assert vault.unseal(blob, "correct horse battery staple") == payload
    try:
        vault.unseal(blob, "wrong passphrase entirely"); raise SystemExit("wrong passphrase opened it!")
    except InvalidTag:
        pass
    bad = dict(blob, ct=vault.b64(bytes([vault.unb64(blob["ct"])[0] ^ 1]) + vault.unb64(blob["ct"])[1:]))
    try:
        vault.unseal(bad, "correct horse battery staple"); raise SystemExit("tampered vault opened!")
    except InvalidTag:
        pass
    priv, pub = vault.new_inbox_keys()
    marker = "PLAINTEXT-MUST-NOT-LEAK-7f3a"   # long enough that random ciphertext never contains it
    item = vault.lock_for_inbox({"kind": "jobs_digest", "markdown": "# hi", "check": marker}, pub)
    assert vault.unlock_inbox(item, priv)["markdown"] == "# hi"
    assert marker not in json.dumps(item)
    assert marker not in json.dumps(vault.seal({"files": {"x": marker}}, "correct horse battery staple"))
    print("vault crypto ok: round trip, wrong passphrase rejected, tampering rejected, inbox ok")
    if out_dir:   # fixtures for the browser-side (WebCrypto) compatibility test
        Path(out_dir, "fixture.json").write_text(json.dumps(
            {"vault": blob, "passphrase": "correct horse battery staple", "payload": payload,
             "inbox_item": item, "inbox_private_key": priv, "inbox_public_key": pub}))


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else None)
# Cups_Y1106
