import asyncio
import json
import time
from collections import defaultdict
from typing import Any

from app.core.config import settings
from app.core.logging import get_logger

logger = get_logger(__name__)


class KafkaEventBus:
    """
    Kafka Event Producer + In-Process SSE Stream Broadcaster.
    - When Kafka is reachable, publishes domain events (`order.created`,
      `payment.succeeded`, `payment.failed`, `order.shipped`) to Kafka topics.
    - Also notifies live SSE subscribers so customers watch their Order Saga
      progress in real time!
    """

    def __init__(self) -> None:
        self._producer: Any = None
        self._offline_until: float = 0.0
        self._sse_subscribers: dict[str, list[asyncio.Queue[dict[str, Any]]]] = defaultdict(list)

    async def _get_producer(self) -> Any:
        if not settings.KAFKA_BOOTSTRAP_SERVERS or not settings.KAFKA_BOOTSTRAP_SERVERS.strip():
            return None
        if self._producer is None:
            if time.time() < self._offline_until:
                return None
            try:
                from aiokafka import AIOKafkaProducer

                producer = AIOKafkaProducer(
                    bootstrap_servers=settings.KAFKA_BOOTSTRAP_SERVERS,
                    request_timeout_ms=1000,
                )
                await asyncio.wait_for(producer.start(), timeout=1.0)
                self._producer = producer
            except Exception as exc:
                self._offline_until = time.time() + 30.0
                logger.info("kafka_offline_using_inprocess_saga", reason=str(exc))
                return None
        return self._producer

    async def publish(self, topic: str, key: str, payload: dict[str, Any]) -> bool:
        # Always fan out to any live SSE listeners tracking this order
        order_id = str(payload.get("order_id", key))
        for q in list(self._sse_subscribers.get(order_id, [])):
            await q.put({"topic": topic, **payload})

        producer = await self._get_producer()
        if producer is None:
            return False
        try:
            await producer.send_and_wait(
                topic,
                key=key.encode("utf-8"),
                value=json.dumps(payload, default=str).encode("utf-8"),
            )
            logger.info("kafka_event_published", topic=topic, key=key)
            return True
        except Exception as exc:
            logger.warning("kafka_publish_failed", topic=topic, error=str(exc))
            return False

    def subscribe_sse(self, order_id: str) -> asyncio.Queue[dict[str, Any]]:
        q: asyncio.Queue[dict[str, Any]] = asyncio.Queue()
        self._sse_subscribers[order_id].append(q)
        return q

    def unsubscribe_sse(self, order_id: str, q: asyncio.Queue[dict[str, Any]]) -> None:
        if q in self._sse_subscribers.get(order_id, []):
            self._sse_subscribers[order_id].remove(q)

    async def close(self) -> None:
        if self._producer is not None:
            await self._producer.stop()
            self._producer = None


kafka_bus = KafkaEventBus()
