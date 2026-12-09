from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy import update
from sqlalchemy.orm import Session, selectinload

from app.auth import current_user, manager
from app.db import get_db
from app.models import Item, Reservation, User, utcnow
from app.routes.items import get_item
from app.serial import reservation_out
from app.stock import available, from_units, order_reservation, to_units

router = APIRouter(prefix="/api/reservations", tags=["reservations"])


class ReservationIn(BaseModel):
    item_id: int
    qty: float
    order_ref: str
    note: str | None = None


@router.get("")
def list_reservations(status: str | None = "active", item_id: int | None = None, order_ref: str | None = None,
                      user: User = Depends(current_user), db: Session = Depends(get_db)):
    q = (db.query(Reservation).options(selectinload(Reservation.item), selectinload(Reservation.creator))
         .filter(Reservation.company_id == user.company_id))
    if status:
        q = q.filter(Reservation.status == status)
    if item_id:
        q = q.filter(Reservation.item_id == item_id)
    if order_ref:
        q = q.filter(Reservation.order_ref.ilike(f"%{order_ref.strip()}%"))
    return [reservation_out(r) for r in q.order_by(Reservation.id.desc()).limit(500).all()]


@router.post("")
def create_reservation(body: ReservationIn, user: User = Depends(manager), db: Session = Depends(get_db)):
    item = get_item(db, body.item_id, user)
    if item.status != "active":
        raise HTTPException(400, "Item is archived")
    order_ref = (body.order_ref or "").strip()
    if not order_ref:
        raise HTTPException(400, "Order reference is required")
    qty = to_units(body.qty)
    held = db.execute(
        update(Item).where(Item.id == item.id, Item.current_qty - Item.reserved_qty >= qty)
        .values(reserved_qty=Item.reserved_qty + qty).returning(Item.reserved_qty)
        .execution_options(synchronize_session=False)).scalar()
    if held is None:
        db.refresh(item)
        raise HTTPException(400, f"Not enough available stock. Available: {from_units(available(item))} {item.unit}")
    r = order_reservation(db, item, order_ref)
    if r:
        r.qty += qty
        r.remaining += qty
    else:
        r = Reservation(company_id=user.company_id, item_id=item.id, qty=qty, remaining=qty, order_ref=order_ref,
                        note=(body.note or "").strip() or None, created_by=user.id)
        db.add(r)
    db.commit()
    db.refresh(r)
    return reservation_out(r)


@router.post("/{rid}/release")
def release(rid: int, user: User = Depends(manager), db: Session = Depends(get_db)):
    r = db.get(Reservation, rid)
    if not r or r.company_id != user.company_id:
        raise HTTPException(404, "Reservation not found")
    remaining = r.remaining
    done = (db.query(Reservation).filter(Reservation.id == r.id, Reservation.status == "active",
                                         Reservation.remaining == remaining)
            .update({Reservation.status: "released", Reservation.closed_by: user.id,
                     Reservation.closed_at: utcnow()}, synchronize_session=False))
    if not done:
        raise HTTPException(409, "Reservation was already used or released")
    db.execute(update(Item).where(Item.id == r.item_id)
               .values(reserved_qty=Item.reserved_qty - remaining).execution_options(synchronize_session=False))
    db.commit()
    db.refresh(r)
    return reservation_out(r)
