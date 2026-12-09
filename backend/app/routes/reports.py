import io
import math
from collections import defaultdict
from datetime import datetime, timedelta

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import StreamingResponse
from openpyxl import Workbook
from openpyxl.styles import Font
from sqlalchemy import func
from sqlalchemy.orm import Session, selectinload

from app.auth import manager
from app.db import get_db
from app.models import Item, Reservation, StockMovement, User
from app.routes.stock import _cell, date_filter
from app.serial import reservation_out
from app.stock import available, from_units

router = APIRouter(prefix="/api/reports", tags=["reports"])
NO_ORDER = "(no order)"


def _table(columns, rows, fmt, name, totals=None):
    if fmt != "xlsx":
        return {"columns": [{"key": k, "label": label, "kind": kind} for k, label, kind in columns],
                "rows": rows, "totals": totals or {}}
    wb = Workbook()
    ws = wb.active
    ws.title = name[:31]
    ws.append([label for _, label, _ in columns])
    for cell in ws[1]:
        cell.font = Font(bold=True)
    for r in rows:
        ws.append([_cell(r.get(k)) for k, _, _ in columns])
    if totals:
        ws.append([totals.get(k, "Total" if i == 0 else None) for i, (k, _, _) in enumerate(columns)])
        for cell in ws[ws.max_row]:
            cell.font = Font(bold=True)
    for i, (k, label, kind) in enumerate(columns):
        ws.column_dimensions[ws.cell(1, i + 1).column_letter].width = 30 if kind == "text" else 14
    ws.freeze_panes = "A2"
    buf = io.BytesIO()
    wb.save(buf)
    buf.seek(0)
    filename = f"{name}-{datetime.utcnow():%Y%m%d}.xlsx"
    return StreamingResponse(buf, media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                             headers={"Content-Disposition": f'attachment; filename="{filename}"'})


def _cost(m: StockMovement) -> float:
    unit_cost = m.unit_cost if m.unit_cost is not None else (m.item.unit_cost or 0)
    return abs(from_units(m.qty_change)) * unit_cost


def _usage(db, user, date_from=None, date_to=None, tz=0, since=None):
    q = (db.query(StockMovement).options(selectinload(StockMovement.item))
         .filter(StockMovement.company_id == user.company_id, StockMovement.type == "out"))
    if since:
        q = q.filter(StockMovement.created_at >= since)
    return date_filter(q, date_from, date_to, tz).all()


def _r3(v):
    return round(v, 3)


@router.get("/usage-by-item")
def usage_by_item(date_from: str | None = None, date_to: str | None = None, tz: int = 0, format: str = "json",
                  user: User = Depends(manager), db: Session = Depends(get_db)):
    acc = {}
    for m in _usage(db, user, date_from, date_to, tz):
        a = acc.setdefault(m.item_id, {"code": m.item.code, "name": m.item.name, "unit": m.item.unit,
                                       "qty": 0, "cost": 0.0, "orders": set()})
        a["qty"] -= m.qty_change
        a["cost"] += _cost(m)
        if m.order_ref:
            a["orders"].add(m.order_ref.strip().lower())
    rows = [{**a, "qty": from_units(a["qty"]), "cost": _r3(a["cost"]), "orders": len(a["orders"])}
            for a in sorted(acc.values(), key=lambda a: -a["cost"])]
    cols = [("code", "Code", "code"), ("name", "Item", "text"), ("unit", "Unit", "unit"), ("qty", "Used", "qty"),
            ("orders", "Orders", "int"), ("cost", "Cost", "money")]
    return _table(cols, rows, format, "usage-by-item", {"cost": _r3(sum(r["cost"] for r in rows))})


@router.get("/usage-by-order")
def usage_by_order(date_from: str | None = None, date_to: str | None = None, tz: int = 0, q: str | None = None,
                   format: str = "json", user: User = Depends(manager), db: Session = Depends(get_db)):
    acc = {}
    for m in _usage(db, user, date_from, date_to, tz):
        ref = (m.order_ref or "").strip() or NO_ORDER
        a = acc.setdefault(ref.lower(), {"order_ref": ref, "lines": 0, "items": set(), "cost": 0.0, "last": None,
                                          "reserved": 0.0})
        a["lines"] += 1
        a["items"].add(m.item_id)
        a["cost"] += _cost(m)
        a["last"] = max(a["last"] or m.created_at, m.created_at)
    for r in (db.query(Reservation).options(selectinload(Reservation.item))
              .filter(Reservation.company_id == user.company_id, Reservation.status == "active")):
        ref = r.order_ref.strip()
        a = acc.setdefault(ref.lower(), {"order_ref": ref, "lines": 0, "items": set(), "cost": 0.0, "last": None,
                                          "reserved": 0.0})
        a["reserved"] += from_units(r.remaining) * (r.item.unit_cost or 0)
    needle = (q or "").strip().lower()
    rows = [{"order_ref": a["order_ref"], "lines": a["lines"], "items": len(a["items"]), "cost": _r3(a["cost"]),
             "reserved_cost": _r3(a["reserved"]), "last_used": a["last"].isoformat() + "Z" if a["last"] else None}
            for key, a in acc.items() if not needle or needle in key]
    rows.sort(key=lambda r: r["last_used"] or "9999", reverse=True)
    cols = [("order_ref", "Order / design", "order"), ("items", "Items", "int"), ("lines", "Entries", "int"),
            ("cost", "Material cost", "money"), ("reserved_cost", "Still reserved", "money"),
            ("last_used", "Last used", "date")]
    return _table(cols, rows, format, "usage-by-order", {"cost": _r3(sum(r["cost"] for r in rows)),
                                                         "reserved_cost": _r3(sum(r["reserved_cost"] for r in rows))})


