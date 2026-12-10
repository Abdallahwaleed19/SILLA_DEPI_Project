"""
backend/middleware/security.py
==============================
Production security headers, lightweight sliding-window rate limiter,
and admin authentication guard.
"""

from __future__ import annotations

import hmac
import time
from collections import defaultdict, deque
from typing import Deque, Dict

from fastapi import Header, HTTPException, Request
from starlette.middleware.base import BaseHTTPMiddleware

from backend.config import ADMIN_API_TOKEN, RATE_LIMIT_PER_MINUTE


class SecurityHeadersMiddleware(BaseHTTPMiddleware):
    """Adds standard hardening headers and measures request timing."""

    async def dispatch(self, request: Request, call_next):
        start = time.perf_counter()
        response = await call_next(request)
        elapsed_ms = round((time.perf_counter() - start) * 1000, 2)

        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
        response.headers["Permissions-Policy"] = "geolocation=(), microphone=(), camera=()"
        response.headers["X-Response-Time-Ms"] = str(elapsed_ms)
        return response


class SlidingWindowRateLimiter:
    """In-memory per-IP rate limiter for API abuse protection."""

    def __init__(self, limit_per_minute: int = RATE_LIMIT_PER_MINUTE):
        self.limit = limit_per_minute
        self._hits: Dict[str, Deque[float]] = defaultdict(deque)

    def check(self, key: str) -> None:
        now = time.time()
        window_start = now - 60.0
        q = self._hits[key]
        while q and q[0] < window_start:
            q.popleft()
        if len(q) >= self.limit:
            raise HTTPException(status_code=429, detail="Rate limit exceeded. Please wait before retrying.")
        q.append(now)


rate_limiter = SlidingWindowRateLimiter()


def enforce_rate_limit(request: Request) -> None:
    client_ip = request.client.host if request.client else "unknown"
    rate_limiter.check(client_ip)


def require_admin_token(x_admin_token: str = Header(default="")) -> None:
    """Protect administrative endpoints using constant-time token comparison."""
    if not ADMIN_API_TOKEN:
        raise HTTPException(
            status_code=503,
            detail="Admin endpoints are disabled because SILLA_ADMIN_TOKEN is not configured.",
        )
    if not x_admin_token or not hmac.compare_digest(x_admin_token, ADMIN_API_TOKEN):
        raise HTTPException(status_code=403, detail="Invalid or missing X-Admin-Token.")
