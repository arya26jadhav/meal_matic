import os
from datetime import datetime, date as date_type
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, UploadFile, File, Form
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from database import SessionLocal
from models import School, User, Implementation, Attendance, Wastage
from attendance_ocr import extract_attendance_counts

router = APIRouter(prefix="/school", tags=["Daily Data"])

UPLOAD_ROOT = os.path.join(os.path.dirname(__file__), "uploads", "school_documents")
MAX_FILE_SIZE_BYTES = 10 * 1024 * 1024  # 10 MB

ALLOWED_PHOTO_TYPES = {"image/jpeg", "image/png", "image/webp"}


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def _get_school_or_404(db: Session, user_id: int) -> School:
    user = db.query(User).filter(User.user_id == user_id).first()
    if not user:
        raise HTTPException(status_code=404, detail="User not found")

    if user.role != "SCHOOL":
        raise HTTPException(status_code=403, detail="User is not a SCHOOL role")

    school = db.query(School).filter(School.user_id == user_id).first()
    if not school:
        raise HTTPException(
            status_code=400,
            detail="Complete the school profile before using this feature"
        )
    return school


def _get_implementation_for_school(db: Session, school_id: int) -> Implementation:
    impl = db.query(Implementation).filter(Implementation.school_id == school_id).first()
    if not impl:
        raise HTTPException(
            status_code=400,
            detail="No implementation record exists for this school yet"
        )
    return impl


def _save_upload(user_id: int, subfolder: str, filename: str, contents: bytes) -> str:
    folder = os.path.join(UPLOAD_ROOT, str(user_id), subfolder)
    os.makedirs(folder, exist_ok=True)

    safe_name = os.path.basename(filename)
    file_path = os.path.join(folder, safe_name)

    with open(file_path, "wb") as f:
        f.write(contents)

    return file_path


# ============================================================
# POST /school/attendance/{user_id}/extract
# Reads a register photo with a vision model and returns suggested
# present/absent counts. Does NOT save anything — the teacher reviews
# the auto-filled values and submits via the endpoint below.
# ============================================================

@router.post("/attendance/{user_id}/extract")
async def extract_attendance(
    user_id: int,
    date: date_type = Form(...),
    class_grade: Optional[str] = Form(None),
    photo: UploadFile = File(...),
    db: Session = Depends(get_db)
):
    _get_school_or_404(db, user_id)

    if photo.content_type not in ALLOWED_PHOTO_TYPES:
        raise HTTPException(status_code=400, detail="Photo must be JPEG, PNG, or WEBP")

    contents = await photo.read()
    if len(contents) > MAX_FILE_SIZE_BYTES:
        raise HTTPException(status_code=400, detail="File too large. Max size is 10 MB.")

    return await extract_attendance_counts(contents, str(date), class_grade)


# ============================================================
# POST /school/attendance/{user_id}
# Daily, per class_grade. present_count comes from the form — either
# typed by the teacher or auto-filled via /attendance/{user_id}/extract
# and confirmed. One row per (school, date, class_grade) — resubmitting
# updates it.
# ============================================================

@router.post("/attendance/{user_id}")
async def submit_attendance(
    user_id: int,
    date: date_type = Form(...),
    class_grade: str = Form(...),
    present_count: int = Form(...),
    photo: Optional[UploadFile] = File(None),
    db: Session = Depends(get_db)
):
    school = _get_school_or_404(db, user_id)

    photo_path = None
    if photo is not None:
        if photo.content_type not in ALLOWED_PHOTO_TYPES:
            raise HTTPException(status_code=400, detail="Photo must be JPEG, PNG, or WEBP")

        contents = await photo.read()
        if len(contents) > MAX_FILE_SIZE_BYTES:
            raise HTTPException(status_code=400, detail="File too large. Max size is 10 MB.")

        photo_path = _save_upload(
            user_id, "attendance",
            f"{date}_{class_grade}_{photo.filename}",
            contents
        )

    existing = db.query(Attendance).filter(
        Attendance.school_id == school.school_id,
        Attendance.date == date,
        Attendance.class_grade == class_grade,
    ).first()

    if existing:
        existing.present_count = present_count
        if photo_path is not None:
            existing.register_photo = photo_path
        db.commit()
        attendance_id = existing.attendance_id
    else:
        new_row = Attendance(
            school_id=school.school_id,
            date=date,
            class_grade=class_grade,
            present_count=present_count,
            register_photo=photo_path,
            verification_status="PENDING",
        )
        db.add(new_row)
        db.commit()
        db.refresh(new_row)
        attendance_id = new_row.attendance_id

    return {
        "message": "Attendance saved successfully.",
        "attendance_id": attendance_id
    }


