from __future__ import annotations

from datetime import datetime
from decimal import Decimal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import case, select
from sqlalchemy.orm import Session

from ..auth import current_user
from ..db import get_session, utcnow
from .models import PRIORITIES, WishItem
from .preview import PreviewError, fetch_preview

router = APIRouter(prefix="/api/wish", tags=["wish"])


class WishOut(BaseModel):
    id: int
    title: str
    url: str
    image_url: str
    price: Decimal | None
    currency: str
    priority: str
    notes: str
    bought_at: datetime | None
    bought_by: str
    created_by: str
    created_at: datetime

    model_config = {"from_attributes": True}


def _prio(v: str | None) -> str | None:
    if v is not None and v not in PRIORITIES:
        raise ValueError(f"priority must be one of {PRIORITIES}")
    return v


class WishIn(BaseModel):
    title: str = Field(min_length=1, max_length=300)
    url: str = ""
    image_url: str = ""
    price: Decimal | None = Field(default=None, ge=0)
    currency: str = "USD"
    priority: str = "med"
    notes: str = ""

    @field_validator("priority")
    @classmethod
    def _p(cls, v):
        return _prio(v)


class WishPatch(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=300)
    url: str | None = None
    image_url: str | None = None
    price: Decimal | None = Field(default=None, ge=0)
    currency: str | None = None
    priority: str | None = None
    notes: str | None = None
    bought: bool | None = None

    @field_validator("priority")
    @classmethod
    def _p(cls, v):
        return _prio(v)


class PreviewIn(BaseModel):
    url: str


class PreviewOut(BaseModel):
    title: str
    image_url: str
    price: Decimal | None
    currency: str


def _get(db: Session, item_id: int) -> WishItem:
    item = db.get(WishItem, item_id)
    if not item:
        raise HTTPException(404, "item not found")
    return item


@router.get("", response_model=list[WishOut])
def list_items(include_bought: bool = False, db: Session = Depends(get_session), _: str = Depends(current_user)):
    order = case({"high": 0, "med": 1, "low": 2}, value=WishItem.priority)
    stmt = select(WishItem)
    if not include_bought:
        stmt = stmt.where(WishItem.bought_at.is_(None))
    stmt = stmt.order_by(WishItem.bought_at.is_not(None), order, WishItem.created_at.desc())
    return list(db.scalars(stmt))


@router.post("", response_model=WishOut)
def create_item(body: WishIn, db: Session = Depends(get_session), user: str = Depends(current_user)):
    item = WishItem(**body.model_dump(), created_by=user, updated_by=user)
    db.add(item)
    db.commit()
    db.refresh(item)
    return item


@router.post("/preview", response_model=PreviewOut)
def preview(body: PreviewIn, _: str = Depends(current_user)):
    try:
        p = fetch_preview(body.url)
    except PreviewError as exc:
        raise HTTPException(422, str(exc)) from exc
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(502, f"could not read that page: {exc.__class__.__name__}") from exc
    return PreviewOut(title=p.title, image_url=p.image_url, price=p.price, currency=p.currency)


@router.patch("/{item_id}", response_model=WishOut)
def update_item(item_id: int, body: WishPatch, db: Session = Depends(get_session), user: str = Depends(current_user)):
    item = _get(db, item_id)
    data = body.model_dump(exclude_unset=True)
    bought = data.pop("bought", None)
    for k, v in data.items():
        setattr(item, k, v)
    if bought is True and item.bought_at is None:
        item.bought_at, item.bought_by = utcnow(), user
    elif bought is False:
        item.bought_at, item.bought_by = None, ""
    item.updated_by = user
    db.commit()
    db.refresh(item)
    return item


@router.delete("/{item_id}", status_code=204)
def delete_item(item_id: int, db: Session = Depends(get_session), _: str = Depends(current_user)):
    db.delete(_get(db, item_id))
    db.commit()
