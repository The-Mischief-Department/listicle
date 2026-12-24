from __future__ import annotations

import json
import os

import httpx
import pytest
from fastapi.testclient import TestClient

from lists_app.apps import create_gateway_app
from lists_app.config import Settings
from lists_app.places.google import PlacesClient

TAYLOR = "taylor@example.com"
SAM = "sam@example.com"


PG_URL = os.environ.get("TEST_DATABASE_URL", "")


def _reset_pg() -> None:
    from sqlalchemy import create_engine, text

    eng = create_engine(PG_URL.replace("postgresql://", "postgresql+psycopg://", 1))
    with eng.begin() as conn:
        for schema in ("core", "places", "wish", "shopping"):
            conn.execute(text(f'DROP SCHEMA IF EXISTS "{schema}" CASCADE'))
    eng.dispose()


@pytest.fixture(autouse=True)
def _fresh_db():
    if PG_URL:
        _reset_pg()
    yield


def settings(tmp_path, **kw) -> Settings:
    base = dict(
        database_url=PG_URL or f"sqlite:///{tmp_path}/test.db",
        internal_token="",
        access_team_domain="",
        access_aud="",
        dev_user_email=TAYLOR,
        users=f"{TAYLOR}:Taylor,{SAM}:Sam",
        google_places_key="",
        static_dir=str(tmp_path / "static"),
    )
    base.update(kw)
    return Settings(**base)


GOOGLE_PLACE = {
    "id": "ChIJjoes",
    "displayName": {"text": "Joe's Pizza"},
    "formattedAddress": "7 Carmine St, New York, NY 10014",
    "location": {"latitude": 40.7305, "longitude": -74.0021},
    "primaryTypeDisplayName": {"text": "Pizza restaurant"},
    "googleMapsUri": "https://maps.google.com/?cid=1",
    "rating": 4.5,
    "priceLevel": "PRICE_LEVEL_INEXPENSIVE",
    "regularOpeningHours": {"weekdayDescriptions": ["Monday: 10 AM - 4 AM"]},
}


DUMPLING = {"id": "ChIJdumpling", "displayName": {"text": "Dumpling House"},
            "formattedAddress": "118 Eldridge St, New York, NY"}


def fake_google() -> PlacesClient:
    def handler(req: httpx.Request) -> httpx.Response:
        assert req.headers["X-Goog-Api-Key"] == "k"
        if req.url.path.endswith(":searchText"):
            q = json.loads(req.content)["textQuery"]
            if "nowhere" in q.lower():
                return httpx.Response(200, json={})
            if "dumpling" in q.lower():
                return httpx.Response(200, json={"places": [DUMPLING]})
            return httpx.Response(200, json={"places": [GOOGLE_PLACE]})
        if req.url.path.endswith("/places/ChIJjoes"):
            return httpx.Response(200, json=GOOGLE_PLACE)
        return httpx.Response(404, json={})

    return PlacesClient("k", transport=httpx.MockTransport(handler))


@pytest.fixture
def client(tmp_path):
    app = create_gateway_app("all", settings(tmp_path))
    with TestClient(app) as c:
        yield c


@pytest.fixture
def gclient(tmp_path):
    app = create_gateway_app("all", settings(tmp_path, google_places_key="k"))
    app.state.places_client = fake_google()
    with TestClient(app) as c:
        yield c
