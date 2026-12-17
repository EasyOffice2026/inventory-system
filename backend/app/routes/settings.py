import re

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.auth import current_user, hash_password, manager, owner
from app.db import get_db
from app.models import ROLES, TYPES, Category, Item, Location, Supplier, User
from app.serial import user_out

router = APIRouter(prefix="/api", tags=["settings"])


class UserIn(BaseModel):
    username: str | None = None
    name: str | None = None
    phone: str | None = None
    role: str | None = None
    language: str | None = None
    password: str | None = None
    is_active: bool | None = None
    whatsapp_alerts: bool | None = None


class CategoryIn(BaseModel):
    type: str | None = None
    name: str | None = None
    name_ar: str | None = None
    code_prefix: str | None = None
    is_active: bool | None = None


class SupplierIn(BaseModel):
    name: str | None = None
    phone: str | None = None
    country: str | None = None
    notes: str | None = None
    is_active: bool | None = None


class LocationIn(BaseModel):
    name: str | None = None
    is_active: bool | None = None


def _own(db: Session, model, obj_id: int, user: User):
    obj = db.get(model, obj_id)
    if not obj or obj.company_id != user.company_id:
        raise HTTPException(404, "Not found")
    return obj


# Users (owner only)

@router.get("/users")
def list_users(user: User = Depends(owner), db: Session = Depends(get_db)):
    rows = db.query(User).filter(User.company_id == user.company_id).order_by(User.name).all()
    return [user_out(u) for u in rows]


def _validate_user(body: UserIn):
    if body.role is not None and body.role not in ROLES:
        raise HTTPException(400, "Invalid role")
    if body.password is not None and len(body.password) < 8:
        raise HTTPException(400, "Password must be at least 8 characters")
    if body.language is not None and body.language not in ("en", "ar"):
        raise HTTPException(400, "Invalid language")


@router.post("/users")
def create_user(body: UserIn, user: User = Depends(owner), db: Session = Depends(get_db)):
    _validate_user(body)
    username = (body.username or "").strip().lower()
    if not re.fullmatch(r"[a-z0-9._-]{3,40}", username):
        raise HTTPException(400, "Username must be 3-40 letters, numbers, dots, dashes or underscores")
    if not body.name or not body.password or not body.role:
        raise HTTPException(400, "Name, password and role are required")
    if db.query(User).filter(User.username == username).first():
        raise HTTPException(400, "Username already taken")
    u = User(company_id=user.company_id, username=username, name=body.name.strip(), phone=body.phone,
             role=body.role, language=body.language or "en", password_hash=hash_password(body.password),
             whatsapp_alerts=bool(body.whatsapp_alerts))
    db.add(u)
    db.commit()
    return user_out(u)


@router.put("/users/{user_id}")
def update_user(user_id: int, body: UserIn, user: User = Depends(owner), db: Session = Depends(get_db)):
    _validate_user(body)
    u = _own(db, User, user_id, user)
    if u.id == user.id and (body.role not in (None, "owner") or body.is_active is False):
        raise HTTPException(400, "You cannot remove your own owner access")
    for field in ("name", "phone", "role", "language", "is_active", "whatsapp_alerts"):
        value = getattr(body, field)
        if value is not None:
            setattr(u, field, value)
    if body.password:
        u.password_hash = hash_password(body.password)
    db.commit()
    return user_out(u)


# Categories

def category_out(c: Category, item_count: int = 0):
    return {"id": c.id, "type": c.type, "name": c.name, "name_ar": c.name_ar,
            "code_prefix": c.code_prefix, "is_active": c.is_active, "item_count": item_count}


@router.get("/categories")
def list_categories(user: User = Depends(current_user), db: Session = Depends(get_db)):
    rows = db.query(Category).filter(Category.company_id == user.company_id).order_by(Category.type, Category.name).all()
    counts = dict(db.query(Item.category_id, func.count(Item.id))
                  .filter(Item.company_id == user.company_id).group_by(Item.category_id).all())
    return [category_out(c, counts.get(c.id, 0)) for c in rows]


def _prefix(value: str) -> str:
    prefix = (value or "").strip().upper()
    if not re.fullmatch(r"[A-Z]{3}", prefix):
        raise HTTPException(400, "Code prefix must be exactly 3 letters")
    return prefix


