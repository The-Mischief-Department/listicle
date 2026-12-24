from __future__ import annotations

from datetime import datetime
from decimal import Decimal

from sqlalchemy import DateTime, Integer, Numeric, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from ..db import Audited, Base

PRIORITIES = ("low", "med", "high")


class WishItem(Audited, Base):
    __tablename__ = "wish_items"
    __table_args__ = {"schema": "wish"}

    id: Mapped[int] = mapped_column(primary_key=True)
    title: Mapped[str] = mapped_column(String(300))
    url: Mapped[str] = mapped_column(String(2000), default="")
    image_url: Mapped[str] = mapped_column(String(2000), default="")
    price: Mapped[Decimal | None] = mapped_column(Numeric(12, 2), nullable=True)
    currency: Mapped[str] = mapped_column(String(3), default="USD")
    priority: Mapped[str] = mapped_column(String(4), default="med")
    notes: Mapped[str] = mapped_column(Text, default="")
    bought_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    bought_by: Mapped[str] = mapped_column(String(320), default="")





class GiftItem(Audited, Base):
    """One item on a person's Christmas list. The owner never sees who claimed it."""

    __tablename__ = "gift_items"
    __table_args__ = {"schema": "wish"}

    id: Mapped[int] = mapped_column(primary_key=True)
    owner: Mapped[str] = mapped_column(String(320), index=True)
    year: Mapped[int] = mapped_column(Integer, index=True)
    title: Mapped[str] = mapped_column(String(300))
    url: Mapped[str] = mapped_column(String(2000), default="")
    image_url: Mapped[str] = mapped_column(String(2000), default="")
    price: Mapped[Decimal | None] = mapped_column(Numeric(12, 2), nullable=True)
    currency: Mapped[str] = mapped_column(String(3), default="USD")
    priority: Mapped[str] = mapped_column(String(4), default="med")
    notes: Mapped[str] = mapped_column(Text, default="")
    claimed_by: Mapped[str] = mapped_column(String(320), default="")
    claimed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
TABLES = [WishItem, GiftItem]
