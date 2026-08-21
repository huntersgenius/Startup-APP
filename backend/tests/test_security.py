"""Regression tests for the findings from the branch security review.

Each test here corresponds to a specific way money or accounts could be taken,
and each one failed before the corresponding fix.
"""

from __future__ import annotations

import hashlib
import time

import pytest

from app.config import Settings
from app.payments import payme


# --------------------------------------------------------------------------
# Finding 1 — Click callback signature bypass when the secret is unset
# --------------------------------------------------------------------------


def _click_form(order_id: int, amount: int, secret: str, trans_id: str = "forged-1") -> dict:
    sign_time = "2026-08-20 12:00:00"
    digest = hashlib.md5(  # noqa: S324 - Click's protocol mandates MD5
        f"{trans_id}12345{secret}{order_id}{amount}0{sign_time}".encode()
    ).hexdigest()
    return {
        "click_trans_id": trans_id,
        "service_id": "12345",
        "merchant_trans_id": str(order_id),
        "amount": str(amount),
        "action": "0",
        "error": "0",
        "sign_time": sign_time,
        "sign_string": digest,
    }


def test_click_callback_is_refused_when_no_secret_is_configured(client, auth, monkeypatch):
    """With an empty secret every signature input is attacker-controlled.

    An attacker could compute a valid MD5 locally and credit themselves for
    free, so the handler has to fail closed rather than validate against "".
    """
    from app.payments import click as click_module

    headers, _ = auth()
    order = client.post(
        "/checkout", json={"pack_id": 2, "provider": "click"}, headers=headers
    ).json()
    before = client.get("/auth/me", headers=headers).json()["mock_credits"]

    monkeypatch.setattr(click_module.settings, "click_secret_key", "")

    forged = _click_form(order["order_id"], order["amount_uzs"], secret="")
    body = client.post("/payments/click", data=forged).json()

    assert body["error"] == click_module.ERR_SIGN_CHECK_FAILED
    assert client.get("/auth/me", headers=headers).json()["mock_credits"] == before


# --------------------------------------------------------------------------
# Finding 3 — callbacks must not settle another provider's order
# --------------------------------------------------------------------------


def test_click_cannot_settle_a_payme_order(client, auth):
    headers, _ = auth()
    order = client.post(
        "/checkout", json={"pack_id": 2, "provider": "payme"}, headers=headers
    ).json()
    before = client.get("/auth/me", headers=headers).json()["mock_credits"]

    # Correctly signed with the real secret — only the provider is wrong.
    form = _click_form(order["order_id"], order["amount_uzs"], secret="test-click-secret")
    body = client.post("/payments/click", data=form).json()

    assert body["error"] == -5  # order not found
    assert client.get("/auth/me", headers=headers).json()["mock_credits"] == before


def test_payme_cannot_settle_a_click_order(client, auth):
    import base64

    headers, _ = auth()
    order = client.post(
        "/checkout", json={"pack_id": 2, "provider": "click"}, headers=headers
    ).json()

    token = base64.b64encode(b"Paycom:test-payme-key").decode()
    body = client.post(
        "/payments/payme",
        json={
            "jsonrpc": "2.0",
            "id": 1,
            "method": "CreateTransaction",
            "params": {
                "id": "cross-provider",
                "time": int(time.time() * 1000),
                "account": {"order_id": order["order_id"]},
                "amount": order["amount_uzs"] * 100,
            },
        },
        headers={"Authorization": f"Basic {token}"},
    ).json()

    assert body["error"]["code"] == payme.ERR_ORDER_NOT_FOUND


def test_payme_cannot_settle_a_mock_order(client, auth):
    """The dev-only `mock` rail must not be reachable through a real provider."""
    import base64

    headers, _ = auth()
    order = client.post(
        "/checkout", json={"pack_id": 1, "provider": "mock"}, headers=headers
    ).json()

    token = base64.b64encode(b"Paycom:test-payme-key").decode()
    body = client.post(
        "/payments/payme",
        json={
            "jsonrpc": "2.0",
            "id": 1,
            "method": "CheckPerformTransaction",
            "params": {
                "account": {"order_id": order["order_id"]},
                "amount": order["amount_uzs"] * 100,
            },
        },
        headers={"Authorization": f"Basic {token}"},
    ).json()

    assert body["error"]["code"] == payme.ERR_ORDER_NOT_FOUND


# --------------------------------------------------------------------------
# Finding 2 — development defaults must not survive into a deployment
# --------------------------------------------------------------------------


def test_otp_echo_is_off_unless_explicitly_enabled():
    """Echoing a live OTP hands over any account by phone number alone.

    Asserts the declared default rather than an instance, because the test
    environment deliberately switches the echo on.
    """
    assert Settings.model_fields["otp_debug_echo"].default is False


@pytest.mark.parametrize("environment", ["local", "test", "dev", "development"])
def test_development_environments_are_permitted(environment):
    settings = Settings(_env_file=None, environment=environment)
    assert settings.is_development
    assert settings.unsafe_settings() == []


@pytest.mark.parametrize("environment", ["production", "prod", "staging", "Production", ""])
def test_anything_not_on_the_allow_list_is_treated_as_a_deployment(environment):
    """A typo like `prod` must fail closed, not sail through."""
    settings = Settings(_env_file=None, environment=environment)
    assert not settings.is_development


def test_shipped_defaults_are_reported_as_unsafe_in_a_deployment():
    settings = Settings(_env_file=None, environment="production", otp_debug_echo=True)
    problems = "\n".join(settings.unsafe_settings())

    assert "TAYYOR_JWT_SECRET" in problems
    assert "TAYYOR_ADMIN_TOKEN" in problems
    assert "TAYYOR_OTP_DEBUG_ECHO" in problems


def test_a_properly_configured_deployment_is_accepted():
    settings = Settings(
        _env_file=None,
        environment="production",
        jwt_secret="a-real-secret-from-the-secret-manager",
        admin_token="a-real-admin-token",
        otp_debug_echo=False,
    )
    assert settings.unsafe_settings() == []


def test_the_app_refuses_to_boot_with_development_defaults(monkeypatch):
    from app import main
    from app.config import InsecureConfiguration

    monkeypatch.setattr(main.settings, "environment", "production")
    monkeypatch.setattr(main.settings, "jwt_secret", Settings.DEV_JWT_SECRET)

    from fastapi.testclient import TestClient

    with pytest.raises(InsecureConfiguration) as caught:
        with TestClient(main.app):
            pass
    assert "TAYYOR_JWT_SECRET" in str(caught.value)


def test_mock_settlement_is_unreachable_outside_development(client, auth, monkeypatch):
    from app.routers import billing

    headers, _ = auth()
    order = client.post(
        "/checkout", json={"pack_id": 1, "provider": "mock"}, headers=headers
    ).json()

    monkeypatch.setattr(billing.settings, "environment", "production")

    assert client.post("/checkout", json={"pack_id": 1, "provider": "mock"}, headers=headers).status_code == 403
    assert client.post(f"/checkout/{order['order_id']}/settle-mock", headers=headers).status_code == 403
