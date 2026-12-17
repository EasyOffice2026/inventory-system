import numpy as np
from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app import vision
from app.auth import can_see_costs, current_user, owner
from app.db import get_db
from app.media import read_image
from app.models import Company, Item, ItemPhoto, User
from app.serial import item_out

router = APIRouter(prefix="/api/scan", tags=["scan"])
RESULTS = 5
# With enough photos, the company's average photo vector is subtracted first. This removes what all photos share
# (background, lighting, "a close-up of a small object") and separates items far better than raw CLIP similarity.
CENTER_MIN_PHOTOS = 8
# Similarity that maps to an 80% score, measured on varied re-shoots of the same item vs. different items.
BOUNDARY_CENTERED, BOUNDARY_RAW = 0.385, 0.90


def _unit(m: np.ndarray) -> np.ndarray:
    n = np.linalg.norm(m, axis=-1, keepdims=True)
    return m / np.where(n == 0, 1, n)


def _percent(sim: float, boundary: float) -> int:
    score = 80 * sim / boundary if sim <= boundary else 80 + 20 * (sim - boundary) / (1 - boundary)
    return int(round(min(100.0, max(0.0, score))))


class ScanSettingsIn(BaseModel):
    match_threshold: int


@router.get("/settings")
def read_settings(user: User = Depends(current_user), db: Session = Depends(get_db)):
    return {"match_threshold": db.get(Company, user.company_id).match_threshold, "enabled": vision.enabled()}


@router.put("/settings")
def update_settings(body: ScanSettingsIn, user: User = Depends(owner), db: Session = Depends(get_db)):
    if not 50 <= body.match_threshold <= 99:
        raise HTTPException(400, "Match threshold must be between 50% and 99%")
    company = db.get(Company, user.company_id)
    company.match_threshold = body.match_threshold
    db.commit()
    return read_settings(user, db)


@router.post("/photo")
def match_photo(file: UploadFile = File(...), user: User = Depends(current_user), db: Session = Depends(get_db)):
    if not vision.enabled():
        raise HTTPException(503, "Photo recognition is not available")
    query = vision.embed(read_image(file, 640))
    rows = (db.query(ItemPhoto.item_id, ItemPhoto.embedding).join(Item, Item.id == ItemPhoto.item_id)
            .filter(Item.company_id == user.company_id, Item.status == "active", ItemPhoto.embedding.isnot(None))
            .all())
    best: dict[int, float] = {}
    boundary = BOUNDARY_RAW
    if rows and query is not None:
        matrix = np.stack([np.frombuffer(e, dtype=np.float32) for _, e in rows])
        if len(rows) >= CENTER_MIN_PHOTOS:
            mean = matrix.mean(axis=0)
            matrix, query, boundary = _unit(matrix - mean), _unit(query - mean), BOUNDARY_CENTERED
        for (item_id, _), sim in zip(rows, matrix @ query):
            best[item_id] = max(best.get(item_id, -1.0), float(sim))
    top = sorted(best.items(), key=lambda kv: kv[1], reverse=True)[:RESULTS]
    items = {i.id: i for i in db.query(Item).filter(Item.id.in_([i for i, _ in top])).all()}
    threshold = db.get(Company, user.company_id).match_threshold
    results = [{"item": item_out(items[i], can_see_costs(user)), "score": _percent(s, boundary)} for i, s in top]
    return {"threshold": threshold, "confident": bool(results) and results[0]["score"] >= threshold,
            "results": results}
