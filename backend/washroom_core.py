"""
Washroom photo evidence: model, geotag (EXIF GPS) reading and summary helpers.

Free of router imports so school_washroom.py (school + govt endpoints) and
government_monitoring.py (school detail) can both use it without a circular import.
"""
import os
from datetime import datetime, timedelta
from typing import Optional

from sqlalchemy import Column, Integer, String, DateTime, Text, Numeric, Float, ForeignKey

from database import Base
from geotag import read_geotag, read_taken_at, distance_m, sha256_of  # noqa: F401  (re-exported for school_washroom.py)

# A photo further than this from the school's saved location is flagged (not rejected).
MAX_DISTANCE_M = float(os.getenv("WASHROOM_MAX_DISTANCE_M", "500"))
# A photo taken longer ago than this is flagged as possibly old.
MAX_AGE_DAYS = int(os.getenv("WASHROOM_MAX_AGE_DAYS", "30"))
MAX_PHOTOS_PER_AREA = 5

# key -> (label, required for the school's report to count as complete)
AREAS = {
    "BOYS_WASHROOM": ("Boys' Washroom", True),
    "GIRLS_WASHROOM": ("Girls' Washroom", True),
    "HANDWASH_STATION": ("Handwashing Station", True),
    "STAFF_WASHROOM": ("Staff Washroom", False),
    "CWSN_WASHROOM": ("Accessible (CWSN) Washroom", False),
}


class SchoolWashroomPhoto(Base):
    __tablename__ = "school_washroom_photo"

    photo_id = Column(Integer, primary_key=True, index=True)
    school_id = Column(Integer, ForeignKey("school.school_id", ondelete="CASCADE"), nullable=False, index=True)
    area = Column(String(30), nullable=False)               # key from AREAS
    note = Column(Text, nullable=True)
    latitude = Column(Numeric(10, 7), nullable=False)       # read from the photo's EXIF GPS tag
    longitude = Column(Numeric(10, 7), nullable=False)
    taken_at = Column(DateTime, nullable=True)              # camera capture time from EXIF, if present
    distance_m = Column(Float, nullable=True)               # distance from the school's saved location
    original_filename = Column(String(255), nullable=False)
    stored_path = Column(Text, nullable=False)
    file_size_bytes = Column(Integer, nullable=False)
    sha256 = Column(String(64), nullable=False, index=True)
    uploaded_at = Column(DateTime, nullable=False, default=datetime.utcnow)


# EXIF / geotag helpers live in geotag.py (shared with meal verification).


# ------------------------------------------------------------------ output

def flags_for(p: SchoolWashroomPhoto) -> list[str]:
    flags = []
    if p.distance_m is not None and p.distance_m > MAX_DISTANCE_M:
        km = p.distance_m / 1000
        far = f"{km:.1f} km" if km >= 1 else f"{int(p.distance_m)} m"
        flags.append(f"Taken {far} from the school's saved location")
    if p.taken_at is None:
        flags.append("No capture time in the photo")
    elif p.taken_at < datetime.utcnow() - timedelta(days=MAX_AGE_DAYS):
        flags.append(f"Taken more than {MAX_AGE_DAYS} days ago")
    return flags


def photo_out(p: SchoolWashroomPhoto) -> dict:
    lat, lon = float(p.latitude), float(p.longitude)
    return {
        "id": p.photo_id,
        "area": p.area,
        "areaLabel": AREAS.get(p.area, (p.area,))[0],
        "note": p.note or "",
        "latitude": lat,
        "longitude": lon,
        "mapUrl": f"https://www.google.com/maps?q={lat:.6f},{lon:.6f}",
        "takenAt": p.taken_at.isoformat() if p.taken_at else None,
        "distanceM": round(p.distance_m) if p.distance_m is not None else None,
        "uploadedAt": p.uploaded_at.isoformat() if p.uploaded_at else None,
        "fileName": p.original_filename,
        "flags": flags_for(p),
    }


def summarize(photos: list[SchoolWashroomPhoto]) -> dict:
    counts = {k: 0 for k in AREAS}
    for p in photos:
        if p.area in counts:
            counts[p.area] += 1
    required = [k for k, (_l, req) in AREAS.items() if req]
    missing = [AREAS[k][0] for k in required if counts[k] == 0]
    return {
        "total": len(photos),
        "areas": [
            {"area": k, "label": AREAS[k][0], "required": AREAS[k][1], "count": counts[k]}
            for k in AREAS
        ],
        "requiredCovered": len(required) - len(missing),
        "requiredTotal": len(required),
        "missing": missing,
        "complete": not missing,
        "flagged": sum(1 for p in photos if flags_for(p)),
        "lastUploadedAt": max((p.uploaded_at for p in photos), default=None).isoformat() if photos else None,
    }
