import asyncio
import logging
from contextlib import asynccontextmanager
from datetime import datetime, timedelta, timezone
from typing import Any

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from pydantic import ValidationError
from slowapi import _rate_limit_exceeded_handler
from slowapi.errors import RateLimitExceeded
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.api.aggregates import router as aggregates_router
from app.api.alerts import router as alerts_router
from app.api.analytics import router as analytics_router
from app.api.auth import limiter
from app.api.auth import router as auth_router
from app.api.cameras import router as cameras_router
from app.api.events import router as events_router
from app.api.health import router as health_router
from app.api.lines import router as lines_router
from app.api.retention import router as retention_router
from app.api.rules import router as rules_router
from app.api.settings import router as settings_router
from app.api.stream import router as stream_router
from app.api.users import router as users_router
from app.api.websocket import router as websocket_router
from app.api.workers import router as workers_router
from app.api.zones import router as zones_router
from app.config import get_settings
from app.db.session import get_engine
from app.services import worker_agent, worker_status
from app.services.aggregation import aggregate_events
from app.services.alerts import alert_message, persist_alert_message
from app.services.event_broadcaster import manager
from app.services.events import persist_message
from app.services.redis_subscriber import RedisSubscriber

logger = logging.getLogger(__name__)
settings = get_settings()
STATUS_REQUEST_INTERVAL_SECONDS = 10


async def _process_redis_message(message: dict[str, Any]) -> None:
    if message.get("type") == "event" and settings.database_url:
        try:
            stored = await asyncio.to_thread(persist_message, message)
            if stored is None:
                return
        except (SQLAlchemyError, ValidationError) as exc:
            logger.warning("failed to persist Redis event: %s", exc)
            return
    elif message.get("type") == "alert" and settings.database_url:
        try:
            stored_alert = await asyncio.to_thread(persist_alert_message, message)
            if stored_alert is None:
                return
            message = alert_message(stored_alert)
        except (SQLAlchemyError, ValidationError) as exc:
            logger.warning("failed to persist Redis alert: %s", exc)
            return
    await manager.broadcast(message)


async def _forward_redis_messages(subscriber: RedisSubscriber) -> None:
    while True:
        await _process_redis_message(await subscriber.queue.get())


async def _forward_worker_status(subscriber: RedisSubscriber) -> None:
    while True:
        worker_status.ingest_status_message(await subscriber.queue.get())


async def _request_worker_status_periodically() -> None:
    while True:
        await asyncio.sleep(STATUS_REQUEST_INTERVAL_SECONDS)
        try:
            await worker_agent.request_status()
        except Exception:
            logger.debug("failed to request worker status", exc_info=True)


async def _aggregate_periodically() -> None:
    """Keep minute aggregates current without requiring an external cron job."""
    interval = max(30, settings.aggregation_interval_seconds)
    while True:
        await asyncio.sleep(interval)
        try:
            def run() -> None:
                now = datetime.now(timezone.utc)
                with Session(get_engine()) as db:
                    aggregate_events(
                        db,
                        since=now - timedelta(seconds=interval * 2),
                        until=now.replace(second=0, microsecond=0),
                    )

            await asyncio.to_thread(run)
        except Exception:
            logger.warning("scheduled aggregation failed", exc_info=True)


@asynccontextmanager
async def lifespan(app: FastAPI):
    subscriber = RedisSubscriber(redis_url=settings.redis_url)
    status_subscriber = RedisSubscriber(
        redis_url=settings.redis_url, channel=settings.worker_status_channel
    )
    await subscriber.start()
    await status_subscriber.start()
    app.state.redis_subscriber = subscriber
    app.state.worker_status_subscriber = status_subscriber
    # Fake/test subscribers may not expose is_running; assume a subscriber
    # that started successfully is active unless it explicitly says otherwise.
    subscriber_running = getattr(subscriber, "is_running", True)
    status_subscriber_running = getattr(status_subscriber, "is_running", True)
    forwarder = (
        asyncio.create_task(_forward_redis_messages(subscriber))
        if subscriber_running
        else None
    )
    status_forwarder = (
        asyncio.create_task(_forward_worker_status(status_subscriber))
        if status_subscriber_running
        else None
    )
    status_requester = (
        asyncio.create_task(_request_worker_status_periodically())
        if status_subscriber_running
        else None
    )
    aggregation_task = (
        asyncio.create_task(_aggregate_periodically())
        if settings.database_url
        else None
    )
    try:
        yield
    finally:
        tasks = tuple(
            task
            for task in (forwarder, status_forwarder, status_requester, aggregation_task)
            if task is not None
        )
        for task in tasks:
            task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)
        await subscriber.stop()
        await status_subscriber.stop()


_production = settings.environment == "production"
app = FastAPI(
    title=settings.app_name,
    lifespan=lifespan,
    docs_url=None if _production else "/docs",
    redoc_url=None if _production else "/redoc",
    openapi_url=None if _production else "/openapi.json",
)
app.state.limiter = limiter
app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(health_router)
app.include_router(analytics_router)
app.include_router(cameras_router)
app.include_router(workers_router)
app.include_router(stream_router)
app.include_router(aggregates_router)
app.include_router(auth_router)
app.include_router(users_router)
app.include_router(settings_router)
app.include_router(zones_router)
app.include_router(lines_router)
app.include_router(events_router)
app.include_router(alerts_router)
app.include_router(retention_router)
app.include_router(rules_router)
app.include_router(websocket_router)
