"""Payme (Paycom) Merchant API.

Payme does not redirect back with a result; it drives a JSON-RPC state machine
against our endpoint and we credit the user only on PerformTransaction. The
error codes below are Payme's, not ours — the merchant cabinet's test suite
checks for these exact values.

Amounts on the wire are in tiyin (1 soʻm = 100 tiyin).
"""

from __future__ import annotations

import base64
import binascii
from datetime import datetime, timezone
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from .. import credits
from ..config import get_settings
from ..models import Order, OrderState, ProviderTransaction, User

settings = get_settings()

TIYIN_PER_SUM = 100

# Payme transaction states.
STATE_CREATED = 1
STATE_PERFORMED = 2
STATE_CANCELLED_BEFORE_PERFORM = -1
STATE_CANCELLED_AFTER_PERFORM = -2

# Payme error codes, per developer.help.paycom.uz/metody-merchant-api/oshibki-errors/
#
# The per-method allow-list from that page is narrower than it looks, and the
# merchant cabinet's acceptance suite checks it:
#   CheckPerformTransaction  -31001, -31050..-31099
#   CreateTransaction        -31001, -31008, -31050..-31099
#   PerformTransaction       -31003, -31008, -31050..-31099
#   CancelTransaction        -31003, -31007
#   CheckTransaction         -31003
ERR_NOT_POST = -32300  # request method is not POST
ERR_PARSE = -32700  # JSON could not be parsed
ERR_INVALID_PARAMS = -32600  # missing field or wrong type in the RPC envelope
ERR_METHOD_NOT_FOUND = -32601
ERR_INTERNAL = -32400  # database/filesystem failure on our side
ERR_AUTH = -32504
ERR_WRONG_AMOUNT = -31001
ERR_TXN_NOT_FOUND = -31003
ERR_CANNOT_CANCEL = -31007  # goods/services already delivered
ERR_CANNOT_PERFORM = -31008  # transaction state forbids the operation
# -31050..-31099 is the "bad customer input" range; the `data` field must name
# the offending subfield of `account`.
ERR_ORDER_NOT_FOUND = -31050
ERR_ORDER_NOT_PAYABLE = -31051

# How long a created-but-unperformed transaction stays valid, per Payme's spec.
TXN_TIMEOUT_MS = 12 * 60 * 60 * 1000


class PaymeError(Exception):
    def __init__(self, code: int, message: str, data: str | None = None):
        self.code = code
        self.message = message
        self.data = data
        super().__init__(message)

    def as_response(self, request_id: Any) -> dict:
        error: dict[str, Any] = {
            "code": self.code,
            # Payme renders whichever locale the payer's app is set to.
            "message": {"uz": self.message, "ru": self.message, "en": self.message},
        }
        if self.data:
            error["data"] = self.data
        return {"jsonrpc": "2.0", "id": request_id, "error": error}


def _now_ms() -> int:
    return int(datetime.now(timezone.utc).timestamp() * 1000)


def check_auth(authorization: str | None) -> None:
    """Basic auth with the literal login "Paycom" and the merchant key."""
    if not settings.payme_key:
        raise PaymeError(ERR_AUTH, "payme is not configured on this server")
    if not authorization or not authorization.lower().startswith("basic "):
        raise PaymeError(ERR_AUTH, "authorization required")
    try:
        decoded = base64.b64decode(authorization.split(" ", 1)[1]).decode()
    except (binascii.Error, UnicodeDecodeError, IndexError) as exc:
        raise PaymeError(ERR_AUTH, "malformed authorization header") from exc
    login, _, password = decoded.partition(":")
    if login != "Paycom" or password != settings.payme_key:
        raise PaymeError(ERR_AUTH, "invalid merchant credentials")


def _resolve_order(db: Session, params: dict) -> Order:
    account = params.get("account") or {}
    raw_id = account.get("order_id")
    if raw_id is None:
        raise PaymeError(ERR_ORDER_NOT_FOUND, "order_id is required", data="order_id")
    try:
        order_id = int(raw_id)
    except (TypeError, ValueError) as exc:
        raise PaymeError(ERR_ORDER_NOT_FOUND, "order_id must be numeric", data="order_id") from exc

    order = db.get(Order, order_id)
    # An order must be settled by the rail it was created for; see the matching
    # check in click.handle. Same error either way so the response does not
    # reveal which orders exist.
    if order is None or order.provider != "payme":
        raise PaymeError(ERR_ORDER_NOT_FOUND, "order not found", data="order_id")
    return order


