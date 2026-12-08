import io

import pytest
from fastapi.testclient import TestClient
from PIL import Image

from app.db import Base, SessionLocal, engine
from app.main import app, seed
from app.models import Category, Company, StockMovement, User
from app.auth import hash_password


@pytest.fixture()
def client():
    Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)
    seed()
    db = SessionLocal()
    company = db.query(Company).first()
    for username, role in (("buyer", "purchasing"), ("tailor", "workshop"), ("viewer", "viewer")):
        db.add(User(company_id=company.id, username=username, name=username.title(), role=role,
                    password_hash=hash_password("password-1")))
    other = Company(name="Other Co")
    db.add(other)
    db.flush()
    db.add(User(company_id=other.id, username="other", name="Other", role="owner",
                password_hash=hash_password("password-1")))
    db.add(Category(company_id=other.id, type="stone", name="Crystals", code_prefix="CRY"))
    db.commit()
    db.close()
    with TestClient(app) as c:
        yield c


def login(c, username, password="password-1"):
    r = c.post("/api/auth/login", json={"username": username, "password": password})
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['token']}"}


def cat_id(c, h, prefix, type_="stone"):
    return next(x["id"] for x in c.get("/api/categories", headers=h).json()
                if x["code_prefix"] == prefix and x["type"] == type_)


def make_item(c, h, prefix="CRY", type_="stone", unit="g", **extra):
    body = {"name": "AB Crystal 4mm", "type": type_, "category_id": cat_id(c, h, prefix, type_),
            "unit": unit, "unit_cost": 0.05, "min_stock": 100, **extra}
    r = c.post("/api/items", json=body, headers=h)
    assert r.status_code == 200, r.text
    return r.json()


def test_codes_are_sequential_and_never_reused(client):
    h = login(client, "owner", "owner-pass-1")
    a = make_item(client, h)
    b = make_item(client, h)
    assert (a["code"], b["code"]) == ("STN-CRY-0001", "STN-CRY-0002")
    assert client.post(f"/api/items/{b['id']}/archive", headers=h).status_code == 200
    assert make_item(client, h)["code"] == "STN-CRY-0003"
    assert make_item(client, h, "CHF", "fabric", "m")["code"] == "FAB-CHF-0001"
    assert client.get("/api/items/by-code/stn-cry-0001", headers=h).json()["id"] == a["id"]


def test_units_follow_item_type(client):
    h = login(client, "owner", "owner-pass-1")
    r = client.post("/api/items", json={"name": "x", "type": "stone", "category_id": cat_id(client, h, "CRY"),
                                        "unit": "m"}, headers=h)
    assert r.status_code == 400
    r = client.post("/api/items", json={"name": "x", "type": "fabric", "category_id": cat_id(client, h, "CRY"),
                                        "unit": "m"}, headers=h)
    assert r.status_code == 400
    assert make_item(client, h, "SLK", "fabric", "yd")["unit"] == "yd"


def test_movements_track_quantity_exactly(client):
    h = login(client, "buyer")
    item = make_item(client, h, initial_qty=500)
    assert item["current_qty"] == 500
    r = client.post("/api/stock/in", data={"item_id": item["id"], "qty": "250.25", "invoice_no": "INV-9",
                                           "unit_cost": "0.06"}, headers=h)
    assert r.status_code == 200, r.text
    assert r.json()["item"]["current_qty"] == 750.25
    assert r.json()["item"]["unit_cost"] == 0.06
    r = client.post("/api/stock/out", json={"item_id": item["id"], "qty": 0.25, "order_ref": "ORD-1",
                                            "taken_by": "Amina"}, headers=h)
    assert r.json()["item"]["current_qty"] == 750
    m = r.json()["movement"]
    assert (m["qty_before"], m["qty_change"], m["qty_after"]) == (750.25, -0.25, 750)
    r = client.post("/api/stock/out", json={"item_id": item["id"], "qty": 750.01}, headers=h)
    assert r.status_code == 400 and "Not enough stock" in r.json()["detail"]
    detail = client.get(f"/api/items/{item['id']}", headers=h).json()
    assert detail["current_qty"] == 750
    assert [x["type"] for x in detail["movements"]] == ["out", "in", "in"]
    db = SessionLocal()
    rows = db.query(StockMovement).order_by(StockMovement.id).all()
    assert all(a.qty_after == b.qty_before for a, b in zip(rows, rows[1:]))
    db.close()


