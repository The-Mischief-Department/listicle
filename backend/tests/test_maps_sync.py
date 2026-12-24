from __future__ import annotations

import json

import httpx

from lists_app.apps import create_gateway_app
from lists_app.places.maps_list import MapsListClient, extract_list_id, parse_response

from .conftest import fake_google, settings


def _place(name, addr, lat, lng, cid, pid, note=None):
    return [None, [None, None, name, None, addr, [None, None, lat, lng], cid, pid], name, note]


LIST_JSON = [[None, None, None, None, "To try", None, None, None, [
    _place("Joe's Pizza", "7 Carmine St", 40.73, -74.0, ["0x1", "0x2"], "ChIJjoes", "slice"),
    _place("Dumpling House", "118 Eldridge St", 40.71, -73.99, ["0x3", "0x4"], None),
]]]
LIST_TEXT = ")]}'\n" + json.dumps(LIST_JSON)


def test_parse_response():
    ml = parse_response(LIST_TEXT)
    assert ml.title == "To try"
    assert [p.name for p in ml.places] == ["Joe's Pizza", "Dumpling House"]
    assert ml.places[0].cid == "0x1:0x2" and ml.places[0].google_place_id == "ChIJjoes"
    assert ml.places[0].note == "slice"
    assert ml.places[1].google_place_id is None


def test_extract_list_id():
    assert extract_list_id("https://www.google.com/maps/placelists/list/AbCdEfGhIjKlMnOp?g_ep=x")[0] == "AbCdEfGhIjKlMnOp"
    lid, _ = extract_list_id("https://www.google.com/maps/@/data=!3m1!4b1!4m3!11m2!2sQwErTyUiOpAsDfGh12!3e3")
    assert lid == "QwErTyUiOpAsDfGh12"
    assert extract_list_id("https://www.google.com/maps/place/Joe")[0] is None


def fake_maps(fail=False) -> MapsListClient:
    def handler(req: httpx.Request) -> httpx.Response:
        if req.url.host == "maps.app.goo.gl":
            return httpx.Response(302, headers={"location": "https://www.google.com/maps/placelists/list/AbCdEfGhIjKlMnOp"})
        if req.url.path == "/maps/preview/entitylist/getlist":
            assert "AbCdEfGhIjKlMnOp" in str(req.url)
            return httpx.Response(500 if fail else 200, text=LIST_TEXT)
        return httpx.Response(404)

    return MapsListClient(transport=httpx.MockTransport(handler))


def test_sync_imports_once_and_reports_errors(tmp_path):
    from fastapi.testclient import TestClient

    app = create_gateway_app("all", settings(tmp_path, google_places_key="k"))
    app.state.places_client = fake_google()
    app.state.maps_list_client = fake_maps()
    with TestClient(app) as c:
        # One place already saved by hand: the sync must not duplicate it.
        c.post("/api/places", json={"name": "Joe's Pizza"})
        src = c.post("/api/places/sync-sources", json={"share_url": "https://maps.app.goo.gl/xyz"}).json()
        assert c.post("/api/places/sync-sources", json={"share_url": "ftp://x"}).status_code == 422
        out = c.post(f"/api/places/sync-sources/{src['id']}/run").json()
        assert out["last_status"] == "ok" and out["list_name"] == "To try" and out["last_added"] == 1
        names = sorted(p["name"] for p in c.get("/api/places").json())
        assert names == ["Dumpling House", "Joe's Pizza"]
        dumpling = [p for p in c.get("/api/places").json() if p["name"] == "Dumpling House"][0]
        assert dumpling["source"] == "maps_sync" and dumpling["created_by"] == "taylor@example.com"
        again = c.post(f"/api/places/sync-sources/{src['id']}/run").json()
        assert again["last_added"] == 0
        assert len(c.get("/api/places").json()) == 2

        app.state.maps_list_client = fake_maps(fail=True)
        bad = c.post(f"/api/places/sync-sources/{src['id']}/run").json()
        assert bad["last_status"] == "error" and "500" in bad["last_error"]
        assert len(c.get("/api/places").json()) == 2
        assert c.delete(f"/api/places/sync-sources/{src['id']}").status_code == 204
