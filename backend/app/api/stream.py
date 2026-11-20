from collections.abc import AsyncIterator

import httpx
from fastapi import APIRouter, Header, HTTPException, Query, status
from fastapi.responses import StreamingResponse

from app.api.auth import SessionDep, get_current_user
from app.services import worker_agent

router = APIRouter()

DEFAULT_CONTENT_TYPE = "multipart/x-mixed-replace; boundary=frame"


def _resolve_token(token: str | None, authorization: str | None) -> str | None:
    if token:
        return token
    if authorization and authorization.lower().startswith("bearer "):
        return authorization[7:].strip()
    return None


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
            headers={"WWW-Authenticate": "Bearer"},
        )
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
