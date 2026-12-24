"""Shopping lists. This API is also the contract HouseholdHub will call later."""
from __future__ import annotations

from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..auth import current_user
from ..db import get_session, utcnow
from .models import ShoppingItem, ShoppingList

router = APIRouter(prefix="/api/shopping", tags=["shopping"])


class ItemOut(BaseModel):
    id: int
    list_id: int
    text: str
    quantity: str
    category: str
    position: int
    checked: bool
    checked_at: datetime | None
    checked_by: str
    created_by: str

    @classmethod
    def of(cls, i: ShoppingItem) -> "ItemOut":
        return cls(id=i.id, list_id=i.list_id, text=i.text, quantity=i.quantity, category=i.category,
                   position=i.position, checked=i.checked_at is not None, checked_at=i.checked_at,
                   checked_by=i.checked_by, created_by=i.created_by)


class ListOut(BaseModel):
    id: int
    name: str
    store: str
    archived: bool
    open_count: int
    items: list[ItemOut]

    @classmethod
    def of(cls, sl: ShoppingList) -> "ListOut":
        items = [ItemOut.of(i) for i in sl.items]
        return cls(id=sl.id, name=sl.name, store=sl.store, archived=sl.archived,
                   open_count=sum(1 for i in items if not i.checked), items=items)


class ListIn(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    store: str = ""


class ListPatch(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=120)
    store: str | None = None
    archived: bool | None = None


class ItemIn(BaseModel):
    text: str = Field(min_length=1, max_length=300)
    quantity: str = ""
    category: str = ""


class ItemPatch(BaseModel):
    text: str | None = Field(default=None, min_length=1, max_length=300)
    quantity: str | None = None
    category: str | None = None
    checked: bool | None = None
    position: int | None = None


class ReorderIn(BaseModel):
    item_ids: list[int]


def _list(db: Session, list_id: int) -> ShoppingList:
    sl = db.get(ShoppingList, list_id)
    if not sl:
        raise HTTPException(404, "list not found")
    return sl


def _item(db: Session, list_id: int, item_id: int) -> ShoppingItem:
    item = db.get(ShoppingItem, item_id)
    if not item or item.list_id != list_id:
        raise HTTPException(404, "item not found")
    return item


@router.get("/lists", response_model=list[ListOut])
def lists(include_archived: bool = False, db: Session = Depends(get_session), _: str = Depends(current_user)):
    stmt = select(ShoppingList).order_by(ShoppingList.archived, ShoppingList.updated_at.desc())
    if not include_archived:
        stmt = stmt.where(ShoppingList.archived.is_(False))
    return [ListOut.of(sl) for sl in db.scalars(stmt)]


@router.post("/lists", response_model=ListOut)
def create_list(body: ListIn, db: Session = Depends(get_session), user: str = Depends(current_user)):
    sl = ShoppingList(name=body.name.strip(), store=body.store, created_by=user, updated_by=user)
    db.add(sl)
    db.commit()
    db.refresh(sl)
    return ListOut.of(sl)


@router.get("/lists/{list_id}", response_model=ListOut)
def get_list(list_id: int, db: Session = Depends(get_session), _: str = Depends(current_user)):
    return ListOut.of(_list(db, list_id))


@router.patch("/lists/{list_id}", response_model=ListOut)
def update_list(list_id: int, body: ListPatch, db: Session = Depends(get_session), user: str = Depends(current_user)):
    sl = _list(db, list_id)
    for k, v in body.model_dump(exclude_unset=True).items():
        setattr(sl, k, v)
    sl.updated_by = user
    db.commit()
    db.refresh(sl)
    return ListOut.of(sl)


@router.delete("/lists/{list_id}", status_code=204)
def delete_list(list_id: int, db: Session = Depends(get_session), _: str = Depends(current_user)):
    db.delete(_list(db, list_id))
    db.commit()


@router.post("/lists/{list_id}/items", response_model=ItemOut)
def add_item(list_id: int, body: ItemIn, db: Session = Depends(get_session), user: str = Depends(current_user)):
    sl = _list(db, list_id)
    last = db.scalar(select(func.max(ShoppingItem.position)).where(ShoppingItem.list_id == list_id))
    item = ShoppingItem(list_id=sl.id, text=body.text.strip(), quantity=body.quantity, category=body.category,
                        position=(last or 0) + 1, created_by=user, updated_by=user)
    db.add(item)
    sl.updated_at = utcnow()
    db.commit()
    db.refresh(item)
    return ItemOut.of(item)


@router.patch("/lists/{list_id}/items/{item_id}", response_model=ItemOut)
def update_item(list_id: int, item_id: int, body: ItemPatch, db: Session = Depends(get_session),
                user: str = Depends(current_user)):
    item = _item(db, list_id, item_id)
    data = body.model_dump(exclude_unset=True)
    checked = data.pop("checked", None)
    for k, v in data.items():
        setattr(item, k, v)
    if checked is True and item.checked_at is None:
        item.checked_at, item.checked_by = utcnow(), user
    elif checked is False:
        item.checked_at, item.checked_by = None, ""
    item.updated_by = user
    db.commit()
    db.refresh(item)
    return ItemOut.of(item)


@router.delete("/lists/{list_id}/items/{item_id}", status_code=204)
def delete_item(list_id: int, item_id: int, db: Session = Depends(get_session), _: str = Depends(current_user)):
    db.delete(_item(db, list_id, item_id))
    db.commit()


@router.post("/lists/{list_id}/clear-checked", response_model=ListOut)
def clear_checked(list_id: int, db: Session = Depends(get_session), _: str = Depends(current_user)):
    sl = _list(db, list_id)
    for item in list(sl.items):
        if item.checked_at is not None:
            db.delete(item)
    db.commit()
    db.refresh(sl)
    return ListOut.of(sl)


@router.post("/lists/{list_id}/reorder", response_model=ListOut)
def reorder(list_id: int, body: ReorderIn, db: Session = Depends(get_session), _: str = Depends(current_user)):
    sl = _list(db, list_id)
    by_id = {i.id: i for i in sl.items}
    for pos, item_id in enumerate(body.item_ids, start=1):
        if item_id in by_id:
            by_id[item_id].position = pos
    db.commit()
    db.refresh(sl)
    return ListOut.of(sl)
