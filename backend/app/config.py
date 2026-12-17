"""Application settings, read from environment variables.

Keeping configuration out of the code means the same Docker image can run on a
laptop, in CI and in production. pydantic-settings also validates the values, so
a typo like MQTT_PORT=abc stops the app at startup rather than failing later.
"""

from functools import lru_cache

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    # `database_url` is filled from DATABASE_URL, and so on (case-insensitive).
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    database_url: str = "postgresql+asyncpg://edgehub:edgehub@localhost:5432/edgehub"

    mqtt_host: str = "localhost"
    mqtt_port: int = 1883
    mqtt_username: str | None = None
    mqtt_password: str | None = None
    mqtt_client_id: str = "edgehub-backend"
    mqtt_reconnect_seconds: float = Field(default=3, gt=0)

    device_offline_after_seconds: int = Field(default=15, gt=0)
    status_check_interval_seconds: float = Field(default=5, gt=0)

    cors_origins: str = ""
    log_level: str = "INFO"

    @property
    def cors_origin_list(self) -> list[str]:
        """Turn "http://a.com, http://b.com" into a list."""
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]


@lru_cache
def get_settings() -> Settings:
    """Read the environment once and reuse the result."""
    return Settings()
