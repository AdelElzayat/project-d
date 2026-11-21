from fastapi import APIRouter

from app.config import get_settings

router = APIRouter()


@router.get("/health")
def health_check():
    settings = get_settings()
    response: dict[str, str] = {"status": "ok"}
    # Health checks stay public for orchestration, but production does not
    # disclose the deployment environment or service name.
    if settings.environment != "production":
        response["app_name"] = settings.app_name
        response["environment"] = settings.environment
    return response
