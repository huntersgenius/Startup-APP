from __future__ import annotations

from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Header, Request, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from .. import credits, schemas, security
from ..config import get_settings
from ..db import get_db
from ..i18n import pick
from ..models import Order, OrderState, Pack, User
from ..payments import click as click_provider
from ..payments import payme as payme_provider
from .catalog import locale_from_header

router = APIRouter(tags=["billing"])
settings = get_settings()


@router.get("/packs", response_model=list[schemas.PackOut])
def list_packs(db: Session = Depends(get_db), locale: str = Depends(locale_from_header)):
    packs = db.scalars(
        select(Pack).where(Pack.is_active.is_(True)).order_by(Pack.sort_order, Pack.id)
    ).all()
    return [
        schemas.PackOut(
            id=p.id,
            code=p.code,
            title=pick(locale, p.title_uz, p.title_ru),
            mock_credits=p.mock_credits,
            price_uzs=p.price_uzs,
            price_per_mock_uzs=round(p.price_uzs / p.mock_credits),
        )
        for p in packs
    ]


@router.post("/checkout", response_model=schemas.CheckoutOut, status_code=status.HTTP_201_CREATED)
def create_checkout(
    payload: schemas.CheckoutIn,
    db: Session = Depends(get_db),
    user: User = Depends(security.get_current_user),
):
    """Create a pending order and return where to pay for it.

    Nothing is credited here. Credits arrive only when the provider confirms
    settlement on its callback.
    """
    pack = db.get(Pack, payload.pack_id)
    if pack is None or not pack.is_active:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "pack not found")

    if payload.provider == "payme" and not settings.payme_merchant_id:
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, "payme is not configured")
    if payload.provider == "click" and not settings.click_service_id:
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, "click is not configured")
    if payload.provider == "mock" and not settings.is_development:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "mock provider is disabled in production")

    order = Order(
        user_id=user.id,
        pack_id=pack.id,
        amount_uzs=pack.price_uzs,
        provider=payload.provider,
        state=OrderState.PENDING.value,
    )
    db.add(order)
    db.commit()
    db.refresh(order)

    if payload.provider == "payme":
        url = payme_provider.checkout_url(order)
    elif payload.provider == "click":
        url = click_provider.checkout_url(order)
    else:
        url = None

    return schemas.CheckoutOut(
        order_id=order.id,
        provider=order.provider,
        amount_uzs=order.amount_uzs,
        checkout_url=url,
        state=order.state,
    )


@router.post("/checkout/{order_id}/settle-mock", response_model=schemas.UserOut)
def settle_mock_order(
    order_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(security.get_current_user),
):
    """Settle a `mock` order without a real payment provider.

    Exists so the full purchase loop is exercisable in development and in
    tests. Refuses to run in production and refuses non-mock orders.
    """
    if not settings.is_development:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "not available outside development")

    order = db.get(Order, order_id)
    if order is None or order.user_id != user.id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "order not found")
    if order.provider != "mock":
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "only mock orders can be settled this way")
    if order.state == OrderState.PAID.value:
        db.refresh(user)
        return schemas.UserOut.model_validate(user)
    if order.state != OrderState.PENDING.value:
        raise HTTPException(status.HTTP_409_CONFLICT, f"order is {order.state}")

    order.state = OrderState.PAID.value
    order.paid_at = datetime.now(timezone.utc)
    credits.adjust(
        db, user, order.pack.mock_credits, reason="pack_purchase", ref_type="order", ref_id=order.id
    )
    db.commit()
    db.refresh(user)
    return schemas.UserOut.model_validate(user)


@router.post("/payments/payme")
async def payme_callback(
    request: Request,
    db: Session = Depends(get_db),
    authorization: str | None = Header(default=None),
):
    """Payme Merchant API endpoint (JSON-RPC 2.0).

    Always answers 200 with a JSON-RPC envelope; Payme reads the `error`
    object, not the HTTP status.
    """
    try:
        payme_provider.check_auth(authorization)
    except payme_provider.PaymeError as exc:
        body = await _safe_json(request)
        return exc.as_response(body.get("id") if isinstance(body, dict) else None)

    body = await _safe_json(request)
    if not isinstance(body, dict):
        # -32700, not -32300: the spec reserves -32300 for "request method is
        # not POST" and uses -32700 for a body that will not parse.
        return payme_provider.PaymeError(
            payme_provider.ERR_PARSE, "malformed JSON-RPC body"
        ).as_response(None)

    return payme_provider.dispatch(db, body)


@router.post("/payments/click")
async def click_callback(request: Request, db: Session = Depends(get_db)):
    """Click Shop API endpoint. Handles both Prepare (action=0) and Complete (action=1)."""
    form = dict(await request.form())
    return click_provider.handle(db, form)


async def _safe_json(request: Request):
    try:
        return await request.json()
    except Exception:  # noqa: BLE001 - any parse failure is the same to us
        return None


@router.get("/orders", response_model=list[dict])
def list_orders(db: Session = Depends(get_db), user: User = Depends(security.get_current_user)):
    orders = db.scalars(
        select(Order).where(Order.user_id == user.id).order_by(Order.id.desc()).limit(50)
    ).all()
    return [
        {
            "id": o.id,
            "pack": o.pack.code,
            "amount_uzs": o.amount_uzs,
            "provider": o.provider,
            "state": o.state,
            "created_at": o.created_at,
            "paid_at": o.paid_at,
        }
        for o in orders
    ]
