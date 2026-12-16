"""Stdlib authenticated encryption helper for external finance/API secrets at rest."""

from __future__ import annotations

import base64
import hashlib
import hmac
import secrets

from app.config import get_settings

ENC_PREFIX = "enc:v1:"


def _derive_keys() -> tuple[bytes, bytes]:
    raw_secret = (get_settings().app_secret_key or "jeolsemiein-dev-secret-change-in-production").encode("utf-8")
    master = hashlib.pbkdf2_hmac("sha256", raw_secret, b"jeolsemiein-erp-secret-v1", 60000, dklen=64)
    return master[:32], master[32:]


def _keystream(enc_key: bytes, nonce: bytes, length: int) -> bytes:
    out = bytearray()
    counter = 0
    while len(out) < length:
        block = hashlib.sha256(enc_key + nonce + counter.to_bytes(4, "big")).digest()
        out.extend(block)
        counter += 1
    return bytes(out[:length])


def encrypt_secret(plaintext: str | None) -> str:
    text = str(plaintext or "").strip()
    if not text:
        return ""
    if text.startswith(ENC_PREFIX):
        return text
    enc_key, mac_key = _derive_keys()
    nonce = secrets.token_bytes(16)
    pt = text.encode("utf-8")
    ks = _keystream(enc_key, nonce, len(pt))
    ct = bytes(a ^ b for a, b in zip(pt, ks))
    tag = hmac.new(mac_key, nonce + ct, hashlib.sha256).digest()
    token = base64.urlsafe_b64encode(nonce + tag + ct).decode("ascii")
    return f"{ENC_PREFIX}{token}"


def decrypt_secret(ciphertext: str | None) -> str:
    raw = str(ciphertext or "").strip()
    if not raw:
        return ""
    if not raw.startswith(ENC_PREFIX):
        # Legacy plaintext fallback compatibility
        return raw
    payload = raw[len(ENC_PREFIX) :]
    try:
        blob = base64.urlsafe_b64decode(payload.encode("ascii"))
    except Exception:
        return ""
    if len(blob) < 48:
        return ""
    nonce = blob[:16]
    tag = blob[16:48]
    ct = blob[48:]
    enc_key, mac_key = _derive_keys()
    expected = hmac.new(mac_key, nonce + ct, hashlib.sha256).digest()
    if not hmac.compare_digest(tag, expected):
        return ""
    ks = _keystream(enc_key, nonce, len(ct))
    pt = bytes(a ^ b for a, b in zip(ct, ks))
    try:
        return pt.decode("utf-8")
    except UnicodeDecodeError:
        return ""
