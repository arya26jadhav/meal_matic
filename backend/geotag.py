"""
Shared geotag (EXIF GPS) helpers for every photo upload that must prove where it was taken
(washroom photos, meal verification), plus the table that stores a meal verification's geotag.

Free of router imports so any router / core module can import it.
"""
import hashlib
import io
import math
from datetime import datetime, timedelta
from typing import Optional

from PIL import Image
from sqlalchemy import Column, Integer, String, DateTime, Numeric, Float, ForeignKey

from database import Base

GEOTAG_REQUIRED_MESSAGE = (
    "This photo has no location (geotag) in it, so it can't be accepted. Turn on Location for your "
    "camera app and take the photo again. Photos sent through WhatsApp or screenshots lose their location."
)

_GPS_IFD = 0x8825
_EXIF_IFD = 0x8769


class VerificationGeotag(Base):
    """Geotag of the photo behind a meal verification (kept in its own table so `verification` is untouched)."""
    __tablename__ = "verification_geotag"

    verification_id = Column(
        Integer, ForeignKey("verification.verification_id", ondelete="CASCADE"), primary_key=True
    )
    school_id = Column(Integer, ForeignKey("school.school_id", ondelete="CASCADE"), nullable=False, index=True)
    latitude = Column(Numeric(10, 7), nullable=False)
    longitude = Column(Numeric(10, 7), nullable=False)
    taken_at = Column(DateTime, nullable=True)
    distance_m = Column(Float, nullable=True)       # distance from the school's saved location
    sha256 = Column(String(64), nullable=False, index=True)
    recorded_at = Column(DateTime, nullable=False, default=datetime.utcnow)


def _to_degrees(value) -> Optional[float]:
    try:
        d, m, s = (float(x) for x in value)
        return d + m / 60.0 + s / 3600.0
    except (TypeError, ValueError, ZeroDivisionError):
        return None


def read_geotag(contents: bytes) -> Optional[tuple[float, float]]:
    """(latitude, longitude) from the photo's EXIF GPS block, or None if it has no usable geotag."""
    try:
        gps = Image.open(io.BytesIO(contents)).getexif().get_ifd(_GPS_IFD)
    except Exception:
        return None
    if not gps:
        return None
    lat = _to_degrees(gps.get(2))
    lon = _to_degrees(gps.get(4))
    if lat is None or lon is None:
        return None
    if str(gps.get(1, "N")).strip().upper().startswith("S"):
        lat = -lat
    if str(gps.get(3, "E")).strip().upper().startswith("W"):
        lon = -lon
    if not (-90 <= lat <= 90 and -180 <= lon <= 180):
        return None
    if abs(lat) < 1e-6 and abs(lon) < 1e-6:      # (0, 0) is what broken cameras write
        return None
    return lat, lon


def read_taken_at(contents: bytes) -> Optional[datetime]:
    try:
        exif = Image.open(io.BytesIO(contents)).getexif()
        raw = exif.get_ifd(_EXIF_IFD).get(36867) or exif.get(306)   # DateTimeOriginal, then DateTime
        return datetime.strptime(str(raw).strip()[:19], "%Y:%m:%d %H:%M:%S") if raw else None
    except Exception:
        return None


def distance_m(lat1, lon1, lat2, lon2) -> float:
    """Great-circle distance in metres."""
    r = 6371000.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp, dl = p2 - p1, math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r * math.asin(math.sqrt(a))


def sha256_of(contents: bytes) -> str:
    return hashlib.sha256(contents).hexdigest()


def capture_flags(taken_at: Optional[datetime], dist: Optional[float],
                  max_distance_m: float, max_age_days: int) -> list[str]:
    """Human-readable reasons a geotagged photo deserves a second look (it is still accepted)."""
    flags = []
    if dist is not None and dist > max_distance_m:
        far = f"{dist / 1000:.1f} km" if dist >= 1000 else f"{int(dist)} m"
        flags.append(f"Taken {far} from the school's saved location")
    if taken_at is None:
        flags.append("No capture time in the photo")
    elif taken_at < datetime.utcnow() - timedelta(days=max_age_days):
        flags.append(f"Taken more than {max_age_days} days ago")
    return flags
