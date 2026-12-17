"""Sensor reading logic: store readings and query them back."""

import logging
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from sqlalchemy import DateTime, Interval, func, literal, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Device, SensorReading
from app.schemas import (
    HistoryOut,
    HistoryPoint,
    HistoryRange,
    MetricSummary,
    TelemetryPayload,
)
from app.services.devices import get_device

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class Window:
    duration: timedelta
    bucket: timedelta


# Every range returns 90 to 170 points, however many raw readings there are. One
# device sending every 3 seconds makes 200,000 readings a week: far more than a
# chart has pixels, and slow to send.
WINDOWS = {
    HistoryRange.MINUTES_15: Window(timedelta(minutes=15), timedelta(seconds=10)),
    HistoryRange.HOUR: Window(timedelta(hours=1), timedelta(seconds=30)),
    HistoryRange.DAY: Window(timedelta(hours=24), timedelta(minutes=10)),
    HistoryRange.WEEK: Window(timedelta(days=7), timedelta(hours=1)),
}

# date_bin() lines buckets up with this moment. Any fixed time works.
BUCKET_ORIGIN = datetime(2025, 1, 1, tzinfo=UTC)


def _time_bucket(size: timedelta):
    """SQL that rounds recorded_at down to the start of its bucket."""
    return func.date_bin(
        literal(size, Interval),
        SensorReading.recorded_at,
        literal(BUCKET_ORIGIN, DateTime(timezone=True)),
        type_=DateTime(timezone=True),
    ).label("bucket")


async def store_reading(session: AsyncSession, device_id: str, data: TelemetryPayload) -> bool:
    """Save one reading and mark the device online. Returns False for a duplicate.

    Both changes share one transaction: either both are saved or neither is.
    """
    device = await get_device(session, device_id)
    now = datetime.now(UTC)

    result = await session.execute(
        insert(SensorReading)
        .values(
            device_pk=device.id,
            temperature=data.temperature,
            humidity=data.humidity,
            recorded_at=data.timestamp or now,
        )
        # Makes this operation idempotent: repeating it changes nothing.
        .on_conflict_do_nothing(constraint="uq_reading_device_time")
    )

    if not device.is_online:
        logger.info("Device %s is online", device_id)
    device.is_online = True
    # Our clock, not the device's: a wrong device clock must not affect its status.
    device.last_seen_at = now
    await session.commit()
    return result.rowcount == 1


async def list_readings(
    session: AsyncSession,
    device_id: str,
    *,
    start: datetime | None,
    end: datetime | None,
    limit: int,
) -> list[SensorReading]:
    """Raw readings, newest first."""
    device = await get_device(session, device_id)
    query = select(SensorReading).where(SensorReading.device_pk == device.id)
    if start is not None:
        query = query.where(SensorReading.recorded_at >= start)
    if end is not None:
        query = query.where(SensorReading.recorded_at < end)
    query = query.order_by(SensorReading.recorded_at.desc()).limit(limit)
    return list(await session.scalars(query))


async def get_history(
    session: AsyncSession, device_id: str, history_range: HistoryRange
) -> HistoryOut:
    """Averages per time bucket for a chart, plus min/avg/max for the whole period."""
    device = await get_device(session, device_id)
    window = WINDOWS[history_range]
    end = datetime.now(UTC)
    start = end - window.duration
    in_window = (
        SensorReading.device_pk == device.id,
        SensorReading.recorded_at >= start,
        SensorReading.recorded_at <= end,
    )

    bucket = _time_bucket(window.bucket)
    rows = await session.execute(
        select(bucket, func.avg(SensorReading.temperature), func.avg(SensorReading.humidity))
        .where(*in_window)
        .group_by("bucket")
        .order_by("bucket")
    )
    points = [
        HistoryPoint(time=time, temperature=round(temperature, 2), humidity=round(humidity, 2))
        for time, temperature, humidity in rows
    ]

    # Computed from raw readings, because averaging would hide short spikes.
    async def summarise(column) -> MetricSummary | None:
        low, average, high = (
            await session.execute(
                select(func.min(column), func.avg(column), func.max(column)).where(*in_window)
            )
        ).one()
        if low is None:
            return None
        return MetricSummary(min=round(low, 2), avg=round(average, 2), max=round(high, 2))

    return HistoryOut(
        range=history_range,
        start=start,
        end=end,
        bucket_seconds=int(window.bucket.total_seconds()),
        points=points,
        temperature=await summarise(SensorReading.temperature),
        humidity=await summarise(SensorReading.humidity),
    )


async def get_trends(session: AsyncSession, minutes: int) -> dict[str, list[float]]:
    """Recent temperatures for every device, for the small charts in the device list.

    One query for all devices, so the dashboard does not send a request per device.
    """
    bucket = _time_bucket(timedelta(minutes=1))
    rows = await session.execute(
        select(Device.device_id, bucket, func.avg(SensorReading.temperature))
        .join(SensorReading, SensorReading.device_pk == Device.id)
        .where(SensorReading.recorded_at >= datetime.now(UTC) - timedelta(minutes=minutes))
        .group_by(Device.device_id, "bucket")
        .order_by(Device.device_id, "bucket")
    )
    trends: dict[str, list[float]] = {}
    for device_id, _, temperature in rows:
        trends.setdefault(device_id, []).append(round(temperature, 2))
    return trends
