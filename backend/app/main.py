from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.v1.router import api_router
from app.core.config import settings
from app.core.exceptions import register_exception_handlers
from app.core.kafka import kafka_bus
from app.core.logging import get_logger, setup_logging
from app.core.metrics import PrometheusMiddleware, metrics_response
from app.core.redis import redis_manager
from app.db.base import Base
from app.db.seed import seed_demo_data
from app.db.session import AsyncSessionLocal, engine
from app.models import *  # noqa: F401, F403

setup_logging()
logger = get_logger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    logger.info("shopsphere_startup", env=settings.APP_ENV)
    # Ensure schema exists & seed demo catalog idempotently
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    async with AsyncSessionLocal() as db:
        await seed_demo_data(db)
    yield
    await kafka_bus.close()
    await redis_manager.close()
    await engine.dispose()


def create_app() -> FastAPI:
    app = FastAPI(
        title=f"{settings.APP_NAME} API",
        version="1.0.0",
        description="High-Concurrency Multi-Vendor E-Commerce, Flash-Sale & Event-Driven Order API",
        docs_url="/docs",
        lifespan=lifespan,
    )
    app.add_middleware(PrometheusMiddleware)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.CORS_ORIGINS,
        allow_origin_regex=r"^https://shop-sphere.*\.vercel\.app$",
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    register_exception_handlers(app)
    app.add_api_route("/metrics", metrics_response, methods=["GET"], include_in_schema=False)
    app.include_router(api_router, prefix=settings.API_V1_PREFIX)
    return app


app = create_app()
