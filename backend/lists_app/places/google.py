"""Google Places API (New) client: text search and place details.

Docs: https://developers.google.com/maps/documentation/places/web-service/text-search
The key is a server key restricted to the Places API; the browser never sees it.
"""
from __future__ import annotations

from dataclasses import dataclass, field

import httpx

BASE = "https://places.googleapis.com/v1"
FIELDS = [
    "id",
    "displayName",
    "formattedAddress",
    "location",
    "primaryTypeDisplayName",
    "googleMapsUri",
    "websiteUri",
    "rating",
    "priceLevel",
    "regularOpeningHours.weekdayDescriptions",
]


@dataclass
class PlaceInfo:
    google_place_id: str
    name: str
    address: str = ""
    lat: float | None = None
    lng: float | None = None
    category: str = ""
    maps_url: str = ""
    website: str = ""
    google_rating: float | None = None
    price_level: str = ""
    hours: list[str] = field(default_factory=list)

    @classmethod
    def from_api(cls, p: dict) -> "PlaceInfo":
        loc = p.get("location") or {}
        price = (p.get("priceLevel") or "").removeprefix("PRICE_LEVEL_").replace("_", " ").lower()
        return cls(
            google_place_id=p.get("id", ""),
            name=(p.get("displayName") or {}).get("text", ""),
            address=p.get("formattedAddress", ""),
            lat=loc.get("latitude"),
            lng=loc.get("longitude"),
            category=(p.get("primaryTypeDisplayName") or {}).get("text", ""),
            maps_url=p.get("googleMapsUri", ""),
            website=p.get("websiteUri", ""),
            google_rating=p.get("rating"),
            price_level="" if price == "unspecified" else price,
            hours=(p.get("regularOpeningHours") or {}).get("weekdayDescriptions", []),
        )


class PlacesClient:
    def __init__(self, api_key: str, transport: httpx.BaseTransport | None = None):
        self.api_key = api_key
        self._client = httpx.Client(timeout=10, transport=transport)

    @property
    def enabled(self) -> bool:
        return bool(self.api_key)

    def _headers(self, mask: str) -> dict[str, str]:
        return {"X-Goog-Api-Key": self.api_key, "X-Goog-FieldMask": mask}

    def search(self, query: str, limit: int = 5) -> list[PlaceInfo]:
        if not self.enabled or not query.strip():
            return []
        mask = ",".join(f"places.{f}" for f in FIELDS)
        resp = self._client.post(
            f"{BASE}/places:searchText",
            headers=self._headers(mask),
            json={"textQuery": query, "pageSize": limit},
        )
        resp.raise_for_status()
        return [PlaceInfo.from_api(p) for p in resp.json().get("places", [])]

    def details(self, place_id: str) -> PlaceInfo | None:
        if not self.enabled or not place_id:
            return None
        resp = self._client.get(f"{BASE}/places/{place_id}", headers=self._headers(",".join(FIELDS)))
        if resp.status_code == 404:
            return None
        resp.raise_for_status()
        return PlaceInfo.from_api(resp.json())
