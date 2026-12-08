from decimal import ROUND_HALF_UP, Decimal

from fastapi import HTTPException
from sqlalchemy import update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models import QTY_SCALE, TYPES, Category, CodeCounter, Item, StockMovement, User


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


def stock_status(item: Item) -> str:
    if item.current_qty <= 0:
        return "out"
    if item.min_stock and item.current_qty <= item.min_stock:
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
                   **fields) -> StockMovement:
    """Changes stock and writes the ledger row in the caller's transaction.

    The conditional UPDATE is atomic, so concurrent deductions can never take stock below zero.
    """
    if change == 0:
        raise HTTPException(400, "Quantity change cannot be zero")
    if item.status != "active":
        raise HTTPException(400, "Item is archived")
    after = db.execute(
        update(Item)
        .where(Item.id == item.id, Item.company_id == user.company_id,
               Item.current_qty + change >= 0)
        .values(current_qty=Item.current_qty + change)
        .returning(Item.current_qty)
        .execution_options(synchronize_session=False)
    ).scalar()
    if after is None:
        db.refresh(item)
        raise HTTPException(400, f"Not enough stock. Available: {from_units(item.current_qty)} {item.unit}")
    movement = StockMovement(
        company_id=user.company_id, item_id=item.id, type=movement_type,
        qty_before=after - change, qty_change=change, qty_after=after, user_id=user.id, **fields)
    db.add(movement)
    db.flush()
    db.refresh(item)
    return movement
