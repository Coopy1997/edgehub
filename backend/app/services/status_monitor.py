"""Background task that notices when devices go quiet.

MQTT's "last will" message covers a dropped connection. It does not cover a device
that is connected but frozen, or one whose will was sent while we were not listening.
Checking how long each device has been silent covers all of those cases.
"""

import asyncio
import logging

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.services.devices import mark_silent_devices_offline

logger = logging.getLogger(__name__)


async def run_status_monitor(
    session_factory: async_sessionmaker[AsyncSession],
    *,
    offline_after_seconds: int,
    check_every_seconds: float,
) -> None:
    while True:
        try:
            async with session_factory() as session:
                for device_id in await mark_silent_devices_offline(session, offline_after_seconds):
                    logger.warning(
                        "Device %s is offline: silent for over %s seconds",
                        device_id,
                        offline_after_seconds,
                    )
        except Exception:
            # A short database outage must not end this loop for good.
            logger.exception("Status check failed, will try again")
        # asyncio.sleep lets other work run meanwhile. time.sleep would freeze the API.
        await asyncio.sleep(check_every_seconds)
