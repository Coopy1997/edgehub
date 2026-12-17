"""MQTT messages and online/offline status."""

from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import func, select, update

from app.models import Device, SensorReading
from app.mqtt.handler import handle_message
from app.mqtt.topics import parse_topic
from app.services.devices import get_device, mark_silent_devices_offline


async def count_readings(session) -> int:
    return await session.scalar(select(func.count()).select_from(SensorReading))


@pytest.mark.parametrize(
    ("topic", "expected"),
    [
        ("edgehub/devices/pump-1/telemetry", ("pump-1", "telemetry")),
        ("edgehub/devices/pump-1/status", ("pump-1", "status")),
        ("edgehub/devices/pump-1/other", None),
        ("edgehub/devices//telemetry", None),
        ("other/devices/pump-1/telemetry", None),
        ("edgehub/devices/pump-1/telemetry/extra", None),
    ],
)
def test_parse_topic(topic, expected):
    assert parse_topic(topic) == expected


async def test_reading_is_stored_and_device_goes_online(session, device, send):
    await send(device, temperature=4.5, humidity=61)

    reading = await session.scalar(select(SensorReading))
    assert (reading.temperature, reading.humidity) == (4.5, 61)
    stored = await get_device(session, device)
    assert stored.is_online is True
    assert datetime.now(UTC) - stored.last_seen_at < timedelta(seconds=5)


async def test_timestamp_is_optional(session, session_factory, device):
    topic = f"edgehub/devices/{device}/telemetry"
    await handle_message(topic, b'{"temperature": 5, "humidity": 50}', session_factory)

    reading = await session.scalar(select(SensorReading))
    assert datetime.now(UTC) - reading.recorded_at < timedelta(seconds=5)


async def test_duplicate_delivery_is_stored_once(session, device, send):
    moment = datetime.now(UTC)
    await send(device, at=moment)
    await send(device, at=moment)

    assert await count_readings(session) == 1


@pytest.mark.parametrize(
    "payload",
    [
        b"not json",
        b"",
        b"\xff\xfe",
        b"[]",
        b'{"temperature": 20}',
        b'{"temperature": "hot", "humidity": 50}',
        b'{"temperature": 900, "humidity": 50}',
        b'{"temperature": 20, "humidity": 101}',
        b'{"temperature": NaN, "humidity": 50}',
        b'{"temperature": 20, "humidity": 50, "timestamp": "2099-01-01T00:00:00Z"}',
        b'{"temperature": 20, "humidity": 50, "timestamp": "2025-01-01T00:00:00"}',
    ],
)
async def test_invalid_payload_is_ignored(session, session_factory, device, payload):
    # Must not raise: an exception here would stop the consumer for every device.
    await handle_message(f"edgehub/devices/{device}/telemetry", payload, session_factory)

    assert await count_readings(session) == 0
    assert (await get_device(session, device)).is_online is False


async def test_unregistered_device_is_ignored(session, send):
    await send("stranger")

    assert await count_readings(session) == 0


async def test_last_will_marks_device_offline(client, session_factory, device, send):
    await send(device)
    await handle_message(f"edgehub/devices/{device}/status", b"offline", session_factory)

    body = (await client.get(f"/api/v1/devices/{device}")).json()
    assert body["is_online"] is False


async def test_online_status_alone_does_not_mark_device_online(client, session_factory, device):
    # It may be an old retained message, so only a reading counts as proof of life.
    await handle_message(f"edgehub/devices/{device}/status", b"online", session_factory)

    body = (await client.get(f"/api/v1/devices/{device}")).json()
    assert body["is_online"] is False


async def test_silent_device_is_marked_offline(client, session, device, send):
    await client.post("/api/v1/devices", json={"device_id": "active", "name": "Active"})
    await send(device)
    await send("active")
    await session.execute(
        update(Device)
        .where(Device.device_id == device)
        .values(last_seen_at=datetime.now(UTC) - timedelta(seconds=60))
    )
    await session.commit()

    assert await mark_silent_devices_offline(session, offline_after_seconds=15) == [device]
    # Already offline, so a second check changes nothing.
    assert await mark_silent_devices_offline(session, offline_after_seconds=15) == []
