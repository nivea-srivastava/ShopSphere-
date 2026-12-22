import asyncio
from datetime import UTC, datetime

from fastapi import APIRouter, status
from fastapi.responses import JSONResponse
from pydantic import BaseModel
from redis.asyncio import Redis
from sqlalchemy import text

from app.core.config import settings
from app.db.session import engine

router = APIRouter(prefix="/health", tags=["Health"])


class ServiceStatus(BaseModel):
    status: str
    detail: str | None = None


@router.get("")
async def liveness() -> dict[str, str]:
    return {"status": "ok", "app": settings.APP_NAME, "timestamp": datetime.now(UTC).isoformat()}


async def _check_db() -> ServiceStatus:
    try:
        async with engine.connect() as conn:
            await asyncio.wait_for(conn.execute(text("SELECT 1")), timeout=3.0)
        return ServiceStatus(status="up", detail=f"{engine.dialect.name} connected")
    except Exception as exc:
        return ServiceStatus(status="down", detail=str(exc))


async def _check_redis() -> ServiceStatus:
    if not settings.REDIS_URL or not settings.REDIS_URL.strip():
        return ServiceStatus(status="fallback", detail="In-memory fallback")
    client: Redis | None = None
    try:
        client = Redis.from_url(settings.REDIS_URL, socket_connect_timeout=2.0, socket_timeout=2.0)
        await client.ping()
        return ServiceStatus(status="up")
    except Exception as exc:
        return ServiceStatus(status="down", detail=str(exc))
    finally:
        if client is not None:
            await client.aclose()


@router.get("/ready")
async def readiness() -> JSONResponse:
    db_s, redis_s = await asyncio.gather(_check_db(), _check_redis())
    db_ok = db_s.status == "up"
    payload = {
        "status": "ready"
        if db_ok and redis_s.status in ("up", "fallback")
        else ("degraded" if db_ok else "unhealthy"),
        "services": {
            "postgres": db_s.model_dump(),
            "redis": redis_s.model_dump(),
            "kafka": {
                "status": "outbox_ready",
                "detail": "Transactional Outbox + In-Process Saga active",
            },
        },
        "timestamp": datetime.now(UTC).isoformat(),
    }
    return JSONResponse(
        status_code=status.HTTP_200_OK if db_ok else status.HTTP_503_SERVICE_UNAVAILABLE,
        content=payload,
    )
