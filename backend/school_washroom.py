"""
School portal: upload geotagged washroom photos and download a PDF report.
Government portal: the same photos/report, read-only, under School Monitoring.

Only JPEG photos that carry a GPS location in their EXIF data are accepted.
Files are stored untouched (re-encoding would strip the geotag) under
uploads/school_washroom/<school_id>/ (uploads/ is git-ignored).
"""
import os
import uuid
from datetime import datetime

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse, Response
from sqlalchemy.orm import Session

from database import SessionLocal
from models import School, User
from washroom_core import (
    SchoolWashroomPhoto, AREAS, MAX_PHOTOS_PER_AREA, read_geotag, read_taken_at,
    distance_m, sha256_of, photo_out, summarize,
)
from washroom_report import build_report
from government_monitoring import _scope, _scoped_schools, _place

router = APIRouter(tags=["School Washroom Photos"])

UPLOAD_ROOT = os.path.join(os.path.dirname(__file__), "uploads", "school_washroom")
MAX_FILE_SIZE_BYTES = 10 * 1024 * 1024
ALLOWED_EXTENSIONS = {"jpg", "jpeg"}


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def _school_for_user(db: Session, user_id: int) -> School:
    user = db.query(User).filter(User.user_id == user_id).first()
    if not user:
        raise HTTPException(status_code=404, detail="User not found")
    if user.role != "SCHOOL":
        raise HTTPException(status_code=403, detail="User is not a SCHOOL role")
    school = db.query(School).filter(School.user_id == user_id).first()
    if not school:
        raise HTTPException(status_code=400, detail="Complete the school profile before uploading photos")
    return school


def _photos(db: Session, school_id: int):
    return db.query(SchoolWashroomPhoto).filter(
        SchoolWashroomPhoto.school_id == school_id
    ).order_by(SchoolWashroomPhoto.uploaded_at.desc()).all()


def _photo_or_404(db: Session, school_id: int, photo_id: int) -> SchoolWashroomPhoto:
    p = db.query(SchoolWashroomPhoto).filter(
        SchoolWashroomPhoto.photo_id == photo_id, SchoolWashroomPhoto.school_id == school_id
    ).first()
    if not p:
        raise HTTPException(status_code=404, detail="Photo not found")
    return p


def _image_response(p: SchoolWashroomPhoto):
    if not os.path.exists(p.stored_path):
        raise HTTPException(status_code=404, detail="Photo file is missing on the server.")
    return FileResponse(p.stored_path, media_type="image/jpeg", filename=p.original_filename,
                        content_disposition_type="inline")


def _pdf_response(school: School, photos, location_text: str = ""):
    try:
        pdf = build_report(school, photos, location_text)
    except ImportError:
        raise HTTPException(status_code=500, detail="PDF support is not installed on the server. Run: pip install reportlab")
    safe = "".join(c if c.isalnum() else "-" for c in (school.udise_code or school.school_name or "school"))
    return Response(pdf, media_type="application/pdf",
                    headers={"Content-Disposition": f'attachment; filename="washroom-report-{safe}.pdf"'})


# ============================================================
# SCHOOL PORTAL
# ============================================================

# GET /school/washroom/{user_id}
@router.get("/school/washroom/{user_id}")
def list_my_washroom_photos(user_id: int, db: Session = Depends(get_db)):
    school = _school_for_user(db, user_id)
    photos = _photos(db, school.school_id)
    return {
        "areas": [{"area": k, "label": l, "required": r} for k, (l, r) in AREAS.items()],
        "maxPerArea": MAX_PHOTOS_PER_AREA,
        "photos": [photo_out(p) for p in photos],
        "summary": summarize(photos),
    }


