from __future__ import annotations

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text

from lists_app.apps import create_gateway_app
from lists_app.config import Settings

from .conftest import TAYLOR, settings

PARENTS = "parents@example.com"
SIS = "sis@example.com"
GUEST = "ian@example.com"
USERS = f"{TAYLOR}:Taylor:gifts,{GUEST}:Guest,{PARENTS}:Mom & Dad:family,{SIS}:Sis:family"


@pytest.fixture
def app(tmp_path):
    return create_gateway_app("all", settings(tmp_path, users=USERS))


def as_user(app, email):
    """Dev mode acts as DEV_USER_EMAIL; switch who that is on the (frozen) settings object."""
    object.__setattr__(app.state.settings, "dev_user_email", email)
    return TestClient(app)


def test_parse_user_flags():
    s = Settings(users=f"a@x.com:A, b@x.com:B:gifts, c@x.com:C:family, d@x.com")
    got = {u.email: (u.name, u.role, u.gifts) for u in s.parsed_users()}
    assert got == {"a@x.com": ("A", "full", False), "b@x.com": ("B", "full", True),
                   "c@x.com": ("C", "family", True), "d@x.com": ("d", "full", False)}
    with pytest.raises(ValueError):
        Settings(users="a@x.com:A:admin").parsed_users()


def test_family_sees_only_gifts(app):
    c = as_user(app, PARENTS)
    me = c.get("/api/me").json()
    assert me["role"] == "family" and me["gifts"] is True
    assert {u["email"] for u in me["users"]} == {TAYLOR, PARENTS, SIS}  # Guest is not on the gift lists
    for path in ("/api/places", "/api/wish", "/api/shopping/lists", "/api/places/tags"):
        assert c.get(path).status_code == 403, path
    assert c.post("/api/shopping/lists", json={"name": "x"}).status_code == 403
    assert c.get("/api/gifts").status_code == 200
    assert c.get("/api/giftsx").status_code == 403


def test_non_gift_user_cannot_see_gifts(app):
    c = as_user(app, GUEST)
    assert c.get("/api/gifts").status_code == 403
    assert c.get("/api/wish").status_code == 200
    assert c.get("/api/me").json()["role"] == "full"


def test_gift_lists_and_secret_claims(app):
    c = as_user(app, SIS)
    sock = c.post("/api/gifts", json={"title": "Wool socks", "priority": "high"}).json()
    assert sock["owner"] == SIS
    as_user(app, TAYLOR)
    mine = c.post("/api/gifts", json={"title": "Headphones", "price": "199"}).json()
    # Taylor can't edit or delete his sister's item, but can claim it.
    assert c.patch(f"/api/gifts/{sock['id']}", json={"title": "x"}).status_code == 403
    assert c.delete(f"/api/gifts/{sock['id']}").status_code == 403
    assert c.post(f"/api/gifts/{mine['id']}/claim").status_code == 403
    claimed = c.post(f"/api/gifts/{sock['id']}/claim").json()
    assert claimed["claimed_by"] == TAYLOR
    # Parents see Taylor's claim on the sister's item, and can't take it over.
    as_user(app, PARENTS)
    items = {i["title"]: i for i in c.get("/api/gifts").json()}
    assert set(items) == {"Wool socks", "Headphones"}
    assert items["Wool socks"]["claimed_by"] == TAYLOR
    assert c.post(f"/api/gifts/{sock['id']}/claim").status_code == 409
    assert c.delete(f"/api/gifts/{sock['id']}/claim").status_code == 403
    c.post(f"/api/gifts/{mine['id']}/claim")
    # The sister never sees who is getting her item.
    as_user(app, SIS)
    items = {i["title"]: i for i in c.get("/api/gifts").json()}
    assert items["Wool socks"]["claimed_by"] == "" and items["Wool socks"]["claimed_at"] is None
    assert items["Headphones"]["claimed_by"] == PARENTS
    assert c.patch(f"/api/gifts/{sock['id']}", json={"notes": "size M"}).json()["claimed_by"] == ""
    # Other years are separate.
    c.post("/api/gifts", json={"title": "Old", "year": 2020})
    assert [i["title"] for i in c.get("/api/gifts", params={"year": 2020}).json()] == ["Old"]
    assert 2020 in c.get("/api/gifts/years").json()
    assert c.delete(f"/api/gifts/{sock['id']}").status_code == 204


def test_old_users_table_gets_new_columns(tmp_path):
    url = f"sqlite:///{tmp_path}/old.db"
    eng = create_engine(url)
    with eng.begin() as conn:
        conn.execute(text("CREATE TABLE users (id INTEGER PRIMARY KEY, email VARCHAR(320) UNIQUE, display_name VARCHAR(120),"
                          " created_at DATETIME, updated_at DATETIME, created_by VARCHAR(320), updated_by VARCHAR(320))"))
        conn.execute(text("INSERT INTO users (email, display_name) VALUES ('taylor@example.com', 'Taylor')"))
    eng.dispose()
    app = create_gateway_app("all", settings(tmp_path, database_url=url, users=f"{TAYLOR}:Taylor:gifts"))
    with TestClient(app) as c:
        me = c.get("/api/me").json()
        assert me["role"] == "full" and me["gifts"] is True
