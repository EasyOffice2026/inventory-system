"""Image embeddings for photo recognition (CLIP via fastembed, ONNX on CPU)."""
import logging
import os
import threading

import numpy as np
from PIL import Image

from app.media import upload_path

log = logging.getLogger("inventory.vision")
MODEL = "Qdrant/clip-ViT-B-32-vision"
_model = None
_lock = threading.Lock()
_embedder = None  # test hook: callable(Image) -> np.ndarray


def enabled() -> bool:
    return _embedder is not None or os.environ.get("IMAGE_MATCH", "on") != "off"


def set_embedder(fn):
    global _embedder
    _embedder = fn


def _clip(img: Image.Image) -> np.ndarray:
    global _model
    with _lock:
        if _model is None:
            from fastembed import ImageEmbedding
            _model = ImageEmbedding(MODEL, cache_dir=os.environ.get("FASTEMBED_CACHE"))
        return next(iter(_model.embed([img])))


def embed(img: Image.Image) -> np.ndarray | None:
    if not enabled():
        return None
    vec = np.asarray((_embedder or _clip)(img.convert("RGB")), dtype=np.float32)
    norm = float(np.linalg.norm(vec))
    return vec / norm if norm else None


def embed_upload(url: str) -> bytes | None:
    path = upload_path(url)
    if not path:
        return None
    try:
        with Image.open(path) as img:
            vec = embed(img)
        return vec.tobytes() if vec is not None else None
    except Exception:
        log.exception("Could not embed %s", url)
        return None


def backfill():
    """Embeds every item photo saved before photo recognition existed (or whose embedding failed)."""
    from app.db import SessionLocal
    from app.models import ItemPhoto
    if not enabled():
        return
    db = SessionLocal()
    try:
        for photo in db.query(ItemPhoto).filter(ItemPhoto.embedding.is_(None)).all():
            photo.embedding = embed_upload(photo.image_url)
            db.commit()
        if _embedder is None:
            _clip(Image.new("RGB", (32, 32)))  # load the model before the first scan
    except Exception:
        log.exception("Photo embedding backfill failed")
    finally:
        db.close()


def start_backfill():
    if enabled():
        threading.Thread(target=backfill, name="photo-embeddings", daemon=True).start()
