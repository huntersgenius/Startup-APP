from __future__ import annotations

import hashlib
import hmac
import re
import secrets
from datetime import datetime, timedelta, timezone

from fastapi import Depends, Header, HTTPException, status
from jose import JWTError, jwt
from sqlalchemy.orm import Session

from .config import get_settings
from .db import get_db
from .models import User

settings = get_settings()

_DIGITS = re.compile(r"\D+")


class PhoneFormatError(ValueError):
    pass


def normalize_phone(raw: str) -> str:
    """Normalise any locally-written Uzbek number to E.164.

    Accepts +998 90 123 45 67, 998901234567 and the bare 901234567 that people
    actually type, and rejects anything that is not a 9-digit Uzbek subscriber
    number.
    """
    if not raw:
        raise PhoneFormatError("phone is required")
    digits = _DIGITS.sub("", raw)
    if digits.startswith("998"):
        digits = digits[3:]
    if len(digits) != 9:
        raise PhoneFormatError("expected a 9-digit Uzbek number, optionally prefixed with 998")
    return f"+998{digits}"


def generate_otp(length: int | None = None) -> str:
    n = length or settings.otp_length
    return "".join(secrets.choice("0123456789") for _ in range(n))


def hash_otp(phone: str, code: str) -> str:
    """HMAC the code so a database read does not hand over live OTPs.

    A 6-digit space is brute-forceable by anyone holding both the hash and the
    server secret; the real protections are the 5-minute TTL and the attempt
    counter, not the hash.
    """
    msg = f"{phone}:{code}".encode()
    return hmac.new(settings.jwt_secret.encode(), msg, hashlib.sha256).hexdigest()


def verify_otp(phone: str, code: str, expected_hash: str) -> bool:
    return hmac.compare_digest(hash_otp(phone, code), expected_hash)


def create_access_token(user_id: int) -> str:
    now = datetime.now(timezone.utc)
    payload = {
        "sub": str(user_id),
        "iat": int(now.timestamp()),
        "exp": int((now + timedelta(minutes=settings.jwt_ttl_minutes)).timestamp()),
    }
    return jwt.encode(payload, settings.jwt_secret, algorithm=settings.jwt_algorithm)


def decode_access_token(token: str) -> int:
    try:
        payload = jwt.decode(token, settings.jwt_secret, algorithms=[settings.jwt_algorithm])
        return int(payload["sub"])
    except (JWTError, KeyError, ValueError) as exc:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "invalid or expired token") from exc


def get_current_user(
    authorization: str | None = Header(default=None),
    db: Session = Depends(get_db),
) -> User:
    if not authorization or not authorization.lower().startswith("bearer "):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "missing bearer token")
    user_id = decode_access_token(authorization.split(" ", 1)[1].strip())
    user = db.get(User, user_id)
    if user is None or not user.is_active:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "user not found or disabled")
    return user


def require_admin(x_admin_token: str | None = Header(default=None)) -> None:
    """Guard for the operator console.

    A shared static token is deliberate for the MVP: the console is internal
    and single-operator. Replacing it with real admin accounts is a v2 item.
    """
    if not x_admin_token or not hmac.compare_digest(x_admin_token, settings.admin_token):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "admin token required")
