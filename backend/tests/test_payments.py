"""Payme and Click callback tests.

Both providers are money paths driven entirely by someone else's retries, so
the properties that matter are: an unauthenticated caller cannot move money,
and a repeated callback cannot deliver twice.
"""

from __future__ import annotations

import base64
import hashlib
import time

from app.payments import payme


def _now_ms() -> int:
    """Payme measures its 12-hour transaction timeout from the `time` it sends,
    so tests must use a realistic clock or Create/Perform is correctly refused."""
    return int(time.time() * 1000)


def _basic(key: str = "test-payme-key") -> dict:
    token = base64.b64encode(f"Paycom:{key}".encode()).decode()
    return {"Authorization": f"Basic {token}"}


def _rpc(client, method: str, params: dict, headers: dict | None = None):
    return client.post(
        "/payments/payme",
        json={"jsonrpc": "2.0", "id": 1, "method": method, "params": params},
        headers=_basic() if headers is None else headers,
    ).json()


def _order(client, headers, provider: str = "payme", pack_id: int = 2) -> dict:
    return client.post(
        "/checkout", json={"pack_id": pack_id, "provider": provider}, headers=headers
    ).json()


def _credits(client, headers) -> int:
    return client.get("/auth/me", headers=headers).json()["mock_credits"]


# --------------------------------------------------------------------------
# Payme
# --------------------------------------------------------------------------


def test_payme_rejects_missing_or_wrong_credentials(client, auth):
    headers, _ = auth()
    order = _order(client, headers)
    params = {"account": {"order_id": order["order_id"]}, "amount": order["amount_uzs"] * 100}

    no_auth = client.post(
        "/payments/payme",
        json={"jsonrpc": "2.0", "id": 1, "method": "CheckPerformTransaction", "params": params},
    ).json()
    assert no_auth["error"]["code"] == payme.ERR_AUTH

    bad = _rpc(client, "CheckPerformTransaction", params, headers=_basic("wrong-key"))
    assert bad["error"]["code"] == payme.ERR_AUTH


def test_payme_unknown_method_is_reported(client):
    body = _rpc(client, "NoSuchMethod", {})
    assert body["error"]["code"] == payme.ERR_METHOD_NOT_FOUND


def test_payme_rejects_a_wrong_amount(client, auth):
    headers, _ = auth()
    order = _order(client, headers)
    body = _rpc(
        client,
        "CheckPerformTransaction",
        {"account": {"order_id": order["order_id"]}, "amount": 1},
    )
    assert body["error"]["code"] == payme.ERR_WRONG_AMOUNT


def test_payme_rejects_an_unknown_order(client):
    body = _rpc(client, "CheckPerformTransaction", {"account": {"order_id": 999999}, "amount": 100})
    assert body["error"]["code"] == payme.ERR_ORDER_NOT_FOUND


def test_payme_full_lifecycle_credits_exactly_once(client, auth):
    headers, _ = auth()
    order = _order(client, headers)
    amount = order["amount_uzs"] * 100
    account = {"order_id": order["order_id"]}
    before = _credits(client, headers)

    assert _rpc(client, "CheckPerformTransaction", {"account": account, "amount": amount})["result"] == {
        "allow": True
    }

    created = _rpc(
        client, "CreateTransaction", {"id": "txn-lifecycle", "time": _now_ms(), "account": account, "amount": amount}
    )["result"]
    assert created["state"] == payme.STATE_CREATED
    assert _credits(client, headers) == before, "creating must not credit anything"

    performed = _rpc(client, "PerformTransaction", {"id": "txn-lifecycle"})["result"]
    assert performed["state"] == payme.STATE_PERFORMED

    packs = {p["id"]: p for p in client.get("/packs").json()}
    granted = packs[2]["mock_credits"]
    assert _credits(client, headers) == before + granted

    # Payme retries Perform; the grant must not repeat.
    again = _rpc(client, "PerformTransaction", {"id": "txn-lifecycle"})["result"]
    assert again["state"] == payme.STATE_PERFORMED
    assert _credits(client, headers) == before + granted


