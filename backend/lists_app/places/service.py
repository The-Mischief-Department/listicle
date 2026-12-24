"""Places logic shared by the API and the maps-sync job."""
from __future__ import annotations

import csv
import io
import logging
import re
from dataclasses import dataclass

from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from ..db import utcnow
from .google import PlaceInfo, PlacesClient
from .maps_list import ListedPlace, MapsListClient, MapsListError
from .models import MapsSyncSource, Place, PlaceTag

log = logging.getLogger(__name__)
URL_RE = re.compile(r"https?://\S+")


def apply_info(place: Place, info: PlaceInfo, overwrite_name: bool = False) -> None:
    if overwrite_name or not place.name:
        place.name = info.name or place.name
    place.google_place_id = info.google_place_id or place.google_place_id
    place.address = info.address or place.address
    place.lat = info.lat if info.lat is not None else place.lat
    place.lng = info.lng if info.lng is not None else place.lng
    place.category = info.category or place.category
    place.maps_url = info.maps_url or place.maps_url
    place.website = info.website or place.website
    place.google_rating = info.google_rating if info.google_rating is not None else place.google_rating
    place.price_level = info.price_level or place.price_level
    if info.hours:
        place.hours = "\n".join(info.hours)


def find_existing(db: Session, google_place_id: str | None, cid: str | None) -> Place | None:
    conds = []
    if google_place_id:
        conds.append(Place.google_place_id == google_place_id)
    if cid:
        conds.append(Place.google_cid == cid)
    if not conds:
        return None
    return db.scalars(select(Place).where(or_(*conds))).first()


def set_tags(place: Place, tags: list[str]) -> None:
    clean = sorted({t.strip().lower() for t in tags if t and t.strip()})
    existing = {t.tag: t for t in place.tags}
    place.tags = [existing.get(t) or PlaceTag(tag=t) for t in clean]


@dataclass
class AddResult:
    place: Place
    created: bool


def add_place(
    db: Session,
    gclient: PlacesClient,
    user: str,
    *,
    name: str,
    address: str = "",
    google_place_id: str | None = None,
    maps_url: str = "",
    notes: str = "",
    category: str = "",
    tags: list[str] | None = None,
    status: str = "want",
    source: str = "manual",
    cid: str | None = None,
    lat: float | None = None,
    lng: float | None = None,
    enrich: bool = True,
) -> AddResult:
    """Create a place, or return the existing one with the same Google id."""
    info: PlaceInfo | None = None
    if enrich and gclient.enabled:
        try:
            if google_place_id:
                info = gclient.details(google_place_id)
            if info is None and name:
                hits = gclient.search(f"{name} {address}".strip(), limit=1)
                info = hits[0] if hits else None
        except Exception as exc:  # enrichment is best effort
            log.warning("Places enrichment failed for %r: %s", name, exc)
    gid = (info.google_place_id if info else None) or google_place_id
    existing = find_existing(db, gid, cid)
    if existing:
        return AddResult(existing, False)
    place = Place(
        name=name.strip(),
        address=address,
        google_place_id=gid,
        google_cid=cid,
        maps_url=maps_url,
        notes=notes,
        category=category,
        status=status,
        source=source,
        lat=lat,
        lng=lng,
        created_by=user,
        updated_by=user,
    )
    if info:
        apply_info(place, info, overwrite_name=not name.strip())
    if not place.name:
        place.name = "Untitled place"
    set_tags(place, tags or [])
    db.add(place)
    db.commit()
    db.refresh(place)
    return AddResult(place, True)


def parse_share(title: str, text: str, url: str) -> tuple[str, str, str]:
    """(name, address, maps_url) from what Google Maps hands the share sheet.

    Android sends text like "Joe's Pizza\n7 Carmine St, New York\nhttps://maps.app.goo.gl/abc".
    """
    blob = "\n".join(x for x in (title, text, url) if x)
    urls = URL_RE.findall(blob)
    maps_url = url or (urls[0] if urls else "")
    lines = [ln.strip() for ln in URL_RE.sub("", blob).splitlines() if ln.strip()]
    lines = [ln for ln in lines if ln.lower() not in {"google maps", "shared from google maps"}]
    name = lines[0] if lines else ""
    address = lines[1] if len(lines) > 1 else ""
    return name, address, maps_url


def import_takeout_csv(db: Session, gclient: PlacesClient, user: str, content: bytes, list_tag: str = "") -> dict:
    """Google Takeout > Saved: one CSV per list with Title, Note, URL columns."""
    text = content.decode("utf-8-sig", errors="replace")
    reader = csv.DictReader(io.StringIO(text))
    added = skipped = 0
    for row in reader:
        row = {(k or "").strip().lower(): (v or "").strip() for k, v in row.items()}
        title = row.get("title", "")
        if not title:
            skipped += 1
            continue
        res = add_place(
            db,
            gclient,
            user,
            name=title,
            notes=row.get("note", "") or row.get("comment", ""),
            maps_url=row.get("url", ""),
            tags=[list_tag] if list_tag else [],
            source="takeout",
        )
        if res.created:
            added += 1
        else:
            skipped += 1
    return {"added": added, "skipped": skipped}


def run_sync_source(db: Session, gclient: PlacesClient, mclient: MapsListClient, src: MapsSyncSource) -> int:
    """Import new places from one shared Google Maps list. Never deletes."""
    src.last_checked_at = utcnow()
    try:
        mlist = mclient.fetch(src.share_url)
    except (MapsListError, Exception) as exc:  # noqa: BLE001 - any failure is reported, not raised
        src.last_status = "error"
        src.last_error = str(exc)[:1000] or exc.__class__.__name__
        src.last_added = 0
        db.commit()
        log.error("maps-sync failed for source %s: %s", src.id, src.last_error)
        return 0
    if mlist.title:
        src.list_name = mlist.title
    owner = src.created_by or "maps-sync"
    added = 0
    for lp in mlist.places:
        if find_existing(db, lp.google_place_id, lp.cid):
            continue
        res = add_place(
            db,
            gclient,
            owner,
            name=lp.name,
            address=lp.address,
            google_place_id=lp.google_place_id,
            cid=lp.cid,
            lat=lp.lat,
            lng=lp.lng,
            notes=lp.note,
            source="maps_sync",
        )
        if res.created:
            if not res.place.google_cid and lp.cid:
                res.place.google_cid = lp.cid
                db.commit()
            added += 1
    src.last_status = "ok"
    src.last_error = ""
    src.last_added = added
    db.commit()
    return added


def listed_to_dict(lp: ListedPlace) -> dict:
    return lp.__dict__.copy()
