from __future__ import annotations

import logging
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from .. import credits, ratelimit, schemas, security
from ..config import get_settings
from ..db import get_db
from ..i18n import normalize_locale
from ..models import OtpChallenge, User

router = APIRouter(prefix="/auth", tags=["auth"])
log = logging.getLogger("tayyor.auth")
settings = get_settings()

# Anything below this and a user could farm free credits by re-registering,
# or grind OTPs. One live challenge per number at a time.
RESEND_COOLDOWN_SECONDS = 30

# Per-phone controls do not stop one caller cycling through many numbers,
# which is what makes SMS pumping profitable. These cap that per IP.
otp_request_limiter = ratelimit.RateLimiter(
    settings.otp_requests_per_ip, settings.otp_requests_window_seconds
)
otp_verify_limiter = ratelimit.RateLimiter(
    settings.otp_verifications_per_ip, settings.otp_verifications_window_seconds
)


@router.post("/request-otp", response_model=schemas.OtpRequestOut)
def request_otp(
    payload: schemas.OtpRequest, request: Request, db: Session = Depends(get_db)
):
    ratelimit.enforce(
        otp_request_limiter,
        ratelimit.client_ip(request, settings.trust_forwarded_for),
        "too many code requests from this network — try again later",
    )
    try:
        phone = security.normalize_phone(payload.phone)
    except security.PhoneFormatError as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, str(exc)) from exc

    now = datetime.now(timezone.utc)
    live = db.scalars(
        select(OtpChallenge)
        .where(OtpChallenge.phone == phone, OtpChallenge.consumed_at.is_(None))
        .order_by(OtpChallenge.id.desc())
        .limit(1)
    ).first()

    if live is not None:
        created = live.created_at
        if created.tzinfo is None:
            created = created.replace(tzinfo=timezone.utc)
        if (now - created).total_seconds() < RESEND_COOLDOWN_SECONDS:
            raise HTTPException(
                status.HTTP_429_TOO_MANY_REQUESTS,
                f"wait {RESEND_COOLDOWN_SECONDS}s before requesting another code",
            )
        # Supersede the previous challenge so only one code is ever live.
        live.consumed_at = now

    code = security.generate_otp()
    db.add(
        OtpChallenge(
            phone=phone,
            code_hash=security.hash_otp(phone, code),
            expires_at=now + timedelta(seconds=settings.otp_ttl_seconds),
        )
    )
    db.commit()

    # An SMS gateway (Eskiz/Play Mobile are the usual local choices) goes here.
    # Until then the code is logged and, outside production, echoed back.
    log.info("OTP for %s: %s", phone, code)
    return schemas.OtpRequestOut(
        phone=phone,
        expires_in=settings.otp_ttl_seconds,
        debug_code=code if settings.otp_debug_echo and settings.is_development else None,
    )


@router.post("/verify-otp", response_model=schemas.TokenOut)
def verify_otp(
    payload: schemas.OtpVerify, request: Request, db: Session = Depends(get_db)
):
    # Without this, the per-challenge attempt cap could be sidestepped by
    # guessing one code each across very many numbers.
    ratelimit.enforce(
        otp_verify_limiter,
        ratelimit.client_ip(request, settings.trust_forwarded_for),
        "too many verification attempts from this network — try again later",
    )
    try:
        phone = security.normalize_phone(payload.phone)
    except security.PhoneFormatError as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, str(exc)) from exc

    now = datetime.now(timezone.utc)
    challenge = db.scalars(
        select(OtpChallenge)
        .where(OtpChallenge.phone == phone, OtpChallenge.consumed_at.is_(None))
        .order_by(OtpChallenge.id.desc())
        .limit(1)
    ).first()

    if challenge is None:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "no active code for this number")

    expires = challenge.expires_at
    if expires.tzinfo is None:
        expires = expires.replace(tzinfo=timezone.utc)
    if expires < now:
        challenge.consumed_at = now
        db.commit()
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "code expired")

    if challenge.attempts >= settings.otp_max_attempts:
        challenge.consumed_at = now
        db.commit()
        raise HTTPException(status.HTTP_429_TOO_MANY_REQUESTS, "too many attempts, request a new code")

    if not security.verify_otp(phone, payload.code, challenge.code_hash):
        challenge.attempts += 1
        db.commit()
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "incorrect code")

    challenge.consumed_at = now

    user = db.scalars(select(User).where(User.phone == phone)).first()
    if user is None:
        user = User(
            phone=phone,
            display_name=payload.display_name,
            locale=normalize_locale(payload.locale),
            mock_credits=0,
        )
        db.add(user)
        db.flush()
        # Everyone gets a free paper so the core loop can be experienced
        # before the paywall.
        credits.adjust(db, user, settings.free_mock_credits, reason="signup_grant")
    else:
        if payload.display_name:
            user.display_name = payload.display_name
        if payload.locale:
            user.locale = normalize_locale(payload.locale)

    user.last_login_at = now
    db.commit()
    db.refresh(user)

    return schemas.TokenOut(
        access_token=security.create_access_token(user.id),
        user=schemas.UserOut.model_validate(user),
    )


@router.get("/me", response_model=schemas.UserOut)
def me(user: User = Depends(security.get_current_user)):
    return schemas.UserOut.model_validate(user)


@router.patch("/me", response_model=schemas.UserOut)
def update_me(
    payload: schemas.UserUpdate,
    user: User = Depends(security.get_current_user),
    db: Session = Depends(get_db),
):
    if payload.display_name is not None:
        user.display_name = payload.display_name
    if payload.locale is not None:
        user.locale = normalize_locale(payload.locale)
    if payload.grade is not None:
        user.grade = payload.grade
    if payload.region is not None:
        user.region = payload.region
    db.commit()
    db.refresh(user)
    return schemas.UserOut.model_validate(user)