def test_payme_create_transaction_is_idempotent(client, auth):
    headers, _ = auth()
    order = _order(client, headers)
    params = {
        "id": "txn-idem",
        "time": _now_ms(),
        "account": {"order_id": order["order_id"]},
        "amount": order["amount_uzs"] * 100,
    }
    first = _rpc(client, "CreateTransaction", params)["result"]
    second = _rpc(client, "CreateTransaction", params)["result"]
    assert first["transaction"] == second["transaction"]
    assert first["create_time"] == second["create_time"]


def test_payme_refuses_a_second_transaction_on_the_same_order(client, auth):
    headers, _ = auth()
    order = _order(client, headers)
    account = {"order_id": order["order_id"]}
    amount = order["amount_uzs"] * 100

    _rpc(client, "CreateTransaction", {"id": "txn-first", "time": _now_ms(), "account": account, "amount": amount})
    clash = _rpc(
        client, "CreateTransaction", {"id": "txn-second", "time": _now_ms(), "account": account, "amount": amount}
    )
    assert clash["error"]["code"] == payme.ERR_CANNOT_PERFORM


def test_payme_cancel_after_perform_reverses_the_credits(client, auth):
    headers, _ = auth()
    order = _order(client, headers)
    account = {"order_id": order["order_id"]}
    amount = order["amount_uzs"] * 100
    before = _credits(client, headers)

    _rpc(client, "CreateTransaction", {"id": "txn-refund", "time": _now_ms(), "account": account, "amount": amount})
    _rpc(client, "PerformTransaction", {"id": "txn-refund"})
    assert _credits(client, headers) > before

    cancelled = _rpc(client, "CancelTransaction", {"id": "txn-refund", "reason": 5})["result"]
    assert cancelled["state"] == payme.STATE_CANCELLED_AFTER_PERFORM
    assert _credits(client, headers) == before


def test_payme_refund_never_drives_the_balance_negative(client, auth, db):
    """A student who already sat the paper cannot be pushed below zero."""
    headers, _ = auth()
    order = _order(client, headers, pack_id=1)
    account = {"order_id": order["order_id"]}
    amount = order["amount_uzs"] * 100

    _rpc(client, "CreateTransaction", {"id": "txn-spend", "time": _now_ms(), "account": account, "amount": amount})
    _rpc(client, "PerformTransaction", {"id": "txn-spend"})

    # Burn every credit the user has.
    exams = client.get("/exams").json()
    exam_id = next(e["id"] for e in exams if e["code"] == "dtm_majburiy")
    while _credits(client, headers) > 0:
        started = client.post("/attempts", json={"template_id": exam_id}, headers=headers)
        assert started.status_code == 201, started.text
        submitted = client.post(
            f"/attempts/{started.json()['id']}/submit",
            json={"submission_key": f"burn-{started.json()['id']:08d}", "answers": []},
            headers=headers,
        )
        assert submitted.status_code == 200, submitted.text
    assert _credits(client, headers) == 0

    _rpc(client, "CancelTransaction", {"id": "txn-spend", "reason": 5})
    assert _credits(client, headers) == 0


def test_payme_check_transaction_reports_state(client, auth):
    headers, _ = auth()
    order = _order(client, headers)
    account = {"order_id": order["order_id"]}
    amount = order["amount_uzs"] * 100
    _rpc(client, "CreateTransaction", {"id": "txn-check", "time": 42, "account": account, "amount": amount})

    body = _rpc(client, "CheckTransaction", {"id": "txn-check"})["result"]
    assert body["state"] == payme.STATE_CREATED
    assert body["create_time"] == 42

    missing = _rpc(client, "CheckTransaction", {"id": "does-not-exist"})
    assert missing["error"]["code"] == payme.ERR_TXN_NOT_FOUND


def test_payme_checkout_url_encodes_merchant_order_and_amount(client, auth):
    headers, _ = auth()
    order = _order(client, headers)
    url = order["checkout_url"]
    encoded = url.rsplit("/", 1)[-1]
    decoded = base64.b64decode(encoded).decode()
    assert f"ac.order_id={order['order_id']}" in decoded
    assert f"a={order['amount_uzs'] * 100}" in decoded
    assert "m=test-merchant" in decoded


