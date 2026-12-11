import os
import io
from datetime import datetime, date as date_type
from typing import List

from fastapi import APIRouter, Depends, HTTPException, UploadFile, File
from pydantic import BaseModel
from sqlalchemy.orm import Session
import openpyxl

from database import SessionLocal
from models import School, User, Enrollment, Calendar

router = APIRouter(prefix="/school", tags=["School Documents"])

# All uploaded files land here, organized per school user.
UPLOAD_ROOT = os.path.join(os.path.dirname(__file__), "uploads", "school_documents")

MAX_FILE_SIZE_BYTES = 10 * 1024 * 1024  # 10 MB cap per file

ALLOWED_ENROLLMENT_TYPES = {
    "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",  # .xlsx
    "application/vnd.ms-excel",  # .xls
}

VALID_DAY_TYPES = {"WORKING", "HOLIDAY"}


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
            detail="Complete the school profile before uploading documents"
        )
    return school


def _save_upload(user_id: int, subfolder: str, filename: str, contents: bytes) -> str:
    folder = os.path.join(UPLOAD_ROOT, str(user_id), subfolder)
    os.makedirs(folder, exist_ok=True)

    safe_name = os.path.basename(filename)
    file_path = os.path.join(folder, safe_name)

    with open(file_path, "wb") as f:
        f.write(contents)

    return file_path


# ============================================================
# Request models
# ============================================================

class CalendarDayInput(BaseModel):
    date: date_type
    day_type: str  # "WORKING" or "HOLIDAY"


class CalendarUploadRequest(BaseModel):
    days: List[CalendarDayInput]


class EnrollmentRowInput(BaseModel):
    academic_year: str
    class_grade: str
    age_group: str = None
    boys_count: int = 0
    girls_count: int = 0


class EnrollmentSaveRequest(BaseModel):
    rows: List[EnrollmentRowInput]


# Expected header row in the enrollment Excel sheet (case-insensitive,
# whitespace-insensitive). Order in the file doesn't matter, but all
# five must be present as column headers in row 1.
EXPECTED_ENROLLMENT_HEADERS = {
    "academic_year",
    "class_grade",
    "age_group",
    "boys_count",
    "girls_count",
}


def _parse_enrollment_excel(contents: bytes):
    try:
        workbook = openpyxl.load_workbook(io.BytesIO(contents), data_only=True)
    except Exception:
        raise HTTPException(status_code=400, detail="Could not read the Excel file. Make sure it's a valid .xlsx file.")

    sheet = workbook.active
    rows = list(sheet.iter_rows(values_only=True))

    if not rows:
        raise HTTPException(status_code=400, detail="The uploaded Excel file is empty.")

    header_row = rows[0]
    header_map = {}
    for idx, cell in enumerate(header_row):
        if cell is None:
            continue
        key = str(cell).strip().lower().replace(" ", "_")
        header_map[key] = idx

    missing = EXPECTED_ENROLLMENT_HEADERS - set(header_map.keys())
    if missing:
        raise HTTPException(
            status_code=400,
            detail=f"Excel is missing required column(s): {', '.join(sorted(missing))}. "
                   f"Expected headers: academic_year, class_grade, age_group, boys_count, girls_count"
        )

    parsed_rows = []
    for row_num, row in enumerate(rows[1:], start=2):
        # Skip fully blank rows
        if all(cell is None for cell in row):
            continue

        def get(col_name):
            idx = header_map[col_name]
            return row[idx] if idx < len(row) else None

        academic_year = get("academic_year")
        class_grade = get("class_grade")
        age_group = get("age_group")
        boys_count = get("boys_count")
        girls_count = get("girls_count")

        if academic_year is None or class_grade is None:
            raise HTTPException(
                status_code=400,
                detail=f"Row {row_num}: academic_year and class_grade are required."
            )

        try:
            boys_count = int(boys_count) if boys_count is not None else 0
            girls_count = int(girls_count) if girls_count is not None else 0
        except (ValueError, TypeError):
            raise HTTPException(
                status_code=400,
                detail=f"Row {row_num}: boys_count and girls_count must be whole numbers."
            )

        parsed_rows.append({
            "academic_year": str(academic_year).strip(),
            "class_grade": str(class_grade).strip(),
            "age_group": str(age_group).strip() if age_group is not None else None,
            "boys_count": boys_count,
            "girls_count": girls_count,
        })

    if not parsed_rows:
        raise HTTPException(status_code=400, detail="No data rows found below the header.")

    return parsed_rows


# ============================================================
# POST /school/upload-calendar/{user_id}
# Frontend sends the full list of dates the school marked on its
# calendar UI. Replace-on-edit: wipe old rows for this school, then
# insert the new list.
# ============================================================

@router.post("/upload-calendar/{user_id}")
def upload_calendar(
    user_id: int,
    data: CalendarUploadRequest,
    db: Session = Depends(get_db)
):
    school = _get_school_or_404(db, user_id)

    if not data.days:
        raise HTTPException(status_code=400, detail="No calendar days provided.")

    for d in data.days:
        if d.day_type.upper() not in VALID_DAY_TYPES:
            raise HTTPException(
                status_code=400,
                detail=f"Invalid day_type '{d.day_type}' for {d.date}. Must be WORKING or HOLIDAY."
            )

    db.query(Calendar).filter(Calendar.school_id == school.school_id).delete()

    for d in data.days:
        db.add(Calendar(
            school_id=school.school_id,
            date=d.date,
            day_type=d.day_type.upper(),
        ))

    db.commit()

    return {
        "message": "Calendar saved successfully.",
        "days_saved": len(data.days)
    }


