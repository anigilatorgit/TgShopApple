from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession


from database.models import User, Category, Product


async def orm_add_object(obj, session: AsyncSession):
    """
    Добавляет объект в базу данных и сохраняет изменения.

    Args:
        obj: Экземпляр модели SQLAlchemy, который нужно добавить в базу данных.
        session (AsyncSession): Асинхронная сессия SQLAlchemy для работы с БД.

    Raises:
        SQLAlchemyError: Если произошла ошибка при добавлении или коммите.
    """
    session.add(obj)
    await session.commit()


async def orm_get_user(session: AsyncSession, user_id: int):
    """
    Получает пользователя по его идентификатору.

    Args:
        session (AsyncSession): Асинхронная сессия SQLAlchemy для работы с БД.
        user_id (int): Идентификатор пользователя (например, Telegram ID).

    Returns:
        User | None: Экземпляр модели User, если пользователь найден, иначе None.
    """
    query = select(User).where(User.user_id == user_id)
    result = await session.execute(query)
    return result.scalar()


async def orm_get_categories(session: AsyncSession):
    categories = (await session.execute(select(Category).order_by(Category.id))).scalars().all()
    return categories


async def orm_get_products_by_category(session: AsyncSession, category_id: int):
    result = await session.execute(select(Product).where(Product.category_id == category_id))
    return result.scalars().all()


async def orm_get_all_products(session: AsyncSession):
    result = await session.execute(select(Product))
    return result.scalars().all()
