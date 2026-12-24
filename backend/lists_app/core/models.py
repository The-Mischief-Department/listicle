from __future__ import annotations

from sqlalchemy import Boolean, String, false
from sqlalchemy.orm import Mapped, mapped_column

from ..db import Audited, Base


class User(Audited, Base):
    __tablename__ = "users"
    __table_args__ = {"schema": "core"}

    id: Mapped[int] = mapped_column(primary_key=True)
    email: Mapped[str] = mapped_column(String(320), unique=True)
    display_name: Mapped[str] = mapped_column(String(120))
    # "full": the whole app. "family": only the Christmas gift lists.
    role: Mapped[str] = mapped_column(String(16), default="full", server_default="full")
    # On the Christmas gift lists (has a list, sees the others').
    gifts: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false())


TABLES = [User]