# ============================================================
# POST /school/upload-enrollment/{user_id}
# ============================================================

@router.post("/upload-enrollment/{user_id}")
async def upload_enrollment(
    user_id: int,
    file: UploadFile = File(...),
    db: Session = Depends(get_db)
):
    school = _get_school_or_404(db, user_id)

    if file.content_type not in ALLOWED_ENROLLMENT_TYPES:
        raise HTTPException(
            status_code=400,
            detail="Only Excel files (.xlsx or .xls) are allowed for enrollment data"
        )

    contents = await file.read()

    if len(contents) > MAX_FILE_SIZE_BYTES:
        raise HTTPException(status_code=400, detail="File too large. Max size is 10 MB.")

    file_path = _save_upload(user_id, "enrollment", file.filename, contents)

    # Parse the sheet before touching the DB, so a bad file never
    # wipes existing data.
    parsed_rows = _parse_enrollment_excel(contents)

    # Replace-on-edit: wipe this school's old enrollment rows, then
    # insert the freshly parsed ones.
    db.query(Enrollment).filter(Enrollment.school_id == school.school_id).delete()

    for row in parsed_rows:
        db.add(Enrollment(
            school_id=school.school_id,
            academic_year=row["academic_year"],
            class_grade=row["class_grade"],
            age_group=row["age_group"],
            boys_count=row["boys_count"],
            girls_count=row["girls_count"],
        ))

    school.enrollment_file_path = file_path
    school.enrollment_uploaded_at = datetime.utcnow()
    db.commit()

    return {
        "message": "Enrollment file uploaded and parsed successfully.",
        "file_name": file.filename,
        "rows_saved": len(parsed_rows),
        "uploaded_at": school.enrollment_uploaded_at
    }


# ============================================================
# POST /school/enrollment/{user_id}
# Manual save from the Enrollment grid UI (class-by-class rows
# typed directly into the page, no Excel involved). Same
# replace-on-edit behaviour as the Excel upload path, so either
# entry method leaves the table in a consistent state.
# ============================================================

@router.post("/enrollment/{user_id}")
def save_enrollment(
    user_id: int,
    data: EnrollmentSaveRequest,
    db: Session = Depends(get_db)
):
    school = _get_school_or_404(db, user_id)

    if not data.rows:
        raise HTTPException(status_code=400, detail="No enrollment rows provided.")

    db.query(Enrollment).filter(Enrollment.school_id == school.school_id).delete()

    for row in data.rows:
        db.add(Enrollment(
            school_id=school.school_id,
            academic_year=row.academic_year,
            class_grade=row.class_grade,
            age_group=row.age_group,
            boys_count=row.boys_count,
            girls_count=row.girls_count,
        ))

    school.enrollment_uploaded_at = datetime.utcnow()
    db.commit()

    return {
        "message": "Enrollment data saved successfully.",
        "rows_saved": len(data.rows)
    }


# ============================================================
# GET /school/documents/{user_id}
# Check upload status for both documents.
# ============================================================

@router.get("/documents/{user_id}")
def get_documents_status(user_id: int, db: Session = Depends(get_db)):
    school = _get_school_or_404(db, user_id)

    calendar_count = db.query(Calendar).filter(Calendar.school_id == school.school_id).count()

    return {
        "calendar_uploaded": calendar_count > 0,
        "calendar_days_count": calendar_count,
        "enrollment_uploaded": school.enrollment_file_path is not None,
        "enrollment_uploaded_at": school.enrollment_uploaded_at
    }


# ============================================================
# GET /school/calendar/{user_id}
# Returns the calendar rows currently stored for this school.
# ============================================================

@router.get("/calendar/{user_id}")
def get_calendar(user_id: int, db: Session = Depends(get_db)):
    school = _get_school_or_404(db, user_id)

    rows = db.query(Calendar).filter(
        Calendar.school_id == school.school_id
    ).order_by(Calendar.date).all()

    return {
        "school_id": school.school_id,
        "calendar": [
            {
                "calendar_id": r.calendar_id,
                "date": r.date,
                "day_type": r.day_type,
            }
            for r in rows
        ]
    }


# ============================================================
# GET /school/enrollment/{user_id}
# Returns the parsed enrollment rows currently stored for this school.
# ============================================================

@router.get("/enrollment/{user_id}")
def get_enrollment(user_id: int, db: Session = Depends(get_db)):
    school = _get_school_or_404(db, user_id)

    rows = db.query(Enrollment).filter(Enrollment.school_id == school.school_id).all()

    return {
        "school_id": school.school_id,
        "enrollment": [
            {
                "enrollment_id": r.enrollment_id,
                "academic_year": r.academic_year,
                "class_grade": r.class_grade,
                "age_group": r.age_group,
                "boys_count": r.boys_count,
                "girls_count": r.girls_count,
            }
            for r in rows
        ]
    }