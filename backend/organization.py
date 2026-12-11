from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.orm import Session
from typing import Optional

from database import SessionLocal
from models import Organization, User

router = APIRouter(prefix="/organization", tags=["Organization"])


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


# ============================================================
# Request models
# ============================================================

class OrganizationProfileRequest(BaseModel):
    user_id: int
    organization_name: str
    organization_type: str
    registration_number: str
    address: str
    organization_contact: str
    organization_email: str
    contact_person_name: str
    contact_person_contact: Optional[str] = None
    contact_person_email: Optional[str] = None
    unit_id: Optional[int] = None


# ============================================================
# GET /organization/profile/{user_id}
# Used right after OTP verify to decide Dashboard vs Popup,
# and to populate the dashboard once a profile exists.
# ============================================================

@router.get("/profile/{user_id}")
def get_organization_profile(user_id: int, db: Session = Depends(get_db)):

    user = db.query(User).filter(User.user_id == user_id).first()
    if not user:
        raise HTTPException(status_code=404, detail="User not found")

    if user.role != "ORGANIZATION":
        raise HTTPException(status_code=403, detail="User is not an ORGANIZATION role")

    organization = db.query(Organization).filter(Organization.user_id == user_id).first()

    if not organization:
        return {"profile_complete": False, "organization": None}

    return {
        "profile_complete": True,
        "organization": {
            "organization_id": organization.organization_id,
            "organization_name": organization.organization_name,
            "organization_type": organization.organization_type,
            "registration_number": organization.registration_number,
            "address": organization.address,
            "organization_contact": organization.organization_contact,
            "organization_email": organization.organization_email,
            "contact_person_name": organization.contact_person_name,
            "contact_person_contact": organization.contact_person_contact,
            "contact_person_email": organization.contact_person_email,
            "unit_id": organization.unit_id,
            "status": organization.status,
        }
    }


# ============================================================
# POST /organization/complete-profile
# Submitted from the "Dashboard + Profile Popup" form for an
# ORGANIZATION admin who does not yet have an organization row.
# ============================================================

@router.post("/complete-profile")
def complete_organization_profile(data: OrganizationProfileRequest, db: Session = Depends(get_db)):

    user = db.query(User).filter(User.user_id == data.user_id).first()
    if not user:
        raise HTTPException(status_code=404, detail="User not found")

    if user.role != "ORGANIZATION":
        raise HTTPException(status_code=403, detail="User is not an ORGANIZATION role")

    existing = db.query(Organization).filter(Organization.user_id == data.user_id).first()
    if existing:
        raise HTTPException(status_code=400, detail="Organization profile already exists")

    organization = Organization(
        user_id=data.user_id,
        organization_name=data.organization_name,
        organization_type=data.organization_type,
        registration_number=data.registration_number,
        address=data.address,
        organization_contact=data.organization_contact,
        organization_email=data.organization_email,
        contact_person_name=data.contact_person_name,
        contact_person_contact=data.contact_person_contact,
        contact_person_email=data.contact_person_email,
        unit_id=data.unit_id,
        status="ACTIVE",
    )
    db.add(organization)
    db.commit()
    db.refresh(organization)

    return {
        "message": "Organization profile submitted successfully.",
        "organization_id": organization.organization_id,
        "status": organization.status
    }
