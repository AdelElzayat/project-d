"""In-memory revocation state for issued JWTs.

JWTs stay cryptographically valid until ``exp``, so logout has to leave a
server-side record that makes an already-issued token unusable. Every access
and refresh token now carries a ``jti``; logout records that id and also sets a
per-user cutoff so older sibling tokens (for example the refresh token issued
alongside the access token) are rejected too.
"""

from __future__ import annotations

import threading
from datetime import datetime, timezone
from typing import Any

_lock = threading.Lock()
_revoked_jtis: set[str] = set()
_revoked_before: dict[str, datetime] = {}


def _jti(payload: dict[str, Any]) -> str | None:
    value = payload.get("jti")
    return value if isinstance(value, str) and value else None


def _issued_at(payload: dict[str, Any]) -> datetime | None:
    value = payload.get("iat")
    if isinstance(value, datetime):
        return value if value.tzinfo else value.replace(tzinfo=timezone.utc)
    if isinstance(value, (int, float)):
        return datetime.fromtimestamp(value, tz=timezone.utc)
    return None


def revoke_token(payload: dict[str, Any]) -> None:
    """Revoke one token id and all tokens of the same user issued before it."""
    jti = _jti(payload)
    subject = payload.get("sub")
    issued_at = _issued_at(payload)
    with _lock:
        if jti:
            _revoked_jtis.add(jti)
        if isinstance(subject, str) and subject and issued_at is not None:
            previous = _revoked_before.get(subject)
            if previous is None or issued_at > previous:
                _revoked_before[subject] = issued_at


def is_revoked(payload: dict[str, Any]) -> bool:
    """Return True when ``payload`` belongs to a logged-out session."""
    jti = _jti(payload)
    subject = payload.get("sub")
    issued_at = _issued_at(payload)
    with _lock:
        if jti and jti in _revoked_jtis:
            return True
        if isinstance(subject, str) and subject and issued_at is not None:
            cutoff = _revoked_before.get(subject)
            return cutoff is not None and issued_at <= cutoff
    return False


def reset() -> None:
    """Clear all revocation state. Intended for isolated test setups."""
    with _lock:
        _revoked_jtis.clear()
        _revoked_before.clear()
