"""Shared test setup.

Tests run against a real PostgreSQL, not SQLite, because the code relies on features
SQLite does not have (date_bin, LATERAL). They use their own database, so running
them never touches your development data.
"""

import json
import os
from datetime import UTC, datetime

import asyncpg
import httpx
import pytest
import pytest_asyncio
from sqlalchemy import text
from sqlalchemy.engine import make_url
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
from sqlalchemy.pool import NullPool

TEST_DATABASE_URL = os.getenv(
    "TEST_DATABASE_URL", "postgresql+asyncpg://edgehub:edgehub@localhost:5432/edgehub_test"
)
# Set before importing the app, which reads its settings on import.
os.environ["DATABASE_URL"] = TEST_DATABASE_URL

from app.database import get_session  # noqa: E402
from app.main import app  # noqa: E402
from app.models import Base  # noqa: E402
from app.mqtt.handler import handle_message  # noqa: E402


async def create_database_if_missing() -> None:
    url = make_url(TEST_DATABASE_URL)
    # The next fixture drops every table, so refuse to touch a database that is not
    # clearly meant for tests.
    assert url.database.endswith("_test"), "TEST_DATABASE_URL must end in _test"
    connection = await asyncpg.connect(
        host=url.host,
        port=url.port or 5432,
        user=url.username,
        password=url.password,
        database="postgres",
    )
    try:
        await connection.execute(f'CREATE DATABASE "{url.database}"')
    except asyncpg.DuplicateDatabaseError:
        pass
    finally:
        await connection.close()


@pytest_asyncio.fixture(scope="session", loop_scope="session")
async def prepared_database() -> None:
    await create_database_if_missing()
    engine = create_async_engine(TEST_DATABASE_URL, poolclass=NullPool)
    async with engine.begin() as connection:
        await connection.run_sync(Base.metadata.drop_all)
        await connection.run_sync(Base.metadata.create_all)
    await engine.dispose()


@pytest.fixture
async def session_factory(prepared_database):
    """Database access for one test, starting from empty tables."""
    engine = create_async_engine(TEST_DATABASE_URL, poolclass=NullPool)
    async with engine.begin() as connection:
        await connection.execute(text("TRUNCATE devices, sensor_readings RESTART IDENTITY CASCADE"))
    yield async_sessionmaker(engine, expire_on_commit=False)
    await engine.dispose()


@pytest.fixture
async def session(session_factory):
    async with session_factory() as session:
        yield session


@pytest.fixture
async def client(session_factory):
    """An HTTP client that calls the app directly, with no server or network.

    The app's lifespan does not run here, so no MQTT connection is attempted.
    """

    async def use_test_database():
        async with session_factory() as session:
            yield session

    app.dependency_overrides[get_session] = use_test_database
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        yield client
    app.dependency_overrides.clear()


@pytest.fixture
async def device(client) -> str:
    """Registers a device and returns its id."""
    response = await client.post(
        "/api/v1/devices",
        json={"device_id": "cold-storage", "name": "Cold storage", "location": "Building A"},
    )
    assert response.status_code == 201
    return "cold-storage"


@pytest.fixture
def send(session_factory):
    """Delivers a reading as if it had arrived over MQTT."""

    async def _send(device_id: str, temperature=4.0, humidity=60.0, at: datetime | None = None):
        payload = {
            "temperature": temperature,
            "humidity": humidity,
            "timestamp": (at or datetime.now(UTC)).isoformat(),
        }
        await handle_message(
            f"edgehub/devices/{device_id}/telemetry", json.dumps(payload).encode(), session_factory
        )

    return _send
