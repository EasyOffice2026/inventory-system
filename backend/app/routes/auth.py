import os
import secrets
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException
from jose import JWTError, jwt
from pydantic import BaseModel
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.auth import create_token, current_user, hash_password, verify_password
from app.companies import new_company
from app.db import get_db
from app.models import ROLES, Company, SsoToken, User, utcnow
from app.serial import user_out

router = APIRouter(prefix="/api/auth", tags=["auth"])


class LoginIn(BaseModel):
    username: str
    password: str


class SsoIn(BaseModel):
    token: str


class MeIn(BaseModel):
    language: str | None = None
    current_password: str | None = None
    new_password: str | None = None


def me_out(db: Session, user: User):
    company = db.get(Company, user.company_id)
    return {**user_out(user), "company": {"id": company.id, "name": company.name,
                                          "name_ar": company.name_ar, "currency": company.currency}}


@router.post("/login")
def login(body: LoginIn, db: Session = Depends(get_db)):
    user = db.query(User).filter(User.username == body.username.strip().lower()).first()
    if not user or not user.is_active or not verify_password(body.password, user.password_hash):
        raise HTTPException(401, "Invalid username or password")
    return {"token": create_token(user), "user": me_out(db, user)}


def _sso_claims(token: str) -> dict:
    secret = os.environ.get("HRM_SSO_SECRET")
    if not secret:
        raise HTTPException(503, "HRM sign-in is not configured")
    try:
        claims = jwt.decode(token, secret, algorithms=["HS256"], audience="nexera-inventory", issuer="nexera-hrm",
                            options={"require_exp": True, "require_jti": True})
        claims["hrm_user_id"] = int(claims["sub"])
        claims["brand_id"] = int(claims["brand_id"])
    except (JWTError, KeyError, TypeError, ValueError):
        raise HTTPException(401, "Sign-in link is invalid or has expired. Open Inventory again from HRM.")
    if claims.get("role") not in ROLES:
        raise HTTPException(403, "You do not have inventory access")
    return claims


def _sso_company(db: Session, claims: dict) -> Company:
    company = db.query(Company).filter(Company.hrm_brand_id == claims["brand_id"]).first()
    if company:
        return company
    try:
        company = new_company(db, claims.get("brand_name") or f"Company {claims['brand_id']}",
                              claims.get("brand_name_ar"), hrm_brand_id=claims["brand_id"])
        db.commit()
        return company
    except IntegrityError:
        db.rollback()
        return db.query(Company).filter(Company.hrm_brand_id == claims["brand_id"]).one()


@router.post("/sso")
def sso(body: SsoIn, db: Session = Depends(get_db)):
    claims = _sso_claims(body.token)
    db.query(SsoToken).filter(SsoToken.expires_at < utcnow() - timedelta(minutes=5)).delete()
    db.add(SsoToken(jti=str(claims["jti"]),
                    expires_at=datetime.fromtimestamp(claims["exp"], timezone.utc).replace(tzinfo=None)))
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(401, "Sign-in link was already used. Open Inventory again from HRM.")
    company = _sso_company(db, claims)
    user = (db.query(User)
            .filter(User.company_id == company.id, User.hrm_user_id == claims["hrm_user_id"]).first())
    if not user:
        user = User(company_id=company.id, hrm_user_id=claims["hrm_user_id"],
                    username=f"hrm-{claims['hrm_user_id']}-{company.id}-{secrets.token_hex(4)}",
                    password_hash=hash_password(secrets.token_urlsafe(32)), name=claims.get("name") or "")
        db.add(user)
    elif not user.is_active:
        raise HTTPException(403, "Your inventory account is suspended. Ask the inventory owner.")
    user.name = claims.get("name") or claims.get("username") or user.name
    user.role = claims["role"]
    db.commit()
    return {"token": create_token(user), "user": me_out(db, user)}


@router.get("/me")
def me(user: User = Depends(current_user), db: Session = Depends(get_db)):
    return me_out(db, user)


@router.put("/me")
def update_me(body: MeIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    if body.language in ("en", "ar"):
        user.language = body.language
    if body.new_password:
        if not body.current_password or not verify_password(body.current_password, user.password_hash):
            raise HTTPException(400, "Current password is incorrect")
        if len(body.new_password) < 8:
            raise HTTPException(400, "Password must be at least 8 characters")
        user.password_hash = hash_password(body.new_password)
    db.commit()
    return me_out(db, user)
