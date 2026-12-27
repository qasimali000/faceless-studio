"""Alerts to your own phone through its browser's push service (RFC 8030, 8188, 8291, 8292).

Apple or Google passes the message on, but it is encrypted for your phone first, so they cannot read it.
"""

from __future__ import annotations

import base64
import json
import os
import time
from functools import lru_cache
from urllib.parse import urlsplit

import httpx
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.hazmat.primitives.asymmetric.utils import decode_dss_signature
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.hkdf import HKDF

from ..domain.errors import PermanentError, RetryableError
from .settings import get_settings

# The page tells us where to send, so only ever the browsers' own services.
SERVICES = (".push.apple.com", "fcm.googleapis.com", ".push.services.mozilla.com", ".notify.windows.com")
CONTACT = "mailto:alerts@example.com"  # required by the standard; deliberately not a real person's address


class Gone(PermanentError):
    """The phone no longer accepts alerts."""


def b64(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode()


def unb64(text: str) -> bytes:
    return base64.urlsafe_b64decode(text + "=" * (-len(text) % 4))


def allowed(endpoint: str) -> bool:
    try:
        parts = urlsplit(endpoint)
        host, port = parts.hostname or "", parts.port
    except ValueError:
        return False
    known = any(host.endswith(x) if x.startswith(".") else host == x for x in SERVICES)
    return parts.scheme == "https" and known and port in (None, 443) and parts.username is None


def _point(key) -> bytes:
    return key.public_key().public_bytes(serialization.Encoding.X962, serialization.PublicFormat.UncompressedPoint)


@lru_cache
def _identity() -> ec.EllipticCurvePrivateKey:
    path = get_settings().data_dir / "push.key"
    try:
        fd = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
        with os.fdopen(fd, "wb") as handle:
            handle.write(
                ec.generate_private_key(ec.SECP256R1()).private_bytes(
                    serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()
                )
            )
    except FileExistsError:
        pass
    return serialization.load_pem_private_key(path.read_bytes(), None)


def public_key() -> str:
    return b64(_point(_identity()))


def _derive(secret: bytes, salt: bytes, info: bytes, size: int) -> bytes:
    return HKDF(hashes.SHA256(), size, salt, info).derive(secret)


def encrypt(message: bytes, p256dh: str, auth: str, salt: bytes = b"", key=None) -> bytes:
    salt, key = salt or os.urandom(16), key or ec.generate_private_key(ec.SECP256R1())
    theirs, ours = unb64(p256dh), _point(key)
    shared = key.exchange(ec.ECDH(), ec.EllipticCurvePublicKey.from_encoded_point(ec.SECP256R1(), theirs))
    base = _derive(shared, unb64(auth), b"WebPush: info\0" + theirs + ours, 32)
    content = _derive(base, salt, b"Content-Encoding: aes128gcm\0", 16)
    nonce = _derive(base, salt, b"Content-Encoding: nonce\0", 12)
    body = AESGCM(content).encrypt(nonce, message + b"\x02", None)
    return salt + (4096).to_bytes(4, "big") + bytes([len(ours)]) + ours + body


def _signature(endpoint: str) -> str:
    parts = urlsplit(endpoint)
    claims = {"aud": f"https://{parts.netloc}", "exp": int(time.time()) + 12 * 3600, "sub": CONTACT}
    text = ".".join(b64(json.dumps(x).encode()) for x in ({"typ": "JWT", "alg": "ES256"}, claims))
    r, s = decode_dss_signature(_identity().sign(text.encode(), ec.ECDSA(hashes.SHA256())))
    return f"vapid t={text}.{b64(r.to_bytes(32, 'big') + s.to_bytes(32, 'big'))}, k={public_key()}"


def send(device: dict, message: dict) -> None:
    if not allowed(device["endpoint"]):
        raise PermanentError("That is not a browser's alert service.")
    headers = {
        "Authorization": _signature(device["endpoint"]),
        "Content-Encoding": "aes128gcm",
        "Content-Type": "application/octet-stream",
        "TTL": "86400",
        "Urgency": "normal",
    }
    body = encrypt(json.dumps(message).encode(), device["p256dh"], device["auth"])
    try:
        reply = httpx.post(device["endpoint"], content=body, headers=headers, timeout=20)
    except httpx.HTTPError as e:
        raise RetryableError(f"The alert service is unreachable: {type(e).__name__}") from e
    if reply.status_code in (404, 410):
        raise Gone("Alerts were turned off on that device.")
    if reply.status_code == 429 or reply.status_code >= 500:
        raise RetryableError(f"The alert service is busy ({reply.status_code}).")
    if reply.is_error:
        raise PermanentError(f"The alert service refused it ({reply.status_code}): {reply.text[:150]}")
