from decimal import ROUND_HALF_UP, Decimal

from fastapi import HTTPException
from sqlalchemy import func, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models import QTY_SCALE, TYPES, Category, CodeCounter, FabricRoll, Item, Reservation, StockMovement, User, utcnow


def to_units(value, allow_zero=False, allow_negative=False) -> int:
    try:
        units = int((Decimal(str(value)) * QTY_SCALE).quantize(Decimal("1"), rounding=ROUND_HALF_UP))
    except Exception:
        raise HTTPException(400, "Invalid quantity")
    if units == 0 and not allow_zero:
        raise HTTPException(400, "Quantity must be greater than zero")
    if units < 0 and not allow_negative:
        raise HTTPException(400, "Quantity cannot be negative")
    return units


def from_units(units) -> float:
    return round((units or 0) / QTY_SCALE, 2)


def available(item: Item) -> int:
    return item.current_qty - (item.reserved_qty or 0)


def stock_status(item: Item) -> str:
    free = available(item)
    if free <= 0:
        return "out"
    if item.min_stock and free <= item.min_stock:
        return "low"
    return "ok"


def next_code(db: Session, company_id: int, item_type: str, category: Category) -> str:
    prefix = f"{TYPES[item_type]}-{category.code_prefix}"
    for _ in range(3):
        number = db.execute(
            update(CodeCounter)
            .where(CodeCounter.company_id == company_id, CodeCounter.prefix == prefix)
            .values(last_number=CodeCounter.last_number + 1)
            .returning(CodeCounter.last_number)
        ).scalar()
        if number is not None:
            return f"{prefix}-{number:04d}"
        try:
            with db.begin_nested():
                db.add(CodeCounter(company_id=company_id, prefix=prefix, last_number=1))
            return f"{prefix}-0001"
        except IntegrityError:
            continue
    raise HTTPException(409, "Could not allocate an item code, please retry")


def apply_movement(db: Session, item: Item, change: int, movement_type: str, user: User,
                   roll: FabricRoll | None = None, release: int = 0, respect_reserved: bool = False,
                   **fields) -> StockMovement:
    """Changes stock and writes the ledger row in the caller's transaction.

    The conditional UPDATEs are atomic, so concurrent deductions can never take stock (or a roll)
    below zero, and usage cannot eat into stock reserved for other orders (respect_reserved).
    `release` is the part of a deduction taken from this order's own reservation.
    """
    if change == 0:
        raise HTTPException(400, "Quantity change cannot be zero")
    if item.status != "active":
        raise HTTPException(400, "Item is archived")
    if item.track_rolls and roll is None:
        raise HTTPException(400, "Choose the roll")
    if roll is not None:
        if roll.item_id != item.id:
            raise HTTPException(400, "Roll belongs to a different item")
        left = db.execute(
            update(FabricRoll)
            .where(FabricRoll.id == roll.id, FabricRoll.length_remaining + change >= 0)
            .values(length_remaining=FabricRoll.length_remaining + change)
            .returning(FabricRoll.length_remaining)
            .execution_options(synchronize_session=False)
        ).scalar()
        if left is None:
            db.refresh(roll)
            raise HTTPException(400, f"Not enough on roll {roll.roll_no}. Available: "
                                     f"{from_units(roll.length_remaining)} {item.unit}")
        db.execute(update(FabricRoll).where(FabricRoll.id == roll.id)
                   .values(status="active" if left > 0 else "finished")
                   .execution_options(synchronize_session=False))
    cond = [Item.id == item.id, Item.company_id == user.company_id, Item.current_qty + change >= 0]
    if roll is None:
        cond.append(Item.track_rolls.is_(False))
    values = {"current_qty": Item.current_qty + change}
    if respect_reserved:
        cond.append(Item.current_qty + change >= Item.reserved_qty - release)
    if release:
        cond.append(Item.reserved_qty >= release)
        values["reserved_qty"] = Item.reserved_qty - release
    after = db.execute(
        update(Item).where(*cond).values(**values).returning(Item.current_qty)
        .execution_options(synchronize_session=False)
    ).scalar()
    if after is None:
        db.refresh(item)
        if item.track_rolls and roll is None:
            raise HTTPException(400, "Choose the roll")
        free = item.current_qty - (item.reserved_qty - release if respect_reserved else 0)
        msg = f"Not enough stock. Available: {from_units(max(free, 0))} {item.unit}"
        if respect_reserved and item.reserved_qty - release > 0:
            msg += f" ({from_units(item.reserved_qty - release)} {item.unit} reserved for other orders)"
        raise HTTPException(400, msg)
    if movement_type == "out" and fields.get("unit_cost") is None:
        fields["unit_cost"] = item.unit_cost
    movement = StockMovement(
        company_id=user.company_id, item_id=item.id, type=movement_type, roll_id=roll.id if roll else None,
        qty_before=after - change, qty_change=change, qty_after=after, user_id=user.id, **fields)
    db.add(movement)
    db.flush()
    db.refresh(item)
    if roll is not None:
        db.refresh(roll)
    return movement


def order_reservation(db: Session, item: Item, order_ref: str | None) -> Reservation | None:
    if not order_ref:
        return None
    return (db.query(Reservation)
            .filter(Reservation.item_id == item.id, Reservation.status == "active",
                    func.lower(Reservation.order_ref) == func.lower(order_ref.strip()))
            .order_by(Reservation.id).first())


def deduct_for_order(db: Session, item: Item, qty: int, user: User, order_ref: str | None = None,
                     roll: FabricRoll | None = None, **fields) -> StockMovement:
    """Stock out that first uses the order's own reservation and never touches other orders' reservations."""
    res = order_reservation(db, item, order_ref)
    release = min(qty, res.remaining) if res else 0
    movement = apply_movement(db, item, -qty, "out", user, roll=roll, release=release, respect_reserved=True,
                              order_ref=order_ref, **fields)
    if res and release:
        done = (db.query(Reservation)
                .filter(Reservation.id == res.id, Reservation.status == "active", Reservation.remaining >= release)
                .update({Reservation.remaining: Reservation.remaining - release}, synchronize_session=False))
        if not done:
            raise HTTPException(409, "Reservation changed, please retry")
        db.refresh(res)
        if res.remaining == 0:
            res.status, res.closed_at, res.closed_by = "consumed", utcnow(), user.id
    return movement


def get_roll(db: Session, item: Item, roll_id: int | None) -> FabricRoll | None:
    if roll_id is None:
        return None
    roll = db.get(FabricRoll, roll_id)
    if not roll or roll.item_id != item.id:
        raise HTTPException(400, "Invalid roll")
    return roll


def new_roll(db: Session, item: Item, roll_no: str | None = None, dye_lot: str | None = None) -> FabricRoll:
    roll_no = (roll_no or "").strip().upper()
    if not roll_no:
        taken = {r for (r,) in db.query(FabricRoll.roll_no).filter(FabricRoll.item_id == item.id)}
        n = len(taken) + 1
        while f"R{n:02d}" in taken:
            n += 1
        roll_no = f"R{n:02d}"
    if db.query(FabricRoll.id).filter(FabricRoll.item_id == item.id, FabricRoll.roll_no == roll_no).first():
        raise HTTPException(400, f"Roll {roll_no} already exists for this item")
    roll = FabricRoll(company_id=item.company_id, item_id=item.id, roll_no=roll_no,
                      dye_lot=(dye_lot or "").strip() or None, length_initial=0, length_remaining=0)
    db.add(roll)
    db.flush()
    return roll