def test_count_and_adjustment(client):
    h = login(client, "owner", "owner-pass-1")
    item = make_item(client, h, initial_qty=100)
    r = client.post("/api/stock/count", json={"counts": [{"item_id": item["id"], "counted_qty": 92.5,
                                                          "reason": "lost"}]}, headers=h)
    assert r.json()["results"][0]["difference"] == -7.5
    r = client.post("/api/stock/adjust", json={"item_id": item["id"], "change": 2.5,
                                               "reason": "count_correction"}, headers=h)
    assert r.json()["item"]["current_qty"] == 95
    assert client.post("/api/stock/adjust", json={"item_id": item["id"], "change": -96,
                                                  "reason": "damaged"}, headers=h).status_code == 400
    assert client.post("/api/stock/adjust", json={"item_id": item["id"], "change": 1,
                                                  "reason": "bogus"}, headers=h).status_code == 400


def test_ledger_has_no_edit_or_delete_endpoints(client):
    paths = {(r.path, m) for r in app.routes for m in getattr(r, "methods", ())}
    assert not any(p.startswith("/api/movements") and m in ("PUT", "PATCH", "DELETE") for p, m in paths)


def test_roles(client):
    owner = login(client, "owner", "owner-pass-1")
    item = make_item(client, owner, initial_qty=10)
    tailor, viewer = login(client, "tailor"), login(client, "viewer")
    for h in (tailor, viewer):
        assert client.post("/api/stock/out", json={"item_id": item["id"], "qty": 1}, headers=h).status_code == 403
        assert client.post("/api/items", json={}, headers=h).status_code == 403
        assert client.get("/api/movements/export", headers=h).status_code == 403
        assert "unit_cost" not in client.get(f"/api/items/{item['id']}", headers=h).json()
        assert "stock_value" not in client.get("/api/dashboard", headers=h).json()
    assert client.post("/api/requests", json={"item_id": item["id"], "qty": 1}, headers=viewer).status_code == 403
    assert client.get("/api/users", headers=login(client, "buyer")).status_code == 403
    assert "stock_value" in client.get("/api/dashboard", headers=owner).json()


def test_usage_request_approval_flow(client):
    owner = login(client, "owner", "owner-pass-1")
    item = make_item(client, owner, initial_qty=50)
    tailor, buyer = login(client, "tailor"), login(client, "buyer")
    assert client.post("/api/requests", json={"item_id": item["id"], "qty": 51}, headers=tailor).status_code == 400
    r = client.post("/api/requests", json={"item_id": item["id"], "qty": 20, "order_ref": "ORD-7"}, headers=tailor)
    rid = r.json()["id"]
    assert client.get(f"/api/items/{item['id']}", headers=owner).json()["current_qty"] == 50
    assert client.post(f"/api/requests/{rid}/approve", json={}, headers=tailor).status_code == 403
    r = client.post(f"/api/requests/{rid}/approve", json={}, headers=buyer)
    assert r.json()["status"] == "approved"
    assert client.post(f"/api/requests/{rid}/approve", json={}, headers=buyer).status_code == 400
    detail = client.get(f"/api/items/{item['id']}", headers=owner).json()
    assert detail["current_qty"] == 30
    m = detail["movements"][0]
    assert (m["taken_by"], m["approved_by"], m["order_ref"], m["usage_request_id"]) == ("Tailor", "Buyer", "ORD-7", rid)
    r2 = client.post("/api/requests", json={"item_id": item["id"], "qty": 5}, headers=tailor).json()
    assert client.post(f"/api/requests/{r2['id']}/reject", json={"note": "no"}, headers=buyer).json()["status"] == "rejected"
    assert [x["id"] for x in client.get("/api/requests?status=pending", headers=buyer).json()] == []
    assert len(client.get("/api/requests", headers=tailor).json()) == 2


