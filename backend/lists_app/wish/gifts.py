"""Christmas gift lists, served by wish-api under /api/gifts.

Everyone on the gift lists sees every list for a year. You edit only your own items, and you can claim
("I'll get this") someone else's item. Claims are never shown to the item's owner, so presents stay a
surprise. lists-web decides who may reach /api/gifts at all (users with the gifts flag).
"""
from __future__ import annotations

from datetime import datetime
from decimal import Decimal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import case, select
from sqlalchemy.orm import Session

from ..auth import current_user
from ..db import get_session, utcnow
from .models import PRIORITIES, GiftItem
from .preview import PreviewError, fetch_preview

router = APIRouter(prefix="/api/gifts", tags=["gifts"])


def current_year() -> int:
    return utcnow().year


class GiftOut(BaseModel):
    id: int
    owner: str
    year: int
    title: str
    url: str
    image_url: str
    price: Decimal | None
    currency: str
    priority: str
    notes: str
    claimed_by: str
    claimed_at: datetime | None
    created_at: datetime


def _out(item: GiftItem, user: str) -> GiftOut:
    mine = item.owner == user
    return GiftOut(
        id=item.id, owner=item.owner, year=item.year, title=item.title, url=item.url, image_url=item.image_url,
        price=item.price, currency=item.currency, priority=item.priority, notes=item.notes,
        claimed_by="" if mine else item.claimed_by, claimed_at=None if mine else item.claimed_at,
        created_at=item.created_at,
    )


def _prio(v: str | None) -> str | None:
    if v is not None and v not in PRIORITIES:
        raise ValueError(f"priority must be one of {PRIORITIES}")
    return v


class GiftIn(BaseModel):
    title: str = Field(min_length=1, max_length=300)
    url: str = ""
    image_url: str = ""
    price: Decimal | None = Field(default=None, ge=0)
    currency: str = "USD"
    priority: str = "med"
    notes: str = ""
    year: int | None = Field(default=None, ge=2000, le=2100)

    @field_validator("priority")
    @classmethod
    def _p(cls, v):
        return _prio(v)


class GiftPatch(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=300)
    url: str | None = None
    image_url: str | None = None
    price: Decimal | None = Field(default=None, ge=0)
    currency: str | None = None
    priority: str | None = None
    notes: str | None = None

    @field_validator("priority")
    @classmethod
    def _p(cls, v):
        return _prio(v)


class PreviewIn(BaseModel):
    url: str


def _get(db: Session, item_id: int) -> GiftItem:
    item = db.get(GiftItem, item_id)
    if not item:
        raise HTTPException(404, "item not found")
    return item


def _own(db: Session, item_id: int, user: str) -> GiftItem:
    item = _get(db, item_id)
    if item.owner != user:
        raise HTTPException(403, "you can only change your own list")
    return item


@router.get("", response_model=list[GiftOut])
def list_items(year: int | None = None, db: Session = Depends(get_session), user: str = Depends(current_user)):
    order = case({"high": 0, "med": 1, "low": 2}, value=GiftItem.priority)
    stmt = (select(GiftItem).where(GiftItem.year == (year or current_year()))
            .order_by(GiftItem.owner, order, GiftItem.created_at.desc()))
    return [_out(i, user) for i in db.scalars(stmt)]


@router.get("/years", response_model=list[int])
def years(db: Session = Depends(get_session), _: str = Depends(current_user)):
    found = set(db.scalars(select(GiftItem.year).distinct()))
    return sorted(found | {current_year()}, reverse=True)


@router.post("", response_model=GiftOut)
def create_item(body: GiftIn, db: Session = Depends(get_session), user: str = Depends(current_user)):
    data = body.model_dump()
    data["year"] = data["year"] or current_year()
    item = GiftItem(**data, owner=user, created_by=user, updated_by=user)
    db.add(item)
    db.commit()
    db.refresh(item)
    return _out(item, user)


@router.post("/preview")
def preview(body: PreviewIn, _: str = Depends(current_user)):
    try:
        p = fetch_preview(body.url)
    except PreviewError as exc:
        raise HTTPException(422, str(exc)) from exc
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(502, f"could not read that page: {exc.__class__.__name__}") from exc
    return {"title": p.title, "image_url": p.image_url, "price": p.price, "currency": p.currency}


@router.patch("/{item_id}", response_model=GiftOut)
def update_item(item_id: int, body: GiftPatch, db: Session = Depends(get_session), user: str = Depends(current_user)):
    item = _own(db, item_id, user)
    for k, v in body.model_dump(exclude_unset=True).items():
        setattr(item, k, v)
    item.updated_by = user
    db.commit()
    db.refresh(item)
    return _out(item, user)


@router.delete("/{item_id}", status_code=204)
def delete_item(item_id: int, db: Session = Depends(get_session), user: str = Depends(current_user)):
    db.delete(_own(db, item_id, user))
    db.commit()


@router.post("/{item_id}/claim", response_model=GiftOut)
def claim(item_id: int, db: Session = Depends(get_session), user: str = Depends(current_user)):
    item = _get(db, item_id)
    if item.owner == user:
        raise HTTPException(403, "you can't claim your own item")
    if item.claimed_by and item.claimed_by != user:
        raise HTTPException(409, "someone else is already getting this")
    if not item.claimed_by:
        item.claimed_by, item.claimed_at = user, utcnow()
        db.commit()
        db.refresh(item)
    return _out(item, user)


@router.delete("/{item_id}/claim", response_model=GiftOut)
def unclaim(item_id: int, db: Session = Depends(get_session), user: str = Depends(current_user)):
    item = _get(db, item_id)
    if item.claimed_by != user:
        raise HTTPException(403, "only the person who claimed it can undo that")
    item.claimed_by, item.claimed_at = "", None
    db.commit()
    db.refresh(item)
    return _out(item, user)
