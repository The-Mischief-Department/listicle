from __future__ import annotations

from datetime import date, datetime

from fastapi import APIRouter, Depends, File, Form, HTTPException, Request, UploadFile
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..auth import current_user
from ..db import get_session
from .google import PlacesClient
from .maps_list import MapsListClient
from .models import STATUSES, MapsSyncSource, Place, PlaceTag
from . import service

router = APIRouter(prefix="/api/places", tags=["places"])


def gclient(request: Request) -> PlacesClient:
    return request.app.state.places_client


def mclient(request: Request) -> MapsListClient:
    return request.app.state.maps_list_client


class PlaceOut(BaseModel):
    id: int
    name: str
    address: str
    lat: float | None
    lng: float | None
    category: str
    google_place_id: str | None
    maps_url: str
    website: str
    google_rating: float | None
    price_level: str
    hours: list[str]
    status: str
    rating: int | None
    notes: str
    visited_on: date | None
    source: str
    tags: list[str]
    created_by: str
    updated_by: str
    created_at: datetime
    updated_at: datetime

    @classmethod
    def of(cls, p: Place) -> "PlaceOut":
        return cls(
            id=p.id,
            name=p.name,
            address=p.address,
            lat=p.lat,
            lng=p.lng,
            category=p.category,
            google_place_id=p.google_place_id,
            maps_url=p.maps_url or _maps_link(p),
            website=p.website,
            google_rating=p.google_rating,
            price_level=p.price_level,
            hours=[h for h in p.hours.split("\n") if h],
            status=p.status,
            rating=p.rating,
            notes=p.notes,
            visited_on=p.visited_on,
            source=p.source,
            tags=[t.tag for t in p.tags],
            created_by=p.created_by,
            updated_by=p.updated_by,
            created_at=p.created_at,
            updated_at=p.updated_at,
        )


def _maps_link(p: Place) -> str:
    from urllib.parse import quote

    q = quote(f"{p.name} {p.address}".strip())
    link = f"https://www.google.com/maps/search/?api=1&query={q}"
    if p.google_place_id:
        link += f"&query_place_id={p.google_place_id}"
    return link


class PlaceIn(BaseModel):
    name: str = ""
    address: str = ""
    google_place_id: str | None = None
    maps_url: str = ""
    notes: str = ""
    category: str = ""
    tags: list[str] = Field(default_factory=list)
    status: str = "want"

    @field_validator("status")
    @classmethod
    def _status(cls, v: str) -> str:
        if v not in STATUSES:
            raise ValueError(f"status must be one of {STATUSES}")
        return v


class PlacePatch(BaseModel):
    name: str | None = None
    address: str | None = None
    notes: str | None = None
    category: str | None = None
    tags: list[str] | None = None
    status: str | None = None
    rating: int | None = Field(default=None, ge=1, le=5)
    visited_on: date | None = None

    @field_validator("status")
    @classmethod
    def _status(cls, v: str | None) -> str | None:
        if v is not None and v not in STATUSES:
            raise ValueError(f"status must be one of {STATUSES}")
        return v


class VisitIn(BaseModel):
    rating: int | None = Field(default=None, ge=1, le=5)
    notes: str | None = None
    visited_on: date | None = None


class ShareIn(BaseModel):
    title: str = ""
    text: str = ""
    url: str = ""


class AddOut(BaseModel):
    place: PlaceOut
    created: bool


class SearchHit(BaseModel):
    google_place_id: str
    name: str
    address: str
    category: str
    google_rating: float | None


class SourceIn(BaseModel):
    share_url: str

    @field_validator("share_url")
    @classmethod
    def _url(cls, v: str) -> str:
        v = v.strip()
        if not v.startswith("https://"):
            raise ValueError("use the https share link from Google Maps")
        return v


class SourceOut(BaseModel):
    id: int
    share_url: str
    list_name: str
    last_checked_at: datetime | None
    last_status: str
    last_error: str
    last_added: int


def _get(db: Session, place_id: int) -> Place:
    p = db.get(Place, place_id)
    if not p:
        raise HTTPException(404, "place not found")
    return p


@router.get("", response_model=list[PlaceOut])
def list_places(status: str | None = None, tag: str | None = None, q: str | None = None,
                db: Session = Depends(get_session), _: str = Depends(current_user)):
    stmt = select(Place)
    if status:
        stmt = stmt.where(Place.status == status)
    if tag:
        stmt = stmt.where(Place.tags.any(PlaceTag.tag == tag.lower()))
    if q:
        like = f"%{q.lower()}%"
        from sqlalchemy import func, or_

        stmt = stmt.where(or_(func.lower(Place.name).like(like), func.lower(Place.address).like(like),
                              func.lower(Place.category).like(like), func.lower(Place.notes).like(like)))
    stmt = stmt.order_by(Place.created_at.desc())
    return [PlaceOut.of(p) for p in db.scalars(stmt)]


@router.get("/search", response_model=list[SearchHit])
def search_google(q: str, client: PlacesClient = Depends(gclient), _: str = Depends(current_user)):
    if not client.enabled:
        return []
    try:
        hits = client.search(q, limit=6)
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(502, f"Google Places search failed: {exc}") from exc
    return [SearchHit(google_place_id=h.google_place_id, name=h.name, address=h.address,
                      category=h.category, google_rating=h.google_rating) for h in hits]


@router.get("/tags", response_model=list[str])
def all_tags(db: Session = Depends(get_session), _: str = Depends(current_user)):
    return sorted(set(db.scalars(select(PlaceTag.tag))))


