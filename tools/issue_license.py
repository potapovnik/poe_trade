#!/usr/bin/env python3
"""Issue an offline device-bound license using the owner's private key."""
import argparse
import base64
import json
import os
import re
import time
from pathlib import Path

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey


DEFAULT_PRIVATE_KEY = (
    Path.home() / "poe_trade_license_issuer_private" / "issuer_private.pem"
)
DEVICE_ID_PATTERN = re.compile(r"[A-F0-9]{24}")


def _encode(data):
    return base64.urlsafe_b64encode(data).decode("ascii").rstrip("=")


def generate_license(device_fingerprint, private_key_path=DEFAULT_PRIVATE_KEY, days=365):
    """Return a signed license blob for a 24-character device fingerprint."""
    device = str(device_fingerprint).strip().upper()
    if not DEVICE_ID_PATTERN.fullmatch(device):
        raise ValueError("ID устройства должен содержать ровно 24 шестнадцатеричных символа.")
    if days < 0:
        raise ValueError("Срок действия не может быть отрицательным.")

    key_path = Path(private_key_path).expanduser()
    if not key_path.is_file():
        raise FileNotFoundError(f"Файл закрытого ключа не найден: {key_path}")

    key = serialization.load_pem_private_key(key_path.read_bytes(), password=None)
    if not isinstance(key, Ed25519PrivateKey):
        raise ValueError("Закрытый ключ должен быть ключом Ed25519.")

    issued = int(time.time())
    payload = {
        "device": device,
        "issued": issued,
        "expires": issued + days * 86400 if days else 0,
        "license_id": _encode(os.urandom(12)),
    }
    raw_payload = json.dumps(payload, separators=(",", ":"), sort_keys=True).encode("utf-8")
    return f"{_encode(raw_payload)}.{_encode(key.sign(raw_payload))}"


def main(argv=None):
    parser = argparse.ArgumentParser(description="Issue signed PoE2 Trade Search license")
    parser.add_argument("device_fingerprint", help="24-character fingerprint displayed by the client")
    parser.add_argument("--days", type=int, default=365, help="validity period (0=perpetual)")
    parser.add_argument("--private-key", default=str(DEFAULT_PRIVATE_KEY))
    args = parser.parse_args(argv)
    try:
        print(generate_license(args.device_fingerprint, args.private_key, args.days))
    except (OSError, TypeError, ValueError) as exc:
        parser.error(str(exc))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
