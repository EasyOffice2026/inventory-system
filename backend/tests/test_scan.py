import io

from PIL import Image

from tests.test_inventory import client, login, make_item  # noqa: F401


def png(color, size=(64, 64), fmt="PNG"):
    img = Image.new("RGB", size, color)
    for x in range(size[0] // 2):
        for y in range(size[1]):
            img.putpixel((x, y), tuple(255 - c for c in color))
    buf = io.BytesIO()
    img.save(buf, fmt)
    return buf.getvalue()


def add_photo(c, h, item_id, data, name="p.png", mime="image/png"):
    return c.post(f"/api/items/{item_id}/photos", files={"file": (name, data, mime)}, headers=h)


def scan(c, h, data):
    r = c.post("/api/scan/photo", files={"file": ("s.jpg", data, "image/png")}, headers=h)
    assert r.status_code == 200, r.text
    return r.json()


def test_photo_match_ranks_and_threshold(client):
    h = login(client, "owner", "owner-pass-1")
    red = make_item(client, h, name="Red stone")
    blue = make_item(client, h, name="Blue stone")
    assert add_photo(client, h, red["id"], png((200, 20, 20))).status_code == 200
    assert add_photo(client, h, blue["id"], png((20, 20, 200))).status_code == 200
    res = scan(client, h, png((200, 20, 20)))
    assert res["threshold"] == 80 and res["confident"]
    assert [r["item"]["id"] for r in res["results"]] == [red["id"], blue["id"]]
    assert res["results"][0]["score"] >= 99 > res["results"][1]["score"]

    assert client.put("/api/scan/settings", json={"match_threshold": 100}, headers=h).status_code == 400
    assert client.put("/api/scan/settings", json={"match_threshold": 95}, headers=h).status_code == 200
    res = scan(client, h, png((120, 60, 60)))
    assert res["threshold"] == 95 and not res["confident"] and len(res["results"]) == 2


def test_photo_match_is_company_scoped_and_skips_archived(client):
    h = login(client, "owner", "owner-pass-1")
    item = make_item(client, h)
    add_photo(client, h, item["id"], png((10, 200, 10)))
    other = login(client, "other")
    assert scan(client, other, png((10, 200, 10)))["results"] == []
    assert client.put("/api/scan/settings", json={"match_threshold": 70}, headers=other).status_code == 200
    assert client.get("/api/scan/settings", headers=h).json()["match_threshold"] == 80
    assert client.put("/api/scan/settings", json={"match_threshold": 70},
                      headers=login(client, "buyer")).status_code == 403
    viewer = login(client, "viewer")
    assert len(scan(client, viewer, png((10, 200, 10)))["results"]) == 1
    client.post(f"/api/items/{item['id']}/archive", headers=h)
    assert scan(client, h, png((10, 200, 10)))["results"] == []


def test_upload_limits_and_formats(client):
    h = login(client, "owner", "owner-pass-1")
    item = make_item(client, h)
    assert add_photo(client, h, item["id"], png((1, 2, 3), fmt="WEBP"), "p.webp", "image/webp").status_code == 200
    import pillow_heif
    heif = pillow_heif.from_pillow(Image.new("RGB", (32, 32), (90, 90, 90)))
    buf = io.BytesIO()
    heif.save(buf, quality=60)
    assert add_photo(client, h, item["id"], buf.getvalue(), "p.heic", "image/heic").status_code == 200
    big = b"\xff\xd8" + b"0" * (10 * 1024 * 1024)
    r = add_photo(client, h, item["id"], big, "big.jpg", "image/jpeg")
    assert r.status_code == 400 and "10 MB" in r.json()["detail"]


def test_backfill_embeds_old_photos(client):
    from app import vision
    from app.db import SessionLocal
    from app.models import ItemPhoto
    h = login(client, "owner", "owner-pass-1")
    item = make_item(client, h)
    add_photo(client, h, item["id"], png((50, 50, 220)))
    db = SessionLocal()
    db.query(ItemPhoto).update({ItemPhoto.embedding: None})
    db.commit()
    assert scan(client, h, png((50, 50, 220)))["results"] == []
    vision.backfill()
    assert db.query(ItemPhoto).filter(ItemPhoto.embedding.is_(None)).count() == 0
    db.close()
    assert scan(client, h, png((50, 50, 220)))["confident"]


def test_large_catalogue_uses_centered_scores(client):
    h = login(client, "owner", "owner-pass-1")
    colors = [(200, 20, 20), (20, 200, 20), (20, 20, 200), (200, 200, 20), (20, 200, 200), (200, 20, 200),
              (120, 60, 20), (60, 20, 120), (240, 240, 240)]
    ids = []
    for i, col in enumerate(colors):
        item = make_item(client, h, name=f"Stone {i}")
        assert add_photo(client, h, item["id"], png(col)).status_code == 200
        ids.append(item["id"])
    res = scan(client, h, png(colors[3]))
    assert res["results"][0]["item"]["id"] == ids[3] and res["results"][0]["score"] == 100 and res["confident"]
    assert len(res["results"]) == 5 and all(r["score"] < 100 for r in res["results"][1:])


def test_invoice_photos_keep_15_mb_limit(client):
    import os
    h = login(client, "owner", "owner-pass-1")
    item = make_item(client, h)
    buf = io.BytesIO()
    Image.frombytes("RGB", (2000, 2000), os.urandom(2000 * 2000 * 3)).save(buf, "PNG")
    assert 10 * 1024 * 1024 < len(buf.getvalue()) < 15 * 1024 * 1024
    r = client.post("/api/stock/in", data={"item_id": item["id"], "qty": "5"},
                    files={"invoice": ("inv.png", buf.getvalue(), "image/png")}, headers=h)
    assert r.status_code == 200, r.text
