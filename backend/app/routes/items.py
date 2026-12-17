import io
import os

from fastapi import APIRouter, Depends, File, HTTPException, Query, Request, UploadFile
from fastapi.responses import StreamingResponse
from pydantic import BaseModel
from reportlab.graphics import renderPDF
from reportlab.graphics.barcode.qr import QrCodeWidget
from reportlab.graphics.shapes import Drawing
from reportlab.lib.units import mm
from reportlab.lib.utils import ImageReader
from reportlab.pdfgen import canvas
from sqlalchemy import or_
from sqlalchemy.orm import Session, selectinload

from app.auth import can_see_costs, current_user, manager
from app import vision
from app.db import get_db
from app.media import delete_upload, save_image, upload_path
from app.models import UNITS, Category, FabricRoll, Item, ItemPhoto, Location, StockMovement, Supplier, UsageRequest, User
from app.serial import item_out, movement_out, roll_out
from app.stock import apply_movement, new_roll, next_code, to_units

router = APIRouter(prefix="/api/items", tags=["items"])
MAX_PHOTOS = 4


class ItemIn(BaseModel):
    name: str | None = None
    type: str | None = None
    category_id: int | None = None
    colour: str | None = None
    size_shape: str | None = None
    unit: str | None = None
    supplier_id: int | None = None
    unit_cost: float | None = None
    location_id: int | None = None
    min_stock: float | None = None
    pieces_per_gram: float | None = None
    notes: str | None = None
    initial_qty: float | None = None
    track_rolls: bool | None = None
    roll_no: str | None = None
    dye_lot: str | None = None


class RollsIn(BaseModel):
    dye_lot: str | None = None


def get_item(db: Session, item_id: int, user: User) -> Item:
    item = db.get(Item, item_id)
    if not item or item.company_id != user.company_id:
        raise HTTPException(404, "Item not found")
    return item


def _ref(db, model, obj_id, user, label):
    if obj_id is None:
        return None
    obj = db.get(model, obj_id)
    if not obj or obj.company_id != user.company_id:
        raise HTTPException(400, f"Invalid {label}")
    return obj


@router.get("")
def list_items(q: str | None = None, type: str | None = None, category_id: int | None = None,
               supplier_id: int | None = None, location_id: int | None = None,
               stock: str | None = None, archived: bool = False,
               user: User = Depends(current_user), db: Session = Depends(get_db)):
    query = (db.query(Item).options(selectinload(Item.photos), selectinload(Item.category),
                                    selectinload(Item.supplier), selectinload(Item.location),
                                    selectinload(Item.rolls))
             .filter(Item.company_id == user.company_id,
                     Item.status == ("archived" if archived else "active")))
    if q:
        like = f"%{q.strip()}%"
        query = query.outerjoin(Category, Item.category_id == Category.id).filter(or_(
            Item.code.ilike(like), Item.name.ilike(like), Item.colour.ilike(like),
            Item.size_shape.ilike(like), Category.name.ilike(like), Category.name_ar.ilike(like)))
    for column, value in ((Item.type, type), (Item.category_id, category_id),
                          (Item.supplier_id, supplier_id), (Item.location_id, location_id)):
        if value:
            query = query.filter(column == value)
    free = Item.current_qty - Item.reserved_qty
    if stock == "out":
        query = query.filter(free <= 0)
    elif stock == "low":
        query = query.filter(free > 0, free <= Item.min_stock)
    elif stock == "ok":
        query = query.filter(free > 0, free > Item.min_stock)
    costs = can_see_costs(user)
    return [item_out(i, costs) for i in query.order_by(Item.code).all()]


@router.get("/by-code/{code}")
def item_by_code(code: str, user: User = Depends(current_user), db: Session = Depends(get_db)):
    item = db.query(Item).filter(Item.company_id == user.company_id,
                                 Item.code == code.strip().upper()).first()
    if not item:
        raise HTTPException(404, "Item not found")
    return item_out(item, can_see_costs(user))


