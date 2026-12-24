from __future__ import annotations

from datetime import datetime

from sqlalchemy import Boolean, DateTime, ForeignKey, Integer, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from ..db import Audited, Base


class ShoppingList(Audited, Base):
    __tablename__ = "shopping_lists"
    __table_args__ = {"schema": "shopping"}

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(120))
    store: Mapped[str] = mapped_column(String(120), default="")
    archived: Mapped[bool] = mapped_column(Boolean, default=False)

    items: Mapped[list[ShoppingItem]] = relationship(
        back_populates="list", cascade="all, delete-orphan", lazy="selectin",
        order_by="(ShoppingItem.checked_at.is_not(None), ShoppingItem.position, ShoppingItem.id)",
    )


class ShoppingItem(Audited, Base):
    __tablename__ = "shopping_items"
    __table_args__ = {"schema": "shopping"}

    id: Mapped[int] = mapped_column(primary_key=True)
    list_id: Mapped[int] = mapped_column(ForeignKey("shopping.shopping_lists.id", ondelete="CASCADE"), index=True)
    text: Mapped[str] = mapped_column(String(300))
    quantity: Mapped[str] = mapped_column(String(40), default="")
    category: Mapped[str] = mapped_column(String(60), default="")
    position: Mapped[int] = mapped_column(Integer, default=0)
    checked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    checked_by: Mapped[str] = mapped_column(String(320), default="")

    list: Mapped[ShoppingList] = relationship(back_populates="items")


TABLES = [ShoppingList, ShoppingItem]
