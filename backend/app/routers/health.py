"""Health check, used by Docker to know when the backend is ready."""

import logging

from fastapi import APIRouter, Request, Response
from sqlalchemy import text

from app.database import SessionDep
from app.schemas import HealthOut

logger = logging.getLogger(__name__)
router = APIRouter(tags=["health"])


@router.get("/health", summary="Check the API and its dependencies")
async def health(request: Request, response: Response, session: SessionDep) -> HealthOut:
    try:
        await session.execute(text("SELECT 1"))
        database_ok = True
    except Exception:
        logger.exception("Health check could not reach the database")
        database_ok = False
        response.status_code = 503

    # Losing MQTT does not make the API unhealthy: history can still be read, and
    # the consumer reconnects by itself.
    mqtt_ok = request.app.state.mqtt_consumer.connected
    return HealthOut(
        status="ok" if database_ok and mqtt_ok else "degraded",
        database="connected" if database_ok else "unavailable",
        mqtt="connected" if mqtt_ok else "disconnected",
    )
