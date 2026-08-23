from __future__ import annotations

import os
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

# Configure before any app module reads settings.
os.environ.setdefault("TAYYOR_DATABASE_URL", "sqlite:///./test_tayyor.db")
os.environ.setdefault("TAYYOR_ENVIRONMENT", "test")
# Opt in explicitly: the echo is off by default so it can never be inherited
# into a deployment by accident.
os.environ.setdefault("TAYYOR_OTP_DEBUG_ECHO", "true")
os.environ.setdefault("TAYYOR_PAYME_KEY", "test-payme-key")
os.environ.setdefault("TAYYOR_PAYME_MERCHANT_ID", "test-merchant")
os.environ.setdefault("TAYYOR_CLICK_SECRET_KEY", "test-click-secret")
os.environ.setdefault("TAYYOR_CLICK_SERVICE_ID", "12345")
os.environ.setdefault("TAYYOR_CLICK_MERCHANT_ID", "54321")

from fastapi.testclient import TestClient  # noqa: E402

from app.db import Base, SessionLocal, engine  # noqa: E402
from app.main import app  # noqa: E402
from app.seed import seed  # noqa: E402


@pytest.fixture(scope="session", autouse=True)
def _database():
    db_path = ROOT / "test_tayyor.db"
    if db_path.exists():
        db_path.unlink()
    Base.metadata.create_all(bind=engine)
    with SessionLocal() as db:
        seed(db)
    yield
    engine.dispose()
    if db_path.exists():
        db_path.unlink()


@pytest.fixture(autouse=True)
def _reset_rate_limiters():
    """Every test shares one client IP, so the OTP limiter would otherwise
    leak state between tests and trip partway through the suite."""
    from app.routers import auth as auth_router

    auth_router.otp_request_limiter.reset()
    auth_router.otp_verify_limiter.reset()
    yield


@pytest.fixture()
def client():
    with TestClient(app) as c:
        yield c


@pytest.fixture()
def db():
    with SessionLocal() as session:
        yield session


_phone_counter = {"n": 0}


@pytest.fixture()
def new_phone():
    def _make() -> str:
        _phone_counter["n"] += 1
        return f"9{_phone_counter['n']:08d}"

    return _make


@pytest.fixture()
def auth(client, new_phone):
    """Register a fresh user and return (headers, user_dict)."""

    def _auth(phone: str | None = None):
        phone = phone or new_phone()
        requested = client.post("/auth/request-otp", json={"phone": phone})
        assert requested.status_code == 200, requested.text
        code = requested.json()["debug_code"]
        assert code, "debug_code must be echoed outside production"
        verified = client.post("/auth/verify-otp", json={"phone": phone, "code": code})
        assert verified.status_code == 200, verified.text
        body = verified.json()
        return {"Authorization": f"Bearer {body['access_token']}"}, body["user"]

    return _auth
