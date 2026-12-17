"""Device logic: register, list, update, delete and track online status."""

import logging
from datetime import UTC, datetime, timedelta

from sqlalchemy import delete, select, true, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.errors import DeviceAlreadyExistsError, DeviceNotFoundError
from app.models import Device, SensorReading
from app.schemas import DeviceCreate, DeviceOut, DeviceStatus, DeviceUpdate, LatestReading

logger = logging.getLogger(__name__)


async def get_device(session: AsyncSession, device_id: str) -> Device:
    device = await session.scalar(select(Device).where(Device.device_id == device_id))
    if device is None:
        raise DeviceNotFoundError(device_id)
    return device


async def create_device(session: AsyncSession, data: DeviceCreate) -> DeviceOut:
    device = Device(**data.model_dump())
    session.add(device)
    try:
        await session.commit()
    except IntegrityError as exc:
        # We do not check "does it exist?" first: two simultaneous requests could
        # both see "no" and both insert. The UNIQUE constraint cannot be raced.
        await session.rollback()
        raise DeviceAlreadyExistsError(data.device_id) from exc
    await session.refresh(device)  # loads created_at, which PostgreSQL filled in
    logger.info("Registered device %s", device.device_id)
    return DeviceOut.model_validate(device)


async def list_devices(
    session: AsyncSession,
    *,
    device_id: str | None = None,
    status: DeviceStatus | None = None,
    limit: int = 100,
    offset: int = 0,
) -> list[DeviceOut]:
    """Devices with their newest reading, in a single query.

    The simple approach (load devices, then query each one's latest reading) is the
    "N+1 queries" problem: 100 devices would mean 101 queries. LATERAL acts like a
    for-each loop inside PostgreSQL: for each device, take the top row of the index.
    """
    latest = (
        select(SensorReading)
        .where(SensorReading.device_pk == Device.id)
        .order_by(SensorReading.recorded_at.desc())
        .limit(1)
        .lateral("latest")
    )
    query = (
        select(Device, latest.c.temperature, latest.c.humidity, latest.c.recorded_at)
        # LEFT JOIN, so devices that have never sent a reading are still listed.
        .outerjoin(latest, true())
        .order_by(Device.name, Device.id)
        .limit(limit)
        .offset(offset)
    )
    if device_id is not None:
        query = query.where(Device.device_id == device_id)
    if status is not None:
        query = query.where(Device.is_online == (status is DeviceStatus.ONLINE))

    result = []
    for device, temperature, humidity, recorded_at in await session.execute(query):
        item = DeviceOut.model_validate(device)
        if recorded_at is not None:
            item.latest_reading = LatestReading(
                temperature=temperature, humidity=humidity, recorded_at=recorded_at
            )
        result.append(item)
    return result


async def get_device_details(session: AsyncSession, device_id: str) -> DeviceOut:
    devices = await list_devices(session, device_id=device_id)
    if not devices:
        raise DeviceNotFoundError(device_id)
    return devices[0]


async def update_device(session: AsyncSession, device_id: str, data: DeviceUpdate) -> DeviceOut:
    device = await get_device(session, device_id)
    # exclude_unset separates "not sent" (leave alone) from "sent as null" (clear it).
    for field, value in data.model_dump(exclude_unset=True).items():
        setattr(device, field, value)
    await session.commit()
    return await get_device_details(session, device_id)


async def delete_device(session: AsyncSession, device_id: str) -> None:
    result = await session.execute(delete(Device).where(Device.device_id == device_id))
    await session.commit()
    if result.rowcount == 0:
        raise DeviceNotFoundError(device_id)
    logger.info("Deleted device %s", device_id)


async def mark_offline(session: AsyncSession, device_id: str) -> None:
    """Called when the broker reports that a device disconnected."""
    device = await get_device(session, device_id)
    if device.is_online:
        device.is_online = False
        await session.commit()
        logger.warning("Device %s disconnected", device_id)


async def mark_silent_devices_offline(
    session: AsyncSession, offline_after_seconds: int
) -> list[str]:
    """Mark every device that has gone quiet as offline, and return their ids."""
    cutoff = datetime.now(UTC) - timedelta(seconds=offline_after_seconds)
    # One UPDATE for all devices. RETURNING tells us which rows actually changed.
    changed = await session.scalars(
        update(Device)
        .where(Device.is_online, Device.last_seen_at < cutoff)
        .values(is_online=False)
        .returning(Device.device_id)
        .execution_options(synchronize_session=False)
    )
    device_ids = list(changed)
    await session.commit()
    return device_ids
