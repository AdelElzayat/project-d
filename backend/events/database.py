from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine
from sqlalchemy.orm import sessionmaker

from core.config import settings

database_url = settings.database_url or "sqlite+aiosqlite:///:memory:"
engine = create_async_engine(
    database_url,
    pool_pre_ping=True,
)

async_session_factory = sessionmaker(
    engine, class_=AsyncSession, expire_on_commit=False
)


async def get_db_session() -> AsyncSession:
    """Get an async database session."""
    async with async_session_factory() as session:
        yield session