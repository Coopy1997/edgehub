"""Database engine and sessions.

Engine  = owns the pool of open connections. One per application.
Session = one unit of work (a transaction). One per request or MQTT message.
"""

from collections.abc import AsyncIterator
from typing import Annotated

from fastapi import Depends
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.config import get_settings

# pool_pre_ping tests a connection before using it, so a database restart does not
# leave us handing out dead connections.
engine = create_async_engine(get_settings().database_url, pool_pre_ping=True)

# expire_on_commit=False: by default SQLAlchemy reloads objects after a commit. In
# async code that hidden reload would raise an error, so we switch it off.
SessionFactory = async_sessionmaker(engine, expire_on_commit=False)


async def get_session() -> AsyncIterator[AsyncSession]:
    """FastAPI dependency: opens a session for a request and always closes it."""
    async with SessionFactory() as session:
        yield session


# Routes write `session: SessionDep`, and tests can swap in a different database.
SessionDep = Annotated[AsyncSession, Depends(get_session)]
