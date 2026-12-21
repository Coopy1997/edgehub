"""Pydantic schemas: the shape of data entering and leaving the application.

These are separate from models.py on purpose. Models describe how data is stored,
schemas describe what a client may send and see. Keeping them apart stops a client
from setting internal fields such as `is_online`.
"""

from datetime import UTC, datetime, timedelta
from enum import StrEnum
from typing import Annotated

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, StringConstraints, field_validator

# Exclude MQTT topic separators and wildcards from device IDs.
DeviceId = Annotated[str, StringConstraints(pattern=r"^[a-z0-9][a-z0-9-]{1,62}$")]
ShortText = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)]


# --- Devices ---------------------------------------------------------------


class DeviceCreate(BaseModel):
    device_id: DeviceId = Field(examples=["cold-storage"])
    name: ShortText = Field(examples=["Cold storage"])
    location: ShortText | None = Field(default=None, examples=["Building A"])


class DeviceUpdate(BaseModel):
    """Every field is optional: PATCH changes only what the client sends."""

    name: ShortText | None = None
    location: ShortText | None = None

    @field_validator("name")
    @classmethod
    def name_cannot_be_null(cls, value: str | None) -> str:
        # Omitted fields are allowed; explicit null is not.
        if value is None:
            raise ValueError("name cannot be null")
        return value


class LatestReading(BaseModel):
    temperature: float
    humidity: float
    recorded_at: datetime


class DeviceOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    device_id: str
    name: str
    location: str | None
    is_online: bool
    last_seen_at: datetime | None
    created_at: datetime
    latest_reading: LatestReading | None = None


class DeviceStatus(StrEnum):
    ONLINE = "online"
    OFFLINE = "offline"


# --- Readings --------------------------------------------------------------


class ReadingOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    temperature: float
    humidity: float
    recorded_at: datetime


class HistoryRange(StrEnum):
    MINUTES_15 = "15m"
    HOUR = "1h"
    DAY = "24h"
    WEEK = "7d"


class HistoryPoint(BaseModel):
    """The average of all readings inside one time bucket."""

    time: datetime
    temperature: float
    humidity: float


class MetricSummary(BaseModel):
    min: float
    avg: float
    max: float


class HistoryOut(BaseModel):
    range: HistoryRange
    start: datetime
    end: datetime
    bucket_seconds: int
    points: list[HistoryPoint]
    # None when the device sent nothing in this period.
    temperature: MetricSummary | None
    humidity: MetricSummary | None


# --- MQTT payloads ---------------------------------------------------------


class TelemetryPayload(BaseModel):
    """What a device publishes. Never trust it: sensors glitch and messages get corrupted."""

    temperature: float = Field(ge=-60, le=150, description="Degrees Celsius")
    humidity: float = Field(ge=0, le=100, description="Relative humidity in percent")
    # Some devices have no clock; supplied timestamps must include a timezone.
    timestamp: AwareDatetime | None = None

    @field_validator("timestamp")
    @classmethod
    def not_in_the_future(cls, value: datetime | None) -> datetime | None:
        # Allow clock drift without letting future readings skew history.
        if value is not None and value > datetime.now(UTC) + timedelta(minutes=1):
            raise ValueError("timestamp is in the future")
        return value


# --- Health ----------------------------------------------------------------


class HealthOut(BaseModel):
    status: str
    database: str
    mqtt: str
