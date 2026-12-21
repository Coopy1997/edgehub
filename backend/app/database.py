"""Database engine and sessions.

Engine  = owns the pool of open connections. One per application.
Session = one unit of work (a transaction). One per request or MQTT message.
"""

from collections.abc import AsyncIterator
from typing import Annotated

from fastapi import Depends
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.config import get_settings

# Check pooled connections after database restarts.
engine = create_async_engine(get_settings().database_url, pool_pre_ping=True)

# Avoid implicit async reloads after commit.
SessionFactory = async_sessionmaker(engine, expire_on_commit=False)


async def get_session() -> AsyncIterator[AsyncSession]:
    """FastAPI dependency: opens a session for a request and always closes it."""
    async with SessionFactory() as session:
        yield session


SessionDep = Annotated[AsyncSession, Depends(get_session)]
