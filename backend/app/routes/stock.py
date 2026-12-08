import io
from datetime import datetime, timedelta

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from fastapi.responses import StreamingResponse
from openpyxl import Workbook
from openpyxl.styles import Font
from pydantic import BaseModel
from sqlalchemy.orm import Session, selectinload

from app.auth import can_see_costs, current_user, manager
from app.db import get_db
from app.media import save_image
from app.models import StockMovement, Supplier, User
from app.routes.items import get_item
from app.serial import item_out, movement_out
from app.stock import apply_movement, from_units, to_units

router = APIRouter(prefix="/api", tags=["stock"])

ADJUST_REASONS = ("count_correction", "damaged", "lost", "returned", "entry_error", "other")


class OutIn(BaseModel):
    item_id: int
    qty: float
    order_ref: str | None = None
    taken_by: str | None = None
    note: str | None = None


class AdjustIn(BaseModel):
    item_id: int
    change: float
    reason: str
    note: str | None = None


class CountLine(BaseModel):
    item_id: int
    counted_qty: float
    reason: str | None = None


class CountIn(BaseModel):
    counts: list[CountLine]
    note: str | None = None


def _clean(value):
    return value.strip() if isinstance(value, str) and value.strip() else None


@router.post("/stock/in")
def stock_in(item_id: int = Form(...), qty: float = Form(...), supplier_id: int | None = Form(None),
             unit_cost: float | None = Form(None), invoice_no: str | None = Form(None),
             note: str | None = Form(None), invoice: UploadFile | None = File(None),
             user: User = Depends(manager), db: Session = Depends(get_db)):
    item = get_item(db, item_id, user)
    if supplier_id is not None:
        supplier = db.get(Supplier, supplier_id)
        if not supplier or supplier.company_id != user.company_id:
            raise HTTPException(400, "Invalid supplier")
    if unit_cost is not None and unit_cost < 0:
        raise HTTPException(400, "Unit cost cannot be negative")
    attachment = save_image(invoice, f"invoices/{user.company_id}")[0] if invoice and invoice.filename else None
    movement = apply_movement(
        db, item, to_units(qty), "in", user, supplier_id=supplier_id or item.supplier_id,
        unit_cost=unit_cost if unit_cost is not None else item.unit_cost,
        invoice_no=_clean(invoice_no), note=_clean(note), attachment_url=attachment)
    if unit_cost is not None:
        item.unit_cost = unit_cost
    if supplier_id and not item.supplier_id:
        item.supplier_id = supplier_id
    db.commit()
    return {"movement": movement_out(movement, True), "item": item_out(item, True)}


@router.post("/stock/out")
def stock_out(body: OutIn, user: User = Depends(manager), db: Session = Depends(get_db)):
    item = get_item(db, body.item_id, user)
    movement = apply_movement(db, item, -to_units(body.qty), "out", user, order_ref=_clean(body.order_ref),
                              taken_by=_clean(body.taken_by), note=_clean(body.note))
    db.commit()
    return {"movement": movement_out(movement, True), "item": item_out(item, True)}


@router.post("/stock/adjust")
def stock_adjust(body: AdjustIn, user: User = Depends(manager), db: Session = Depends(get_db)):
    if body.reason not in ADJUST_REASONS:
        raise HTTPException(400, "Invalid reason")
    item = get_item(db, body.item_id, user)
    movement = apply_movement(db, item, to_units(body.change, allow_negative=True), "adjustment", user,
                              reason=body.reason, note=_clean(body.note))
    db.commit()
    return {"movement": movement_out(movement, True), "item": item_out(item, True)}


@router.post("/stock/count")
def stock_count(body: CountIn, user: User = Depends(manager), db: Session = Depends(get_db)):
    if not body.counts:
        raise HTTPException(400, "No counts entered")
    results = []
    for line in body.counts:
        reason = line.reason or "count_correction"
        if reason not in ADJUST_REASONS:
            raise HTTPException(400, "Invalid reason")
        item = get_item(db, line.item_id, user)
        counted = to_units(line.counted_qty, allow_zero=True)
        db.refresh(item, with_for_update=True)
        diff = counted - item.current_qty
        if diff:
            movement = apply_movement(db, item, diff, "adjustment", user, reason=reason,
                                      note=_clean(body.note) or "Physical stock count")
            if movement.qty_after != counted:
                raise HTTPException(409, f"Stock of {item.code} changed during the count. Please save again.")
        results.append({"item_id": item.id, "code": item.code, "difference": from_units(diff),
                        "current_qty": from_units(item.current_qty)})
    db.commit()
    return {"results": results, "adjusted": sum(1 for r in results if r["difference"])}


