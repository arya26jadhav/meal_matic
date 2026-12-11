"""Small checks on the uploaded meal photo itself (no AI, no database)."""
from __future__ import annotations

import hashlib
import io
from datetime import date, datetime
from typing import Optional

from PIL import Image

_EXIF_DATETIME_ORIGINAL = 36867
_EXIF_DATETIME = 306
_EXIF_IFD = 0x8769


def photo_hash(contents: bytes) -> str:
    return hashlib.sha256(contents).hexdigest()


def _parse(raw) -> Optional[date]:
    try:
        return datetime.strptime(str(raw).strip()[:19], "%Y:%m:%d %H:%M:%S").date()
    except (ValueError, TypeError):
        return None


def photo_taken_on(contents: bytes) -> Optional[date]:
    """Date the camera recorded, if the file still carries it (re-shared/compressed images often don't)."""
    try:
        exif = Image.open(io.BytesIO(contents)).getexif()
        found = _parse(exif.get_ifd(_EXIF_IFD).get(_EXIF_DATETIME_ORIGINAL)) if exif else None
        return found or (_parse(exif.get(_EXIF_DATETIME)) if exif else None)
    except Exception:
        return None


def freshness_flag(taken: Optional[date], planned: Optional[date], tolerance_days: int = 1) -> Optional[dict]:
    """A flag when the photo was clearly taken on a different day than the meal it is verifying."""
    if not taken or not planned:
        return None
    gap = abs((taken - planned).days)
    if gap <= tolerance_days:
        return None
    return {"severity": "high",
            "message": f"The photo was taken on {taken.isoformat()}, but the planned meal is for "
                       f"{planned.isoformat()} ({gap} days apart). It may be an old photo."}
