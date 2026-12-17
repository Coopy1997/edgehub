"""Sensor data endpoints: raw readings, chart history and trends."""

from datetime import UTC, datetime, timedelta

URL = "/api/v1/devices"


async def test_readings_are_newest_first_and_limited(client, device, send):
    now = datetime.now(UTC)
    for minutes_ago, temperature in [(3, 1.0), (1, 3.0), (2, 2.0)]:  # arrive out of order
        await send(device, temperature, at=now - timedelta(minutes=minutes_ago))

    readings = (await client.get(f"{URL}/{device}/readings", params={"limit": 2})).json()

    assert [reading["temperature"] for reading in readings] == [3.0, 2.0]


async def test_readings_can_be_filtered_by_time(client, device, send):
    now = datetime.now(UTC)
    await send(device, 1.0, at=now - timedelta(hours=2))
    await send(device, 2.0, at=now - timedelta(minutes=5))

    response = await client.get(
        f"{URL}/{device}/readings", params={"start": (now - timedelta(hours=1)).isoformat()}
    )

    assert [reading["temperature"] for reading in response.json()] == [2.0]


async def test_invalid_query_parameters_are_rejected(client, device):
    for params in ({"limit": 0}, {"limit": 5000}, {"start": "yesterday"}):
        response = await client.get(f"{URL}/{device}/readings", params=params)
        assert response.status_code == 422
    response = await client.get(f"{URL}/{device}/history", params={"range": "1y"})
    assert response.status_code == 422


async def test_history_averages_readings_in_the_same_bucket(client, device, send):
    # The start of an hour is also the start of a 10-minute bucket ("24h" range).
    hour = datetime.now(UTC).replace(minute=0, second=0, microsecond=0) - timedelta(hours=2)
    await send(device, temperature=10, humidity=40, at=hour + timedelta(minutes=1))
    await send(device, temperature=20, humidity=60, at=hour + timedelta(minutes=2))
    await send(device, temperature=30, humidity=50, at=hour + timedelta(minutes=15))

    history = (await client.get(f"{URL}/{device}/history", params={"range": "24h"})).json()

    assert history["bucket_seconds"] == 600
    assert [point["temperature"] for point in history["points"]] == [15, 30]
    assert datetime.fromisoformat(history["points"][0]["time"]) == hour
    # The summary uses raw readings, so it keeps the true minimum of 10.
    assert history["temperature"] == {"min": 10, "avg": 20, "max": 30}
    assert history["humidity"] == {"min": 40, "avg": 50, "max": 60}


async def test_history_without_readings_is_empty(client, device, send):
    await send(device, at=datetime.now(UTC) - timedelta(days=30))

    history = (await client.get(f"{URL}/{device}/history", params={"range": "7d"})).json()

    assert history["points"] == []
    assert history["temperature"] is None


async def test_trends_cover_all_devices(client, device, send):
    await client.post(URL, json={"device_id": "other", "name": "Other"})
    await send(device, 4.0)
    await send("other", 21.0)

    assert (await client.get("/api/v1/trends")).json() == {device: [4.0], "other": [21.0]}


async def test_health_reports_each_dependency(client):
    response = await client.get("/health")

    assert response.status_code == 200
    # "degraded" because tests run without a broker.
    assert response.json() == {
        "status": "degraded",
        "database": "connected",
        "mqtt": "disconnected",
    }