def _check_amount(order: Order, params: dict) -> None:
    amount = params.get("amount")
    if not isinstance(amount, int) or amount != order.amount_uzs * TIYIN_PER_SUM:
        raise PaymeError(ERR_WRONG_AMOUNT, "incorrect amount")


def _find_txn(db: Session, txn_id: str) -> ProviderTransaction:
    txn = db.scalars(
        select(ProviderTransaction).where(
            ProviderTransaction.provider == "payme",
            ProviderTransaction.provider_txn_id == txn_id,
        )
    ).first()
    if txn is None:
        raise PaymeError(ERR_TXN_NOT_FOUND, "transaction not found")
    return txn


# --------------------------------------------------------------------------
# Methods
# --------------------------------------------------------------------------


def check_perform_transaction(db: Session, params: dict) -> dict:
    order = _resolve_order(db, params)
    _check_amount(order, params)
    if order.state != OrderState.PENDING.value:
        # Not -31008: the spec's method table restricts CheckPerformTransaction
        # to -31001 and the -31050..-31099 account range, and `data` has to name
        # the offending account subfield.
        raise PaymeError(
            ERR_ORDER_NOT_PAYABLE, f"order is already {order.state}", data="order_id"
        )
    return {"allow": True}


def create_transaction(db: Session, params: dict) -> dict:
    txn_id = params.get("id")
    if not txn_id:
        raise PaymeError(ERR_INVALID_PARAMS, "id is required")

    existing = db.scalars(
        select(ProviderTransaction).where(
            ProviderTransaction.provider == "payme",
            ProviderTransaction.provider_txn_id == txn_id,
        )
    ).first()
    if existing is not None:
        # Payme retries CreateTransaction; the call must be idempotent.
        if existing.state != STATE_CREATED:
            raise PaymeError(ERR_CANNOT_PERFORM, "transaction is no longer creatable")
        if _now_ms() - existing.create_time_ms > TXN_TIMEOUT_MS:
            existing.state = STATE_CANCELLED_BEFORE_PERFORM
            existing.cancel_time_ms = _now_ms()
            existing.reason = 4  # timed out
            db.commit()
            raise PaymeError(ERR_CANNOT_PERFORM, "transaction timed out")
        return {
            "create_time": existing.create_time_ms,
            "transaction": str(existing.id),
            "state": existing.state,
        }

    order = _resolve_order(db, params)
    _check_amount(order, params)
    if order.state != OrderState.PENDING.value:
        raise PaymeError(ERR_CANNOT_PERFORM, f"order is already {order.state}")

    # One live transaction per order, otherwise a double-tap in the Payme app
    # could pay for the same pack twice.
    other = db.scalars(
        select(ProviderTransaction).where(
            ProviderTransaction.order_id == order.id,
            ProviderTransaction.state.in_([STATE_CREATED, STATE_PERFORMED]),
        )
    ).first()
    if other is not None:
        raise PaymeError(ERR_CANNOT_PERFORM, "another transaction is already open for this order")

    created_ms = params.get("time") or _now_ms()
    txn = ProviderTransaction(
        order_id=order.id,
        provider="payme",
        provider_txn_id=str(txn_id),
        state=STATE_CREATED,
        amount_uzs=order.amount_uzs,
        create_time_ms=created_ms,
    )
    db.add(txn)
    db.commit()
    db.refresh(txn)
    return {"create_time": txn.create_time_ms, "transaction": str(txn.id), "state": txn.state}


def perform_transaction(db: Session, params: dict) -> dict:
    txn = _find_txn(db, str(params.get("id")))

    if txn.state == STATE_PERFORMED:
        return {
            "transaction": str(txn.id),
            "perform_time": txn.perform_time_ms,
            "state": txn.state,
        }
    if txn.state != STATE_CREATED:
        raise PaymeError(ERR_CANNOT_PERFORM, "transaction is cancelled")
    if _now_ms() - txn.create_time_ms > TXN_TIMEOUT_MS:
        txn.state = STATE_CANCELLED_BEFORE_PERFORM
        txn.cancel_time_ms = _now_ms()
        txn.reason = 4
        db.commit()
        raise PaymeError(ERR_CANNOT_PERFORM, "transaction timed out")

    order = db.get(Order, txn.order_id)
    user = db.get(User, order.user_id)

    txn.state = STATE_PERFORMED
    txn.perform_time_ms = _now_ms()
    order.state = OrderState.PAID.value
    order.paid_at = datetime.now(timezone.utc)

    # This is the only place a purchase turns into credits.
    credits.adjust(
        db,
        user,
        order.pack.mock_credits,
        reason="pack_purchase",
        ref_type="order",
        ref_id=order.id,
    )
    db.commit()

    return {"transaction": str(txn.id), "perform_time": txn.perform_time_ms, "state": txn.state}


