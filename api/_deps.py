"""Dependency providers. Routers stay thin (R7); everything stateful hangs off app.state."""
from __future__ import annotations

import threading
import time
from collections import defaultdict, deque

from fastapi import Header, Request

from dataforge.security.auth import verify_admin_token

from ._errors import HttpError


class RateLimiter:
    """Sliding window per client. In-process state: fine for one instance, not for many (R10 caveat in docs)."""

    def __init__(self, per_minute: int, clock=time.monotonic) -> None:
        self.per_minute, self.clock = per_minute, clock
        self._hits: dict[str, deque[float]] = defaultdict(deque)
        self._lock = threading.Lock()

    def allow(self, key: str) -> bool:
        now = self.clock()
        with self._lock:
            q = self._hits[key]
            while q and now - q[0] > 60:
                q.popleft()
            if len(q) >= self.per_minute:
                return False
            q.append(now)
            return True


def get_settings(request: Request):
    return request.app.state.settings


def get_pipeline(request: Request):
    return request.app.state.pipeline


def get_audit(request: Request):
    return request.app.state.audit


def get_metrics(request: Request):
    return request.app.state.metrics


def rate_limit(request: Request) -> None:
    client = request.client.host if request.client else "unknown"
    if not request.app.state.limiter.allow(client):
        raise HttpError(429, "rate_limited", "Too many analyses in a minute. Wait a little and retry.")


def require_admin(request: Request, x_admin_token: str | None = Header(default=None)) -> None:
    verdict = verify_admin_token(x_admin_token, request.app.state.settings.api_token)
    if verdict == "disabled":
        raise HttpError(403, "admin_disabled", "Admin endpoints are disabled because no API_TOKEN is configured.")
    if verdict == "denied":
        raise HttpError(401, "unauthorized", "Missing or invalid admin token.")
