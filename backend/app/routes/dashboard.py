from datetime import datetime

from fastapi import APIRouter, Depends
from sqlalchemy import func
from sqlalchemy.orm import Session, selectinload

from app.auth import can_see_costs, current_user
from app.db import get_db
from app.models import Item, StockMovement, UsageRequest, User
from app.serial import item_out, movement_out
from app.stock import available, from_units

router = APIRouter(prefix="/api", tags=["dashboard"])


@router.get("/dashboard")
def dashboard(user: User = Depends(current_user), db: Session = Depends(get_db)):
    costs = can_see_costs(user)
    items = (db.query(Item).options(selectinload(Item.photos), selectinload(Item.category))
             .filter(Item.company_id == user.company_id, Item.status == "active").all())
    out = [i for i in items if available(i) <= 0]
    low = [i for i in items if 0 < available(i) <= (i.min_stock or 0)]
    month_start = datetime.utcnow().replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    used = (db.query(StockMovement.item_id, func.sum(-StockMovement.qty_change).label("used"))
            .filter(StockMovement.company_id == user.company_id, StockMovement.type == "out",
                    StockMovement.created_at >= month_start)
            .group_by(StockMovement.item_id).order_by(func.sum(-StockMovement.qty_change).desc()).limit(5).all())
    by_id = {i.id: i for i in items}
    top = [{**item_out(by_id[iid], costs), "used": from_units(q)} for iid, q in used if iid in by_id]
    recent = (db.query(StockMovement)
              .options(selectinload(StockMovement.item), selectinload(StockMovement.user),
                       selectinload(StockMovement.approver), selectinload(StockMovement.supplier))
              .filter(StockMovement.company_id == user.company_id)
              .order_by(StockMovement.id.desc()).limit(10).all())
    pending = db.query(UsageRequest).filter(UsageRequest.company_id == user.company_id,
                                            UsageRequest.status == "pending")
    if not costs:
        pending = pending.filter(UsageRequest.requested_by == user.id)
    data = {
        "total_items": len(items),
        "stones": sum(1 for i in items if i.type == "stone"),
        "fabrics": sum(1 for i in items if i.type == "fabric"),
        "low_count": len(low), "out_count": len(out),
        "alerts": [item_out(i, costs) for i in sorted(out + low, key=lambda i: (available(i) > 0, i.code))][:20],
        "most_used": top,
        "recent": [movement_out(m, costs) for m in recent],
        "pending_requests": pending.count(),
        "reserved_items": sum(1 for i in items if i.reserved_qty),
    }
    if costs:
        data["stock_value"] = round(sum(from_units(i.current_qty) * (i.unit_cost or 0) for i in items), 3)
    return data
