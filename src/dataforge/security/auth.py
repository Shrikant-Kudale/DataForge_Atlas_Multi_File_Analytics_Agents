"""Admin token check. If no token is configured, admin endpoints are disabled rather than open."""
from __future__ import annotations

import hmac


def verify_admin_token(provided: str | None, expected: str | None) -> str:
    """Return 'ok', 'disabled' (no token configured), or 'denied'."""
    if not expected:
        return "disabled"
    if provided and hmac.compare_digest(provided.encode(), expected.encode()):
        return "ok"
    return "denied"
