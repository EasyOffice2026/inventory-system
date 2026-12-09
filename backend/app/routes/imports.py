import io
import math
import zipfile

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from fastapi.responses import StreamingResponse
from openpyxl import Workbook, load_workbook
from openpyxl.styles import Font
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.auth import manager
from app.db import get_db
from app.models import UNITS, Category, Item, Location, Supplier, User
from app.routes.items import ItemIn, _apply_fields
from app.stock import apply_movement, new_roll, next_code, to_units

router = APIRouter(prefix="/api/items/import", tags=["import"])
MAX_ROWS = 2000
MAX_BYTES = 5 * 1024 * 1024

COLUMNS = [("name", "Name*"), ("type", "Type* (stone/fabric)"), ("category", "Category* (name or prefix)"),
           ("unit", "Unit (g/m/yd)"), ("colour", "Colour"), ("size_shape", "Size / shape"),
           ("supplier", "Supplier"), ("location", "Location"), ("unit_cost", "Unit cost (KWD)"),
           ("min_stock", "Minimum stock"), ("pieces_per_gram", "Pieces per gram"), ("opening_qty", "Opening stock"),
           ("track_rolls", "Track rolls (yes/no)"), ("dye_lot", "Dye lot"), ("notes", "Notes")]
TYPE_ALIASES = {"stone": "stone", "stones": "stone", "حجر": "stone", "أحجار": "stone",
                "fabric": "fabric", "fabrics": "fabric", "قماش": "fabric", "أقمشة": "fabric"}


def _key(label) -> str:
    return str(label or "").split("(")[0].replace("*", "").strip().lower()


HEADER_KEYS = {_key(label): k for k, label in COLUMNS} | {k: k for k, _ in COLUMNS}


@router.get("/template")
def template(user: User = Depends(manager), db: Session = Depends(get_db)):
    wb = Workbook()
    ws = wb.active
    ws.title = "Items"
    ws.append([label for _, label in COLUMNS])
    for cell in ws[1]:
        cell.font = Font(bold=True)
    ws.append(["AB Crystal Round 4mm", "stone", "CRY", "g", "Clear AB", "4mm round", "Swarovski", "Rack A / Box 3",
               0.05, 100, 12, 450, "", "", ""])
    ws.append(["Ivory silk chiffon", "fabric", "Chiffon", "m", "Ivory", "140 cm", "Al Noor Textiles", "Rack F",
               3.5, 10, "", 60, "yes", "LOT-2291", ""])
    for i in range(len(COLUMNS)):
        ws.column_dimensions[ws.cell(1, i + 1).column_letter].width = 22
    cats = wb.create_sheet("Categories")
    cats.append(["Type", "Name", "Prefix"])
    for c in (db.query(Category).filter(Category.company_id == user.company_id, Category.is_active.is_(True))
              .order_by(Category.type, Category.name)):
        cats.append([c.type, c.name, c.code_prefix])
    for row in cats.iter_rows():
        for cell in row:
            if cell.data_type == "f":
                cell.data_type = "s"  # store formula-like names as plain text, without a visible apostrophe
    buf = io.BytesIO()
    wb.save(buf)
    buf.seek(0)
    return StreamingResponse(buf, media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                             headers={"Content-Disposition": 'attachment; filename="item-import-template.xlsx"'})


def _text(v):
    if v is None:
        return None
    s = str(v).strip()
    if isinstance(v, float) and v.is_integer():
        s = str(int(v))
    return s or None


def _num(v, label):
    if v is None or str(v).strip() == "":
        return None
    try:
        n = float(str(v).replace(",", "").strip())
    except ValueError:
        raise HTTPException(400, f"{label} must be a number")
    if not math.isfinite(n):
        raise HTTPException(400, f"{label} must be a number")
    return n


MAX_UNZIPPED = 50 * 1024 * 1024


def _read_rows(data: bytes):
    try:
        if sum(i.file_size for i in zipfile.ZipFile(io.BytesIO(data)).infolist()) > MAX_UNZIPPED:
            raise HTTPException(400, "File is too large")
    except zipfile.BadZipFile:
        raise HTTPException(400, "Could not read the file. Upload the .xlsx template.")
    try:
        wb = load_workbook(io.BytesIO(data), read_only=True, data_only=True)
    except Exception:
        raise HTTPException(400, "Could not read the file. Upload the .xlsx template.")
    ws = wb["Items"] if "Items" in wb.sheetnames else wb.worksheets[0]
    rows = ws.iter_rows(values_only=True)
    header = next(rows, None) or ()
    keys = [HEADER_KEYS.get(_key(h)) for h in header]
    if "name" not in keys or "type" not in keys or "category" not in keys:
        raise HTTPException(400, "Header row must include Name, Type and Category columns")
    out = []
    for n, values in enumerate(rows, start=2):
        if not any(v is not None and str(v).strip() for v in values):
            continue
        out.append((n, {k: v for k, v in zip(keys, values) if k}))
        if len(out) > MAX_ROWS:
            raise HTTPException(400, f"At most {MAX_ROWS} items per import")
    return out


