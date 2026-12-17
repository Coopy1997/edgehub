"""Database tables, described as Python classes (SQLAlchemy ORM)."""

from datetime import datetime

from sqlalchemy import BigInteger, DateTime, ForeignKey, String, UniqueConstraint, func
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


class Base(DeclarativeBase):
    pass


class Device(Base):
    __tablename__ = "devices"

    # Internal key: small and never changes, so it is cheap to reference.
    id: Mapped[int] = mapped_column(primary_key=True)
    # Public identifier, used in URLs and MQTT topics, e.g. "cold-storage".
    device_id: Mapped[str] = mapped_column(String(64), unique=True)
    name: Mapped[str] = mapped_column(String(100))
    location: Mapped[str | None] = mapped_column(String(100))

    is_online: Mapped[bool] = mapped_column(default=False, server_default="false")
    last_seen_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class SensorReading(Base):
    __tablename__ = "sensor_readings"
    __table_args__ = (
        # One constraint, two jobs:
        # 1. MQTT QoS 1 may deliver a message twice. The database refuses the copy.
        # 2. PostgreSQL backs it with an index on (device, time), which is exactly
        #    what "readings for device X between A and B" needs to be fast.
        UniqueConstraint("device_pk", "recorded_at", name="uq_reading_device_time"),
    )

    # This table grows forever, so use a 64-bit key.
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    # ON DELETE CASCADE: deleting a device deletes its readings inside PostgreSQL.
    device_pk: Mapped[int] = mapped_column(ForeignKey("devices.id", ondelete="CASCADE"))
    temperature: Mapped[float]
    humidity: Mapped[float]
    # When the sensor took the reading, which may be earlier than when it arrived.
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
