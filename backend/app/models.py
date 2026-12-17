from datetime import datetime, timezone

from sqlalchemy import (Boolean, Column, DateTime, Float, ForeignKey, Index, Integer, LargeBinary, String, Text,
                        UniqueConstraint)
from sqlalchemy.orm import relationship

from app.db import Base


def utcnow():
    return datetime.now(timezone.utc).replace(tzinfo=None)


# Quantities are stored as integers in hundredths of the item's unit (0.01 g, 0.01 m, 0.01 yd)
# so stock arithmetic is exact.
QTY_SCALE = 100

TYPES = {"stone": "STN", "fabric": "FAB"}
UNITS = {"stone": ["g"], "fabric": ["m", "yd"]}
ROLES = ("owner", "purchasing", "workshop", "viewer")
MANAGE_ROLES = ("owner", "purchasing")


class Company(Base):
    __tablename__ = "companies"
    __table_args__ = (Index("uq_companies_hrm_brand", "hrm_brand_id", unique=True),)
    id = Column(Integer, primary_key=True)
    name = Column(String, nullable=False)
    name_ar = Column(String)
    currency = Column(String, default="KWD", nullable=False)
    hrm_brand_id = Column(Integer)
    match_threshold = Column(Integer, default=80, nullable=False)
    created_at = Column(DateTime, default=utcnow)


class User(Base):
    __tablename__ = "users"
    __table_args__ = (Index("uq_users_hrm_company", "company_id", "hrm_user_id", unique=True),)
    id = Column(Integer, primary_key=True)
    company_id = Column(Integer, ForeignKey("companies.id"), nullable=False, index=True)
    username = Column(String, unique=True, nullable=False, index=True)
    password_hash = Column(String, nullable=False)
    name = Column(String, nullable=False)
    phone = Column(String)
    role = Column(String, nullable=False, default="viewer")
    language = Column(String, default="en")
    whatsapp_alerts = Column(Boolean, default=False, nullable=False)
    is_active = Column(Boolean, default=True, nullable=False)
    hrm_user_id = Column(Integer)
    created_at = Column(DateTime, default=utcnow)


class SsoToken(Base):
    """Single-use record of HRM sign-in tokens already redeemed, so a token cannot be replayed."""
    __tablename__ = "sso_tokens"
    jti = Column(String, primary_key=True)
    expires_at = Column(DateTime, nullable=False)


class Category(Base):
    __tablename__ = "categories"
    __table_args__ = (UniqueConstraint("company_id", "type", "code_prefix"),)
    id = Column(Integer, primary_key=True)
    company_id = Column(Integer, ForeignKey("companies.id"), nullable=False, index=True)
    type = Column(String, nullable=False)
    name = Column(String, nullable=False)
    name_ar = Column(String)
    code_prefix = Column(String(3), nullable=False)
    is_active = Column(Boolean, default=True, nullable=False)


class Supplier(Base):
    __tablename__ = "suppliers"
    id = Column(Integer, primary_key=True)
    company_id = Column(Integer, ForeignKey("companies.id"), nullable=False, index=True)
    name = Column(String, nullable=False)
    phone = Column(String)
    country = Column(String)
    notes = Column(Text)
    is_active = Column(Boolean, default=True, nullable=False)


class Location(Base):
    __tablename__ = "locations"
    id = Column(Integer, primary_key=True)
    company_id = Column(Integer, ForeignKey("companies.id"), nullable=False, index=True)
    name = Column(String, nullable=False)
    is_active = Column(Boolean, default=True, nullable=False)


class CodeCounter(Base):
    """Last number issued per code prefix; never decremented, so codes are never reused."""
    __tablename__ = "code_counters"
    __table_args__ = (UniqueConstraint("company_id", "prefix"),)
    id = Column(Integer, primary_key=True)
    company_id = Column(Integer, ForeignKey("companies.id"), nullable=False)
    prefix = Column(String, nullable=False)
    last_number = Column(Integer, default=0, nullable=False)


class Item(Base):
    __tablename__ = "items"
    __table_args__ = (UniqueConstraint("company_id", "code"),)
    id = Column(Integer, primary_key=True)
    company_id = Column(Integer, ForeignKey("companies.id"), nullable=False, index=True)
    code = Column(String, nullable=False, index=True)
    name = Column(String, nullable=False)
    type = Column(String, nullable=False)
    category_id = Column(Integer, ForeignKey("categories.id"), nullable=False)
    colour = Column(String)
    size_shape = Column(String)
    unit = Column(String, nullable=False)
    supplier_id = Column(Integer, ForeignKey("suppliers.id"))
    unit_cost = Column(Float, default=0, nullable=False)
    location_id = Column(Integer, ForeignKey("locations.id"))
    min_stock = Column(Integer, default=0, nullable=False)
    current_qty = Column(Integer, default=0, nullable=False)
    reserved_qty = Column(Integer, default=0, nullable=False)
    track_rolls = Column(Boolean, default=False, nullable=False)
    pieces_per_gram = Column(Float)
    notes = Column(Text)
    status = Column(String, default="active", nullable=False)
    created_by = Column(Integer, ForeignKey("users.id"))
    created_at = Column(DateTime, default=utcnow)
    updated_at = Column(DateTime, default=utcnow, onupdate=utcnow)

    category = relationship("Category")
    supplier = relationship("Supplier")
    location = relationship("Location")
    photos = relationship("ItemPhoto", order_by="(ItemPhoto.is_primary.desc(), ItemPhoto.id)",
                          cascade="all, delete-orphan")
    rolls = relationship("FabricRoll", order_by="FabricRoll.id", viewonly=True)
    reservations = relationship("Reservation", viewonly=True)


