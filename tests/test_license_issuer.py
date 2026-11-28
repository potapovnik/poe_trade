import base64

import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from poe2_trade import license as license_module
from tools.issue_license import generate_license


def _decode(part):
    return base64.urlsafe_b64decode(part + "=" * (-len(part) % 4))


def test_generated_license_is_accepted_by_client_validator(tmp_path, monkeypatch):
    private_key = Ed25519PrivateKey.generate()
    key_path = tmp_path / "issuer.pem"
    key_path.write_bytes(
        private_key.private_bytes(
            encoding=serialization.Encoding.PEM,
            format=serialization.PrivateFormat.PKCS8,
            encryption_algorithm=serialization.NoEncryption(),
        )
    )

    public_key = private_key.public_key().public_bytes(
        encoding=serialization.Encoding.Raw,
        format=serialization.PublicFormat.Raw,
    )
    monkeypatch.setattr(license_module, "PUBLIC_KEY_B64", base64.urlsafe_b64encode(public_key).decode().rstrip("="))
    monkeypatch.setattr(license_module, "device_fingerprint", lambda: "AB" * 12)

    blob = generate_license("ab" * 12, key_path, days=365)
    valid, payload = license_module.validate_license_blob(blob)

    assert valid
    assert payload["device"] == "AB" * 12
    assert payload["expires"] - payload["issued"] == 365 * 86400
    assert len(_decode(payload["license_id"])) == 12


@pytest.mark.parametrize("device_id", ["", "A" * 23, "G" * 24, "A" * 25])
def test_generator_rejects_invalid_device_ids(tmp_path, device_id):
    with pytest.raises(ValueError, match="24"):
        generate_license(device_id, tmp_path / "unused.pem")


def test_generator_rejects_negative_validity(tmp_path):
    with pytest.raises(ValueError, match="отрицательным"):
        generate_license("AB" * 12, tmp_path / "unused.pem", days=-1)
