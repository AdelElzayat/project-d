import uuid
from datetime import datetime, timedelta, timezone
from typing import Annotated

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHash, VerifyMismatchError
from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from fastapi.security import OAuth2PasswordBearer
from jwt import PyJWTError, decode, encode
from pydantic import BaseModel
from slowapi import Limiter
from slowapi.util import get_remote_address
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.db.models.user import User
from app.db.session import get_db
from app.services.token_revocation import is_revoked, revoke_token

router = APIRouter()

oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/auth/login")
_password_hasher = PasswordHasher()
limiter = Limiter(key_func=get_remote_address)

SessionDep = Annotated[Session, Depends(get_db)]
Token = Annotated[str, Depends(oauth2_scheme)]


class LoginRequest(BaseModel):
    username: str
    password: str


class TokenResponse(BaseModel):
    access_token: str
    refresh_token: str
    token_type: str = "bearer"


class UserResponse(BaseModel):
    user_id: str
    username: str
    email: str
    role: str


class RefreshRequest(BaseModel):
    refresh_token: str


def _create_token(
    subject: str,
    role: str,
    token_type: str,
    expires_delta: timedelta,
    *,
    unique: bool = False,
) -> str:
    settings = get_settings()
    now = datetime.now(timezone.utc)
    payload = {
        "sub": subject,
        "role": role,
        "type": token_type,
        "iat": now,
        "exp": now + expires_delta,
    }
    if unique:
        payload["jti"] = str(uuid.uuid4())
    return encode(payload, settings.secret_key, algorithm=settings.algorithm)


def _create_access_token(user_id: str, role: str) -> str:
    settings = get_settings()
    return _create_token(
        user_id,
        role,
        "access",
        timedelta(minutes=settings.access_token_expire_minutes),
        unique=True,
    )


def _create_refresh_token(user_id: str, role: str) -> str:
    settings = get_settings()
    return _create_token(
        user_id,
        role,
        "refresh",
        timedelta(days=settings.refresh_token_expire_days),
        unique=True,
    )


def _decode_token(token: str) -> dict:
    settings = get_settings()
    return decode(token, settings.secret_key, algorithms=[settings.algorithm])


def get_current_user(db: SessionDep, token: Token) -> User:
    try:
        payload = _decode_token(token)
    except PyJWTError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired token",
            headers={"WWW-Authenticate": "Bearer"},
        ) from exc
    if payload.get("type") != "access":
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid token type",
            headers={"WWW-Authenticate": "Bearer"},
        )
    if is_revoked(payload):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Token has been revoked",
            headers={"WWW-Authenticate": "Bearer"},
        )
    user_id = payload.get("sub")
    if not user_id:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid token",
            headers={"WWW-Authenticate": "Bearer"},
        )
    user = db.get(User, user_id)
    if user is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="User not found",
            headers={"WWW-Authenticate": "Bearer"},
        )
    return user


CurrentUser = Annotated[User, Depends(get_current_user)]


def require_role(*allowed_roles: str):
    def role_guard(current_user: CurrentUser) -> User:
        if current_user.role not in allowed_roles:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Insufficient role",
            )
        return current_user

    return role_guard


Admin = Annotated[User, Depends(require_role("admin"))]
AdminOrViewer = Annotated[User, Depends(require_role("admin", "viewer"))]


@router.post("/auth/login", response_model=TokenResponse)
@limiter.limit(get_settings().login_rate_limit)
def login(request: Request, credentials: LoginRequest, db: SessionDep):
    user = db.scalars(select(User).where(User.username == credentials.username)).first()
    if user is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect username or password",
        )
    try:
        _password_hasher.verify(user.password_hash, credentials.password)
    except (VerifyMismatchError, InvalidHash) as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect username or password",
        ) from exc
    return {
        "access_token": _create_access_token(user.user_id, user.role),
        "refresh_token": _create_refresh_token(user.user_id, user.role),
        "token_type": "bearer",
    }


@router.post("/auth/refresh", response_model=TokenResponse)
def refresh(request: RefreshRequest, db: SessionDep):
    try:
        payload = _decode_token(request.refresh_token)
    except PyJWTError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired refresh token",
        ) from exc
    if payload.get("type") != "refresh":
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid token type",
        )
    if is_revoked(payload):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Token has been revoked",
        )
    subject = payload.get("sub")
    role = payload.get("role")
    if not isinstance(subject, str) or not subject or not isinstance(role, str):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid refresh token",
        )
    user = db.get(User, subject)
    if user is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="User not found",
        )
    if isinstance(getattr(user, "role", None), str) and user.role not in {
        "admin", "viewer"
    }:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Insufficient role",
        )
    # Rotate the refresh token so long-lived credentials do not stay in circulation.
    return {
        "access_token": _create_access_token(subject, role),
        "refresh_token": _create_refresh_token(subject, role),
        "token_type": "bearer",
    }


@router.get("/auth/me", response_model=UserResponse)
def current_user(user: AdminOrViewer):
    return {
        "user_id": user.user_id,
        "username": user.username,
        "email": user.email,
        "role": user.role,
    }


@router.post("/auth/logout", status_code=status.HTTP_204_NO_CONTENT)
def logout(token: Token) -> Response:
    """Revoke the presented token and its session siblings.

    Logout is idempotent: an already invalid or expired token still clears the
    client-side session without producing an error.
    """
    try:
        payload = _decode_token(token)
    except PyJWTError:
        return Response(status_code=status.HTTP_204_NO_CONTENT)
    revoke_token(payload)
    return Response(status_code=status.HTTP_204_NO_CONTENT)