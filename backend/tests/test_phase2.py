import io
from datetime import datetime

from openpyxl import Workbook, load_workbook

from app import alerts
from app.alerts import run_daily
from app.db import SessionLocal
from app.models import AlertLog, AlertSettings, User
from tests.test_inventory import cat_id, client, login, make_item  # noqa: F401

OWNER = ("owner", "owner-pass-1")


def fabric(c, h, **extra):
    return make_item(c, h, "CHF", "fabric", "m", name="Ivory chiffon", **extra)


def test_rolls_and_dye_lots(client):
    h = login(client, "buyer")
    item = fabric(client, h, track_rolls=True, initial_qty=30, dye_lot="LOT-A")
    assert item["track_rolls"] and item["rolls"][0]["roll_no"] == "R01" and item["rolls"][0]["dye_lot"] == "LOT-A"
    r = client.post("/api/stock/in", data={"item_id": item["id"], "qty": "20", "dye_lot": "LOT-B"}, headers=h)
    assert r.status_code == 200, r.text
    rolls = {x["roll_no"]: x for x in r.json()["item"]["rolls"]}
    assert rolls["R02"]["length_initial"] == 20 and r.json()["item"]["current_qty"] == 50
    assert client.post("/api/stock/out", json={"item_id": item["id"], "qty": 5}, headers=h).status_code == 400
    r = client.post("/api/stock/out", json={"item_id": item["id"], "qty": 25, "roll_id": rolls["R02"]["id"]},
                    headers=h)
    assert r.status_code == 400 and "R02" in r.json()["detail"]
    r = client.post("/api/stock/out", json={"item_id": item["id"], "qty": 20, "roll_id": rolls["R02"]["id"]},
                    headers=h)
    assert r.status_code == 200 and r.json()["movement"]["dye_lot"] == "LOT-B"
    assert [x["roll_no"] for x in r.json()["item"]["rolls"]] == ["R01"]
    r = client.post("/api/stock/count", json={"counts": [{"item_id": item["id"], "counted_qty": 29}]}, headers=h)
    assert r.status_code == 400
    r = client.post("/api/stock/count", json={"counts": [{"item_id": item["id"], "counted_qty": 29,
                                                          "roll_id": rolls["R01"]["id"]}]}, headers=h)
    assert r.status_code == 200 and r.json()["results"][0]["current_qty"] == 29
    other = fabric(client, h, track_rolls=True, initial_qty=5)
    r = client.post("/api/stock/out", json={"item_id": other["id"], "qty": 1, "roll_id": rolls["R01"]["id"]},
                    headers=h)
    assert r.status_code == 400


def test_enable_rolls_keeps_stock(client):
    h = login(client, "buyer")
    item = fabric(client, h, initial_qty=12)
    r = client.post(f"/api/items/{item['id']}/rolls/enable", json={"dye_lot": "L1"}, headers=h)
    assert r.status_code == 200 and r.json()["rolls"][0]["length_remaining"] == 12
    assert client.post(f"/api/items/{item['id']}/rolls/enable", json={}, headers=h).status_code == 400
    stone = make_item(client, h)
    assert client.post(f"/api/items/{stone['id']}/rolls/enable", json={}, headers=h).status_code == 400


def test_reservations(client):
    h = login(client, "buyer")
    w = login(client, "tailor")
    item = make_item(client, h, initial_qty=100)
    r = client.post("/api/reservations", json={"item_id": item["id"], "qty": 70, "order_ref": "ORD-7"}, headers=h)
    assert r.status_code == 200, r.text
    assert client.post("/api/reservations", json={"item_id": item["id"], "qty": 31, "order_ref": "X"},
                       headers=h).status_code == 400
    assert client.post("/api/reservations", json={"item_id": item["id"], "qty": 5, "order_ref": "X"},
                       headers=w).status_code == 403
    got = client.get(f"/api/items/{item['id']}", headers=h).json()
    assert (got["reserved_qty"], got["available_qty"]) == (70, 30)
    # other orders cannot eat reserved stock
    r = client.post("/api/stock/out", json={"item_id": item["id"], "qty": 31, "order_ref": "OTHER"}, headers=h)
    assert r.status_code == 400 and "reserved" in r.json()["detail"]
    # the reserving order can use its reservation plus free stock
    r = client.post("/api/stock/out", json={"item_id": item["id"], "qty": 50, "order_ref": "ord-7"}, headers=h)
    assert r.status_code == 200 and r.json()["item"]["reserved_qty"] == 20
    # workshop request for the order sees its own reservation as available
    r = client.post("/api/requests", json={"item_id": item["id"], "qty": 40, "order_ref": "ORD-7"}, headers=w)
    assert r.status_code == 200 and r.json()["available"] == 50
    assert client.post("/api/requests", json={"item_id": item["id"], "qty": 31}, headers=w).status_code == 400
    assert client.post(f"/api/requests/{r.json()['id']}/approve", json={}, headers=h).status_code == 200
    res = client.get("/api/reservations?status=", headers=h).json()[0]
    assert res["status"] == "consumed" and res["remaining"] == 0
    got = client.get(f"/api/items/{item['id']}", headers=h).json()
    assert (got["current_qty"], got["reserved_qty"]) == (10, 0)
    r2 = client.post("/api/reservations", json={"item_id": item["id"], "qty": 4, "order_ref": "ORD-8"}, headers=h)
    assert client.post(f"/api/reservations/{r2.json()['id']}/release", headers=h).json()["status"] == "released"
    assert client.post(f"/api/reservations/{r2.json()['id']}/release", headers=h).status_code == 409
    assert client.get(f"/api/items/{item['id']}", headers=h).json()["reserved_qty"] == 0
    o = login(client, "other")
    assert client.get("/api/reservations?status=", headers=o).json() == []
    assert client.post(f"/api/reservations/{r2.json()['id']}/release", headers=o).status_code == 404


