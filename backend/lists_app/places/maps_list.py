"""Read a shared Google Maps saved list.

Google has no API for saved lists, so this reads the same undocumented endpoint
the Maps web app uses for a shared list (approach from
github.com/ForceGT/gmaps-list-export, MIT). It may break when Google changes the
page; callers record the error and the app shows a banner.
"""
from __future__ import annotations

import json
import re
import secrets
import urllib.parse
from dataclasses import dataclass

import httpx

UA_SHORT = "Mozilla/5.0"  # a full browser UA breaks the maps.app.goo.gl redirect
UA = "Mozilla/5.0 (X11; Linux aarch64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/130 Safari/537.36"

_LIST_ID_PATTERNS = [
    re.compile(r"/placelists/list/([A-Za-z0-9_-]{10,})"),
    re.compile(r"!11m\d+!2s([A-Za-z0-9_-]{10,})"),
    re.compile(r"!2s([A-Za-z0-9_-]{16,})"),
]


class MapsListError(RuntimeError):
    pass


@dataclass
class ListedPlace:
    name: str
    address: str = ""
    lat: float | None = None
    lng: float | None = None
    cid: str | None = None
    google_place_id: str | None = None
    note: str = ""


@dataclass
class MapsList:
    title: str
    places: list[ListedPlace]


def extract_list_id(url: str) -> tuple[str | None, str | None]:
    """(list_id, token) from a resolved Google Maps list URL."""
    decoded = urllib.parse.unquote(url)
    token = urllib.parse.parse_qs(urllib.parse.urlparse(url).query).get("token", [None])[0]
    for pat in _LIST_ID_PATTERNS:
        m = pat.search(decoded)
        if m:
            return m.group(1), token
    return None, token


def _get(i: list, idx: int):
    return i[idx] if isinstance(i, list) and len(i) > idx else None


def parse_place(p: list) -> ListedPlace | None:
    info = _get(p, 1)
    name = _get(p, 2)
    if not name or not isinstance(info, list):
        return None
    latlng = _get(info, 5)
    lat = lng = None
    if isinstance(latlng, list) and len(latlng) >= 4:
        lat, lng = latlng[2], latlng[3]
    cid_raw = _get(info, 6)
    cid = f"{cid_raw[0]}:{cid_raw[1]}" if isinstance(cid_raw, list) and len(cid_raw) >= 2 else None
    note = _get(p, 3)
    return ListedPlace(
        name=str(name),
        address=str(_get(info, 4) or ""),
        lat=lat,
        lng=lng,
        cid=cid,
        google_place_id=_get(info, 7) if isinstance(_get(info, 7), str) else None,
        note=note if isinstance(note, str) else "",
    )


def parse_response(text: str) -> MapsList:
    if text.startswith(")]}'"):
        text = text[4:]
    try:
        data = json.loads(text)
        head = data[0]
    except (ValueError, IndexError, TypeError) as exc:
        raise MapsListError("Google returned an unexpected response for the list") from exc
    title = _get(head, 4) or ""
    raw = _get(head, 8) or []
    places = [lp for lp in (parse_place(p) for p in raw) if lp]
    return MapsList(title=str(title), places=places)


class MapsListClient:
    def __init__(self, transport: httpx.BaseTransport | None = None):
        self._client = httpx.Client(timeout=20, transport=transport)

    def resolve(self, share_url: str) -> str:
        """Follow maps.app.goo.gl / goo.gl short links to the full URL."""
        url = share_url.strip()
        for _ in range(6):
            host = urllib.parse.urlparse(url).netloc
            if host.endswith("google.com") and "/maps" in url:
                return url
            resp = self._client.get(url, headers={"User-Agent": UA_SHORT}, follow_redirects=False)
            loc = resp.headers.get("location")
            if not loc:
                return url
            url = urllib.parse.urljoin(url, loc)
        return url

    def fetch(self, share_url: str) -> MapsList:
        full = self.resolve(share_url)
        list_id, token = extract_list_id(full)
        if not list_id:
            raise MapsListError("Could not find a list id in that link. Use the list's Share link from Google Maps.")
        page = f"https://www.google.com/maps/placelists/list/{list_id}"
        if token:
            page += f"?token={token}"
        pb = (
            "!2e2!3e2!4i500!6m3"
            f"!1s{secrets.token_urlsafe(16)}"
            "!15i204459!28e2"
            f"!13s{urllib.parse.quote(page, safe='')}"
            "!16b1"
        )
        qs = urllib.parse.urlencode({"authuser": "0", "hl": "en", "gl": "us"})
        resp = self._client.get(
            f"https://www.google.com/maps/preview/entitylist/getlist?{qs}&pb={pb}",
            headers={"User-Agent": UA, "Accept-Language": "en-US,en;q=0.9"},
        )
        if resp.status_code != 200:
            raise MapsListError(f"Google returned HTTP {resp.status_code} for the list")
        return parse_response(resp.text)
