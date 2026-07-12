import asyncio
from collections.abc import AsyncGenerator

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.orm import DeclarativeBase

from src.config import settings

engine = create_async_engine(settings.database_url, pool_pre_ping=True)
SessionLocal = async_sessionmaker(engine, expire_on_commit=False)


class Base(DeclarativeBase):
    pass


async def get_db() -> AsyncGenerator[AsyncSession, None]:
    async with SessionLocal() as session:
        yield session


# The async engine only connects lazily on first query, so a dead Postgres wouldn't
# surface until the first request/job — this process could sit "up" indefinitely
# against a broken DB. Ping it eagerly at startup, bounded, so a genuinely unreachable
# DB crashes the container instead of silently serving nothing.
async def wait_for_db(startup_timeout: float = 30.0) -> None:
    async def _ping() -> None:
        async with engine.connect() as conn:
            await conn.execute(text("SELECT 1"))

    await asyncio.wait_for(_ping(), timeout=startup_timeout)
