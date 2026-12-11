from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy import text
from sqlalchemy.orm import Session
from typing import Optional

from database import SessionLocal
from models import School, User, AdministrativeUnit

router = APIRouter(prefix="/school", tags=["School"])


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


# ============================================================
# GET /school/administrative-units
# Populates the "Unit ID" dropdown on the school profile form
# with real rows from administrative_unit (State/District/Block).
# ============================================================

@router.get("/administrative-units")
def list_administrative_units(db: Session = Depends(get_db)):
    units = db.query(AdministrativeUnit).order_by(
        AdministrativeUnit.unit_type, AdministrativeUnit.unit_name
    ).all()

    return {
        "units": [
            {
                "unit_id": u.unit_id,
                "unit_name": u.unit_name,
                "unit_type": u.unit_type,
                "parent_unit_id": u.parent_unit_id,
            }
            for u in units
        ]
    }


# ============================================================
# Request models
# ============================================================

class SchoolProfileRequest(BaseModel):
    user_id: int
    school_name: str
    udise_code: str
    school_type: str
    location: str
    region: Optional[str] = None
    school_contact: str
    school_email: str
    headmaster_name: str
    headmaster_contact: Optional[str] = None
    headmaster_email: Optional[str] = None
    unit_id: int
    latitude: Optional[float] = None
    longitude: Optional[float] = None
    diet_type: Optional[str] = None  # 'mixed' or 'vegetarian_only'


class SchoolDraftRequest(BaseModel):
    user_id: int
    school_name: Optional[str] = None
    udise_code: Optional[str] = None
    school_type: Optional[str] = None
    location: Optional[str] = None
    region: Optional[str] = None
    school_contact: Optional[str] = None
    school_email: Optional[str] = None
    headmaster_name: Optional[str] = None
    headmaster_contact: Optional[str] = None
    headmaster_email: Optional[str] = None
    unit_id: Optional[int] = None
    latitude: Optional[float] = None
    longitude: Optional[float] = None
    diet_type: Optional[str] = None  # 'mixed' or 'vegetarian_only'



DIET_TYPES = ("mixed", "vegetarian_only")


def _get_diet(db: Session, school_id: int) -> str:
    row = db.execute(text(
        "SELECT restriction_value FROM school_dietary_restriction "
        "WHERE school_id = :s AND restriction_type = 'diet' AND is_active "
        "ORDER BY restriction_id DESC LIMIT 1"
    ), {"s": school_id}).first()
    return row[0] if row else "mixed"


def _save_diet(db: Session, school_id: int, diet_type: Optional[str]) -> None:
    """Replace the school's diet preference. 'mixed' clears the restriction."""
    if diet_type is None:
        return
    if diet_type not in DIET_TYPES:
        raise HTTPException(status_code=400, detail="diet_type must be 'mixed' or 'vegetarian_only'")
    db.execute(text(
        "UPDATE school_dietary_restriction SET is_active = FALSE "
        "WHERE school_id = :s AND restriction_type = 'diet' AND is_active"
    ), {"s": school_id})
    if diet_type == "vegetarian_only":
        db.execute(text(
            "INSERT INTO school_dietary_restriction "
            "(school_id, restriction_type, restriction_value, is_active) "
            "VALUES (:s, 'diet', 'vegetarian_only', TRUE)"
        ), {"s": school_id})


# ============================================================
# GET /school/profile/{user_id}
# Used right after OTP verify to decide Dashboard vs Popup,
# and to populate the dashboard once a profile exists.
# ============================================================

@router.get("/profile/{user_id}")
def get_school_profile(user_id: int, db: Session = Depends(get_db)):

    user = db.query(User).filter(User.user_id == user_id).first()
    if not user:
        raise HTTPException(status_code=404, detail="User not found")

    if user.role != "SCHOOL":
        raise HTTPException(status_code=403, detail="User is not a SCHOOL role")

    school = db.query(School).filter(School.user_id == user_id).first()

    if not school:
        return {"profile_complete": False, "school": None}

    return {
        "profile_complete": school.status == "ACTIVE",
        "school": {
            "school_id": school.school_id,
            "school_name": school.school_name,
            "udise_code": school.udise_code,
            "school_type": school.school_type,
            "location": school.location,
            "region": school.region,
            "school_contact": school.school_contact,
            "school_email": school.school_email,
            "headmaster_name": school.headmaster_name,
            "headmaster_contact": school.headmaster_contact,
            "headmaster_email": school.headmaster_email,
            "unit_id": school.unit_id,
            "latitude": float(school.latitude) if school.latitude is not None else None,
            "longitude": float(school.longitude) if school.longitude is not None else None,
            "status": school.status,
            "diet_type": _get_diet(db, school.school_id),
        }
    }