def test_reports_and_order_cost(client):
    h = login(client, "buyer")
    sup = client.post("/api/suppliers", json={"name": "Swarovski"}, headers=h).json()
    stone = make_item(client, h, initial_qty=100, supplier_id=sup["id"])  # 0.05 / g
    cloth = fabric(client, h, unit_cost=2, initial_qty=20, min_stock=5)
    client.post("/api/stock/out", json={"item_id": stone["id"], "qty": 40, "order_ref": "B-1"}, headers=h)
    client.post("/api/stock/out", json={"item_id": cloth["id"], "qty": 3, "order_ref": "B-1"}, headers=h)
    client.post("/api/stock/out", json={"item_id": cloth["id"], "qty": 1}, headers=h)
    client.post("/api/reservations", json={"item_id": cloth["id"], "qty": 2, "order_ref": "B-1"}, headers=h)
    d = client.get("/api/reports/order?ref=b-1", headers=h).json()
    assert d["total_cost"] == 8 and d["reserved_cost"] == 4 and len(d["used"]) == 2
    orders = client.get("/api/reports/usage-by-order", headers=h).json()
    assert {r["order_ref"]: r["cost"] for r in orders["rows"]} == {"B-1": 8, "(no order)": 2}
    by_item = client.get("/api/reports/usage-by-item", headers=h).json()
    assert by_item["totals"]["cost"] == 10
    month = client.get("/api/reports/usage-by-month?months=2", headers=h).json()["rows"][0]
    assert month["month"] == datetime.utcnow().strftime("%Y-%m") and (month["stones_g"], month["fabric_m"]) == (40, 4)
    val = client.get("/api/reports/valuation", headers=h).json()
    assert val["totals"]["value"] == 3 + 32
    sp = client.get("/api/reports/supplier-purchases", headers=h).json()
    assert {r["supplier"]: r["value"] for r in sp["rows"]}["Swarovski"] == 5
    re = client.get("/api/reports/reorder?months=1&cover=1", headers=h).json()["rows"]
    # avg 4 m/month x 1 + min 5 - available 14 => no reorder
    assert not any(r["code"] == cloth["code"] for r in re)
    re = client.get("/api/reports/reorder?months=1&cover=3&factor=1.5", headers=h).json()["rows"]
    assert next(r for r in re if r["code"] == cloth["code"])["suggested"] == 4 * 3 * 1.5 + 5 - 14
    x = client.get("/api/reports/valuation?format=xlsx", headers=h)
    assert x.status_code == 200 and load_workbook(io.BytesIO(x.content)).active["A1"].value == "Type"
    assert client.get("/api/reports/valuation", headers=login(client, "tailor")).status_code == 403
    assert client.get("/api/reports/usage-by-order", headers=login(client, "other")).json()["rows"] == []


def _xlsx(rows):
    wb = Workbook()
    ws = wb.active
    ws.title = "Items"
    ws.append(["Name*", "Type* (stone/fabric)", "Category* (name or prefix)", "Unit (g/m/yd)", "Supplier",
               "Unit cost (KWD)", "Opening stock", "Track rolls (yes/no)", "Dye lot", "Notes"])
    for r in rows:
        ws.append(r)
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def _upload(c, h, data, commit=False):
    return c.post("/api/items/import", files={"file": ("items.xlsx", data)}, data={"commit": str(commit).lower()},
                  headers=h)