# --------------------------------------------------------------------------
# Click
# --------------------------------------------------------------------------

CLICK_SECRET = "test-click-secret"


def _click_sign(*parts: str) -> str:
    return hashlib.md5("".join(parts).encode()).hexdigest()  # noqa: S324


def _click_prepare_form(order_id: int, amount: int, trans_id: str = "click-1") -> dict:
    sign_time = "2026-08-20 12:00:00"
    return {
        "click_trans_id": trans_id,
        "service_id": "12345",
        "click_paydoc_id": "999",
        "merchant_trans_id": str(order_id),
        "amount": str(amount),
        "action": "0",
        "error": "0",
        "error_note": "",
        "sign_time": sign_time,
        "sign_string": _click_sign(
            trans_id, "12345", CLICK_SECRET, str(order_id), str(amount), "0", sign_time
        ),
    }


def _click_complete_form(order_id: int, amount: int, prepare_id: int, trans_id: str = "click-1") -> dict:
    sign_time = "2026-08-20 12:01:00"
    return {
        "click_trans_id": trans_id,
        "service_id": "12345",
        "click_paydoc_id": "999",
        "merchant_trans_id": str(order_id),
        "merchant_prepare_id": str(prepare_id),
        "amount": str(amount),
        "action": "1",
        "error": "0",
        "error_note": "",
        "sign_time": sign_time,
        "sign_string": _click_sign(
            trans_id, "12345", CLICK_SECRET, str(order_id), str(prepare_id), str(amount), "1", sign_time
        ),
    }


def test_click_rejects_a_bad_signature(client, auth):
    headers, _ = auth()
    order = _order(client, headers, provider="click")
    form = _click_prepare_form(order["order_id"], order["amount_uzs"])
    form["sign_string"] = "0" * 32

    body = client.post("/payments/click", data=form).json()
    assert body["error"] == -1


def test_click_rejects_a_wrong_amount(client, auth):
    headers, _ = auth()
    order = _order(client, headers, provider="click")
    # Sign the tampered amount properly: the signature passes, the amount check must not.
    form = _click_prepare_form(order["order_id"], 1, trans_id="click-amount")
    body = client.post("/payments/click", data=form).json()
    assert body["error"] == -2


def test_click_prepare_then_complete_credits_once(client, auth):
    headers, _ = auth()
    order = _order(client, headers, provider="click")
    amount = order["amount_uzs"]
    before = _credits(client, headers)

    prepared = client.post(
        "/payments/click", data=_click_prepare_form(order["order_id"], amount, "click-ok")
    ).json()
    assert prepared["error"] == 0
    assert _credits(client, headers) == before, "prepare must not credit"

    prepare_id = prepared["merchant_prepare_id"]
    completed = client.post(
        "/payments/click", data=_click_complete_form(order["order_id"], amount, prepare_id, "click-ok")
    ).json()
    assert completed["error"] == 0

    packs = {p["id"]: p for p in client.get("/packs").json()}
    granted = packs[2]["mock_credits"]
    assert _credits(client, headers) == before + granted

    # Click retries Complete.
    retry = client.post(
        "/payments/click", data=_click_complete_form(order["order_id"], amount, prepare_id, "click-ok")
    ).json()
    assert retry["error"] == 0
    assert _credits(client, headers) == before + granted


def test_click_complete_with_a_mismatched_prepare_id_is_rejected(client, auth):
    headers, _ = auth()
    order = _order(client, headers, provider="click")
    amount = order["amount_uzs"]
    client.post("/payments/click", data=_click_prepare_form(order["order_id"], amount, "click-mismatch"))

    body = client.post(
        "/payments/click",
        data=_click_complete_form(order["order_id"], amount, 999999, "click-mismatch"),
    ).json()
    assert body["error"] == -6


def test_click_unknown_action_is_rejected(client, auth):
    headers, _ = auth()
    order = _order(client, headers, provider="click")
    form = _click_prepare_form(order["order_id"], order["amount_uzs"], "click-action")
    form["action"] = "7"
    body = client.post("/payments/click", data=form).json()
    assert body["error"] == -3
