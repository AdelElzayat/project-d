"""Native development must work even when Docker Redis is unavailable."""

from __future__ import annotations

import asyncio

from redis.exceptions import RedisError

from app.services import worker_agent
from app.services.redis_subscriber import RedisSubscriber


class _FailingPubSub:
    async def subscribe(self, channel: str) -> None:
        raise ConnectionError("redis is not running")


class _FailingRedis:
    def pubsub(self) -> _FailingPubSub:
        return _FailingPubSub()

    async def aclose(self) -> None:
        return None


def test_subscriber_start_does_not_break_startup(monkeypatch) -> None:
    monkeypatch.setattr(
        "app.services.redis_subscriber.Redis.from_url",
        lambda *args, **kwargs: _FailingRedis(),
    )
    subscriber = RedisSubscriber("redis://redis:6379")

    asyncio.run(subscriber.start())

    assert subscriber.is_running is False


class _BrokenStatusClient:
    async def scan_iter(self, match: str | None = None):
        raise RedisError("redis is not running")
        yield  # pragma: no cover - makes this an async generator

    async def aclose(self) -> None:
        return None


def test_worker_status_degrades_to_empty_list(monkeypatch) -> None:
    monkeypatch.setattr(worker_agent, "_client", lambda: _BrokenStatusClient())

    assert asyncio.run(worker_agent.get_worker_status()) == []
