from argon2 import PasswordHasher
from fastapi import APIRouter, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError

from app.api.auth import Admin, SessionDep
from app.db.models.user import User

router = APIRouter()

_password_hasher = PasswordHasher()
_ALLOWED_ROLES = {"admin", "viewer"}


class UserCreate(BaseModel):
    username: str = Field(min_length=1, max_length=64)
    email: str = Field(min_length=3, max_length=255)
    password: str = Field(min_length=8)
    role: str = "viewer"


class UserUpdate(BaseModel):
    username: str | None = Field(default=None, min_length=1, max_length=64)
    email: str | None = Field(default=None, min_length=3, max_length=255)
    password: str | None = Field(default=None, min_length=8)
    role: str | None = None


def _validate_role(role: str) -> str:
    if role not in _ALLOWED_ROLES:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Role must be one of: admin, viewer",
        )
    return role


def _admin_count(db, *, exclude_user_id: str | None = None) -> int:
    query = select(func.count()).select_from(User).where(User.role == "admin")
    if exclude_user_id:
        query = query.where(User.user_id != exclude_user_id)
    return int(db.scalar(query) or 0)


def _guard_admin_change(
    db, *, target: User, current_user: User, new_role: str | None, deleting: bool
) -> None:
    """Prevent self-lockout and removing the final administrator."""
    was_admin = target.role == "admin"
    becomes_admin = new_role == "admin" if new_role is not None else was_admin
    if target.user_id == current_user.user_id:
        if deleting:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="You cannot delete your own account",
            )
        if was_admin and not becomes_admin:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="You cannot demote your own admin account",
            )
    if was_admin and not becomes_admin and _admin_count(db, exclude_user_id=target.user_id) == 0:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="At least one administrator must remain",
        )


def _user_out(user: User) -> dict:
    return {
        "user_id": user.user_id,
        "username": user.username,
        "email": user.email,
        "role": user.role,
        "created_at": user.created_at,
        "updated_at": user.updated_at,
    }


@router.get("/users")
def list_users(db: SessionDep, current_user: Admin):
    users = db.scalars(select(User).order_by(User.username)).all()
    return {"users": [_user_out(user) for user in users]}


@router.post("/users", status_code=status.HTTP_201_CREATED)
def create_user(user_data: UserCreate, db: SessionDep, current_user: Admin):
    role = _validate_role(user_data.role)
    user = User(
        username=user_data.username,
        email=user_data.email,
        password_hash=_password_hasher.hash(user_data.password),
        role=role,
    )
    db.add(user)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Username or email already exists",
        )
    db.refresh(user)
    return _user_out(user)


@router.get("/users/{user_id}")
def get_user(user_id: str, db: SessionDep, current_user: Admin):
    user = db.get(User, user_id)
    if user is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found")
    return _user_out(user)


@router.put("/users/{user_id}")
def update_user(
    user_id: str, user_data: UserUpdate, db: SessionDep, current_user: Admin
):
    user = db.get(User, user_id)
    if user is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found")
    data = user_data.model_dump(exclude_unset=True)
    new_role = None
    if "role" in data and data["role"] is not None:
        new_role = _validate_role(data["role"])
    _guard_admin_change(
        db, target=user, current_user=current_user, new_role=new_role, deleting=False
    )
    if new_role is not None:
        user.role = new_role
    if "username" in data and data["username"] is not None:
        user.username = data["username"]
    if "email" in data and data["email"] is not None:
        user.email = data["email"]
    if "password" in data and data["password"] is not None:
        user.password_hash = _password_hasher.hash(data["password"])
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Username or email already exists",
        )
    db.refresh(user)
    return _user_out(user)


@router.delete("/users/{user_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_user(user_id: str, db: SessionDep, current_user: Admin):
    user = db.get(User, user_id)
    if user is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found")
    _guard_admin_change(
        db, target=user, current_user=current_user, new_role=None, deleting=True
    )
    db.delete(user)
    db.commit()
