from __future__ import annotations

from lists_app.places.service import parse_share


def test_add_and_list_without_google(client):
    r = client.post("/api/places", json={"name": "Tiny Cafe", "tags": ["Brunch", "brunch ", "date night"]})
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["created"] is True
    p = body["place"]
    assert p["status"] == "want"
    assert p["tags"] == ["brunch", "date night"]
    assert p["created_by"] == "taylor@example.com"
    assert p["maps_url"].startswith("https://www.google.com/maps/search/")
    assert [x["name"] for x in client.get("/api/places").json()] == ["Tiny Cafe"]
    assert client.get("/api/places", params={"tag": "brunch"}).json()[0]["name"] == "Tiny Cafe"
    assert client.get("/api/places", params={"q": "tiny"}).json()
    assert client.get("/api/places", params={"status": "been"}).json() == []
    assert client.get("/api/places/tags").json() == ["brunch", "date night"]


def test_enrich_and_dedup(gclient):
    r1 = gclient.post("/api/places", json={"name": "joes pizza"}).json()
    assert r1["created"] is True
    p = r1["place"]
    assert p["google_place_id"] == "ChIJjoes"
    assert p["address"].startswith("7 Carmine")
    assert p["category"] == "Pizza restaurant"
    assert p["google_rating"] == 4.5
    assert p["price_level"] == "inexpensive"
    assert p["hours"] == ["Monday: 10 AM - 4 AM"]
    r2 = gclient.post("/api/places", json={"name": "Joe's Pizza Carmine"}).json()
    assert r2["created"] is False and r2["place"]["id"] == p["id"]
    assert len(gclient.get("/api/places").json()) == 1


def test_google_search_endpoint(gclient, client):
    hits = gclient.get("/api/places/search", params={"q": "pizza"}).json()
    assert hits[0]["google_place_id"] == "ChIJjoes"
    assert client.get("/api/places/search", params={"q": "pizza"}).json() == []


def test_visit_patch_delete(client):
    pid = client.post("/api/places", json={"name": "Bar"}).json()["place"]["id"]
    v = client.post(f"/api/places/{pid}/visit", json={"rating": 4, "notes": "great negroni"}).json()
    assert v["status"] == "been" and v["rating"] == 4 and v["visited_on"]
    assert client.post(f"/api/places/{pid}/visit", json={"rating": 9}).status_code == 422
    u = client.patch(f"/api/places/{pid}", json={"status": "want", "tags": ["drinks"]}).json()
    assert u["status"] == "want" and u["tags"] == ["drinks"]
    assert client.patch(f"/api/places/{pid}", json={"status": "nope"}).status_code == 422
    assert client.delete(f"/api/places/{pid}").status_code == 204
    assert client.get(f"/api/places/{pid}").status_code == 404


def test_parse_share_android_text():
    name, addr, url = parse_share("", "Joe's Pizza\n7 Carmine St, New York\nhttps://maps.app.goo.gl/abc123", "")
    assert (name, addr, url) == ("Joe's Pizza", "7 Carmine St, New York", "https://maps.app.goo.gl/abc123")
    name, addr, url = parse_share("Joe's Pizza", "", "https://maps.app.goo.gl/x")
    assert name == "Joe's Pizza" and url == "https://maps.app.goo.gl/x"


def test_share_endpoint(gclient):
    r = gclient.post("/api/places/share", json={"text": "Joe's Pizza\nhttps://maps.app.goo.gl/abc"}).json()
    assert r["created"] is True
    assert r["place"]["source"] == "share"
    assert r["place"]["google_place_id"] == "ChIJjoes"
    assert gclient.post("/api/places/share", json={"text": "https://maps.app.goo.gl/abc"}).status_code == 422


def test_takeout_import(client):
    csv = "Title,Note,URL,Comment\nTiny Cafe,try the cortado,https://www.google.com/maps/place/x,\n,,,\nBar Two,,,\n"
    r = client.post("/api/places/import/takeout", files={"file": ("Want to go.csv", csv, "text/csv")},
                    data={"tag": "want to go"})
    assert r.json() == {"added": 2, "skipped": 1}
    places = {p["name"]: p for p in client.get("/api/places").json()}
    assert places["Tiny Cafe"]["notes"] == "try the cortado"
    assert places["Tiny Cafe"]["tags"] == ["want to go"]
    assert places["Tiny Cafe"]["source"] == "takeout"