# ============================================================
# POST /school/complete-profile
# Submitted from the "Dashboard + Profile Popup" form for a
# SCHOOL admin who does not yet have a school row.
# ============================================================

@router.post("/complete-profile")
def complete_school_profile(data: SchoolProfileRequest, db: Session = Depends(get_db)):

    user = db.query(User).filter(User.user_id == data.user_id).first()
    if not user:
        raise HTTPException(status_code=404, detail="User not found")

    # A brand-new signup has role=None until they pick a portal here.
    # Only block if they already picked a DIFFERENT role.
    if user.role is not None and user.role != "SCHOOL":
        raise HTTPException(status_code=403, detail="User is not a SCHOOL role")

    existing = db.query(School).filter(School.user_id == data.user_id).first()
    if existing and existing.status == "ACTIVE":
        raise HTTPException(status_code=400, detail="School profile already exists")

    if existing:
        # Finalizing a previously saved draft — update in place.
        existing.school_name = data.school_name
        existing.udise_code = data.udise_code
        existing.school_type = data.school_type
        existing.location = data.location
        existing.region = (data.region or "").strip() or None
        existing.school_contact = data.school_contact
        existing.school_email = data.school_email
        existing.headmaster_name = data.headmaster_name
        existing.headmaster_contact = data.headmaster_contact
        existing.headmaster_email = data.headmaster_email
        existing.unit_id = data.unit_id
        existing.latitude = data.latitude
        existing.longitude = data.longitude
        existing.status = "ACTIVE"
        school = existing
    else:
        school = School(
            user_id=data.user_id,
            school_name=data.school_name,
            udise_code=data.udise_code,
            school_type=data.school_type,
            location=data.location,
            region=(data.region or "").strip() or None,
            school_contact=data.school_contact,
            school_email=data.school_email,
            headmaster_name=data.headmaster_name,
            headmaster_contact=data.headmaster_contact,
            headmaster_email=data.headmaster_email,
            unit_id=data.unit_id,
            latitude=data.latitude,
            longitude=data.longitude,
            status="ACTIVE",
        )
        db.add(school)

    if user.role is None:
        user.role = "SCHOOL"
        user.status = "PENDING_APPROVAL"

    db.flush()
    _save_diet(db, school.school_id, data.diet_type)

    db.commit()
    db.refresh(school)

    return {
        "message": "School profile submitted successfully.",
        "school_id": school.school_id,
        "status": school.status
    }


# ============================================================
# POST /school/save-draft
# Used by "Save as Draft" — partial, upserts a DRAFT row.
# Does not require every field, only that something was entered.
# ============================================================

@router.post("/save-draft")
def save_school_draft(data: SchoolDraftRequest, db: Session = Depends(get_db)):

    user = db.query(User).filter(User.user_id == data.user_id).first()
    if not user:
        raise HTTPException(status_code=404, detail="User not found")

    if user.role is not None and user.role != "SCHOOL":
        raise HTTPException(status_code=403, detail="User is not a SCHOOL role")

    existing = db.query(School).filter(School.user_id == data.user_id).first()

    if existing and existing.status == "ACTIVE":
        raise HTTPException(
            status_code=400,
            detail="Profile is already complete — nothing to draft."
        )

    fields = data.dict(exclude={"user_id", "diet_type"}, exclude_unset=True)

    if existing:
        for key, value in fields.items():
            setattr(existing, key, value)
        school = existing
    else:
        if not (data.school_name and data.school_name.strip()):
            raise HTTPException(
                status_code=400,
                detail="Enter at least a school name before saving a draft."
            )
        school = School(user_id=data.user_id, status="DRAFT", **fields)
        db.add(school)

    if user.role is None:
        user.role = "SCHOOL"

    db.flush()
    _save_diet(db, school.school_id, data.diet_type)

    db.commit()
    db.refresh(school)

    return {
        "message": "Draft saved.",
        "school_id": school.school_id,
        "status": school.status
    }


@router.get("/all")
def get_all_schools(db: Session = Depends(get_db)):
    schools = (
        db.query(School)
        .filter(School.status == "ACTIVE")
        .order_by(School.school_name.asc())
        .all()
    )

    return [
        {
            "school_id": school.school_id,
            "school_name": school.school_name,
            "udise_code": school.udise_code,
            "school_type": school.school_type,
            "location": school.location,
            "region": school.region,
            "school_contact": school.school_contact,
            "school_email": school.school_email,
            "headmaster_name": school.headmaster_name,
        }
        for school in schools
    ]