def _movements_query(db, user, item_id=None, type=None, user_id=None, order_ref=None,
                     date_from=None, date_to=None, tz=0):
    q = (db.query(StockMovement)
         .options(selectinload(StockMovement.item), selectinload(StockMovement.user),
                  selectinload(StockMovement.approver), selectinload(StockMovement.supplier))
         .filter(StockMovement.company_id == user.company_id))
    if item_id:
        q = q.filter(StockMovement.item_id == item_id)
    if type:
        q = q.filter(StockMovement.type == type)
    if user_id:
        q = q.filter(StockMovement.user_id == user_id)
    if order_ref:
        q = q.filter(StockMovement.order_ref.ilike(f"%{order_ref.strip()}%"))
    shift = timedelta(minutes=max(-840, min(840, tz)))  # client's UTC offset; dates are local days
    try:
        if date_from:
            q = q.filter(StockMovement.created_at >= datetime.fromisoformat(date_from) - shift)
        if date_to:
            q = q.filter(StockMovement.created_at < datetime.fromisoformat(date_to) + timedelta(days=1) - shift)
    except ValueError:
        raise HTTPException(400, "Invalid date")
    return q.order_by(StockMovement.id.desc())


@router.get("/movements")
def list_movements(item_id: int | None = None, type: str | None = None, user_id: int | None = None,
                   order_ref: str | None = None, date_from: str | None = None, date_to: str | None = None, tz: int = 0,
                   limit: int = 100, offset: int = 0,
                   user: User = Depends(current_user), db: Session = Depends(get_db)):
    q = _movements_query(db, user, item_id, type, user_id, order_ref, date_from, date_to, tz)
    total = q.count()
    rows = q.offset(max(offset, 0)).limit(min(max(limit, 1), 500)).all()
    costs = can_see_costs(user)
    return {"total": total, "rows": [movement_out(m, costs) for m in rows]}


def _cell(v):
    if isinstance(v, str) and v[:1] in ("=", "+", "-", "@", "\t", "\r"):
        return "'" + v
    return v


@router.get("/movements/export")
def export_movements(item_id: int | None = None, type: str | None = None, user_id: int | None = None,
                     order_ref: str | None = None, date_from: str | None = None, date_to: str | None = None, tz: int = 0,
                     user: User = Depends(manager), db: Session = Depends(get_db)):
    rows = _movements_query(db, user, item_id, type, user_id, order_ref, date_from, date_to, tz).limit(50000).all()
    wb = Workbook()
    ws = wb.active
    ws.title = "Movements"
    headers = ["Date (UTC)", "Code", "Item", "Type", "Unit", "Before", "Change", "After", "Order / design",
               "Taken by", "Reason", "Supplier", "Invoice", "Unit cost", "Recorded by", "Approved by", "Note"]
    ws.append(headers)
    for cell in ws[1]:
        cell.font = Font(bold=True)
    for m in rows:
        ws.append([_cell(v) for v in [m.created_at.strftime("%Y-%m-%d %H:%M"), m.item.code, m.item.name, m.type, m.item.unit,
                   from_units(m.qty_before), from_units(m.qty_change), from_units(m.qty_after), m.order_ref,
                   m.taken_by, m.reason, m.supplier.name if m.supplier else None, m.invoice_no, m.unit_cost,
                   m.user.name, m.approver.name if m.approver else None, m.note]])
    for col, width in zip("ABCDEFGHIJKLMNOPQ", (17, 14, 28, 11, 6, 10, 10, 10, 16, 16, 16, 18, 12, 10, 16, 16, 30)):
        ws.column_dimensions[col].width = width
    ws.freeze_panes = "A2"
    buf = io.BytesIO()
    wb.save(buf)
    buf.seek(0)
    name = f"stock-movements-{datetime.utcnow():%Y%m%d}.xlsx"
    return StreamingResponse(buf, media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                             headers={"Content-Disposition": f'attachment; filename="{name}"'})

