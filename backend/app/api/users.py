from fastapi import APIRouter

router = APIRouter()


@router.get("/users")
def list_users():
    return {"users": []}


@router.post("/users")
def create_user():
    return {"message": "user created (stub)"}


@router.get("/users/{user_id}")
def get_user(user_id: str):
    return {"user_id": user_id, "name": "stub"}


@router.put("/users/{user_id}")
def update_user(user_id: str):
    return {"message": "user updated (stub)"}


@router.delete("/users/{user_id}")
def delete_user(user_id: str):
    return {"message": "user deleted (stub)"}
