import logging

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy.ext.asyncio import create_async_engine

from .core.config import settings
from .events.routes import router as events_router
from .events.websocket import router as ws_router

logger = logging.getLogger(__name__)


app = FastAPI(
    title="Project D Event Service",
    description="Event ingestion, listing, and WebSocket push service",
    version="1.0.0",
    docs_url="/api/docs",
    redoc_url="/api/redoc",
)

# Set up CORS
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://localhost:3000"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Include routers
app.include_router(events_router)
app.include_router(ws_router)


@app.on_event("startup")
async def on_startup():
    """Initialize database tables on startup."""
    try:
        engine = create_async_engine(settings.database_url)
        async with engine.begin() as conn:
            from .events import models
            await conn.run_sync(models.Base.metadata.create_all)
        await engine.dispose()
    except Exception as exc:  # noqa: BLE001
        # Database may not be available during testing; health endpoint still works
        logger.warning("Database unavailable during startup: %s", exc)


@app.get("/health", include_in_schema=False)
async def health_check():
    """Health check endpoint."""
    return {"status": "ok", "service": "event-service"}