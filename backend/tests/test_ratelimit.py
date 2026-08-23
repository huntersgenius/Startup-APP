"""IP throttling on the OTP endpoints.

The per-phone cooldown already stops one number being hammered. What these
cover is the other shape: one caller cycling through many numbers, which is
what turns `/auth/request-otp` into an SMS-pumping cost centre once a real
gateway is connected.
"""

from __future__ import annotations

import time

import pytest
from starlette.requests import Request

from app.ratelimit import RateLimiter, client_ip
from app.routers import auth as auth_router


# --------------------------------------------------------------------------
# The limiter itself
# --------------------------------------------------------------------------


def test_requests_are_allowed_up_to_the_limit_then_refused():
    limiter = RateLimiter(limit=3, window_seconds=60)

    assert [limiter.hit("1.2.3.4")[0] for _ in range(3)] == [True, True, True]

    allowed, retry_after = limiter.hit("1.2.3.4")
    assert allowed is False
    assert 0 < retry_after <= 61


def test_each_caller_is_counted_separately():
    limiter = RateLimiter(limit=1, window_seconds=60)

    assert limiter.hit("1.1.1.1")[0] is True
    assert limiter.hit("1.1.1.1")[0] is False
    # A different caller must not inherit the first one's exhausted budget.
    assert limiter.hit("2.2.2.2")[0] is True


def test_the_window_slides():
    limiter = RateLimiter(limit=2, window_seconds=1)

    assert limiter.hit("ip")[0] is True
    assert limiter.hit("ip")[0] is True
    assert limiter.hit("ip")[0] is False

    time.sleep(1.05)
    assert limiter.hit("ip")[0] is True


def test_key_table_is_bounded_against_a_flood_of_distinct_callers():
    limiter = RateLimiter(limit=5, window_seconds=3600, max_keys=10)

    for i in range(200):
        limiter.hit(f"10.0.0.{i}")

    assert len(limiter._hits) <= 10


# --------------------------------------------------------------------------
# Caller identification
# --------------------------------------------------------------------------


def _request(headers: dict[str, str], peer: str = "10.1.1.1") -> Request:
    return Request(
        {
            "type": "http",
            "http_version": "1.1",
            "method": "POST",
            "scheme": "http",
            "path": "/auth/request-otp",
            "raw_path": b"/auth/request-otp",
            "query_string": b"",
            "root_path": "",
            "headers": [(k.lower().encode(), v.encode()) for k, v in headers.items()],
            "client": (peer, 5000),
            "server": ("testserver", 80),
        }
    )


def test_forwarded_header_is_ignored_unless_the_deployment_trusts_it():
    """Otherwise any caller forges a fresh identity per request and the
    limiter counts nothing."""
    request = _request({"x-forwarded-for": "9.9.9.9"}, peer="10.1.1.1")

    assert client_ip(request, trust_forwarded_header=False) == "10.1.1.1"
    assert client_ip(request, trust_forwarded_header=True) == "9.9.9.9"


def test_leftmost_forwarded_entry_is_the_client():
    request = _request({"x-forwarded-for": "9.9.9.9, 10.0.0.1, 10.0.0.2"})
    assert client_ip(request, trust_forwarded_header=True) == "9.9.9.9"


def test_x_real_ip_is_used_when_forwarded_for_is_absent():
    request = _request({"x-real-ip": "8.8.8.8"})
    assert client_ip(request, trust_forwarded_header=True) == "8.8.8.8"


# --------------------------------------------------------------------------
# Endpoint behaviour
# --------------------------------------------------------------------------


@pytest.fixture()
def tight_limits(monkeypatch):
    """Shrink the limits so the test does not have to send 20 requests."""
    monkeypatch.setattr(auth_router, "otp_request_limiter", RateLimiter(3, 3600))
    monkeypatch.setattr(auth_router, "otp_verify_limiter", RateLimiter(3, 3600))


def test_cycling_through_many_numbers_is_throttled(client, tight_limits):
    """Each request uses a different phone, so the per-phone cooldown never
    fires — only the IP limit stands between us and an unbounded SMS bill."""
    codes = [
        client.post("/auth/request-otp", json={"phone": f"9010000{i:02d}"}).status_code
        for i in range(3)
    ]
    assert codes == [200, 200, 200]

    blocked = client.post("/auth/request-otp", json={"phone": "901000099"})
    assert blocked.status_code == 429
    assert int(blocked.headers["retry-after"]) > 0


def test_verification_attempts_are_throttled_across_numbers(client, tight_limits):
    for i in range(3):
        client.post("/auth/verify-otp", json={"phone": f"9020000{i:02d}", "code": "000000"})

    blocked = client.post("/auth/verify-otp", json={"phone": "902000099", "code": "000000"})
    assert blocked.status_code == 429


def test_throttling_does_not_leak_into_a_fresh_limiter(client, tight_limits):
    for i in range(3):
        client.post("/auth/request-otp", json={"phone": f"9030000{i:02d}"})
    assert client.post("/auth/request-otp", json={"phone": "903000099"}).status_code == 429

    auth_router.otp_request_limiter.reset()
    assert client.post("/auth/request-otp", json={"phone": "903000098"}).status_code == 200


def test_default_limits_are_generous_enough_for_cgnat():
    """Uzbek mobile networks are heavily CGNAT'd — one IP fronts many real
    users — so a tight per-IP limit would lock out legitimate students."""
    from app.config import Settings

    defaults = Settings.model_fields
    assert defaults["otp_requests_per_ip"].default >= 20
    assert defaults["otp_requests_window_seconds"].default <= 3600
    # Trusting XFF by default would make the limiter trivially bypassable.
    assert defaults["trust_forwarded_for"].default is False