class ItemPhoto(Base):
    __tablename__ = "item_photos"
    id = Column(Integer, primary_key=True)
    item_id = Column(Integer, ForeignKey("items.id"), nullable=False, index=True)
    image_url = Column(String, nullable=False)
    thumb_url = Column(String, nullable=False)
    is_primary = Column(Boolean, default=False, nullable=False)
    embedding = Column(LargeBinary)
    created_at = Column(DateTime, default=utcnow)


class StockMovement(Base):
    """Append-only stock ledger. Rows are never updated or deleted."""
    __tablename__ = "stock_movements"
    id = Column(Integer, primary_key=True)
    company_id = Column(Integer, ForeignKey("companies.id"), nullable=False, index=True)
    item_id = Column(Integer, ForeignKey("items.id"), nullable=False, index=True)
    type = Column(String, nullable=False)  # in | out | adjustment
    qty_before = Column(Integer, nullable=False)
    qty_change = Column(Integer, nullable=False)
    qty_after = Column(Integer, nullable=False)
    order_ref = Column(String)
    taken_by = Column(String)
    reason = Column(String)
    note = Column(Text)
    supplier_id = Column(Integer, ForeignKey("suppliers.id"))
    unit_cost = Column(Float)
    invoice_no = Column(String)
    attachment_url = Column(String)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    approved_by = Column(Integer, ForeignKey("users.id"))
    usage_request_id = Column(Integer, ForeignKey("usage_requests.id"))
    roll_id = Column(Integer, ForeignKey("fabric_rolls.id"))
    created_at = Column(DateTime, default=utcnow, index=True)

    item = relationship("Item")
    roll = relationship("FabricRoll")
    user = relationship("User", foreign_keys=[user_id])
    approver = relationship("User", foreign_keys=[approved_by])
    supplier = relationship("Supplier")


class UsageRequest(Base):
    __tablename__ = "usage_requests"
    id = Column(Integer, primary_key=True)
    company_id = Column(Integer, ForeignKey("companies.id"), nullable=False, index=True)
    item_id = Column(Integer, ForeignKey("items.id"), nullable=False)
    qty = Column(Integer, nullable=False)
    order_ref = Column(String)
    note = Column(Text)
    roll_id = Column(Integer, ForeignKey("fabric_rolls.id"))
    requested_by = Column(Integer, ForeignKey("users.id"), nullable=False)
    status = Column(String, default="pending", nullable=False)  # pending | approved | rejected
    decided_by = Column(Integer, ForeignKey("users.id"))
    decided_at = Column(DateTime)
    decision_note = Column(Text)
    created_at = Column(DateTime, default=utcnow, index=True)

    item = relationship("Item")
    roll = relationship("FabricRoll")
    requester = relationship("User", foreign_keys=[requested_by])
    decider = relationship("User", foreign_keys=[decided_by])


class FabricRoll(Base):
    """A physical roll of a fabric item. For roll-tracked items, item stock = sum of roll lengths."""
    __tablename__ = "fabric_rolls"
    __table_args__ = (UniqueConstraint("item_id", "roll_no"),)
    id = Column(Integer, primary_key=True)
    company_id = Column(Integer, ForeignKey("companies.id"), nullable=False, index=True)
    item_id = Column(Integer, ForeignKey("items.id"), nullable=False, index=True)
    roll_no = Column(String, nullable=False)
    dye_lot = Column(String)
    length_initial = Column(Integer, default=0, nullable=False)
    length_remaining = Column(Integer, default=0, nullable=False)
    status = Column(String, default="active", nullable=False)  # active | finished
    created_at = Column(DateTime, default=utcnow)


class Reservation(Base):
    """Stock held for a confirmed order; it is released or consumed by stock out for that order."""
    __tablename__ = "reservations"
    id = Column(Integer, primary_key=True)
    company_id = Column(Integer, ForeignKey("companies.id"), nullable=False, index=True)
    item_id = Column(Integer, ForeignKey("items.id"), nullable=False, index=True)
    qty = Column(Integer, nullable=False)
    remaining = Column(Integer, nullable=False)
    order_ref = Column(String, nullable=False, index=True)
    note = Column(Text)
    status = Column(String, default="active", nullable=False)  # active | released | consumed
    created_by = Column(Integer, ForeignKey("users.id"), nullable=False)
    created_at = Column(DateTime, default=utcnow)
    closed_by = Column(Integer, ForeignKey("users.id"))
    closed_at = Column(DateTime)

    item = relationship("Item")
    creator = relationship("User", foreign_keys=[created_by])


class AlertSettings(Base):
    __tablename__ = "alert_settings"
    id = Column(Integer, primary_key=True)
    company_id = Column(Integer, ForeignKey("companies.id"), nullable=False, unique=True)
    enabled = Column(Boolean, default=False, nullable=False)
    api_key_enc = Column(Text)
    summary_template_id = Column(String)
    summary_template_lang = Column(String, default="en")
    request_template_id = Column(String)
    request_template_lang = Column(String, default="en")
    daily_time = Column(String, default="09:00", nullable=False)  # Kuwait time, HH:MM
    notify_requests = Column(Boolean, default=True, nullable=False)
    last_summary_date = Column(String)


class AlertLog(Base):
    __tablename__ = "alert_log"
    id = Column(Integer, primary_key=True)
    company_id = Column(Integer, ForeignKey("companies.id"), nullable=False, index=True)
    kind = Column(String, nullable=False)  # summary | request | test
    recipient = Column(String, nullable=False)
    phone = Column(String, nullable=False)
    text = Column(Text)
    status = Column(String, nullable=False)  # sent | failed
    error = Column(Text)
    created_at = Column(DateTime, default=utcnow, index=True)
