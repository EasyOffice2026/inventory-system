from datetime import datetime, timezone

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.orm import Session, selectinload

from app.auth import current_user, manager, require
from app.db import get_db
from app.models import MANAGE_ROLES, Item, UsageRequest, User
from app.routes.items import get_item
from app.serial import request_out
from app.alerts import notify_request
from app.stock import available, deduct_for_order, from_units, get_roll, order_reservation, to_units

router = APIRouter(prefix="/api/requests", tags=["usage requests"])
requester = require("owner", "purchasing", "workshop")


class RequestIn(BaseModel):
    item_id: int
    qty: float
    roll_id: int | None = None
    order_ref: str | None = None
    note: str | None = None


class DecisionIn(BaseModel):
    note: str | None = None
    roll_id: int | None = None


def _get(db: Session, rid: int, user: User) -> UsageRequest:
    r = db.get(UsageRequest, rid)
    if not r or r.company_id != user.company_id:
        raise HTTPException(404, "Request not found")
    return r


def _now():
    return datetime.now(timezone.utc).replace(tzinfo=None)


@router.post("")
def create_request(body: RequestIn, tasks: BackgroundTasks, user: User = Depends(requester),
                   db: Session = Depends(get_db)):
    item = get_item(db, body.item_id, user)
    if item.status != "active":
        raise HTTPException(400, "Item is archived")
    qty = to_units(body.qty)
    order_ref = (body.order_ref or "").strip() or None
    res = order_reservation(db, item, order_ref)
    free = available(item) + (res.remaining if res else 0)
    if qty > free:
        raise HTTPException(400, f"Not enough stock. Available: {from_units(free)} {item.unit}")
    roll = get_roll(db, item, body.roll_id)
    if roll and qty > roll.length_remaining:
        raise HTTPException(400, f"Not enough on roll {roll.roll_no}. Available: "
                                 f"{from_units(roll.length_remaining)} {item.unit}")
    r = UsageRequest(company_id=user.company_id, item_id=item.id, qty=qty, requested_by=user.id,
                     roll_id=roll.id if roll else None, order_ref=order_ref,
                     note=(body.note or "").strip() or None)
    db.add(r)
    db.commit()
    tasks.add_task(notify_request, r.id)
    return request_out(r)


@router.get("")
def list_requests(status: str | None = None, user: User = Depends(current_user), db: Session = Depends(get_db)):
    q = (db.query(UsageRequest)
         .options(selectinload(UsageRequest.item).selectinload(Item.photos),
                  selectinload(UsageRequest.item).selectinload(Item.rolls),
                  selectinload(UsageRequest.item).selectinload(Item.reservations),
                  selectinload(UsageRequest.roll),
                  selectinload(UsageRequest.requester), selectinload(UsageRequest.decider))
         .filter(UsageRequest.company_id == user.company_id))
    if user.role not in MANAGE_ROLES:
        q = q.filter(UsageRequest.requested_by == user.id)
    if status:
        q = q.filter(UsageRequest.status == status)
    return [request_out(r) for r in q.order_by(UsageRequest.id.desc()).limit(300).all()]


def _pending(r: UsageRequest):
    if r.status != "pending":
        raise HTTPException(400, f"Request is already {r.status}")


def _claim(db: Session, r: UsageRequest, values: dict):
    """Moves a request out of pending only if no concurrent decision got there first."""
    claimed = (db.query(UsageRequest).filter(UsageRequest.id == r.id, UsageRequest.status == "pending")
               .update(values, synchronize_session=False))
    if not claimed:
        raise HTTPException(409, "Request was already decided")


@router.post("/{rid}/approve")
def approve(rid: int, body: DecisionIn, user: User = Depends(manager), db: Session = Depends(get_db)):
    r = _get(db, rid, user)
    _pending(r)
    roll = get_roll(db, r.item, body.roll_id) if body.roll_id else r.roll
    _claim(db, r, {"status": "approved", "decided_by": user.id, "decided_at": _now(),
                   "decision_note": (body.note or "").strip() or None, "roll_id": roll.id if roll else None})
    deduct_for_order(db, r.item, r.qty, user, r.order_ref, roll=roll, taken_by=r.requester.name,
                     note=r.note, usage_request_id=r.id, approved_by=user.id)
    db.commit()
    db.refresh(r)
    return request_out(r)


@router.post("/{rid}/reject")
def reject(rid: int, body: DecisionIn, user: User = Depends(manager), db: Session = Depends(get_db)):
    r = _get(db, rid, user)
    _pending(r)
    _claim(db, r, {"status": "rejected", "decided_by": user.id, "decided_at": _now(),
                   "decision_note": (body.note or "").strip() or None})
    db.commit()
    db.refresh(r)
    return request_out(r)


@router.post("/{rid}/cancel")
def cancel(rid: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    r = _get(db, rid, user)
    if r.requested_by != user.id:
        raise HTTPException(403, "Only the requester can cancel")
    _pending(r)
    _claim(db, r, {"status": "cancelled", "decided_at": _now()})
    db.commit()
    db.refresh(r)
    return request_out(r)
