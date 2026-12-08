from app.models import Item, StockMovement, UsageRequest, User
from app.stock import from_units, stock_status


def iso(dt):
    return dt.isoformat() + "Z" if dt else None


def user_out(u: User):
    return {"id": u.id, "username": u.username, "name": u.name, "phone": u.phone, "role": u.role,
            "language": u.language, "is_active": u.is_active}


def photo_out(p):
    return {"id": p.id, "image_url": p.image_url, "thumb_url": p.thumb_url, "is_primary": p.is_primary}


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
        "usage_request_id": m.usage_request_id, "created_at": iso(m.created_at),
    }
    if costs:
        data["unit_cost"] = m.unit_cost
    return data


def request_out(r: UsageRequest):
    return {
        "id": r.id, "item_id": r.item_id, "item_code": r.item.code, "item_name": r.item.name,
        "unit": r.item.unit, "thumb_url": r.item.photos[0].thumb_url if r.item.photos else None,
        "available": from_units(r.item.current_qty), "qty": from_units(r.qty),
        "order_ref": r.order_ref, "note": r.note, "status": r.status,
        "requested_by": r.requester.name, "requested_by_id": r.requested_by,
        "decided_by": r.decider.name if r.decider else None, "decided_at": iso(r.decided_at),
        "decision_note": r.decision_note, "created_at": iso(r.created_at),
    }
