import secrets
from datetime import datetime, timedelta, timezone

from jose import jwt

from app.db import SessionLocal
from app.models import Company
from tests.test_inventory import client, login  # noqa: F401

SECRET = "sso-test-secret"


def token(brand_id=7, role="purchasing", sub="11", secret=SECRET, ttl=60, **over):
    now = datetime.now(timezone.utc)
    claims = {"iss": "nexera-hrm", "aud": "nexera-inventory", "sub": sub, "jti": secrets.token_urlsafe(8),
              "iat": now, "exp": now + timedelta(seconds=ttl), "username": "yas.mgr", "name": "Yas Manager",
              "role": role, "brand_id": brand_id, "brand_name": "Yas Brand", "brand_name_ar": None, **over}
    return jwt.encode(claims, secret, algorithm="HS256")


def sso(c, t):
    return c.post("/api/auth/sso", json={"token": t})


def link_first_company(brand_id):
    db = SessionLocal()
    company = db.query(Company).order_by(Company.id).first()
    company.hrm_brand_id = brand_id
    db.commit()
    cid = company.id
    db.close()
    return cid


def test_sso_signs_into_linked_company(client):
    cid = link_first_company(7)
    r = sso(client, token())
    assert r.status_code == 200, r.text
    me = r.json()["user"]
    assert me["company"]["id"] == cid and me["role"] == "purchasing" and me["managed_by_hrm"]
    h = {"Authorization": f"Bearer {r.json()['token']}"}
    assert client.get("/api/auth/me", headers=h).json()["name"] == "Yas Manager"
    owner = login(client, "owner", "owner-pass-1")
    assert any(i["id"] == me["id"] for i in client.get("/api/users", headers=owner).json())


def test_role_follows_hrm_and_same_user_reused(client):
    link_first_company(7)
    a = sso(client, token(role="workshop")).json()["user"]
    b = sso(client, token(role="viewer")).json()["user"]
    assert a["id"] == b["id"] and b["role"] == "viewer"


def test_unknown_brand_gets_its_own_company(client):
    link_first_company(7)
    yas = sso(client, token()).json()["user"]["company"]["id"]
    r = sso(client, token(brand_id=99, sub="11"))
    assert r.status_code == 200
    other = r.json()["user"]
    assert other["company"]["id"] != yas and other["company"]["name"] == "Yas Brand"
    h = {"Authorization": f"Bearer {r.json()['token']}"}
    items = client.get("/api/items", headers=h)
    assert items.status_code == 200 and not (items.json().get("items") if isinstance(items.json(), dict) else items.json())
    assert sso(client, token(brand_id=99, sub="12")).json()["user"]["company"]["id"] == other["company"]["id"]


def test_rejects_bad_tokens(client):
    link_first_company(7)
    t = token()
    assert sso(client, t).status_code == 200
    assert sso(client, t).status_code == 401
    assert sso(client, token(ttl=-5)).status_code == 401
    assert sso(client, token(secret="wrong")).status_code == 401
    assert sso(client, token(aud="someone-else")).status_code == 401
    assert sso(client, token(role="superadmin")).status_code == 403
    assert sso(client, "garbage").status_code == 401


def test_suspended_user_stays_suspended(client):
    link_first_company(7)
    uid = sso(client, token()).json()["user"]["id"]
    owner = login(client, "owner", "owner-pass-1")
    assert client.put(f"/api/users/{uid}", json={"is_active": False}, headers=owner).status_code == 200
    assert sso(client, token()).status_code == 403


def test_taken_username_does_not_block_sso(client):
    cid = link_first_company(7)
    owner = login(client, "owner", "owner-pass-1")
    client.post("/api/users", json={"username": f"hrm-11-{cid}", "name": "x", "password": "squat-pass-1",
                                     "role": "viewer"}, headers=owner)
    assert sso(client, token()).status_code == 200