@router.get("/order")
def order_detail(ref: str, user: User = Depends(manager), db: Session = Depends(get_db)):
    """Materials used and still reserved for one order, with material cost."""
    ref = ref.strip()
    if not ref:
        raise HTTPException(400, "Order reference is required")
    q = (db.query(StockMovement).options(selectinload(StockMovement.item), selectinload(StockMovement.roll))
         .filter(StockMovement.company_id == user.company_id, StockMovement.type == "out"))
    q = q.filter(StockMovement.order_ref.is_(None)) if ref == NO_ORDER else q.filter(func.lower(func.trim(StockMovement.order_ref)) == func.lower(ref))
    acc = {}
    for m in q.all():
        a = acc.setdefault(m.item_id, {"item_id": m.item_id, "code": m.item.code, "name": m.item.name,
                                       "unit": m.item.unit, "qty": 0, "cost": 0.0, "rolls": set()})
        a["qty"] -= m.qty_change
        a["cost"] += _cost(m)
        if m.roll_id:
            a["rolls"].add(f"{m.roll.roll_no}" + (f" ({m.roll.dye_lot})" if m.roll.dye_lot else ""))
    used = [{**a, "qty": from_units(a["qty"]), "cost": _r3(a["cost"]), "rolls": ", ".join(sorted(a["rolls"]))}
            for a in sorted(acc.values(), key=lambda a: a["code"])]
    reserved = (db.query(Reservation).options(selectinload(Reservation.item), selectinload(Reservation.creator))
                .filter(Reservation.company_id == user.company_id, Reservation.status == "active",
                        func.lower(Reservation.order_ref) == func.lower(ref)).all())
    return {"order_ref": ref, "used": used, "total_cost": _r3(sum(u["cost"] for u in used)),
            "reserved": [reservation_out(r) for r in reserved],
            "reserved_cost": _r3(sum(from_units(r.remaining) * (r.item.unit_cost or 0) for r in reserved))}


@router.get("/usage-by-month")
def usage_by_month(months: int = 12, tz: int = 0, format: str = "json", user: User = Depends(manager),
                   db: Session = Depends(get_db)):
    months = max(1, min(months, 36))
    shift = timedelta(minutes=max(-840, min(840, tz)))
    now = datetime.utcnow() + shift
    y, mo = now.year, now.month - months + 1
    while mo <= 0:
        y, mo = y - 1, mo + 12
    start = datetime(y, mo, 1) - shift
    acc = defaultdict(lambda: {"g": 0, "m": 0, "yd": 0, "cost": 0.0})
    for m in _usage(db, user, since=start):
        a = acc[(m.created_at + shift).strftime("%Y-%m")]
        a[m.item.unit] -= m.qty_change
        a["cost"] += _cost(m)
    rows = []
    for i in range(months):
        yy, mm = y + (mo - 1 + i) // 12, (mo - 1 + i) % 12 + 1
        key = f"{yy}-{mm:02d}"
        a = acc.get(key, {"g": 0, "m": 0, "yd": 0, "cost": 0.0})
        rows.append({"month": key, "stones_g": from_units(a["g"]), "fabric_m": from_units(a["m"]),
                     "fabric_yd": from_units(a["yd"]), "cost": _r3(a["cost"])})
    rows.reverse()
    cols = [("month", "Month", "text"), ("stones_g", "Stones (g)", "qty"), ("fabric_m", "Fabric (m)", "qty"),
            ("fabric_yd", "Fabric (yd)", "qty"), ("cost", "Cost", "money")]
    return _table(cols, rows, format, "usage-by-month", {"cost": _r3(sum(r["cost"] for r in rows))})


