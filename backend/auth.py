from datetime import datetime, timedelta
import secrets

import bcrypt
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.orm import Session

from database import SessionLocal
from models import User, LoginOTP, School, Organization
from email_service import send_otp_email

router = APIRouter(prefix="/auth", tags=["Auth"])


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


# ============================================================
# Request models
# ============================================================

class LoginRequest(BaseModel):
    email: str
    password: str


class OTPVerifyRequest(BaseModel):
    user_id: int
    otp: str


class AuthenticateRequest(BaseModel):
    email: str
    password: str


class AuthOTPVerifyRequest(BaseModel):
    user_id: int
    otp: str


class CompleteProfileRequest(BaseModel):
    user_id: int
    name: str
    contact: str
    role: str


# ============================================================
# Role -> dashboard mapping
# ============================================================
    
ROLE_DASHBOARDS = {
    "GOVERNMENT": "/government/dashboard",
    "SCHOOL": "/dashboard",
    "ORGANIZATION": "/organization/dashboard",
    "SUPPLIER": "/supplier/dashboard",
}

SELF_SERVICE_ROLES = {"SCHOOL", "ORGANIZATION", "SUPPLIER", "GOVERNMENT"}


# ============================================================
# POST /auth/authenticate
# Single entry point for BOTH old and new users.
# ============================================================

@router.post("/authenticate")
def authenticate(data: AuthenticateRequest, db: Session = Depends(get_db)):

    existing_user = db.query(User).filter(
        User.email == data.email
    ).first()

    if existing_user:
        # ---------- OLD USER PATH ----------
        if existing_user.role is None:
            user = existing_user
        else:
            if not existing_user.password_hash or not bcrypt.checkpw(
                data.password.encode("utf-8"),
                existing_user.password_hash.encode("utf-8")
            ):
                raise HTTPException(
                    status_code=401,
                    detail="Incorrect email or password"
                )
            user = existing_user

    else:
        # ---------- NEW USER PATH ----------
        password_hash = bcrypt.hashpw(
            data.password.encode("utf-8"),
            bcrypt.gensalt()
        ).decode("utf-8")

        user = User(
            email=data.email,
            password_hash=password_hash,
            name=None,
            contact=None,
            role=None,
            status="PENDING",
            created_at=datetime.utcnow()
        )
        db.add(user)
        db.commit()
        db.refresh(user)

    # ---------- Common: generate + send OTP ----------
    otp = f"{secrets.randbelow(1000000):06d}"

    otp_hash = bcrypt.hashpw(
        otp.encode("utf-8"),
        bcrypt.gensalt()
    ).decode("utf-8")

    expires_at = datetime.utcnow() + timedelta(minutes=5)

    new_otp = LoginOTP(
        user_id=user.user_id,
        otp_hash=otp_hash,
        expires_at=expires_at,
        created_at=datetime.utcnow(),
        attempts=0,
        is_used=False
    )
    db.add(new_otp)
    db.commit()

    try:
        send_otp_email(user.email, otp)
    except Exception:
        raise HTTPException(
            status_code=502,
            detail="Failed to send OTP email. Please try again in a moment."
        )

    return {
        "message": "OTP sent to your email.",
        "otp_required": True,
        "user_id": user.user_id,
        "is_new_user": user.role is None
    }


# ============================================================
# POST /auth/authenticate/verify-otp
# ============================================================

@router.post("/authenticate/verify-otp")
def authenticate_verify_otp(data: AuthOTPVerifyRequest, db: Session = Depends(get_db)):

    otp_record = db.query(LoginOTP).filter(
        LoginOTP.user_id == data.user_id,
        LoginOTP.is_used == False
    ).order_by(LoginOTP.created_at.desc()).first()

    if not otp_record:
        raise HTTPException(status_code=400, detail="No OTP found. Please request a new one.")

    if datetime.utcnow() > otp_record.expires_at:
        raise HTTPException(status_code=400, detail="OTP expired. Please request a new one.")

    if otp_record.attempts >= 5:
        raise HTTPException(status_code=429, detail="Too many attempts. Please request a new OTP.")

    if not bcrypt.checkpw(data.otp.encode("utf-8"), otp_record.otp_hash.encode("utf-8")):
        otp_record.attempts += 1
        db.commit()
        raise HTTPException(status_code=400, detail="Incorrect OTP")

    otp_record.is_used = True
    db.commit()

    user = db.query(User).filter(User.user_id == data.user_id).first()
    if not user:
        raise HTTPException(status_code=404, detail="User not found")

    if user.role is None:
        return {
            "needs_profile": True,
            "user_id": user.user_id
        }

    if user.role == "SCHOOL":
        school = db.query(School).filter(School.user_id == user.user_id).first()
        return {
            "needs_profile": False,
            "role": user.role,
            "status": user.status,
            "redirect": ROLE_DASHBOARDS.get(user.role, "/dashboard"),
            "school_profile_complete": school is not None
        }

    if user.role == "ORGANIZATION":
        organization = db.query(Organization).filter(Organization.user_id == user.user_id).first()
        return {
            "needs_profile": False,
            "role": user.role,
            "status": user.status,
            "redirect": ROLE_DASHBOARDS.get(user.role, "/dashboard"),
            "organization_profile_complete": organization is not None
        }

    # generic catch-all for any other role (e.g. SUPPLIER, GOVERNMENT)
    return {
        "needs_profile": False,
        "role": user.role,
        "status": user.status,
        "redirect": ROLE_DASHBOARDS.get(user.role, "/dashboard")
    }



# ============================================================
# POST /auth/complete-profile
# Only reachable after a verified OTP, per the architecture.
# ============================================================

@router.post("/complete-profile")
def complete_profile(data: CompleteProfileRequest, db: Session = Depends(get_db)):

    user = db.query(User).filter(User.user_id == data.user_id).first()

    if not user:
        raise HTTPException(status_code=404, detail="User not found")

    if user.role is not None:
        raise HTTPException(status_code=400, detail="Profile already completed")

    # Enforce diagram order: OTP must be verified before profile completion.
    latest_otp = db.query(LoginOTP).filter(
        LoginOTP.user_id == data.user_id
    ).order_by(LoginOTP.created_at.desc()).first()

    if not latest_otp or not latest_otp.is_used:
        raise HTTPException(
            status_code=403,
            detail="OTP verification required before completing profile"
        )

    role = data.role.upper()

    if role not in SELF_SERVICE_ROLES:
        raise HTTPException(
            status_code=400,
            detail="Invalid role. Allowed roles: SCHOOL, ORGANIZATION, SUPPLIER"
        )

    user.name = data.name
    user.contact = data.contact
    user.role = role
    user.status = "PENDING_APPROVAL"

    db.commit()
    db.refresh(user)

    return {
        "message": "Profile completed. Your account is pending approval.",
        "user_id": user.user_id,
        "role": user.role,
        "status": user.status
    }