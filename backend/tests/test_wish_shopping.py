from __future__ import annotations

from decimal import Decimal

from lists_app.wish.preview import parse_html


def test_wish_flow(client):
    a = client.post("/api/wish", json={"title": "Espresso machine", "price": "499.99", "priority": "high",
                                       "url": "https://example.com/e"}).json()
    client.post("/api/wish", json={"title": "Socks", "priority": "low"})
    client.post("/api/wish", json={"title": "Book"})
    assert client.post("/api/wish", json={"title": "x", "priority": "urgent"}).status_code == 422
    assert [i["title"] for i in client.get("/api/wish").json()] == ["Espresso machine", "Book", "Socks"]
    b = client.patch(f"/api/wish/{a['id']}", json={"bought": True}).json()
    assert b["bought_at"] and b["bought_by"] == "taylor@example.com"
    assert [i["title"] for i in client.get("/api/wish").json()] == ["Book", "Socks"]
    assert len(client.get("/api/wish", params={"include_bought": True}).json()) == 3
    u = client.patch(f"/api/wish/{a['id']}", json={"bought": False}).json()
    assert u["bought_at"] is None
    assert client.delete(f"/api/wish/{a['id']}").status_code == 204


def test_parse_html_meta():
    html = """<html><head><title>Fallback</title>
    <meta property="og:title" content="Nice &amp; Shiny Kettle">
    <meta property="og:image" content='https://img.example.com/k.jpg'>
    <meta property="product:price:amount" content="1,049.00">
    <meta property="product:price:currency" content="usd"></head></html>"""
    p = parse_html(html)
    assert p.title == "Nice & Shiny Kettle"
    assert p.image_url == "https://img.example.com/k.jpg"
    assert p.price == Decimal("1049.00") and p.currency == "USD"
    assert parse_html("<title> Only title </title>").title == "Only title"


def test_preview_rejects_private(client):
    r = client.post("/api/wish/preview", json={"url": "http://127.0.0.1:8000/"})
    assert r.status_code == 422


def test_shopping_flow(client):
    sl = client.post("/api/shopping/lists", json={"name": "Groceries", "store": "Trader Joe's"}).json()
    lid = sl["id"]
    milk = client.post(f"/api/shopping/lists/{lid}/items", json={"text": "Milk", "quantity": "1 gal"}).json()
    eggs = client.post(f"/api/shopping/lists/{lid}/items", json={"text": "Eggs"}).json()
    bread = client.post(f"/api/shopping/lists/{lid}/items", json={"text": "Bread"}).json()
    c = client.patch(f"/api/shopping/lists/{lid}/items/{milk['id']}", json={"checked": True}).json()
    assert c["checked"] and c["checked_by"] == "taylor@example.com"
    got = client.get(f"/api/shopping/lists/{lid}").json()
    assert [i["text"] for i in got["items"]] == ["Eggs", "Bread", "Milk"]
    assert got["open_count"] == 2
    r = client.post(f"/api/shopping/lists/{lid}/reorder", json={"item_ids": [bread["id"], eggs["id"]]}).json()
    assert [i["text"] for i in r["items"]] == ["Bread", "Eggs", "Milk"]
    cleared = client.post(f"/api/shopping/lists/{lid}/clear-checked").json()
    assert [i["text"] for i in cleared["items"]] == ["Bread", "Eggs"]
    assert client.patch(f"/api/shopping/lists/{lid}", json={"archived": True}).json()["archived"]
    assert client.get("/api/shopping/lists").json() == []
    assert len(client.get("/api/shopping/lists", params={"include_archived": True}).json()) == 1
    other = client.post("/api/shopping/lists", json={"name": "Target"}).json()
    assert client.patch(f"/api/shopping/lists/{other['id']}/items/{eggs['id']}", json={"checked": True}).status_code == 404
    assert client.delete(f"/api/shopping/lists/{lid}").status_code == 204
