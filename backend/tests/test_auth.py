from __future__ import annotations

import time

import httpx
import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import rsa
from fastapi.testclient import TestClient

from lists_app.apps import create_gateway_app, create_module_app
from lists_app.auth import AccessVerifier

from .conftest import settings

TEAM = "team.cloudflareaccess.com"
AUD = "aud123"


@pytest.fixture
def key():
    return rsa.generate_private_key(public_exponent=65537, key_size=2048)


def token(key, email, aud=AUD, iss=f"https://{TEAM}"):
    now = int(time.time())
    return jwt.encode({"email": email, "aud": aud, "iss": iss, "iat": now, "exp": now + 300}, key,
                      algorithm="RS256", headers={"kid": "k1"})


def access_app(tmp_path, key, **kw):
    s = settings(tmp_path, dev_user_email="", access_team_domain=TEAM, access_aud=AUD, **kw)
    app = create_gateway_app("all", s)
    return app, s


def patch_keys(monkeypatch, key):
    def load(self):
        self._keys = {"k1": key.public_key()}
        self._fetched = time.time()

    monkeypatch.setattr(AccessVerifier, "_load_keys", load)


def test_access_jwt_required_and_checked(tmp_path, key, monkeypatch):
    patch_keys(monkeypatch, key)
    app, _ = access_app(tmp_path, key)
    with TestClient(app) as c:
        assert c.get("/api/me").status_code == 401
        h = {"Cf-Access-Jwt-Assertion": token(key, "Sam@Example.com")}
        me = c.get("/api/me", headers=h).json()
        assert me["email"] == "sam@example.com" and len(me["users"]) == 2
        assert c.get("/api/me", headers={"Cf-Access-Jwt-Assertion": token(key, "stranger@x.com")}).status_code == 403
        assert c.get("/api/me", headers={"Cf-Access-Jwt-Assertion": token(key, "sam@example.com", aud="other")}).status_code == 401
        other = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        assert c.get("/api/me", headers={"Cf-Access-Jwt-Assertion": token(other, "sam@example.com")}).status_code == 401
        # The plain email header alone is never trusted.
        assert c.get("/api/me", headers={"Cf-Access-Authenticated-User-Email": "taylor@example.com"}).status_code == 401
        # Static files need no auth (Access already gates the hostname).
        assert c.get("/healthz").status_code == 200


def test_not_configured_is_503(tmp_path):
    app = create_gateway_app("all", settings(tmp_path, dev_user_email=""))
    with TestClient(app) as c:
        assert c.get("/api/places").status_code == 503


def test_module_requires_internal_token(tmp_path):
    s = settings(tmp_path, dev_user_email="", internal_token="secret")
    app = create_module_app("shopping", s)
    with TestClient(app) as c:
        assert c.get("/api/shopping/lists").status_code == 401
        assert c.get("/api/shopping/lists", headers={"X-Internal-Token": "nope", "X-Lists-User": "a"}).status_code == 401
        assert c.get("/api/shopping/lists", headers={"X-Internal-Token": "secret"}).status_code == 400
        ok = c.post("/api/shopping/lists", json={"name": "Hub"},
                    headers={"X-Internal-Token": "secret", "X-Lists-User": "householdhub"})
        assert ok.status_code == 200
        assert c.get("/healthz").status_code == 200


def test_gateway_proxies_to_module(tmp_path, key, monkeypatch):
    patch_keys(monkeypatch, key)
    s = settings(tmp_path, dev_user_email="", internal_token="secret", access_team_domain=TEAM, access_aud=AUD)
    module = create_module_app("shopping", s)
    gw = create_gateway_app("web", s)
    gw.state.proxy_client = httpx.AsyncClient(transport=httpx.ASGITransport(app=module), base_url="http://shopping-api:8000")
    h = {"Cf-Access-Jwt-Assertion": token(key, "taylor@example.com")}
    with TestClient(gw) as c:
        r = c.post("/api/shopping/lists", json={"name": "Groceries"}, headers=h)
        assert r.status_code == 200, r.text
        lid = r.json()["id"]
        item = c.post(f"/api/shopping/lists/{lid}/items", json={"text": "Milk"}, headers=h).json()
        assert item["created_by"] == "taylor@example.com"
        assert c.get("/api/shopping/lists", params={"include_archived": "true"}, headers=h).json()[0]["open_count"] == 1
        assert c.get("/api/nope/x", headers=h).status_code == 404
        assert c.get("/api/shopping/lists").status_code == 401


def test_spa_fallback(tmp_path):
    static = tmp_path / "static"
    static.mkdir()
    (static / "index.html").write_text("<html>lists</html>")
    (static / "app.js").write_text("console.log(1)")
    app = create_gateway_app("all", settings(tmp_path))
    with TestClient(app) as c:
        assert c.get("/places/12").text == "<html>lists</html>"
        assert c.get("/app.js").text == "console.log(1)"
        assert c.get("/../../etc/passwd").text == "<html>lists</html>"


def test_family_through_gateway_reaches_only_gifts(tmp_path, key, monkeypatch):
    patch_keys(monkeypatch, key)
    s = settings(tmp_path, dev_user_email="", internal_token="secret", access_team_domain=TEAM, access_aud=AUD,
                 users="taylor@example.com:Taylor:gifts,parents@example.com:Mom & Dad:family")
    module = create_module_app("wish", s)
    gw = create_gateway_app("web", s)
    gw.state.proxy_client = httpx.AsyncClient(transport=httpx.ASGITransport(app=module), base_url="http://wish-api:8000")
    h = {"Cf-Access-Jwt-Assertion": token(key, "parents@example.com")}
    with TestClient(gw) as c:
        r = c.post("/api/gifts", json={"title": "Puzzle"}, headers=h)
        assert r.status_code == 200, r.text
        assert r.json()["owner"] == "parents@example.com"
        assert c.get("/api/wish", headers=h).status_code == 403
        assert c.get("/api/shopping/lists", headers=h).status_code == 403
        # No escaping /api/gifts into another module with dot segments, encoded or not.
        for sneaky in ("/api/gifts/..%2Fwish", "/api/gifts/%2E%2E/wish", "/api/gifts//..//wish", "/api/gifts/..%5Cwish"):
            assert c.get(sneaky, headers=h).status_code in (403, 404), sneaky