def cancel_transaction(db: Session, params: dict) -> dict:
    txn = _find_txn(db, str(params.get("id")))
    reason = params.get("reason")

    if txn.state in (STATE_CANCELLED_BEFORE_PERFORM, STATE_CANCELLED_AFTER_PERFORM):
        return {
            "transaction": str(txn.id),
            "cancel_time": txn.cancel_time_ms,
            "state": txn.state,
        }

    order = db.get(Order, txn.order_id)

    if txn.state == STATE_CREATED:
        txn.state = STATE_CANCELLED_BEFORE_PERFORM
    else:
        # Refund after delivery. Credits already spent are not clawed back
        # below zero; the balance simply floors at what is left.
        user = db.get(User, order.user_id)
        take_back = min(order.pack.mock_credits, user.mock_credits)
        if take_back:
            credits.adjust(
                db, user, -take_back, reason="pack_refund", ref_type="order", ref_id=order.id
            )
        txn.state = STATE_CANCELLED_AFTER_PERFORM

    txn.cancel_time_ms = _now_ms()
    txn.reason = reason
    order.state = OrderState.CANCELLED.value
    order.cancelled_at = datetime.now(timezone.utc)
    db.commit()

    return {"transaction": str(txn.id), "cancel_time": txn.cancel_time_ms, "state": txn.state}


def check_transaction(db: Session, params: dict) -> dict:
    txn = _find_txn(db, str(params.get("id")))
    return {
        "create_time": txn.create_time_ms,
        "perform_time": txn.perform_time_ms,
        "cancel_time": txn.cancel_time_ms,
        "transaction": str(txn.id),
        "state": txn.state,
        "reason": txn.reason,
    }


def get_statement(db: Session, params: dict) -> dict:
    start = params.get("from", 0)
    end = params.get("to", _now_ms())
    rows = db.scalars(
        select(ProviderTransaction)
        .where(
            ProviderTransaction.provider == "payme",
            ProviderTransaction.create_time_ms >= start,
            ProviderTransaction.create_time_ms <= end,
        )
        .order_by(ProviderTransaction.create_time_ms)
    ).all()
    return {
        "transactions": [
            {
                "id": t.provider_txn_id,
                "time": t.create_time_ms,
                "amount": t.amount_uzs * TIYIN_PER_SUM,
                "account": {"order_id": str(t.order_id)},
                "create_time": t.create_time_ms,
                "perform_time": t.perform_time_ms,
                "cancel_time": t.cancel_time_ms,
                "transaction": str(t.id),
                "state": t.state,
                "reason": t.reason,
            }
            for t in rows
        ]
    }


_METHODS = {
    "CheckPerformTransaction": check_perform_transaction,
    "CreateTransaction": create_transaction,
    "PerformTransaction": perform_transaction,
    "CancelTransaction": cancel_transaction,
    "CheckTransaction": check_transaction,
    "GetStatement": get_statement,
}


def dispatch(db: Session, body: dict) -> dict:
    request_id = body.get("id")
    method = body.get("method")
    params = body.get("params") or {}

    handler = _METHODS.get(method)
    if handler is None:
        return PaymeError(ERR_METHOD_NOT_FOUND, f"unknown method {method!r}").as_response(request_id)

    try:
        return {"jsonrpc": "2.0", "id": request_id, "result": handler(db, params)}
    except PaymeError as exc:
        db.rollback()
        return exc.as_response(request_id)


def checkout_url(order: Order) -> str:
    """Build the hosted-checkout link the client opens.

    Payme takes a base64 payload of `m=<merchant>;ac.order_id=<id>;a=<tiyin>`.
    """
    payload = f"m={settings.payme_merchant_id};ac.order_id={order.id};a={order.amount_uzs * TIYIN_PER_SUM}"
    encoded = base64.b64encode(payload.encode()).decode()
    return f"{settings.payme_checkout_url}/{encoded}"
