"""Click Shop API (the two-step Prepare / Complete flow).

Click posts form-encoded callbacks signed with an MD5 digest over a fixed
field order. Unlike Payme it is a two-phase commit: Prepare reserves, Complete
delivers. Credits are granted only in Complete.
"""

from __future__ import annotations

import hashlib
import hmac
from datetime import datetime, timezone
from urllib.parse import urlencode

from sqlalchemy import select
from sqlalchemy.orm import Session

from .. import credits
from ..config import get_settings
from ..models import Order, OrderState, ProviderTransaction, User

settings = get_settings()

ACTION_PREPARE = 0
ACTION_COMPLETE = 1

# Click error codes.
ERR_OK = 0
ERR_SIGN_CHECK_FAILED = -1
ERR_INCORRECT_AMOUNT = -2
ERR_ACTION_NOT_FOUND = -3
ERR_ALREADY_PAID = -4
ERR_USER_NOT_FOUND = -5
ERR_TRANSACTION_NOT_FOUND = -6
ERR_TRANSACTION_CANCELLED = -9


def _expected_sign(
    click_trans_id: str,
    service_id: str,
    merchant_trans_id: str,
    merchant_prepare_id: str | None,
    amount: str,
    action: str,
    sign_time: str,
) -> str:
    """MD5 over Click's fixed concatenation.

    merchant_prepare_id is present for Complete and absent for Prepare — the
    field order is part of the contract, not something we choose.
    """
    parts = [click_trans_id, service_id, settings.click_secret_key, merchant_trans_id]
    if merchant_prepare_id is not None:
        parts.append(merchant_prepare_id)
    parts += [amount, action, sign_time]
    # MD5 is Click's requirement, not a security choice of ours; the secret in
    # the middle is what makes the digest unforgeable.
    return hashlib.md5("".join(parts).encode()).hexdigest()  # noqa: S324


def _error(code: int, note: str, **extra) -> dict:
    return {"error": code, "error_note": note, **extra}


def _verify(form: dict, action: int) -> dict | None:
    """Return an error payload if the signature does not check out, else None."""
    click_trans_id = str(form.get("click_trans_id", ""))
    service_id = str(form.get("service_id", ""))
    merchant_trans_id = str(form.get("merchant_trans_id", ""))
    amount = str(form.get("amount", ""))
    sign_time = str(form.get("sign_time", ""))
    sign_string = str(form.get("sign_string", ""))
    merchant_prepare_id = (
        str(form.get("merchant_prepare_id", "")) if action == ACTION_COMPLETE else None
    )

    expected = _expected_sign(
        click_trans_id, service_id, merchant_trans_id, merchant_prepare_id, amount, str(action), sign_time
    )
    if not hmac.compare_digest(expected, sign_string.lower()):
        return _error(ERR_SIGN_CHECK_FAILED, "signature check failed")
    return None


def handle(db: Session, form: dict) -> dict:
    # Fail closed when Click is not configured. Without this the signature
    # below would be an MD5 over an empty secret — every input to which is
    # attacker-supplied — so anyone could forge a valid callback and credit
    # themselves. Payme's check_auth does the equivalent.
    if not settings.click_secret_key:
        return _error(ERR_SIGN_CHECK_FAILED, "signature check failed")

    try:
        action = int(form.get("action"))
    except (TypeError, ValueError):
        return _error(ERR_ACTION_NOT_FOUND, "action not found")

    if action not in (ACTION_PREPARE, ACTION_COMPLETE):
        return _error(ERR_ACTION_NOT_FOUND, "action not found")

    sign_error = _verify(form, action)
    if sign_error is not None:
        return sign_error

    try:
        order_id = int(form.get("merchant_trans_id"))
    except (TypeError, ValueError):
        return _error(ERR_USER_NOT_FOUND, "order not found")

    order = db.get(Order, order_id)
    # An order must be settled by the rail it was created for. Without this a
    # Click callback could settle a Payme (or dev `mock`) order, defeating
    # per-provider reconciliation. Reuse the not-found error so the response
    # leaks nothing about which orders exist.
    if order is None or order.provider != "click":
        return _error(ERR_USER_NOT_FOUND, "order not found")

    try:
        # Click sends the amount as a decimal string of soʻm.
        amount = float(form.get("amount"))
    except (TypeError, ValueError):
        return _error(ERR_INCORRECT_AMOUNT, "incorrect parameter amount")
    if abs(amount - order.amount_uzs) > 0.01:
        return _error(ERR_INCORRECT_AMOUNT, "incorrect parameter amount")

    click_trans_id = str(form.get("click_trans_id"))

    if action == ACTION_PREPARE:
        return _prepare(db, order, click_trans_id)
    return _complete(db, order, click_trans_id, form)


