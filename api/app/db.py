from collections.abc import AsyncIterator
from functools import lru_cache

from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, create_async_engine

from app.config import get_settings


# Created on first use, not at import, so importing the app doesn't require DATABASE_URL.
@lru_cache
def get_engine() -> AsyncEngine:
    # A cloud database closes connections when it falls asleep. pre_ping checks a pooled connection before
    # reusing it and opens a new one if it is dead, so the first request after a quiet spell still works.
    return create_async_engine(get_settings().database_url, pool_pre_ping=True)


async def get_session() -> AsyncIterator[AsyncSession]:
    async with AsyncSession(get_engine()) as session:
        yield session