@router.get("/valuation")
def valuation(format: str = "json", user: User = Depends(manager), db: Session = Depends(get_db)):
    items = (db.query(Item).options(selectinload(Item.category))
             .filter(Item.company_id == user.company_id, Item.status == "active").all())
    acc = {}
    for i in items:
        a = acc.setdefault((i.category_id, i.unit), {"type": i.type, "category": i.category.name, "unit": i.unit,
                                                     "items": 0, "qty": 0, "reserved": 0, "value": 0.0})
        a["items"] += 1
        a["qty"] += i.current_qty
        a["reserved"] += i.reserved_qty or 0
        a["value"] += from_units(i.current_qty) * (i.unit_cost or 0)
    rows = [{**a, "qty": from_units(a["qty"]), "reserved": from_units(a["reserved"]), "value": _r3(a["value"])}
            for a in sorted(acc.values(), key=lambda a: (a["type"], a["category"]))]
    cols = [("type", "Type", "type"), ("category", "Category", "text"), ("unit", "Unit", "unit"),
            ("items", "Items", "int"), ("qty", "In stock", "qty"), ("reserved", "Reserved", "qty"),
            ("value", "Stock value", "money")]
    return _table(cols, rows, format, "stock-valuation",
                  {"items": sum(r["items"] for r in rows), "value": _r3(sum(r["value"] for r in rows))})


@router.get("/supplier-purchases")
def supplier_purchases(date_from: str | None = None, date_to: str | None = None, tz: int = 0, format: str = "json",
                       user: User = Depends(manager), db: Session = Depends(get_db)):
    q = (db.query(StockMovement).options(selectinload(StockMovement.item), selectinload(StockMovement.supplier))
         .filter(StockMovement.company_id == user.company_id, StockMovement.type == "in"))
    acc = {}
    for m in date_filter(q, date_from, date_to, tz).all():
        name = m.supplier.name if m.supplier else "(no supplier)"
        a = acc.setdefault(name, {"supplier": name, "receipts": 0, "items": set(), "invoices": set(),
                                  "value": 0.0, "last": None})
        a["receipts"] += 1
        a["items"].add(m.item_id)
        if m.invoice_no:
            a["invoices"].add(m.invoice_no)
        a["value"] += from_units(m.qty_change) * (m.unit_cost or 0)
        a["last"] = max(a["last"] or m.created_at, m.created_at)
    rows = [{"supplier": a["supplier"], "receipts": a["receipts"], "items": len(a["items"]),
             "invoices": len(a["invoices"]), "value": _r3(a["value"]), "last_received": a["last"].isoformat() + "Z"}
            for a in sorted(acc.values(), key=lambda a: -a["value"])]
    cols = [("supplier", "Supplier", "text"), ("receipts", "Receipts", "int"), ("items", "Items", "int"),
            ("invoices", "Invoices", "int"), ("value", "Purchase value", "money"),
            ("last_received", "Last received", "date")]
    return _table(cols, rows, format, "supplier-purchases", {"value": _r3(sum(r["value"] for r in rows))})


@router.get("/reorder")
def reorder(months: int = 3, cover: float = 2, factor: float = 1, format: str = "json",
            user: User = Depends(manager), db: Session = Depends(get_db)):
    """Suggests reorder quantities: average monthly usage x months to cover x season factor + minimum - available."""
    months = max(1, min(months, 24))
    if not (0 < cover <= 12) or not (0 < factor <= 5):
        raise HTTPException(400, "Cover must be 0-12 months and factor 0-5")
    used = defaultdict(int)
    for m in _usage(db, user, since=datetime.utcnow() - timedelta(days=30 * months)):
        used[m.item_id] -= m.qty_change
    items = (db.query(Item).options(selectinload(Item.supplier))
             .filter(Item.company_id == user.company_id, Item.status == "active").all())
    rows = []
    for i in items:
        avg = used.get(i.id, 0) / months
        need = avg * cover * factor + (i.min_stock or 0) - available(i)
        if need <= 0:
            continue
        qty = math.ceil(need) / 100
        rows.append({"item_id": i.id, "code": i.code, "name": i.name, "unit": i.unit,
                     "supplier": i.supplier.name if i.supplier else None,
                     "available": from_units(available(i)), "reserved": from_units(i.reserved_qty),
                     "min_stock": from_units(i.min_stock), "avg_monthly": from_units(round(avg)),
                     "suggested": qty, "est_cost": _r3(qty * (i.unit_cost or 0))})
    rows.sort(key=lambda r: (r["supplier"] or "~", r["code"]))
    cols = [("code", "Code", "code"), ("name", "Item", "text"), ("supplier", "Supplier", "text"),
            ("unit", "Unit", "unit"), ("available", "Available", "qty"), ("reserved", "Reserved", "qty"),
            ("min_stock", "Minimum", "qty"), ("avg_monthly", "Avg. monthly use", "qty"),
            ("suggested", "Suggested order", "qty"), ("est_cost", "Est. cost", "money")]
    return _table(cols, rows, format, "reorder-suggestions", {"est_cost": _r3(sum(r["est_cost"] for r in rows))})
