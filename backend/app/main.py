from contextlib import asynccontextmanager

from events import events_router
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.auth import router as auth_router
from app.api.cameras import router as cameras_router
from app.api.health import router as health_router
from app.api.lines import router as lines_router
from app.api.users import router as users_router
from app.api.websocket import router as websocket_router
from app.api.zones import router as zones_router
from app.config import get_settings
from app.services.redis_subscriber import RedisSubscriber

settings = get_settings()


@asynccontextmanager
async def lifespan(app: FastAPI):
    subscriber = RedisSubscriber(redis_url=settings.redis_url)
    if settings.redis_url:
        await subscriber.start()
    app.state.redis_subscriber = subscriber
    yield
    await subscriber.stop()


app = FastAPI(title=settings.app_name, lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(health_router)
app.include_router(cameras_router)
app.include_router(auth_router)
app.include_router(users_router)
app.include_router(zones_router)
app.include_router(lines_router)
app.include_router(events_router, prefix="/events")
app.include_router(websocket_router)
