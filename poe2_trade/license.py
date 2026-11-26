"""Offline Ed25519 license validation. Private issuer key is never shipped with the app."""
import base64, json, hashlib, os, platform, time
from pathlib import Path
PUBLIC_KEY_B64 = "gHKdQTMHcgClkUEvczJ8yhHg2aknbAhg-IZqWmbVF90"
LICENSE_DIR = Path(os.environ.get("APPDATA", str(Path.home()))) / "PoE2TradeSearch"
LICENSE_PATH = LICENSE_DIR / "license.json"

def device_fingerprint():
    machine = ""
    if os.name == "nt":
        try:
            import winreg
            with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Microsoft\Cryptography") as k:
                machine, _ = winreg.QueryValueEx(k, "MachineGuid")
        except Exception: pass
    seed = machine or (platform.node() + "|" + platform.system() + "|" + platform.machine())
    return hashlib.sha256(seed.encode("utf-8", "ignore")).hexdigest()[:24].upper()

def _decode_part(s):
    return base64.urlsafe_b64decode(s + "=" * (-len(s) % 4))

def validate_license_blob(blob):
    try:
        payload_b64, signature_b64 = str(blob).strip().split(".", 1)
        payload = _decode_part(payload_b64)
        signature = _decode_part(signature_b64)
        from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
        Ed25519PublicKey.from_public_bytes(_decode_part(PUBLIC_KEY_B64)).verify(signature, payload)
        data = json.loads(payload.decode("utf-8"))
        if data.get("device") != device_fingerprint(): return False, "Лицензия привязана к другому устройству."
        expiry = int(data.get("expires", 0) or 0)
        if expiry and time.time() > expiry: return False, "Срок лицензии истёк."
        return True, data
    except Exception:
        return False, "Лицензионный ключ недействителен."

def get_license_status():
    try:
        blob = json.loads(LICENSE_PATH.read_text(encoding="utf-8")).get("license", "")
        ok, result = validate_license_blob(blob)
        if ok: return {"ok": True, "licensed": True, "message": "Лицензия активирована", "license": result}
        return {"ok": True, "licensed": False, "message": result}
    except Exception:
        return {"ok": True, "licensed": False, "message": "Лицензия не активирована"}

def activate(blob):
    ok, result = validate_license_blob(blob)
    if not ok: return {"ok": False, "error": result}
    LICENSE_DIR.mkdir(parents=True, exist_ok=True)
    LICENSE_PATH.write_text(json.dumps({"license": str(blob).strip()}, ensure_ascii=False), encoding="utf-8")
    return {"ok": True, "message": "Лицензия успешно активирована."}
