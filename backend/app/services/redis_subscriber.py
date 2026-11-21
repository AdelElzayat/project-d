from __future__ import annotations

import asyncio
import json
import logging
from typing import Any

from redis.asyncio import Redis

logger = logging.getLogger(__name__)

DEFAULT_REDIS_CHANNEL = "camera:stream"


class RedisSubscriber:
    def __init__(self, redis_url: str | None = None, channel: str = DEFAULT_REDIS_CHANNEL) -> None:
        self._redis_url = redis_url or ""
        self._channel = channel
        self._redis: Redis | None = None
        self._pubsub: Any = None
        self._running = False
        self._task: asyncio.Task[None] | None = None
        self.queue: asyncio.Queue[dict[str, Any]] = asyncio.Queue()

    @property
    def is_running(self) -> bool:
        return self._running

    async def start(self) -> None:
        if not self._redis_url:
            return
        self._redis = Redis.from_url(self._redis_url, encoding="utf-8", decode_responses=True)
        self._pubsub = self._redis.pubsub()
        try:
            await self._pubsub.subscribe(self._channel)
        except Exception:
            # A missing Redis must not prevent the API from starting. This is
            # common when running the backend natively without Docker.
            logger.warning(
                "redis subscriber unavailable for channel %s; continuing without live events",
                self._channel,
                exc_info=True,
            )
            try:
                await self._redis.aclose()
            except Exception:
                logger.debug("failed to close unused redis client", exc_info=True)
            self._redis = None
            self._pubsub = None
            return
        self._running = True
        self._task = asyncio.create_task(self._listen())

    async def stop(self) -> None:
        self._running = False
        if self._task is not None:
            self._task.cancel()
            try:
                await self._task
            except asyncio.CancelledError:
                pass
        if self._pubsub is not None:
            try:
                await self._pubsub.unsubscribe(self._channel)
            except Exception:
                logger.debug("failed to unsubscribe from %s", self._channel, exc_info=True)
            try:
                await self._pubsub.close()
            except Exception:
                logger.debug("failed to close redis pubsub", exc_info=True)

    async def _listen(self) -> None:
        try:
            async for message in self._pubsub.listen():
                if not self._running:
                    break
                if message["type"] == "message":
                    try:
                        self.queue.put_nowait(json.loads(message["data"]))
                    except (TypeError, ValueError):
                        self.queue.put_nowait({"raw": message["data"]})
        except asyncio.CancelledError:
            raise
        except Exception:
            logger.warning("redis listener stopped unexpectedly", exc_info=True)
        finally:
            self._running = False
