import datetime
from typing import List

from sqlalchemy import DateTime, func, ForeignKey, Column, Integer, String, Float, JSON, PickleType
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


class Base(DeclarativeBase):
    ...


class User(Base):
    __tablename__ = 'user'

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(nullable=False)
    username: Mapped[str] = mapped_column(nullable=True)

    contact_data: Mapped[dict] = mapped_column(JSON, nullable=True, default=dict)

    reg_date: Mapped[datetime.datetime] = mapped_column(nullable=False, server_default=func.now())


class Product(Base):
    __tablename__ = 'product'

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    title: Mapped[str] = mapped_column(nullable=False)
    description: Mapped[str] = mapped_column(nullable=True)
    category_id: Mapped[int] = mapped_column(nullable=False)
    photo_id: Mapped[int] = mapped_column(nullable=True)
    price: Mapped[float] = mapped_column(nullable=False)


class Category(Base):
    __tablename__ = 'category'

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(nullable=False)
    description: Mapped[str] = mapped_column(nullable=True)


class Order(Base):
    __tablename__ = 'order'

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)

    products: Mapped[dict] = mapped_column(JSON, nullable=False)

    amount: Mapped[float] = mapped_column(nullable=False)
    payment_link: Mapped[str] = mapped_column(nullable=True)
    payment_id: Mapped[str] = mapped_column(nullable=True)
    status: Mapped[str] = mapped_column(nullable=False, default="pending")
    discount_percent: Mapped[float] = mapped_column(nullable=True)
    promo_id: Mapped[int] = mapped_column(nullable=True)
    user_id: Mapped[int] = mapped_column(nullable=False)

    created_at: Mapped[datetime.datetime] = mapped_column(nullable=False, server_default=func.now())
    paid_at: Mapped[datetime.datetime] = mapped_column(nullable=True)


class Cart(Base):
    __tablename__ = "cart"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("user.user_id"), nullable=False)
    products: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)
    promo_id: Mapped[int] = mapped_column(nullable=True)
    created_at: Mapped[datetime.datetime] = mapped_column(nullable=False, server_default=func.now())


class PromoCode(Base):
    __tablename__ = "promocodes"

    id = Column(Integer, primary_key=True)
    code = Column(String, unique=True, nullable=False)
    discount_percent = Column(Float, nullable=False)
    used_by = Column(JSON, default=list)
    created_at = Column(DateTime, default=datetime.datetime.utcnow)
    activations = Column(Integer, default=0)
    max_activations = Column(Integer, nullable=True)


class Settings(Base):
    __tablename__ = "settings"

    id = Column(Integer, primary_key=True)
    key = Column(String, unique=True, nullable=False)
    value = Column(String, nullable=False)


class Settings(Base):
    __tablename__ = "settings"

    id = Column(Integer, primary_key=True)
    key = Column(String, unique=True, nullable=False)
    value = Column(String, nullable=False)

