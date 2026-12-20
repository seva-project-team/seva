"""Two-step sign-in with an authenticator app (REQ-IDN-004, ADR-023).

Time-based one-time passwords (RFC 6238: HMAC-SHA1, 30-second steps, 6 digits), built on the standard library so
there is no extra dependency and no outside service. The shared secret is stored encrypted (security.encrypt_secret);
recovery codes are stored only as keyed hashes and shown once.

Rules, all deterministic:
* Setting up creates a pending secret; it becomes active only after one correct code (so a mistyped QR scan can't
  lock anyone out).
* A code is accepted for the current step and one step either side (clock drift), and never twice: the last used
  step is remembered, so a code seen over someone's shoulder can't be replayed.
* Five wrong second-factor attempts end the browser session; the person signs in again.
* A recovery code works once.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import secrets
import struct
from datetime import datetime
from urllib.parse import quote

from ..config import get_settings
from ..security import decrypt_secret, encrypt_secret

STEP = 30
DIGITS = 6
WINDOW = 1
MAX_FAILURES = 5
RECOVERY_CODES = 8
ISSUER = "Seva"


class MfaError(Exception):
    def __init__(self, message: str, status: int = 400):
        super().__init__(message)
        self.status = status


def new_secret() -> str:
    return base64.b32encode(secrets.token_bytes(20)).decode().rstrip("=")


def _key(secret: str) -> bytes:
    return base64.b32decode(secret + "=" * (-len(secret) % 8), casefold=True)


def code_at(secret: str, step: int) -> str:
    digest = hmac.new(_key(secret), struct.pack(">Q", step), hashlib.sha1).digest()
    offset = digest[-1] & 0x0F
    value = struct.unpack(">I", digest[offset:offset + 4])[0] & 0x7FFFFFFF
    return str(value % 10**DIGITS).zfill(DIGITS)


def step_of(t: datetime) -> int:
    return int(t.timestamp()) // STEP


def current_code(secret: str, t: datetime) -> str:
    return code_at(secret, step_of(t))


def match_step(secret: str, code: str, t: datetime, last_step: int | None) -> int | None:
    """The step a code belongs to, or None. A step at or before the last used one never matches again."""
    code = (code or "").strip().replace(" ", "")
    if len(code) != DIGITS or not code.isdigit():
        return None
    now_step = step_of(t)
    for step in range(now_step - WINDOW, now_step + WINDOW + 1):
        if last_step is not None and step <= last_step:
            continue
        if hmac.compare_digest(code_at(secret, step), code):
            return step
    return None


def otpauth_uri(secret: str, account: str) -> str:
    label = quote(f"{ISSUER}:{account}")
    return f"otpauth://totp/{label}?secret={secret}&issuer={ISSUER}&algorithm=SHA1&digits={DIGITS}&period={STEP}"


def _recovery_hash(code: str) -> str:
    norm = code.strip().lower().replace("-", "").replace(" ", "")
    return hmac.new(get_settings().secret_key.encode(), f"seva-recovery:{norm}".encode(), hashlib.sha256).hexdigest()


def new_recovery_codes() -> tuple[list[str], list[str]]:
    """Plain codes to show once, and their hashes to store."""
    plain = []
    for _ in range(RECOVERY_CODES):
        raw = secrets.token_hex(5)
        plain.append(f"{raw[:5]}-{raw[5:]}")
    return plain, [_recovery_hash(c) for c in plain]


def use_recovery(code: str, hashes: list[str]) -> list[str] | None:
    """The remaining hashes if the code is one of them, else None."""
    h = _recovery_hash(code)
    for i, stored in enumerate(hashes):
        if hmac.compare_digest(stored, h):
            return hashes[:i] + hashes[i + 1:]
    return None


# ---------------------------------------------------------------- account operations (callers pass the User row)


def is_on(user) -> bool:
    return user.mfa_enabled_at is not None


def is_admin(user, memberships: list[dict]) -> bool:
    return bool(user.is_platform_reviewer) or any(
        "admin" in m["roles"] and m["status"] == "active" for m in memberships)


def start_setup(user) -> dict:
    if is_on(user):
        raise MfaError("Two-step sign-in is already on. Turn it off first to set up a new device.", 409)
    secret = new_secret()
    user.mfa_pending_secret = encrypt_secret(secret)
    account = user.email or user.phone or user.name
    return {"secret": secret, "otpauth_uri": otpauth_uri(secret, account)}


def confirm_setup(user, code: str, t: datetime) -> list[str]:
    secret = decrypt_secret(user.mfa_pending_secret or "")
    if not secret:
        raise MfaError("Start the setup first.", 409)
    step = match_step(secret, code, t, None)
    if step is None:
        raise MfaError("That code is not right. Check the time on your phone and try the newest code.")
    plain, hashes = new_recovery_codes()
    user.mfa_secret = user.mfa_pending_secret
    user.mfa_pending_secret = None
    user.mfa_enabled_at = t
    user.mfa_last_step = step
    user.mfa_recovery = hashes
    return plain


def check(user, code: str | None, recovery_code: str | None, t: datetime) -> str:
    """'code' or 'recovery' when the second factor is right; raises MfaError otherwise."""
    if not is_on(user):
        raise MfaError("Two-step sign-in is not on for this account.", 409)
    if recovery_code:
        rest = use_recovery(recovery_code, list(user.mfa_recovery or []))
        if rest is None:
            raise MfaError("That recovery code is not right or was already used.")
        user.mfa_recovery = rest
        return "recovery"
    step = match_step(decrypt_secret(user.mfa_secret or ""), code or "", t, user.mfa_last_step)
    if step is None:
        raise MfaError("That code is not right. Wait for the next code and try again.")
    user.mfa_last_step = step
    return "code"


def turn_off(user, code: str, t: datetime) -> None:
    check(user, code, None, t)
    user.mfa_secret = None
    user.mfa_pending_secret = None
    user.mfa_enabled_at = None
    user.mfa_last_step = None
    user.mfa_recovery = []


def required_for_admins() -> bool:
    """Production refuses admin actions until the admin has turned two-step sign-in on; the demo only nudges."""
    st = get_settings()
    return st.admin_mfa_required if st.admin_mfa_required is not None else st.env == "production"
