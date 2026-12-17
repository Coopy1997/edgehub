"""Device endpoints: registration, validation, listing, updating, deleting."""

import asyncio

import pytest
from sqlalchemy import func, select

from app.models import SensorReading

URL = "/api/v1/devices"


async def test_register_device(client):
    response = await client.post(
        URL, json={"device_id": "server-room", "name": "  Server room  ", "location": None}
    )

    assert response.status_code == 201
    body = response.json()
    assert body["device_id"] == "server-room"
    assert body["name"] == "Server room"  # surrounding spaces are removed
    assert body["is_online"] is False  # it has not sent anything yet
    assert body["latest_reading"] is None


async def test_duplicate_device_is_rejected(client, device):
    response = await client.post(URL, json={"device_id": device, "name": "Copy"})

    assert response.status_code == 409
    assert "already registered" in response.json()["detail"]


async def test_simultaneous_registrations_create_only_one_device(client):
    body = {"device_id": "race", "name": "Race"}
    responses = await asyncio.gather(*(client.post(URL, json=body) for _ in range(5)))

    assert sorted(response.status_code for response in responses) == [201, 409, 409, 409, 409]


@pytest.mark.parametrize(
    "body",
    [
        {"name": "No id"},
        {"device_id": "ok-id"},
        {"device_id": "ok-id", "name": "   "},
        {"device_id": "Has Spaces", "name": "x"},
        {"device_id": "evil/+/#", "name": "x"},  # MQTT wildcards
        {"device_id": "a" * 64, "name": "x"},
    ],
)
async def test_invalid_registration_is_rejected(client, body):
    assert (await client.post(URL, json=body)).status_code == 422


async def test_unknown_device_returns_404(client):
    for path in ("nope", "nope/readings", "nope/history"):
        response = await client.get(f"{URL}/{path}")
        assert response.status_code == 404
        assert response.json() == {"detail": "Device 'nope' was not found"}
    assert (await client.patch(f"{URL}/nope", json={"name": "x"})).status_code == 404
    assert (await client.delete(f"{URL}/nope")).status_code == 404


async def test_list_devices_and_filter_by_status(client, device, send):
    await client.post(URL, json={"device_id": "silent", "name": "Silent"})
    await send(device, temperature=4.2)

    everything = (await client.get(URL)).json()
    online = (await client.get(URL, params={"status": "online"})).json()
    offline = (await client.get(URL, params={"status": "offline"})).json()

    assert [item["device_id"] for item in everything] == [device, "silent"]  # sorted by name
    assert [item["device_id"] for item in online] == [device]
    assert online[0]["latest_reading"]["temperature"] == 4.2
    assert [item["device_id"] for item in offline] == ["silent"]
    assert (await client.get(URL, params={"status": "broken"})).status_code == 422


async def test_update_changes_only_the_fields_that_were_sent(client, device):
    renamed = await client.patch(f"{URL}/{device}", json={"name": "Freezer"})
    assert renamed.status_code == 200
    assert renamed.json()["name"] == "Freezer"
    assert renamed.json()["location"] == "Building A"

    cleared = await client.patch(f"{URL}/{device}", json={"location": None})
    assert cleared.json()["location"] is None

    assert (await client.patch(f"{URL}/{device}", json={"name": None})).status_code == 422


async def test_delete_removes_device_and_readings(client, device, send, session):
    await send(device)
    assert (await client.delete(f"{URL}/{device}")).status_code == 204
    assert (await client.get(f"{URL}/{device}")).status_code == 404
    assert await session.scalar(select(func.count()).select_from(SensorReading)) == 0
