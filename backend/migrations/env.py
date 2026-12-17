"""Alembic entry point: connects to the database and applies migrations.

Create a new migration after changing models.py:
    alembic revision --autogenerate -m "describe the change"
Apply all pending migrations:
    alembic upgrade head
"""

import asyncio

from alembic import context
from sqlalchemy.engine import Connection
from sqlalchemy.ext.asyncio import create_async_engine
from sqlalchemy.pool import NullPool

from app.config import get_settings
from app.logging_config import configure_logging
from app.models import Base

configure_logging(get_settings().log_level)


def run_migrations(connection: Connection) -> None:
    context.configure(connection=connection, target_metadata=Base.metadata)
    with context.begin_transaction():
        context.run_migrations()


async def main() -> None:
    engine = create_async_engine(get_settings().database_url, poolclass=NullPool)
    async with engine.connect() as connection:
        # Alembic itself is synchronous, so run_sync bridges the two worlds.
        await connection.run_sync(run_migrations)
    await engine.dispose()


asyncio.run(main())
