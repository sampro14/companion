"""Print a new Web Push key pair as environment variables."""

import base64

from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat


def encode(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode()


key = ec.generate_private_key(ec.SECP256R1())
public = key.public_key().public_bytes(Encoding.X962, PublicFormat.UncompressedPoint)
print(f"COMPANION_VAPID_PRIVATE_KEY={encode(key.private_numbers().private_value.to_bytes(32))}")
print(f"COMPANION_VAPID_PUBLIC_KEY={encode(public)}")
