from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.auth import create_token, current_user, hash_password, verify_password
from app.db import get_db
from app.models import Company, User
from app.serial import user_out

router = APIRouter(prefix="/api/auth", tags=["auth"])


class LoginIn(BaseModel):
    username: str
    password: str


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
