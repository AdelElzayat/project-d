"""Short-lived, camera-scoped tokens for MJPEG stream URLs.

Browsers cannot attach an ``Authorization`` header to an ``<img>`` request, so
the stream URL needs a credential in the query string. The access JWT must
never be used there: proxies and log files would capture a credential that
grants full API access. Instead the browser first calls
``GET /stream/{camera_id}/token`` with its bearer token and receives a
single-purpose token that is scoped to one camera and expires quickly.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import uuid
from datetime import datetime, timedelta, timezone
from typing import Any

from app.config import get_settings
from app.services.token_revocation import is_revoked

STREAM_TOKEN_TYPE = "stream"
STREAM_TOKEN_TTL_SECONDS = 300


def _b64url(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def _unb64url(value: str) -> bytes:
    return base64.urlsafe_b64decode(value + "=" * (-len(value) % 4))


def _sign(body: str) -> str:
    secret = get_settings().secret_key.encode("utf-8")
    return _b64url(hmac.new(secret, body.encode("ascii"), hashlib.sha256).digest())


def create_stream_token(user_id: str, camera_id: str) -> tuple[str, int]:
    """Create a stream token. Returns ``(token, expires_in_seconds)``."""
    now = datetime.now(timezone.utc)
    payload = {
        "typ": STREAM_TOKEN_TYPE,
        "sub": user_id,
        "cam": camera_id,
        "iat": int(now.timestamp()),
        "exp": int((now + timedelta(seconds=STREAM_TOKEN_TTL_SECONDS)).timestamp()),
        "jti": str(uuid.uuid4()),
    }
    body = _b64url(
        json.dumps(payload, separators=(",", ":"), sort_keys=True).encode("utf-8")
    )
    return f"{body}.{_sign(body)}", STREAM_TOKEN_TTL_SECONDS


def decode_stream_token(token: str) -> dict[str, Any] | None:
    """Validate signature, type, expiry, and logout revocation.

    Returns the payload on success and ``None`` on any failure. The payload
    uses ``sub``/``iat`` keys so it is compatible with ``is_revoked()``.
    """
    if not isinstance(token, str) or token.count(".") != 1:
        return None
    body, signature = token.split(".", 1)
    try:
        expected = _sign(body)
        if not hmac.compare_digest(signature, expected):
            return None
        payload = json.loads(_unb64url(body))
    except (ValueError, UnicodeDecodeError, TypeError):
        return None
    if not isinstance(payload, dict):
        return None
    if payload.get("typ") != STREAM_TOKEN_TYPE:
        return None
    now = datetime.now(timezone.utc).timestamp()
    expires = payload.get("exp")
    if not isinstance(expires, (int, float)) or expires <= now:
        return None
    if not isinstance(payload.get("sub"), str) or not isinstance(
        payload.get("cam"), str
    ):
        return None
    if is_revoked(payload):
        return None
    return payload