# ============================================================
# GET /school/attendance/{user_id}
# ============================================================

@router.get("/attendance/{user_id}")
def list_attendance(user_id: int, db: Session = Depends(get_db)):
    school = _get_school_or_404(db, user_id)

    rows = db.query(Attendance).filter(
        Attendance.school_id == school.school_id
    ).order_by(Attendance.date.desc()).all()

    return {
        "school_id": school.school_id,
        "attendance": [
            {
                "attendance_id": r.attendance_id,
                "date": r.date,
                "class_grade": r.class_grade,
                "present_count": r.present_count,
                "register_photo": r.register_photo,
                "verification_status": r.verification_status,
            }
            for r in rows
        ]
    }


# ============================================================
# Wastage — daily, one row per school per day
# ============================================================

class WastageRequest(BaseModel):
    date: date_type
    prepared_quantity: float = Field(..., ge=0)
    served_quantity: float = Field(..., ge=0)
    leftover_quantity: float = Field(..., ge=0)
    reason: Optional[str] = None


# ============================================================
# POST /school/wastage/{user_id}
# One row per (school's implementation, date) — resubmitting
# updates it.
# ============================================================

@router.post("/wastage/{user_id}")
def submit_wastage(
    user_id: int,
    data: WastageRequest,
    db: Session = Depends(get_db)
):
    school = _get_school_or_404(db, user_id)
    implementation = _get_implementation_for_school(db, school.school_id)

    existing = db.query(Wastage).filter(
        Wastage.implementation_id == implementation.implementation_id,
        Wastage.date == data.date,
    ).first()

    if existing:
        existing.prepared_quantity = data.prepared_quantity
        existing.served_quantity = data.served_quantity
        existing.leftover_quantity = data.leftover_quantity
        existing.reason = data.reason
        db.commit()
        wastage_id = existing.wastage_id
    else:
        new_row = Wastage(
            implementation_id=implementation.implementation_id,
            date=data.date,
            prepared_quantity=data.prepared_quantity,
            served_quantity=data.served_quantity,
            leftover_quantity=data.leftover_quantity,
            reason=data.reason,
        )
        db.add(new_row)
        db.commit()
        db.refresh(new_row)
        wastage_id = new_row.wastage_id

    return {
        "message": "Wastage data saved successfully.",
        "wastage_id": wastage_id
    }


# ============================================================
# GET /school/wastage/{user_id}
# ============================================================

@router.get("/wastage/{user_id}")
def list_wastage(user_id: int, db: Session = Depends(get_db)):
    school = _get_school_or_404(db, user_id)
    implementation = _get_implementation_for_school(db, school.school_id)

    rows = db.query(Wastage).filter(
        Wastage.implementation_id == implementation.implementation_id
    ).order_by(Wastage.date.desc()).all()

    return {
        "school_id": school.school_id,
        "wastage": [
            {
                "wastage_id": r.wastage_id,
                "date": r.date,
                "prepared_quantity": float(r.prepared_quantity) if r.prepared_quantity is not None else None,
                "served_quantity": float(r.served_quantity) if r.served_quantity is not None else None,
                "leftover_quantity": float(r.leftover_quantity) if r.leftover_quantity is not None else None,
                "reason": r.reason,
            }
            for r in rows
        ]
    }
