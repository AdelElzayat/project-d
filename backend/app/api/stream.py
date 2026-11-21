from collections.abc import AsyncIterator

import httpx
from fastapi import APIRouter, Header, HTTPException, Query, status
from fastapi.responses import StreamingResponse

from app.api.auth import CurrentUser, SessionDep, get_current_user
from app.db.models.user import User
from app.services import worker_agent
from app.services.stream_tokens import create_stream_token, decode_stream_token

router = APIRouter()

DEFAULT_CONTENT_TYPE = "multipart/x-mixed-replace; boundary=frame"

_UNAUTHORIZED_HEADERS = {"WWW-Authenticate": "Bearer"}


def _resolve_token(token: str | None, authorization: str | None) -> str | None:
    if token:
        return token
    if authorization and authorization.lower().startswith("bearer "):
        return authorization[7:].strip()
    return None


@router.get("/stream/{camera_id}/token")
def issue_stream_token(camera_id: str, user: CurrentUser) -> dict[str, object]:
    """Issue a short-lived, camera-scoped credential for an ``<img>`` URL.

    The browser authenticates this call with its bearer token; the returned
    value is the only credential that may appear in a stream query string.
    """
    stream_token, expires_in = create_stream_token(user.user_id, camera_id)
    return {
        "token": stream_token,
        "token_type": "stream",
        "expires_in": expires_in,
    }


@router.get("/stream/{camera_id}")
async def proxy_stream(
    camera_id: str,
    db: SessionDep,
    token: str | None = Query(default=None),
    authorization: str | None = Header(default=None),
) -> StreamingResponse:
    auth_token = _resolve_token(token, authorization)
    if not auth_token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Not authenticated",
            headers=_UNAUTHORIZED_HEADERS,
        )

    # A query-string credential must be a short-lived stream token. Accepting
    # the access JWT here would expose a full-privilege token to proxy logs.
    stream_payload = decode_stream_token(auth_token) if token else None
    if token and stream_payload is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=(
                "Stream URLs require a short-lived stream token from "
                "/stream/{camera_id}/token"
            ),
            headers=_UNAUTHORIZED_HEADERS,
        )

    if stream_payload is not None:
        if stream_payload.get("cam") != camera_id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Stream token is scoped to another camera",
            )
        user = db.get(User, stream_payload["sub"])
        if user is None:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="User not found",
                headers=_UNAUTHORIZED_HEADERS,
            )
    else:
        # Non-browser clients may still authenticate with an Authorization
        # header; the access JWT is never accepted from the query string.
        user = get_current_user(db, auth_token)

    if user.role not in {"admin", "viewer"}:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Insufficient role",
        )

    stream_url = await worker_agent.get_stream_url(camera_id)
    if not stream_url:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Camera stream is not available",
        )

    client = httpx.AsyncClient(timeout=None, follow_redirects=True)
    try:
        upstream = await client.send(
            client.build_request("GET", stream_url), stream=True
        )
    except httpx.HTTPError as exc:
        await client.aclose()
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="Camera stream is unavailable",
        ) from exc

    if upstream.status_code >= status.HTTP_400_BAD_REQUEST:
        await upstream.aclose()
        await client.aclose()
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="Camera stream is unavailable",
        )

    async def relay() -> AsyncIterator[bytes]:
        try:
            async for chunk in upstream.aiter_bytes():
                yield chunk
        finally:
            await upstream.aclose()
            await client.aclose()

    return StreamingResponse(
        relay(),
        status_code=upstream.status_code,
        headers={
            "Content-Type": upstream.headers.get("content-type", DEFAULT_CONTENT_TYPE),
            "Cache-Control": "no-store",
        },
    )
