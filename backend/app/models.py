"""Database tables, described as Python classes (SQLAlchemy ORM)."""

from datetime import datetime

from sqlalchemy import BigInteger, DateTime, ForeignKey, String, UniqueConstraint, func
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


class Base(DeclarativeBase):
    pass


class Device(Base):
    __tablename__ = "devices"

    id: Mapped[int] = mapped_column(primary_key=True)
    # Public ID used by the API and MQTT.
    device_id: Mapped[str] = mapped_column(String(64), unique=True)
    name: Mapped[str] = mapped_column(String(100))
    location: Mapped[str | None] = mapped_column(String(100))

    is_online: Mapped[bool] = mapped_column(default=False, server_default="false")
    last_seen_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class SensorReading(Base):
    __tablename__ = "sensor_readings"
    __table_args__ = (
        # Deduplicate QoS 1 messages and index per-device history.
        UniqueConstraint("device_pk", "recorded_at", name="uq_reading_device_time"),
    )

    # Use a 64-bit key for the high-volume readings table.
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    device_pk: Mapped[int] = mapped_column(ForeignKey("devices.id", ondelete="CASCADE"))
    temperature: Mapped[float]
    humidity: Mapped[float]
    # Sensor timestamp, not ingestion time.
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
