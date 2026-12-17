"""Creates the FastAPI application and starts the background tasks."""

import asyncio
import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.config import get_settings
from app.database import SessionFactory, engine
from app.errors import register_error_handlers
from app.logging_config import configure_logging
from app.mqtt.consumer import MqttConsumer
from app.routers import devices, health, readings
from app.services.status_monitor import run_status_monitor

settings = get_settings()
configure_logging(settings.log_level)
logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    """Code before `yield` runs at startup, code after it at shutdown.

    Both tasks share one event loop with the HTTP API. That works because they spend
    nearly all their time waiting for the network or the database, not computing.
    """
    # Keep references to the tasks: asyncio may discard a task nobody refers to.
    tasks = [
        asyncio.create_task(app.state.mqtt_consumer.run(), name="mqtt-consumer"),
        asyncio.create_task(
            run_status_monitor(
                SessionFactory,
                offline_after_seconds=settings.device_offline_after_seconds,
                check_every_seconds=settings.status_check_interval_seconds,
            ),
            name="status-monitor",
        ),
    ]
    logger.info("EdgeHub started")
    yield
    for task in tasks:
        task.cancel()
    await asyncio.gather(*tasks, return_exceptions=True)
    await engine.dispose()
    logger.info("EdgeHub stopped")


app = FastAPI(
    title="EdgeHub API",
    description="Register IoT devices, see which are online and read their sensor history.",
    version="1.0.0",
    lifespan=lifespan,
)
app.state.mqtt_consumer = MqttConsumer(settings, SessionFactory)

# Browsers block cross-origin requests unless the API allows them. With Docker
# Compose, nginx serves both from one origin, so this list is normally empty.
if settings.cors_origin_list:
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origin_list,
        allow_methods=["GET", "POST", "PATCH", "DELETE"],
        allow_headers=["Content-Type"],
    )

register_error_handlers(app)
app.include_router(health.router)
# A version in the path lets a future v2 exist without breaking current clients.
app.include_router(devices.router, prefix="/api/v1")
app.include_router(readings.router, prefix="/api/v1")
