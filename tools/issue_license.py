#!/usr/bin/env python3
"""Issue an offline device-bound license. Run only on the license owner's machine."""
import argparse,base64,json,time
from pathlib import Path
from cryptography.hazmat.primitives import serialization

def enc(b): return base64.urlsafe_b64encode(b).decode().rstrip('=')
parser=argparse.ArgumentParser(description="Issue signed PoE2 Trade Search license")
parser.add_argument("device_fingerprint", help="24-character fingerprint displayed by the client")
parser.add_argument("--days", type=int, default=365, help="validity period (0=perpetual)")
parser.add_argument("--private-key", default=str(Path.home()/"poe_trade_license_issuer_private"/"issuer_private.pem"))
args=parser.parse_args()
key=serialization.load_pem_private_key(Path(args.private_key).read_bytes(),password=None)
payload={"device":args.device_fingerprint.strip().upper(),"issued":int(time.time()),"expires":int(time.time()+args.days*86400) if args.days>0 else 0,"license_id":enc(__import__('os').urandom(12))}
raw=json.dumps(payload,separators=(",",":"),sort_keys=True).encode()
blob=enc(raw)+"."+enc(key.sign(raw))
print(blob)
