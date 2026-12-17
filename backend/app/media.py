import io
import os
import uuid

from fastapi import HTTPException, UploadFile
from PIL import Image, ImageOps
from pillow_heif import register_heif_opener

register_heif_opener()

from app.db import UPLOAD_DIR

MAX_BYTES = 10 * 1024 * 1024
INVOICE_MAX_BYTES = 15 * 1024 * 1024
MAX_PIXELS = 60_000_000


def save_image(upload: UploadFile, folder: str, size: int = 1600, thumb: int | None = None,
               max_bytes: int = MAX_BYTES):
    """Stores a re-encoded JPEG (strips metadata, fixes rotation). Returns (url, thumb_url)."""
    data = upload.file.read(max_bytes + 1)
    if len(data) > max_bytes:
        raise HTTPException(400, f"Image is larger than {max_bytes // (1024 * 1024)} MB")
    img = open_image(data, size)
    os.makedirs(os.path.join(UPLOAD_DIR, folder), exist_ok=True)
    name = uuid.uuid4().hex

    def write(im, suffix, max_side):
        im = im.copy()
        im.thumbnail((max_side, max_side))
        filename = f"{name}{suffix}.jpg"
        im.save(os.path.join(UPLOAD_DIR, folder, filename), "JPEG", quality=85, optimize=True)
        return f"/uploads/{folder}/{filename}"

    url = write(img, "", size)
    return url, (write(img, "_t", thumb) if thumb else None)


def read_image(upload: UploadFile, size: int = 1600) -> Image.Image:
    data = upload.file.read(MAX_BYTES + 1)
    if len(data) > MAX_BYTES:
        raise HTTPException(400, "Image is larger than 10 MB")
    return open_image(data, size)


def open_image(data: bytes, size: int) -> Image.Image:
    """Decodes JPEG/PNG/WebP/HEIC, fixes rotation and returns an RGB image no larger than `size`."""
    try:
        img = Image.open(io.BytesIO(data))
        if img.width * img.height > MAX_PIXELS:
            raise HTTPException(400, "Image resolution is too large")
        img.draft("RGB", (size, size))
        img = ImageOps.exif_transpose(img)
        img = img.convert("RGB")
        img.thumbnail((size, size))
        return img
    except HTTPException:
        raise
    except Exception:
        raise HTTPException(400, "File is not a supported image")


def delete_upload(url: str | None):
    if not url or not url.startswith("/uploads/"):
        return
    path = os.path.normpath(os.path.join(UPLOAD_DIR, url[len("/uploads/"):]))
    if path.startswith(os.path.normpath(UPLOAD_DIR)) and os.path.isfile(path):
        os.remove(path)


def upload_path(url: str) -> str | None:
    if not url or not url.startswith("/uploads/"):
        return None
    path = os.path.normpath(os.path.join(UPLOAD_DIR, url[len("/uploads/"):]))
    return path if path.startswith(os.path.normpath(UPLOAD_DIR)) and os.path.isfile(path) else None