def _check_prefix_free(db, company_id, item_type, prefix, exclude_id=None):
    q = db.query(Category).filter(Category.company_id == company_id, Category.type == item_type,
                                  Category.code_prefix == prefix)
    if exclude_id:
        q = q.filter(Category.id != exclude_id)
    if q.first():
        raise HTTPException(400, f"Prefix {prefix} is already used")


@router.post("/categories")
def create_category(body: CategoryIn, user: User = Depends(manager), db: Session = Depends(get_db)):
    if body.type not in TYPES:
        raise HTTPException(400, "Type must be stone or fabric")
    if not body.name:
        raise HTTPException(400, "Name is required")
    prefix = _prefix(body.code_prefix)
    _check_prefix_free(db, user.company_id, body.type, prefix)
    c = Category(company_id=user.company_id, type=body.type, name=body.name.strip(),
                 name_ar=body.name_ar, code_prefix=prefix)
    db.add(c)
    db.commit()
    return category_out(c)


@router.put("/categories/{cat_id}")
def update_category(cat_id: int, body: CategoryIn, user: User = Depends(manager), db: Session = Depends(get_db)):
    c = _own(db, Category, cat_id, user)
    used = db.query(Item).filter(Item.category_id == c.id).first() is not None
    if body.type is not None and body.type != c.type:
        if used or body.type not in TYPES:
            raise HTTPException(400, "Type cannot be changed for a category with items")
        if body.code_prefix is None or _prefix(body.code_prefix) == c.code_prefix:
            _check_prefix_free(db, user.company_id, body.type, c.code_prefix, c.id)
        c.type = body.type
    if body.code_prefix is not None and _prefix(body.code_prefix) != c.code_prefix:
        if used:
            raise HTTPException(400, "Prefix cannot change once items have codes")
        prefix = _prefix(body.code_prefix)
        _check_prefix_free(db, user.company_id, c.type, prefix, c.id)
        c.code_prefix = prefix
    for field in ("name", "name_ar", "is_active"):
        value = getattr(body, field)
        if value is not None:
            setattr(c, field, value)
    db.commit()
    return category_out(c)


# Suppliers & locations

def supplier_out(s: Supplier):
    return {"id": s.id, "name": s.name, "phone": s.phone, "country": s.country, "notes": s.notes,
            "is_active": s.is_active}


@router.get("/suppliers")
def list_suppliers(user: User = Depends(current_user), db: Session = Depends(get_db)):
    rows = db.query(Supplier).filter(Supplier.company_id == user.company_id).order_by(Supplier.name).all()
    return [supplier_out(s) for s in rows]


@router.post("/suppliers")
def create_supplier(body: SupplierIn, user: User = Depends(manager), db: Session = Depends(get_db)):
    if not body.name:
        raise HTTPException(400, "Name is required")
    s = Supplier(company_id=user.company_id, name=body.name.strip(), phone=body.phone,
                 country=body.country, notes=body.notes)
    db.add(s)
    db.commit()
    return supplier_out(s)


@router.put("/suppliers/{sid}")
def update_supplier(sid: int, body: SupplierIn, user: User = Depends(manager), db: Session = Depends(get_db)):
    s = _own(db, Supplier, sid, user)
    for field, value in body.model_dump(exclude_none=True).items():
        setattr(s, field, value)
    db.commit()
    return supplier_out(s)


def location_out(loc: Location):
    return {"id": loc.id, "name": loc.name, "is_active": loc.is_active}


@router.get("/locations")
def list_locations(user: User = Depends(current_user), db: Session = Depends(get_db)):
    rows = db.query(Location).filter(Location.company_id == user.company_id).order_by(Location.name).all()
    return [location_out(loc) for loc in rows]


@router.post("/locations")
def create_location(body: LocationIn, user: User = Depends(manager), db: Session = Depends(get_db)):
    if not body.name:
        raise HTTPException(400, "Name is required")
    loc = Location(company_id=user.company_id, name=body.name.strip())
    db.add(loc)
    db.commit()
    return location_out(loc)


@router.put("/locations/{lid}")
def update_location(lid: int, body: LocationIn, user: User = Depends(manager), db: Session = Depends(get_db)):
    loc = _own(db, Location, lid, user)
    for field, value in body.model_dump(exclude_none=True).items():
        setattr(loc, field, value)
    db.commit()
    return location_out(loc)