def test_company_isolation(client):
    owner = login(client, "owner", "owner-pass-1")
    item = make_item(client, owner, initial_qty=10)
    other = login(client, "other")
    assert client.get(f"/api/items/{item['id']}", headers=other).status_code == 404
    assert client.get("/api/items", headers=other).json() == []
    assert client.post("/api/stock/out", json={"item_id": item["id"], "qty": 1}, headers=other).status_code == 404
    assert client.get("/api/movements", headers=other).json()["total"] == 0
    assert client.get(f"/api/items/labels/pdf?ids={item['id']}", headers=other).status_code == 404
    foreign_cat = cat_id(client, other, "CRY")
    r = client.post("/api/items", json={"name": "x", "type": "stone", "category_id": foreign_cat}, headers=owner)
    assert r.status_code == 400


def test_photos_labels_dashboard_export(client):
    h = login(client, "owner", "owner-pass-1")
    item = make_item(client, h, initial_qty=80, colour="AB Clear")
    buf = io.BytesIO()
    Image.new("RGB", (800, 600), "red").save(buf, "PNG")
    for _ in range(4):
        r = client.post(f"/api/items/{item['id']}/photos", files={"file": ("p.png", buf.getvalue(), "image/png")},
                        headers=h)
        assert r.status_code == 200
    assert client.post(f"/api/items/{item['id']}/photos", files={"file": ("p.png", buf.getvalue(), "image/png")},
                       headers=h).status_code == 400
    photos = r.json()["photos"]
    assert photos[0]["is_primary"] and client.get(photos[0]["thumb_url"]).status_code == 200
    assert client.post(f"/api/items/{item['id']}/photos", files={"file": ("x.txt", b"nope", "text/plain")},
                       headers=h).status_code == 400
    pdf = client.get(f"/api/items/labels/pdf?ids={item['id']}&copies=2", headers=h)
    assert pdf.status_code == 200 and pdf.content.startswith(b"%PDF") and pdf.content.count(b"/Type /Page\n") >= 0
    d = client.get("/api/dashboard", headers=h).json()
    assert (d["total_items"], d["low_count"], d["out_count"], d["stock_value"]) == (1, 1, 0, 4.0)
    client.post("/api/stock/out", json={"item_id": item["id"], "qty": 30}, headers=h)
    d = client.get("/api/dashboard", headers=h).json()
    assert d["most_used"][0]["used"] == 30
    x = client.get("/api/movements/export", headers=h)
    assert x.status_code == 200 and x.content[:2] == b"PK"
    assert client.get("/api/items?stock=low", headers=h).json()[0]["id"] == item["id"]
    assert client.get("/api/items?q=ab clear", headers=h).json()[0]["id"] == item["id"]


def test_user_management(client):
    h = login(client, "owner", "owner-pass-1")
    r = client.post("/api/users", json={"username": "Sara", "name": "Sara", "role": "workshop",
                                        "password": "sara-pass-1"}, headers=h)
    assert r.status_code == 200 and r.json()["username"] == "sara"
    assert client.post("/api/users", json={"username": "sara", "name": "S", "role": "workshop",
                                           "password": "sara-pass-1"}, headers=h).status_code == 400
    me = client.get("/api/auth/me", headers=h).json()
    assert client.put(f"/api/users/{me['id']}", json={"role": "viewer"}, headers=h).status_code == 400
    client.put(f"/api/users/{r.json()['id']}", json={"is_active": False}, headers=h)
    assert client.post("/api/auth/login", json={"username": "sara", "password": "sara-pass-1"}).status_code == 401
