"""Phone numbers and one-time sign-in codes: pure rules, no database (REQ-IDN-004).

The API layer (app/api/auth.py) stores challenges and applies these rules. Keeping them here
means the limits are unit-tested without a database.

- Phone numbers are Indian mobiles, stored in E.164 form: +91 followed by 10 digits starting 6-9.
- A code is 6 random digits, valid for 5 minutes. Only an HMAC of it is stored.
- At most 3 codes per phone in 15 minutes, and 5 wrong guesses per code: the 6th attempt is refused.
"""

from __future__ import annotations

import hashlib
import hmac
import re
import secrets
from datetime import datetime, timedelta

CODE_TTL = timedelta(minutes=5)
REQUEST_WINDOW = timedelta(minutes=15)
MAX_REQUESTS_PER_WINDOW = 3
MAX_ATTEMPTS = 5

_MOBILE = re.compile(r"^[6-9]\d{9}$")


def normalise_phone(raw: str) -> str | None:
    """Return '+91XXXXXXXXXX' for a valid Indian mobile number, else None.

    Accepts spaces, dashes, brackets, a leading 0, '91' or '+91'.
    """
    digits = re.sub(r"[\s\-().]", "", raw or "")
    if digits.startswith("+"):
        if not digits.startswith("+91"):
            return None
        digits = digits[3:]
    elif len(digits) == 12 and digits.startswith("91"):
        digits = digits[2:]
    elif len(digits) == 11 and digits.startswith("0"):
        digits = digits[1:]
    return f"+91{digits}" if _MOBILE.match(digits) else None


def mask_phone(phone: str) -> str:
    """Show only the last 4 digits, for messages and logs."""
    return f"+91 ••••••{phone[-4:]}" if phone else ""


def new_code() -> str:
    return f"{secrets.randbelow(10**6):06d}"


def hash_code(code: str, phone: str, secret: str) -> str:
    """HMAC keyed by the server secret and bound to the phone, so a stolen table row is useless alone."""
    return hmac.new(secret.encode(), f"otp:{phone}:{code}".encode(), hashlib.sha256).hexdigest()


def code_matches(code: str, phone: str, secret: str, stored_hash: str) -> bool:
    return hmac.compare_digest(hash_code(code.strip(), phone, secret), stored_hash)


def can_request(recent_request_times: list[datetime], at: datetime) -> bool:
    """True if another code may be sent: fewer than MAX_REQUESTS_PER_WINDOW in the last window."""
    return sum(1 for t in recent_request_times if at - t < REQUEST_WINDOW) < MAX_REQUESTS_PER_WINDOW


def verify_refusal(attempts: int, expires_at: datetime, consumed: bool, at: datetime) -> str | None:
    """Why a verify attempt must be refused before the code is even checked, or None if it may proceed."""
    if consumed:
        return "used"
    if attempts >= MAX_ATTEMPTS:
        return "locked"
    if at >= expires_at:
        return "expired"
    return None