@router.get("/{item_id}")
def item_detail(item_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    item = get_item(db, item_id, user)
    costs = can_see_costs(user)
    movements = (db.query(StockMovement).filter(StockMovement.item_id == item.id)
                 .order_by(StockMovement.id.desc()).limit(50).all())
    all_rolls = db.query(FabricRoll).filter(FabricRoll.item_id == item.id).order_by(FabricRoll.id).all()
    return {**item_out(item, costs), "movements": [movement_out(m, costs) for m in movements],
            "all_rolls": [roll_out(r) for r in all_rolls]}


def _apply_fields(db, item: Item, body: ItemIn, user: User):
    if body.name is not None:
        if not body.name.strip():
            raise HTTPException(400, "Name is required")
        item.name = body.name.strip()
    if body.category_id is not None:
        cat = _ref(db, Category, body.category_id, user, "category")
        if cat.type != item.type:
            raise HTTPException(400, "Category belongs to a different item type")
        item.category_id = cat.id
    if body.unit is not None:
        if body.unit not in UNITS[item.type]:
            raise HTTPException(400, f"Unit for {item.type} must be one of {', '.join(UNITS[item.type])}")
        if item.id and body.unit != item.unit and (
                db.query(StockMovement.id).filter(StockMovement.item_id == item.id).first()
                or db.query(UsageRequest.id).filter(UsageRequest.item_id == item.id).first()):
            raise HTTPException(400, "Unit cannot change once the item has stock history")
        item.unit = body.unit
    if "supplier_id" in body.model_fields_set:
        _ref(db, Supplier, body.supplier_id, user, "supplier")
        item.supplier_id = body.supplier_id
    if "location_id" in body.model_fields_set:
        _ref(db, Location, body.location_id, user, "location")
        item.location_id = body.location_id
    if body.unit_cost is not None:
        if body.unit_cost < 0:
            raise HTTPException(400, "Unit cost cannot be negative")
        item.unit_cost = body.unit_cost
    if body.min_stock is not None:
        item.min_stock = to_units(body.min_stock, allow_zero=True)
    if "pieces_per_gram" in body.model_fields_set:
        if body.pieces_per_gram is not None and body.pieces_per_gram <= 0:
            raise HTTPException(400, "Pieces per gram must be positive")
        item.pieces_per_gram = body.pieces_per_gram if item.type == "stone" else None
    for field in ("colour", "size_shape", "notes"):
        if field in body.model_fields_set:
            value = getattr(body, field)
            setattr(item, field, value.strip() if isinstance(value, str) and value.strip() else None)


@router.post("")
def create_item(body: ItemIn, user: User = Depends(manager), db: Session = Depends(get_db)):
    if body.type not in UNITS:
        raise HTTPException(400, "Type must be stone or fabric")
    if not body.category_id or not body.name:
        raise HTTPException(400, "Name and category are required")
    category = _ref(db, Category, body.category_id, user, "category")
    if category.type != body.type:
        raise HTTPException(400, "Category belongs to a different item type")
    item = Item(company_id=user.company_id, type=body.type, name="", category_id=category.id,
                unit=UNITS[body.type][0], current_qty=0, min_stock=0, unit_cost=0, created_by=user.id)
    _apply_fields(db, item, body, user)
    item.code = next_code(db, user.company_id, body.type, category)
    item.track_rolls = bool(body.track_rolls) and body.type == "fabric"
    db.add(item)
    db.flush()
    if body.initial_qty:
        roll = new_roll(db, item, body.roll_no, body.dye_lot) if item.track_rolls else None
        apply_movement(db, item, to_units(body.initial_qty), "in", user, roll=roll, note="Opening stock",
                       unit_cost=item.unit_cost, supplier_id=item.supplier_id)
        if roll:
            roll.length_initial = roll.length_remaining
    db.commit()
    return item_out(item, True)


@router.put("/{item_id}")
def update_item(item_id: int, body: ItemIn, user: User = Depends(manager), db: Session = Depends(get_db)):
    item = get_item(db, item_id, user)
    if body.type is not None and body.type != item.type:
        raise HTTPException(400, "Item type cannot be changed; its code depends on it")
    _apply_fields(db, item, body, user)
    db.commit()
    return item_out(item, True)


@router.post("/{item_id}/rolls/enable")
def enable_rolls(item_id: int, body: RollsIn, user: User = Depends(manager), db: Session = Depends(get_db)):
    """Switches a fabric to per-roll tracking; current stock becomes the first roll. Cannot be undone."""
    item = get_item(db, item_id, user)
    if item.type != "fabric":
        raise HTTPException(400, "Only fabrics can be tracked by roll")
    if item.track_rolls:
        raise HTTPException(400, "Item is already tracked by roll")
    db.refresh(item, with_for_update=True)
    item.track_rolls = True
    if item.current_qty > 0:
        roll = new_roll(db, item, None, body.dye_lot)
        roll.length_initial = roll.length_remaining = item.current_qty
    db.commit()
    db.refresh(item)
    return item_out(item, True)


@router.put("/{item_id}/rolls/{roll_id}")
def update_roll(item_id: int, roll_id: int, body: RollsIn, user: User = Depends(manager),
                db: Session = Depends(get_db)):
    item = get_item(db, item_id, user)
    roll = db.get(FabricRoll, roll_id)
    if not roll or roll.item_id != item.id:
        raise HTTPException(404, "Roll not found")
    roll.dye_lot = (body.dye_lot or "").strip() or None
    db.commit()
    return roll_out(roll)


@router.post("/{item_id}/archive")
def archive_item(item_id: int, user: User = Depends(manager), db: Session = Depends(get_db)):
    item = get_item(db, item_id, user)
    item.status = "archived"
    db.commit()
    return item_out(item, True)


@router.post("/{item_id}/restore")
def restore_item(item_id: int, user: User = Depends(manager), db: Session = Depends(get_db)):
    item = get_item(db, item_id, user)
    item.status = "active"
    db.commit()
    return item_out(item, True)


@router.post("/{item_id}/photos")
def add_photo(item_id: int, file: UploadFile = File(...), user: User = Depends(manager),
              db: Session = Depends(get_db)):
    item = get_item(db, item_id, user)
    if len(item.photos) >= MAX_PHOTOS:
        raise HTTPException(400, f"An item can have at most {MAX_PHOTOS} photos")
    url, thumb = save_image(file, f"items/{user.company_id}", thumb=400)
    db.add(ItemPhoto(item_id=item.id, image_url=url, thumb_url=thumb, is_primary=not item.photos,
                     embedding=vision.embed_upload(url)))
    db.commit()
    db.refresh(item)
    return item_out(item, True)


@router.post("/{item_id}/photos/{photo_id}/primary")
def set_primary(item_id: int, photo_id: int, user: User = Depends(manager), db: Session = Depends(get_db)):
    item = get_item(db, item_id, user)
    if photo_id not in {p.id for p in item.photos}:
        raise HTTPException(404, "Photo not found")
    for p in item.photos:
        p.is_primary = p.id == photo_id
    db.commit()
    db.refresh(item)
    return item_out(item, True)


@router.delete("/{item_id}/photos/{photo_id}")
def delete_photo(item_id: int, photo_id: int, user: User = Depends(manager), db: Session = Depends(get_db)):
    item = get_item(db, item_id, user)
    photo = next((p for p in item.photos if p.id == photo_id), None)
    if not photo:
        raise HTTPException(404, "Photo not found")
    was_primary = photo.is_primary
    item.photos.remove(photo)
    db.flush()
    if was_primary and item.photos:
        item.photos[0].is_primary = True
    db.commit()
    delete_upload(photo.image_url)
    delete_upload(photo.thumb_url)
    db.refresh(item)
    return item_out(item, True)


def public_base(request: Request) -> str:
    return (os.environ.get("PUBLIC_URL") or str(request.base_url)).rstrip("/")


def _fit(c, text, font, size, width):
    c.setFont(font, size)
    while text and c.stringWidth(text, font, size) > width:
        text = text[:-2] + "…" if len(text) > 2 else ""
    return text


@router.get("/labels/pdf")
def labels_pdf(request: Request, ids: str = Query(...), copies: int = Query(1, ge=1, le=50),
               user: User = Depends(current_user), db: Session = Depends(get_db)):
    try:
        id_list = [int(x) for x in ids.split(",") if x.strip()]
    except ValueError:
        raise HTTPException(400, "Invalid ids")
    if len(id_list) > 200:
        raise HTTPException(400, "Print at most 200 items at a time")
    items = [get_item(db, i, user) for i in id_list]
    if not items:
        raise HTTPException(400, "No items selected")
    base = public_base(request)
    W, H = 50 * mm, 30 * mm
    buf = io.BytesIO()
    c = canvas.Canvas(buf, pagesize=(W, H))
    c.setTitle("Item labels")
    for item in items:
        for _ in range(copies):
            qr = QrCodeWidget(f"{base}/i/{item.code}", barLevel="M")
            x0, y0, x1, y1 = qr.getBounds()
            side = 26 * mm
            d = Drawing(side, side, transform=[side / (x1 - x0), 0, 0, side / (y1 - y0), 0, 0])
            d.add(qr)
            renderPDF.draw(d, c, 1.5 * mm, (H - side) / 2)
            tx, tw = 28.5 * mm, 20.5 * mm
            c.setFillColorRGB(0, 0, 0)
            c.drawString(tx, H - 6 * mm, _fit(c, item.code, "Helvetica-Bold", 8, tw))
            c.drawString(tx, H - 10 * mm, _fit(c, item.name, "Helvetica", 6.5, tw))
            if item.colour:
                c.drawString(tx, H - 13.5 * mm, _fit(c, item.colour, "Helvetica", 6, tw))
            thumb = upload_path(item.photos[0].thumb_url) if item.photos else None
            if thumb:
                try:
                    c.drawImage(ImageReader(thumb), tx, 2 * mm, 12 * mm, 12 * mm,
                                preserveAspectRatio=True, anchor="sw")
                except Exception:
                    pass
            c.showPage()
    c.save()
    buf.seek(0)
    return StreamingResponse(buf, media_type="application/pdf",
                             headers={"Content-Disposition": 'inline; filename="labels.pdf"'})

