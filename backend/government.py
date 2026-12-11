from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy import func
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from database import SessionLocal
from models import (
    User, GovernmentAdminProfile, GovernmentAuthority, Unit, School, AdministrativeUnit,
)

router = APIRouter(prefix="/government", tags=["Government"])

# Administrative level chosen on the profile form -> administrative_unit.unit_type
LEVEL_TO_UNIT_TYPE = {
    "State": "STATE",
    "District": "DISTRICT",
    "Block": "BLOCK",
    "Monitoring Officer": "DISTRICT",
}


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def _get_government_user_or_error(db: Session, user_id: int) -> User:
    user = db.query(User).filter(User.user_id == user_id).first()
    if not user:
        raise HTTPException(status_code=404, detail="User not found")
    if user.role != "GOVERNMENT":
        raise HTTPException(status_code=403, detail="User is not a GOVERNMENT role")
    return user


def _get_admin_profile_or_404(db: Session, user_id: int) -> GovernmentAdminProfile:
    _get_government_user_or_error(db, user_id)

    profile = db.query(GovernmentAdminProfile).filter(
        GovernmentAdminProfile.user_id == user_id
    ).first()

    if not profile:
        raise HTTPException(
            status_code=400,
            detail="Please complete your government profile first."
        )
    return profile


# ============================================================
# GET /government/jurisdictions
# Real State / District / Block names for the profile form.
# ============================================================

@router.get("/jurisdictions")
def list_jurisdictions(db: Session = Depends(get_db)):
    out = {"State": [], "District": [], "Block": []}
    for u in db.query(AdministrativeUnit).order_by(AdministrativeUnit.unit_name).all():
        key = (u.unit_type or "").title()
        if key in out and u.unit_name not in out[key]:
            out[key].append(u.unit_name)
    return out


# ============================================================
# GET /government/profile/{user_id}
# ============================================================

@router.get("/profile/{user_id}")
def get_profile(user_id: int, db: Session = Depends(get_db)):
    user = _get_government_user_or_error(db, user_id)

    profile = db.query(GovernmentAdminProfile).filter(
        GovernmentAdminProfile.user_id == user_id
    ).first()

    # Not set up yet -> the frontend shows the "Complete Your Government Profile" form,
    # pre-filled with what we already know from the account.
    if not profile:
        return {
            "completed": False,
            "officerName": user.name or "",
            "officialEmail": user.email or "",
            "contactNumber": user.contact or "",
            "department": "",
            "administrativeLevel": "",
            "jurisdiction": "",
        }

    authority = db.query(GovernmentAuthority).filter(
        GovernmentAuthority.government_id == profile.government_id
    ).first()

    unit = None
    if profile.unit_id:
        unit = db.query(AdministrativeUnit).filter(
            AdministrativeUnit.unit_id == profile.unit_id
        ).first() or db.query(Unit).filter(Unit.unit_id == profile.unit_id).first()

    return {
        "completed": True,
        # fields the React profile form / dashboard use
        "officerName": user.name or "",
        "officialEmail": (authority.email if authority else None) or user.email or "",
        "contactNumber": (authority.contact if authority else None) or user.contact or "",
        "department": profile.department or "",
        "administrativeLevel": profile.administrative_level or "",
        "jurisdiction": unit.unit_name if unit else "",
        # original fields, unchanged
        "admin_id": profile.admin_id,
        "authority": {
            "government_id": authority.government_id,
            "authority_name": authority.authority_name,
            "department": authority.department,
            "authority_type": authority.authority_type,
            "status": authority.status,
        } if authority else None,
        "unit": {
            "unit_id": unit.unit_id,
            "unit_name": unit.unit_name,
            "unit_type": unit.unit_type,
        } if unit else None,
    }


# ============================================================
# POST /government/profile/{user_id}   (create or update)
# ============================================================

class GovernmentProfileIn(BaseModel):
    officerName: str
    officialEmail: str
    contactNumber: str
    department: str
    administrativeLevel: str
    jurisdiction: str


@router.post("/profile/{user_id}")
def save_profile(user_id: int, data: GovernmentProfileIn, db: Session = Depends(get_db)):
    user = _get_government_user_or_error(db, user_id)

    unit_type = LEVEL_TO_UNIT_TYPE.get(data.administrativeLevel)
    if not unit_type:
        raise HTTPException(status_code=400, detail="Invalid administrative level.")

    unit = db.query(AdministrativeUnit).filter(
        func.lower(AdministrativeUnit.unit_name) == data.jurisdiction.strip().lower(),
        AdministrativeUnit.unit_type == unit_type,
    ).first()
    if not unit:
        raise HTTPException(
            status_code=400,
            detail=f"No {unit_type.lower()} named '{data.jurisdiction}' exists in administrative units.",
        )

    profile = db.query(GovernmentAdminProfile).filter(
        GovernmentAdminProfile.user_id == user_id
    ).first()

    authority = None
    if profile:
        authority = db.query(GovernmentAuthority).filter(
            GovernmentAuthority.government_id == profile.government_id
        ).first()
    if not authority:
        authority = GovernmentAuthority()
        db.add(authority)

    authority.authority_name = f"{data.department} - {unit.unit_name}"
    authority.department = data.department
    authority.authority_type = data.administrativeLevel
    authority.contact = data.contactNumber.strip()[:20]
    authority.email = data.officialEmail.strip()
    authority.status = "ACTIVE"
    db.flush()  # gives the new authority its government_id

    if not profile:
        profile = GovernmentAdminProfile(user_id=user_id, government_id=authority.government_id)
        db.add(profile)
    profile.department = data.department
    profile.administrative_level = data.administrativeLevel
    profile.unit_id = unit.unit_id

    user.name = data.officerName.strip()
    user.contact = data.contactNumber.strip()[:20]

    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(
            status_code=400,
            detail=f"Could not save the profile ({exc.orig.__class__.__name__}). "
                   "Check that government_admin_profile.unit_id references administrative_unit.",
        )

    return {"completed": True, "message": "Government profile saved.", "admin_id": profile.admin_id}


# ============================================================
# GET /government/dashboard/{user_id}   (unchanged)
# ============================================================

@router.get("/dashboard/{user_id}")
def get_dashboard(user_id: int, db: Session = Depends(get_db)):
    profile = _get_admin_profile_or_404(db, user_id)

    schools = []
    if profile.unit_id:
        schools = db.query(School).filter(School.unit_id == profile.unit_id).all()

    return {
        "admin_id": profile.admin_id,
        "unit_id": profile.unit_id,
        "school_count": len(schools),
        "schools": [
            {
                "school_id": s.school_id,
                "school_name": s.school_name,
                "status": s.status,
            }
            for s in schools
        ],
    }
