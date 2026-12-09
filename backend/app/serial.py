from app.models import FabricRoll, Item, Reservation, StockMovement, UsageRequest, User
from app.stock import available, from_units, stock_status


def iso(dt):
    return dt.isoformat() + "Z" if dt else None


def user_out(u: User):
    return {"id": u.id, "username": u.username, "name": u.name, "phone": u.phone, "role": u.role,
            "language": u.language, "is_active": u.is_active, "whatsapp_alerts": bool(u.whatsapp_alerts),
            "managed_by_hrm": u.hrm_user_id is not None}


def photo_out(p):
    return {"id": p.id, "image_url": p.image_url, "thumb_url": p.thumb_url, "is_primary": p.is_primary}


def roll_out(r: FabricRoll):
    return {"id": r.id, "roll_no": r.roll_no, "dye_lot": r.dye_lot, "length_initial": from_units(r.length_initial),
            "length_remaining": from_units(r.length_remaining), "status": r.status, "created_at": iso(r.created_at)}


def reservation_out(r: Reservation):
    return {"id": r.id, "item_id": r.item_id, "item_code": r.item.code, "item_name": r.item.name, "unit": r.item.unit,
            "qty": from_units(r.qty), "remaining": from_units(r.remaining), "order_ref": r.order_ref, "note": r.note,
            "status": r.status, "created_by": r.creator.name, "created_at": iso(r.created_at),
            "closed_at": iso(r.closed_at)}


def item_out(i: Item, costs: bool):
    primary = i.photos[0] if i.photos else None
    data = {
        "id": i.id, "code": i.code, "name": i.name, "type": i.type,
        "category_id": i.category_id, "category": i.category.name if i.category else None,
        "category_ar": i.category.name_ar if i.category else None,
        "colour": i.colour, "size_shape": i.size_shape, "unit": i.unit,
        "supplier_id": i.supplier_id, "supplier": i.supplier.name if i.supplier else None,
        "location_id": i.location_id, "location": i.location.name if i.location else None,
        "min_stock": from_units(i.min_stock), "current_qty": from_units(i.current_qty),
        "reserved_qty": from_units(i.reserved_qty), "available_qty": from_units(available(i)),
        "track_rolls": bool(i.track_rolls),
        "rolls": [roll_out(r) for r in i.rolls if r.status == "active"] if i.track_rolls else [],
        "pieces_per_gram": i.pieces_per_gram, "notes": i.notes, "status": i.status,
        "stock_status": stock_status(i),
        "thumb_url": primary.thumb_url if primary else None,
        "photos": [photo_out(p) for p in i.photos],
        "created_at": iso(i.created_at), "updated_at": iso(i.updated_at),
    }
    if costs:
        data["unit_cost"] = i.unit_cost
        data["stock_value"] = round(from_units(i.current_qty) * (i.unit_cost or 0), 3)
    return data


def movement_out(m: StockMovement, costs: bool):
    data = {
        "id": m.id, "item_id": m.item_id, "item_code": m.item.code, "item_name": m.item.name,
        "unit": m.item.unit, "type": m.type,
        "qty_before": from_units(m.qty_before), "qty_change": from_units(m.qty_change),
        "qty_after": from_units(m.qty_after), "order_ref": m.order_ref, "taken_by": m.taken_by,
        "reason": m.reason, "note": m.note, "invoice_no": m.invoice_no,
        "supplier": m.supplier.name if m.supplier else None, "attachment_url": m.attachment_url if costs else None,
        "user": m.user.name, "approved_by": m.approver.name if m.approver else None,
        "usage_request_id": m.usage_request_id, "roll_no": m.roll.roll_no if m.roll_id else None,
        "dye_lot": m.roll.dye_lot if m.roll_id else None, "created_at": iso(m.created_at),
    }
    if costs:
        data["unit_cost"] = m.unit_cost
    return data


def request_out(r: UsageRequest):
    return {
        "id": r.id, "item_id": r.item_id, "item_code": r.item.code, "item_name": r.item.name,
        "unit": r.item.unit, "thumb_url": r.item.photos[0].thumb_url if r.item.photos else None,
        "available": from_units(available(r.item) + _own_reserved(r)), "qty": from_units(r.qty),
        "track_rolls": bool(r.item.track_rolls), "roll_id": r.roll_id, "roll_no": r.roll.roll_no if r.roll_id else None,
        "rolls": [roll_out(x) for x in r.item.rolls if x.status == "active"] if r.item.track_rolls else [],
        "order_ref": r.order_ref, "note": r.note, "status": r.status,
        "requested_by": r.requester.name, "requested_by_id": r.requested_by,
        "decided_by": r.decider.name if r.decider else None, "decided_at": iso(r.decided_at),
        "decision_note": r.decision_note, "created_at": iso(r.created_at),
    }


def _own_reserved(r: UsageRequest) -> int:
    """Stock reserved for the request's own order is available to that request."""
    if not r.order_ref or r.status != "pending":
        return 0
    ref = r.order_ref.strip().lower()
    return sum(x.remaining for x in r.item.reservations if x.status == "active" and x.order_ref.strip().lower() == ref)
