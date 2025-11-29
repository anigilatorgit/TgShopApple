from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from database.models import Base
import config


engine = create_async_engine(url=config.DB_LITE, echo=True)
session_maker = async_sessionmaker(bind=engine, class_=AsyncSession, expire_on_commit=False)


async def create_db():
    """Создаёт все таблицы в базе данных согласно описанным моделям SQLAlchemy."""

    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)


async def drop_db():
    """Удаляет все таблицы из базы данных, описанные в моделях SQLAlchemy."""

    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)