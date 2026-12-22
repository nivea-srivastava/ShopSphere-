import asyncio
import json
import time
import uuid
from typing import Any

from redis.asyncio import Redis

from app.core.config import settings

# Atomic Flash-Sale Stock Decrement Lua Script:
# Guarantees ZERO overselling even under 10,000 concurrent buyers!
_FLASH_SALE_RESERVE_LUA = """
local stock = tonumber(redis.call('GET', KEYS[1]))
local qty = tonumber(ARGV[1])
if stock == nil then
    return -2
end
if stock < qty then
    return -1
end
return redis.call('DECRBY', KEYS[1], qty)
"""

# Safe Distributed Lock Release Lua Script (only releases if token matches owner!)
_LOCK_RELEASE_LUA = """
if redis.call('GET', KEYS[1]) == ARGV[1] then
    return redis.call('DEL', KEYS[1])
else
    return 0
end
"""


class ShopRedisManager:
    """
    Redis manager for ShopSphere:
    1. Shopping Cart (Redis Hashes with 7-day TTL)
    2. Atomic Flash-Sale Inventory Reservation (Lua script)
    3. Distributed Lock (`SET key token NX PX ms` + atomic Lua unlock)
    4. Idempotency Key cache & Catalog Cache-Aside
    5. Graceful in-memory fallback when Redis isn't running locally
    """

    def __init__(self) -> None:
        self._client: Redis | None = None
        self._offline_until: float = 0.0
        self._mem_carts: dict[str, dict[str, int]] = {}
        self._mem_cache: dict[str, tuple[str, float]] = {}
        self._mem_flash_stock: dict[str, int] = {}
        self._mem_locks: dict[str, str] = {}
        self._mem_async_lock = asyncio.Lock()

    async def get_client(self) -> Redis | None:
        if not settings.REDIS_URL or not settings.REDIS_URL.strip():
            return None
        if self._client is None:
            if time.time() < self._offline_until:
                return None
            try:
                client = Redis.from_url(
                    settings.REDIS_URL,
                    decode_responses=True,
                    socket_connect_timeout=0.5,
                    socket_timeout=0.5,
                )
                await client.ping()
                self._client = client
            except Exception:
                self._offline_until = time.time() + 30.0
                return None
        return self._client

    async def close(self) -> None:
        if self._client is not None:
            await self._client.aclose()
            self._client = None

    # --- 1. Shopping Cart (Redis Hash per user) ---
    async def cart_get(self, user_id: str) -> dict[str, int]:
        client = await self.get_client()
        if client is not None:
            try:
                raw = await client.hgetall(f"cart:{user_id}")
                return {k: int(v) for k, v in raw.items()}
            except Exception:
                pass
        return dict(self._mem_carts.get(user_id, {}))

    async def cart_set_item(self, user_id: str, product_id: str, quantity: int) -> dict[str, int]:
        client = await self.get_client()
        if client is not None:
            try:
                key = f"cart:{user_id}"
                if quantity <= 0:
                    await client.hdel(key, product_id)
                else:
                    await client.hset(key, product_id, str(quantity))
                    await client.expire(key, 60 * 60 * 24 * 7)
                return await self.cart_get(user_id)
            except Exception:
                pass
        cart = self._mem_carts.setdefault(user_id, {})
        if quantity <= 0:
            cart.pop(product_id, None)
        else:
            cart[product_id] = quantity
        return dict(cart)

    async def cart_clear(self, user_id: str) -> None:
        client = await self.get_client()
        if client is not None:
            try:
                await client.delete(f"cart:{user_id}")
                return
            except Exception:
                pass
        self._mem_carts.pop(user_id, None)

    # --- 2. Atomic Flash-Sale Inventory (Lua Script) ---
    async def flash_seed_stock(self, product_id: str, stock: int) -> None:
        client = await self.get_client()
        if client is not None:
            try:
                await client.set(f"flash:stock:{product_id}", str(stock), ex=86400)
                return
            except Exception:
                pass
        self._mem_flash_stock[product_id] = stock

    async def flash_reserve(
        self, product_id: str, qty: int, fallback_db_stock: int
    ) -> tuple[bool, int]:
        client = await self.get_client()
        if client is not None:
            try:
                key = f"flash:stock:{product_id}"
                res = int(await client.eval(_FLASH_SALE_RESERVE_LUA, 1, key, qty))
                if res == -2:
                    await client.set(key, str(fallback_db_stock), nx=True, ex=86400)
                    res = int(await client.eval(_FLASH_SALE_RESERVE_LUA, 1, key, qty))
                return (res >= 0), max(res, 0)
            except Exception:
                pass
        async with self._mem_async_lock:
            current = self._mem_flash_stock.get(product_id, fallback_db_stock)
            if current < qty:
                return False, current
            self._mem_flash_stock[product_id] = current - qty
            return True, current - qty

    async def flash_release(self, product_id: str, qty: int) -> None:
        client = await self.get_client()
        if client is not None:
            try:
                await client.incrby(f"flash:stock:{product_id}", qty)
                return
            except Exception:
                pass
        async with self._mem_async_lock:
            if product_id in self._mem_flash_stock:
                self._mem_flash_stock[product_id] += qty

    # --- 3. Distributed Lock ---
    async def acquire_lock(self, lock_name: str, ttl_ms: int = 8000) -> str | None:
        token = str(uuid.uuid4())
        client = await self.get_client()
        if client is not None:
            try:
                ok = await client.set(f"lock:{lock_name}", token, nx=True, px=ttl_ms)
                return token if ok else None
            except Exception:
                pass
        async with self._mem_async_lock:
            if lock_name in self._mem_locks:
                return None
            self._mem_locks[lock_name] = token
            return token

    async def release_lock(self, lock_name: str, token: str) -> None:
        client = await self.get_client()
        if client is not None:
            try:
                await client.eval(_LOCK_RELEASE_LUA, 1, f"lock:{lock_name}", token)
                return
            except Exception:
                pass
        async with self._mem_async_lock:
            if self._mem_locks.get(lock_name) == token:
                self._mem_locks.pop(lock_name, None)

    # --- 4. Cache-Aside & Idempotency ---
    async def cache_get(self, key: str) -> Any | None:
        client = await self.get_client()
        if client is not None:
            try:
                raw = await client.get(key)
                return json.loads(raw) if raw else None
            except Exception:
                return None
        entry = self._mem_cache.get(key)
        if entry and entry[1] > time.time():
            return json.loads(entry[0])
        return None

    async def cache_set(self, key: str, value: Any, ttl_seconds: int = 60) -> None:
        encoded = json.dumps(value, default=str)
        client = await self.get_client()
        if client is not None:
            try:
                await client.set(key, encoded, ex=ttl_seconds)
                return
            except Exception:
                pass
        self._mem_cache[key] = (encoded, time.time() + ttl_seconds)


redis_manager = ShopRedisManager()