@router.post("", response_model=AddOut)
def create_place(body: PlaceIn, db: Session = Depends(get_session), user: str = Depends(current_user),
                 client: PlacesClient = Depends(gclient)):
    if not body.name.strip() and not body.google_place_id:
        raise HTTPException(422, "name or google_place_id required")
    res = service.add_place(db, client, user, name=body.name, address=body.address,
                            google_place_id=body.google_place_id, maps_url=body.maps_url, notes=body.notes,
                            category=body.category, tags=body.tags, status=body.status)
    return AddOut(place=PlaceOut.of(res.place), created=res.created)


@router.post("/share", response_model=AddOut)
def share_place(body: ShareIn, db: Session = Depends(get_session), user: str = Depends(current_user),
                client: PlacesClient = Depends(gclient)):
    name, address, maps_url = service.parse_share(body.title, body.text, body.url)
    if not name:
        raise HTTPException(422, "could not read a place name from the shared text")
    res = service.add_place(db, client, user, name=name, address=address, maps_url=maps_url, source="share")
    return AddOut(place=PlaceOut.of(res.place), created=res.created)


@router.post("/import/takeout")
async def import_takeout(file: UploadFile = File(...), tag: str = Form(""), db: Session = Depends(get_session),
                         user: str = Depends(current_user), client: PlacesClient = Depends(gclient)):
    content = await file.read()
    if len(content) > 2_000_000:
        raise HTTPException(413, "CSV too large")
    return service.import_takeout_csv(db, client, user, content, list_tag=tag)


@router.get("/sync-sources", response_model=list[SourceOut])
def list_sources(db: Session = Depends(get_session), _: str = Depends(current_user)):
    return [SourceOut.model_validate(s, from_attributes=True)
            for s in db.scalars(select(MapsSyncSource).order_by(MapsSyncSource.id))]


@router.post("/sync-sources", response_model=SourceOut)
def add_source(body: SourceIn, db: Session = Depends(get_session), user: str = Depends(current_user)):
    src = MapsSyncSource(share_url=body.share_url, created_by=user, updated_by=user)
    db.add(src)
    db.commit()
    db.refresh(src)
    return SourceOut.model_validate(src, from_attributes=True)


@router.delete("/sync-sources/{source_id}", status_code=204)
def delete_source(source_id: int, db: Session = Depends(get_session), _: str = Depends(current_user)):
    src = db.get(MapsSyncSource, source_id)
    if not src:
        raise HTTPException(404, "source not found")
    db.delete(src)
    db.commit()


@router.post("/sync-sources/{source_id}/run", response_model=SourceOut)
def run_source(source_id: int, db: Session = Depends(get_session), _: str = Depends(current_user),
               client: PlacesClient = Depends(gclient), mc: MapsListClient = Depends(mclient)):
    src = db.get(MapsSyncSource, source_id)
    if not src:
        raise HTTPException(404, "source not found")
    service.run_sync_source(db, client, mc, src)
    db.refresh(src)
    return SourceOut.model_validate(src, from_attributes=True)


@router.get("/{place_id}", response_model=PlaceOut)
def get_place(place_id: int, db: Session = Depends(get_session), _: str = Depends(current_user)):
    return PlaceOut.of(_get(db, place_id))


@router.patch("/{place_id}", response_model=PlaceOut)
def update_place(place_id: int, body: PlacePatch, db: Session = Depends(get_session),
                 user: str = Depends(current_user)):
    p = _get(db, place_id)
    data = body.model_dump(exclude_unset=True)
    tags = data.pop("tags", None)
    for k, v in data.items():
        setattr(p, k, v)
    if tags is not None:
        service.set_tags(p, tags)
    p.updated_by = user
    db.commit()
    db.refresh(p)
    return PlaceOut.of(p)


@router.post("/{place_id}/visit", response_model=PlaceOut)
def mark_visited(place_id: int, body: VisitIn, db: Session = Depends(get_session),
                 user: str = Depends(current_user)):
    p = _get(db, place_id)
    p.status = "been"
    p.visited_on = body.visited_on or date.today()
    if body.rating is not None:
        p.rating = body.rating
    if body.notes is not None:
        p.notes = body.notes
    p.updated_by = user
    db.commit()
    db.refresh(p)
    return PlaceOut.of(p)


@router.post("/{place_id}/refresh", response_model=PlaceOut)
def refresh_from_google(place_id: int, db: Session = Depends(get_session), user: str = Depends(current_user),
                        client: PlacesClient = Depends(gclient)):
    p = _get(db, place_id)
    if not client.enabled:
        raise HTTPException(503, "Google Places key not configured")
    info = client.details(p.google_place_id) if p.google_place_id else None
    if info is None:
        hits = client.search(f"{p.name} {p.address}".strip(), limit=1)
        info = hits[0] if hits else None
    if info is None:
        raise HTTPException(404, "Google found no match")
    other = service.find_existing(db, info.google_place_id, None)
    if other and other.id != p.id:
        raise HTTPException(409, f"already saved as place {other.id}")
    service.apply_info(p, info)
    p.updated_by = user
    db.commit()
    db.refresh(p)
    return PlaceOut.of(p)


@router.delete("/{place_id}", status_code=204)
def delete_place(place_id: int, db: Session = Depends(get_session), _: str = Depends(current_user)):
    db.delete(_get(db, place_id))
    db.commit()
