"""Passwords and stored credentials.

- Passwords: scrypt (memory-hard, in Python's standard library) with a random salt.
- Credentials for AI providers and connectors: encrypted at rest with Fernet
  (AES + HMAC). The browser can write a secret but never read it back; APIs
  only ever return a masked identity such as `sim-…f3a9`.
"""

import base64
import hashlib
import hmac
import os
import secrets

from cryptography.fernet import Fernet, InvalidToken

from .config import get_settings


def hash_password(password: str) -> str:
    salt = os.urandom(16)
    digest = hashlib.scrypt(password.encode(), salt=salt, n=2**14, r=8, p=1)
    return f"scrypt${salt.hex()}${digest.hex()}"


def verify_password(password: str, stored: str) -> bool:
    try:
        _, salt_hex, digest_hex = stored.split("$")
    except ValueError:
        return False
    digest = hashlib.scrypt(password.encode(), salt=bytes.fromhex(salt_hex), n=2**14, r=8, p=1)
    return hmac.compare_digest(digest.hex(), digest_hex)


def _fernet() -> Fernet:
    key = hashlib.sha256(("seva-credentials:" + get_settings().secret_key).encode()).digest()
    return Fernet(base64.urlsafe_b64encode(key))


def encrypt_secret(value: str) -> str:
    return _fernet().encrypt(value.encode()).decode() if value else ""


def decrypt_secret(token: str) -> str:
    if not token:
        return ""
    try:
        return _fernet().decrypt(token.encode()).decode()
    except InvalidToken:
        return ""


def mask(value: str) -> str:
    if not value:
        return ""
    prefix = value.split("-")[0] if "-" in value[:8] else value[:2]
    return f"{prefix}-…{value[-4:]}"


def new_token() -> str:
    return secrets.token_urlsafe(32)
