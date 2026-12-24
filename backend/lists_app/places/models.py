from __future__ import annotations

from datetime import date, datetime

from sqlalchemy import Date, DateTime, Float, ForeignKey, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from ..db import Audited, Base

STATUSES = ("want", "been")
SOURCES = ("manual", "share", "maps_sync", "takeout")


class Place(Audited, Base):
    __tablename__ = "places"
    __table_args__ = {"schema": "places"}

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(300))
    address: Mapped[str] = mapped_column(String(500), default="")
    lat: Mapped[float | None] = mapped_column(Float, nullable=True)
    lng: Mapped[float | None] = mapped_column(Float, nullable=True)
    category: Mapped[str] = mapped_column(String(120), default="")
    google_place_id: Mapped[str | None] = mapped_column(String(200), unique=True, nullable=True)
    google_cid: Mapped[str | None] = mapped_column(String(100), unique=True, nullable=True)
    maps_url: Mapped[str] = mapped_column(String(1000), default="")
    website: Mapped[str] = mapped_column(String(1000), default="")
    google_rating: Mapped[float | None] = mapped_column(Float, nullable=True)
    price_level: Mapped[str] = mapped_column(String(40), default="")
    hours: Mapped[str] = mapped_column(Text, default="")  # newline-separated weekday descriptions
    status: Mapped[str] = mapped_column(String(10), default="want")
    rating: Mapped[int | None] = mapped_column(Integer, nullable=True)
    notes: Mapped[str] = mapped_column(Text, default="")
    visited_on: Mapped[date | None] = mapped_column(Date, nullable=True)
    source: Mapped[str] = mapped_column(String(20), default="manual")

    tags: Mapped[list[PlaceTag]] = relationship(
        back_populates="place", cascade="all, delete-orphan", lazy="selectin", order_by="PlaceTag.tag"
    )


class PlaceTag(Base):
    __tablename__ = "place_tags"
    __table_args__ = (UniqueConstraint("place_id", "tag"), {"schema": "places"})

    id: Mapped[int] = mapped_column(primary_key=True)
    place_id: Mapped[int] = mapped_column(ForeignKey("places.places.id", ondelete="CASCADE"))
    tag: Mapped[str] = mapped_column(String(60))
    place: Mapped[Place] = relationship(back_populates="tags")


class MapsSyncSource(Audited, Base):
    __tablename__ = "maps_sync_sources"
    __table_args__ = {"schema": "places"}

    id: Mapped[int] = mapped_column(primary_key=True)
    share_url: Mapped[str] = mapped_column(String(1000))
    list_name: Mapped[str] = mapped_column(String(300), default="")
    last_checked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    last_status: Mapped[str] = mapped_column(String(20), default="never")  # never | ok | error
    last_error: Mapped[str] = mapped_column(Text, default="")
    last_added: Mapped[int] = mapped_column(Integer, default=0)


TABLES = [Place, PlaceTag, MapsSyncSource]