# POST /school/washroom/{user_id}  (multipart: file, area, note?)
@router.post("/school/washroom/{user_id}")
async def upload_washroom_photo(
    user_id: int,
    file: UploadFile = File(...),
    area: str = Form(...),
    note: str = Form(""),
    db: Session = Depends(get_db),
):
    school = _school_for_user(db, user_id)

    if area not in AREAS:
        raise HTTPException(status_code=400, detail="Choose which washroom area the photo shows.")

    filename = os.path.basename(file.filename or "")
    ext = filename.rsplit(".", 1)[-1].lower() if "." in filename else ""
    if ext not in ALLOWED_EXTENSIONS:
        raise HTTPException(status_code=400, detail="Only JPG photos taken with the camera's location turned on are accepted.")

    contents = await file.read()
    if not contents:
        raise HTTPException(status_code=400, detail="The uploaded file is empty.")
    if len(contents) > MAX_FILE_SIZE_BYTES:
        raise HTTPException(status_code=400, detail="Photo too large. Max size is 10 MB.")
    if not contents.startswith(b"\xff\xd8\xff"):
        raise HTTPException(status_code=400, detail="The file does not look like a valid JPEG photo.")

    geo = read_geotag(contents)
    if geo is None:
        raise HTTPException(
            status_code=400,
            detail="This photo has no location (geotag) in it, so it can't be accepted. Turn on Location for your "
                   "camera app and take the photo again. Photos sent through WhatsApp or screenshots lose their location.",
        )
    lat, lon = geo

    digest = sha256_of(contents)
    if db.query(SchoolWashroomPhoto).filter(
        SchoolWashroomPhoto.school_id == school.school_id, SchoolWashroomPhoto.sha256 == digest
    ).first():
        raise HTTPException(status_code=400, detail="This exact photo has already been uploaded.")

    in_area = db.query(SchoolWashroomPhoto).filter(
        SchoolWashroomPhoto.school_id == school.school_id, SchoolWashroomPhoto.area == area
    ).count()
    if in_area >= MAX_PHOTOS_PER_AREA:
        raise HTTPException(status_code=400,
                            detail=f"You can upload up to {MAX_PHOTOS_PER_AREA} photos per area. Delete one to add another.")

    dist = None
    if school.latitude is not None and school.longitude is not None:
        dist = distance_m(float(school.latitude), float(school.longitude), lat, lon)

    folder = os.path.join(UPLOAD_ROOT, str(school.school_id))
    os.makedirs(folder, exist_ok=True)
    stored_path = os.path.join(folder, f"{uuid.uuid4().hex}.jpg")
    with open(stored_path, "wb") as f:
        f.write(contents)

    photo = SchoolWashroomPhoto(
        school_id=school.school_id, area=area, note=note.strip()[:500] or None,
        latitude=lat, longitude=lon, taken_at=read_taken_at(contents), distance_m=dist,
        original_filename=filename, stored_path=stored_path, file_size_bytes=len(contents),
        sha256=digest, uploaded_at=datetime.utcnow(),
    )
    db.add(photo)
    try:
        db.commit()
    except Exception:
        db.rollback()
        try:
            os.remove(stored_path)
        except OSError:
            pass
        raise
    db.refresh(photo)
    return photo_out(photo)


# GET /school/washroom/{user_id}/report   (declared before the {photo_id} routes)
@router.get("/school/washroom/{user_id}/report")
def my_washroom_report(user_id: int, db: Session = Depends(get_db)):
    school = _school_for_user(db, user_id)
    return _pdf_response(school, _photos(db, school.school_id))


# GET /school/washroom/{user_id}/{photo_id}/image
@router.get("/school/washroom/{user_id}/{photo_id}/image")
def my_washroom_image(user_id: int, photo_id: int, db: Session = Depends(get_db)):
    school = _school_for_user(db, user_id)
    return _image_response(_photo_or_404(db, school.school_id, photo_id))


# DELETE /school/washroom/{user_id}/{photo_id}
@router.delete("/school/washroom/{user_id}/{photo_id}")
def delete_washroom_photo(user_id: int, photo_id: int, db: Session = Depends(get_db)):
    school = _school_for_user(db, user_id)
    p = _photo_or_404(db, school.school_id, photo_id)
    path = p.stored_path
    db.delete(p)
    db.commit()
    try:
        if os.path.exists(path):
            os.remove(path)
    except OSError:
        pass
    return {"message": "Photo deleted."}


# ============================================================
# GOVERNMENT PORTAL (School Monitoring) - read only
# ============================================================

def _gov_school_or_404(db: Session, user_id: int, school_id: int):
    units, scope_ids = _scope(db, user_id)
    school = next((s for s in _scoped_schools(db, scope_ids) if s.school_id == school_id), None)
    if not school:
        raise HTTPException(status_code=404, detail="School not found in your jurisdiction")
    return units, school


# GET /government/schools/{user_id}/{school_id}/washroom/report
@router.get("/government/schools/{user_id}/{school_id}/washroom/report")
def gov_washroom_report(user_id: int, school_id: int, db: Session = Depends(get_db)):
    units, school = _gov_school_or_404(db, user_id, school_id)
    return _pdf_response(school, _photos(db, school.school_id), _place(units, school))


# GET /government/schools/{user_id}/{school_id}/washroom/{photo_id}/image
@router.get("/government/schools/{user_id}/{school_id}/washroom/{photo_id}/image")
def gov_washroom_image(user_id: int, school_id: int, photo_id: int, db: Session = Depends(get_db)):
    _units, school = _gov_school_or_404(db, user_id, school_id)
    return _image_response(_photo_or_404(db, school.school_id, photo_id))