def test_excel_import(client):
    h = login(client, "buyer")
    t = client.get("/api/items/import/template", headers=h)
    assert t.status_code == 200 and load_workbook(io.BytesIO(t.content))["Items"]["A1"].value == "Name*"
    good = [["Crystal 3mm", "stone", "CRY", "g", "New Supplier", 0.04, 200, "", "", "=HYPERLINK(\"x\")"],
            ["Chiffon ivory", "Fabric", "Chiffon", "m", "new supplier", 2.5, 40, "yes", "LOT-9", ""]]
    bad = good + [["Broken", "metal", "CRY", "", "", "", "", "", "", ""],
                  ["Wrong unit", "stone", "CRY", "m", "", "", "", "", "", ""],
                  ["Bad qty", "stone", "CRY", "g", "", "", "-5", "", "", ""]]
    r = _upload(client, h, _xlsx(bad), commit=True)
    assert r.status_code == 200 and r.json()["imported"] == 0
    assert [e["row"] for e in r.json()["errors"]] == [4, 5, 6]
    assert client.get("/api/items", headers=h).json() == []
    r = _upload(client, h, _xlsx(good))
    assert r.json()["valid"] == 2 and r.json()["imported"] == 0 and client.get("/api/items", headers=h).json() == []
    r = _upload(client, h, _xlsx(good), commit=True)
    assert r.json()["imported"] == 2 and r.json()["new_suppliers"] == ["New Supplier"]
    items = {i["name"]: i for i in client.get("/api/items", headers=h).json()}
    assert items["Crystal 3mm"]["code"] == "STN-CRY-0001" and items["Crystal 3mm"]["current_qty"] == 200
    assert items["Chiffon ivory"]["rolls"][0]["dye_lot"] == "LOT-9"
    assert len(client.get("/api/suppliers", headers=h).json()) == 1
    exp = client.get("/api/movements/export", headers=h)
    assert exp.status_code == 200
    assert _upload(client, h, b"not a spreadsheet").status_code == 400
    assert _upload(client, login(client, "tailor"), _xlsx(good)).status_code == 403
    assert client.get("/api/items", headers=login(client, "other")).json() == []


def test_whatsapp_alerts_off_by_default(client, monkeypatch):
    sent = []
    monkeypatch.setattr(alerts.Zoko, "send", lambda self, *a: sent.append(a))
    h = login(client, *OWNER)
    s = client.get("/api/alerts/settings", headers=h).json()
    assert s["enabled"] is False and s["has_api_key"] is False
    assert client.get("/api/alerts/settings", headers=login(client, "buyer")).status_code == 403
    buyer = next(u for u in client.get("/api/users", headers=h).json() if u["username"] == "buyer")
    client.put(f"/api/users/{buyer['id']}", json={"phone": "99887766", "whatsapp_alerts": True}, headers=h)
    item = make_item(client, h, initial_qty=10)
    client.post("/api/requests", json={"item_id": item["id"], "qty": 1}, headers=login(client, "tailor"))
    run_daily(datetime(2030, 1, 1, 23, 0))
    assert sent == []
    r = client.put("/api/alerts/settings", json={"api_key": "secret-key", "enabled": True, "daily_time": "08:30",
                                                 "summary_template_id": "inv_summary"}, headers=h)
    assert r.json()["has_api_key"] and "secret-key" not in r.text
    assert r.json()["recipients"] == [{"name": "Buyer", "phone": "96599887766"}]
    db = SessionLocal()
    assert db.query(AlertSettings).first().api_key_enc != "secret-key"
    db.close()
    run_daily(datetime(2030, 1, 1, 8, 0))
    assert sent == []
    run_daily(datetime(2030, 1, 1, 8, 31))
    run_daily(datetime(2030, 1, 1, 9, 0))
    assert len(sent) == 1 and sent[0][0] == "96599887766" and sent[0][2] == "inv_summary"
    assert "pending" not in sent[0][1] or "1 usage request" in sent[0][1]
    client.post("/api/requests", json={"item_id": item["id"], "qty": 2, "order_ref": "Z-1"},
                headers=login(client, "tailor"))
    assert len(sent) == 2 and "Z-1" in sent[1][1]
    db = SessionLocal()
    assert db.query(AlertLog).count() == 2
    db.query(User).filter(User.username == "buyer").update({User.whatsapp_alerts: False})
    db.commit()
    db.close()
    assert client.post("/api/alerts/test", json={"kind": "summary"}, headers=h).status_code == 400



def test_order_refs_are_exact_and_reservation_only_orders_listed(client):
    h = login(client, "buyer")
    item = make_item(client, h, initial_qty=100, unit_cost=2)
    assert client.post("/api/reservations", json={"item_id": item["id"], "qty": 40, "order_ref": "A1"},
                       headers=h).status_code == 200
    r = client.post("/api/stock/out", json={"item_id": item["id"], "qty": 70, "order_ref": "A_"}, headers=h)
    assert r.status_code == 400 and r.json()["detail"].startswith("Not enough")
    assert client.get("/api/reports/order?ref=A%25", headers=h).json()["reserved"] == []
    rows = client.get("/api/reports/usage-by-order", headers=h).json()["rows"]
    a1 = next(x for x in rows if x["order_ref"] == "A1")
    assert a1["reserved_cost"] == 80 and a1["last_used"] is None


def test_auto_roll_numbers_skip_used(client):
    h = login(client, "buyer")
    item = fabric(client, h, track_rolls=True)
    assert client.post("/api/stock/in", data={"item_id": item["id"], "qty": "5", "roll_no": "R02"},
                       headers=h).status_code == 200
    r = client.post("/api/stock/in", data={"item_id": item["id"], "qty": "5"}, headers=h)
    assert r.status_code == 200, r.text
    assert sorted(x["roll_no"] for x in r.json()["item"]["rolls"]) == ["R02", "R03"]