def _by_name(db, model, company_id, name, cache, created):
    key = name.lower()
    if key not in cache:
        obj = db.query(model).filter(model.company_id == company_id, func.lower(model.name) == key).first()
        if not obj:
            obj = model(company_id=company_id, name=name)
            db.add(obj)
            db.flush()
            created.append(name)
        cache[key] = obj
    return cache[key]


@router.post("")
def import_items(file: UploadFile = File(...), commit: bool = Form(False), user: User = Depends(manager),
                 db: Session = Depends(get_db)):
    """Validates every row; with commit=true and no errors, creates all items in one transaction.

    Any error (or a dry run) rolls the whole file back, so a failed row never leaves partial data.
    """
    data = file.file.read(MAX_BYTES + 1)
    if len(data) > MAX_BYTES:
        raise HTTPException(400, "File is larger than 5 MB")
    rows = _read_rows(data)
    if not rows:
        raise HTTPException(400, "The file has no item rows")
    cats = db.query(Category).filter(Category.company_id == user.company_id).all()
    suppliers, locations, new_suppliers, new_locations = {}, {}, [], []
    errors, preview = [], []
    for n, r in rows:
        try:
            type_ = TYPE_ALIASES.get((_text(r.get("type")) or "").lower())
            if not type_:
                raise HTTPException(400, "Type must be stone or fabric")
            cat_name = (_text(r.get("category")) or "").lower()
            cat = next((c for c in cats if c.type == type_ and cat_name in
                        (c.name.lower(), (c.name_ar or "").lower(), c.code_prefix.lower())), None)
            if not cat_name or not cat:
                raise HTTPException(400, f"Unknown {type_} category '{_text(r.get('category')) or ''}'")
            supplier = _text(r.get("supplier"))
            location = _text(r.get("location"))
            body = ItemIn(
                name=_text(r.get("name")) or "", category_id=cat.id, colour=_text(r.get("colour")),
                size_shape=_text(r.get("size_shape")), unit=(_text(r.get("unit")) or UNITS[type_][0]).lower(),
                supplier_id=_by_name(db, Supplier, user.company_id, supplier, suppliers, new_suppliers).id
                if supplier else None,
                location_id=_by_name(db, Location, user.company_id, location, locations, new_locations).id
                if location else None,
                unit_cost=_num(r.get("unit_cost"), "Unit cost"), min_stock=_num(r.get("min_stock"), "Minimum stock"),
                pieces_per_gram=_num(r.get("pieces_per_gram"), "Pieces per gram"), notes=_text(r.get("notes")))
            opening = _num(r.get("opening_qty"), "Opening stock")
            if opening is not None and opening < 0:
                raise HTTPException(400, "Opening stock cannot be negative")
            item = Item(company_id=user.company_id, type=type_, name="", category_id=cat.id,
                        unit=UNITS[type_][0], current_qty=0, min_stock=0, unit_cost=0, created_by=user.id,
                        track_rolls=type_ == "fabric" and (_text(r.get("track_rolls")) or "").lower()
                        in ("yes", "y", "true", "1", "نعم"))
            _apply_fields(db, item, body, user)
            item.code = next_code(db, user.company_id, type_, cat)
            db.add(item)
            db.flush()
            if opening:
                roll = new_roll(db, item, None, _text(r.get("dye_lot"))) if item.track_rolls else None
                apply_movement(db, item, to_units(opening), "in", user, roll=roll, note="Opening stock (import)",
                               unit_cost=item.unit_cost, supplier_id=item.supplier_id)
                if roll:
                    roll.length_initial = roll.length_remaining
            if len(preview) < 100:
                preview.append({"row": n, "code": item.code, "name": item.name, "type": type_,
                                "category": cat.name, "unit": item.unit, "opening_qty": opening or 0})
        except HTTPException as e:
            errors.append({"row": n, "message": e.detail})
    result = {"total": len(rows), "valid": len(rows) - len(errors), "errors": errors[:200], "preview": preview,
              "new_suppliers": new_suppliers, "new_locations": new_locations, "imported": 0}
    if commit and not errors:
        db.commit()
        result["imported"] = len(rows)
    else:
        db.rollback()
    return result