def _prepare(db: Session, order: Order, click_trans_id: str) -> dict:
    if order.state == OrderState.PAID.value:
        return _error(ERR_ALREADY_PAID, "already paid")
    if order.state == OrderState.CANCELLED.value:
        return _error(ERR_TRANSACTION_CANCELLED, "transaction cancelled")

    txn = db.scalars(
        select(ProviderTransaction).where(
            ProviderTransaction.provider == "click",
            ProviderTransaction.provider_txn_id == click_trans_id,
        )
    ).first()
    if txn is None:
        txn = ProviderTransaction(
            order_id=order.id,
            provider="click",
            provider_txn_id=click_trans_id,
            state=ACTION_PREPARE,
            amount_uzs=order.amount_uzs,
            create_time_ms=int(datetime.now(timezone.utc).timestamp() * 1000),
        )
        db.add(txn)
        db.commit()
        db.refresh(txn)

    return {
        "error": ERR_OK,
        "error_note": "Success",
        "click_trans_id": click_trans_id,
        "merchant_trans_id": str(order.id),
        # Our own handle for this reservation; Click echoes it back on Complete.
        "merchant_prepare_id": txn.id,
    }


def _complete(db: Session, order: Order, click_trans_id: str, form: dict) -> dict:
    txn = db.scalars(
        select(ProviderTransaction).where(
            ProviderTransaction.provider == "click",
            ProviderTransaction.provider_txn_id == click_trans_id,
        )
    ).first()
    if txn is None:
        return _error(ERR_TRANSACTION_NOT_FOUND, "transaction not found")

    try:
        prepare_id = int(form.get("merchant_prepare_id"))
    except (TypeError, ValueError):
        return _error(ERR_TRANSACTION_NOT_FOUND, "transaction not found")
    if prepare_id != txn.id:
        return _error(ERR_TRANSACTION_NOT_FOUND, "transaction not found")

    # A non-zero error from Click means the payer's side failed; release the
    # reservation rather than delivering.
    try:
        upstream_error = int(form.get("error", 0))
    except (TypeError, ValueError):
        upstream_error = 0
    if upstream_error < 0:
        order.state = OrderState.CANCELLED.value
        order.cancelled_at = datetime.now(timezone.utc)
        txn.state = ERR_TRANSACTION_CANCELLED
        txn.cancel_time_ms = int(datetime.now(timezone.utc).timestamp() * 1000)
        db.commit()
        return _error(ERR_TRANSACTION_CANCELLED, "transaction cancelled")

    if order.state == OrderState.PAID.value:
        # Click retries Complete; deliver the credits exactly once.
        return {
            "error": ERR_OK,
            "error_note": "Success",
            "click_trans_id": click_trans_id,
            "merchant_trans_id": str(order.id),
            "merchant_confirm_id": txn.id,
        }
    if order.state == OrderState.CANCELLED.value:
        return _error(ERR_TRANSACTION_CANCELLED, "transaction cancelled")

    user = db.get(User, order.user_id)
    order.state = OrderState.PAID.value
    order.paid_at = datetime.now(timezone.utc)
    txn.state = ACTION_COMPLETE
    txn.perform_time_ms = int(datetime.now(timezone.utc).timestamp() * 1000)
    credits.adjust(
        db, user, order.pack.mock_credits, reason="pack_purchase", ref_type="order", ref_id=order.id
    )
    db.commit()

    return {
        "error": ERR_OK,
        "error_note": "Success",
        "click_trans_id": click_trans_id,
        "merchant_trans_id": str(order.id),
        "merchant_confirm_id": txn.id,
    }


def checkout_url(order: Order) -> str:
    query = urlencode(
        {
            "service_id": settings.click_service_id,
            "merchant_id": settings.click_merchant_id,
            "amount": order.amount_uzs,
            "transaction_param": order.id,
        }
    )
    return f"{settings.click_checkout_url}?{query}"
