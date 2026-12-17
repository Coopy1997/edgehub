"""Decides what to do with one MQTT message.

This is separate from the network code in consumer.py so it can be tested by calling
a function, with no broker running.
"""

import logging

from pydantic import ValidationError
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.errors import DeviceNotFoundError
from app.mqtt.topics import STATUS, parse_topic
from app.schemas import TelemetryPayload
from app.services.devices import mark_offline
from app.services.readings import store_reading

logger = logging.getLogger(__name__)


async def handle_message(
    topic: str, payload: bytes, session_factory: async_sessionmaker[AsyncSession]
) -> None:
    """Process a message. Never raises: one bad message must not stop the others."""
    parsed = parse_topic(topic)
    if parsed is None:
        logger.warning("Ignoring message on unexpected topic %s", topic)
        return
    device_id, kind = parsed

    try:
        async with session_factory() as session:
            if kind == STATUS:
                # "online" needs no action. The broker stores status messages and
                # replays them when we reconnect, so "online" could be old news.
                # Only a fresh reading proves that a device is alive.
                if payload == b"offline":
                    await mark_offline(session, device_id)
                return

            reading = TelemetryPayload.model_validate_json(payload)
            if not await store_reading(session, device_id, reading):
                logger.debug("Ignored duplicate reading from %s", device_id)
    except ValidationError as exc:
        problems = "; ".join(
            f"{'.'.join(map(str, error['loc'])) or 'payload'}: {error['msg']}"
            for error in exc.errors()
        )
        logger.warning("Rejected reading from %s: %s", device_id, problems)
    except DeviceNotFoundError:
        # Devices must be registered first, so strangers cannot fill the database.
        logger.warning("Ignoring message from unregistered device %s", device_id)
    except Exception:
        logger.exception("Could not process message from %s", device_id)
