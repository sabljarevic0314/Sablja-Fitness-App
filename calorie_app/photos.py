"""Journal photo storage: copies images into data/photos/YYYY-MM/ and makes thumbnails."""

from __future__ import annotations

import io
import uuid
from datetime import date
from pathlib import Path

from PIL import Image, ImageOps

from .config import PHOTOS_DIR

ALLOWED = {".jpg", ".jpeg", ".png", ".webp"}
MAX_SIDE = 2400   # stored image (keeps the folder small but sharp)
THUMB_SIDE = 360


def store(src: Path, day: date) -> str:
    """Copy (and downscale) an image; returns its path relative to PHOTOS_DIR."""
    if src.suffix.lower() not in ALLOWED:
        raise ValueError("Use a JPG, PNG or WEBP image.")
    rel = Path(day.strftime("%Y-%m")) / f"{day.isoformat()}_{uuid.uuid4().hex[:8]}.jpg"
    dest = PHOTOS_DIR / rel
    dest.parent.mkdir(parents=True, exist_ok=True)
    with Image.open(src) as im:
        im = ImageOps.exif_transpose(im).convert("RGB")  # honour phone rotation, drop alpha
        im.thumbnail((MAX_SIDE, MAX_SIDE))
        im.save(dest, "JPEG", quality=88)  # re-encoding also strips EXIF metadata (GPS etc.)
        im.thumbnail((THUMB_SIDE, THUMB_SIDE))
        im.save(thumb_path(dest), "JPEG", quality=80)
    return rel.as_posix()


def thumb_path(full: Path) -> Path:
    return full.with_name(full.stem + "_thumb.jpg")


def full_path(rel: str) -> Path:
    return PHOTOS_DIR / rel


def read_thumb(rel: str) -> bytes | None:
    p = thumb_path(full_path(rel))
    if not p.exists():
        return read_full(rel)
    return p.read_bytes()


def read_full(rel: str, max_side: int = 1600) -> bytes | None:
    p = full_path(rel)
    if not p.exists():
        return None
    with Image.open(p) as im:
        im.thumbnail((max_side, max_side))
        buf = io.BytesIO()
        im.convert("RGB").save(buf, "JPEG", quality=88)
        return buf.getvalue()


def delete(rel: str) -> None:
    p = full_path(rel)
    for f in (p, thumb_path(p)):
        try:
            f.unlink()
        except FileNotFoundError:
            pass
