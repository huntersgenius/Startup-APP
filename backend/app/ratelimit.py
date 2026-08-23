"""IP-based throttling for the OTP endpoints.

The per-phone cooldown in `routers/auth.py` stops one number being hammered.
It does nothing about the other shape of abuse: one caller cycling through
*many* numbers. Today that only costs us log lines, but the moment an SMS
gateway (Eskiz, Play Mobile) is wired in, every request costs real money and
an unthrottled `/auth/request-otp` is an open cheque — SMS pumping is a
standard way to monetise exactly this endpoint.

Deliberately dependency-free and in-process. That is the honest trade for an
MVP running a single uvicorn worker: it costs nothing and closes the hole
today. It does NOT survive horizontal scaling — with N workers the effective
limit is N × the configured one — so `RateLimiter` is written as a swappable
interface, and moving to a shared Redis counter is a matter of implementing
`hit()` elsewhere.

A note specific to this market: Uzbek mobile networks make heavy use of CGNAT,
so a single IP can legitimately front a large number of real users. The
defaults below are set generously for that reason — this is a cost ceiling on
abuse, not a precise per-user quota.
"""

from __future__ import annotations

import threading
import time
from collections import OrderedDict, deque

from fastapi import HTTPException, Request, status


class RateLimiter:
    """Fixed-capacity sliding-window counter, keyed by an arbitrary string."""

    def __init__(self, limit: int, window_seconds: int, max_keys: int = 10_000):
        self.limit = limit
        self.window_seconds = window_seconds
        # Bounded so a flood of distinct IPs cannot grow this without end; the
        # least recently used key is evicted, which at worst forgives an old
        # abuser rather than locking out a new legitimate caller.
        self.max_keys = max_keys
        self._hits: OrderedDict[str, deque[float]] = OrderedDict()
        self._lock = threading.Lock()

    def _prune(self, bucket: deque[float], now: float) -> None:
        cutoff = now - self.window_seconds
        while bucket and bucket[0] <= cutoff:
            bucket.popleft()

    def hit(self, key: str) -> tuple[bool, int]:
        """Record one request. Returns (allowed, seconds_until_retry)."""
        now = time.monotonic()
        with self._lock:
            bucket = self._hits.get(key)
            if bucket is None:
                bucket = self._hits[key] = deque()
            else:
                self._hits.move_to_end(key)

            self._prune(bucket, now)

            if len(bucket) >= self.limit:
                retry_after = int(bucket[0] + self.window_seconds - now) + 1
                return False, max(retry_after, 1)

            bucket.append(now)

            while len(self._hits) > self.max_keys:
                self._hits.popitem(last=False)

            return True, 0

    def reset(self) -> None:
        with self._lock:
            self._hits.clear()


def client_ip(request: Request, trust_forwarded_header: bool) -> str:
    """Best-effort caller identity.

    `X-Forwarded-For` is honoured only when the deployment says it sits behind
    a proxy that sets it. Trusting it unconditionally would make the limiter
    useless — any caller could send a fresh header value per request and never
    be counted twice.
    """
    if trust_forwarded_header:
        forwarded = request.headers.get("x-forwarded-for")
        if forwarded:
            # Left-most entry is the original client; the rest are proxies.
            return forwarded.split(",")[0].strip()
        real_ip = request.headers.get("x-real-ip")
        if real_ip:
            return real_ip.strip()
    return request.client.host if request.client else "unknown"


def enforce(limiter: RateLimiter, key: str, message: str) -> None:
    allowed, retry_after = limiter.hit(key)
    if not allowed:
        raise HTTPException(
            status.HTTP_429_TOO_MANY_REQUESTS,
            message,
            headers={"Retry-After": str(retry_after)},
        )
