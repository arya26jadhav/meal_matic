import os
from datetime import datetime, date as date_type
from typing import Optional, List

from fastapi import APIRouter, Depends, HTTPException, UploadFile, File, Form
from pydantic import BaseModel, Field
from sqlalchemy import func, or_
from sqlalchemy.orm import Session

from database import SessionLocal
import meal_verification
from geotag import (
    VerificationGeotag, GEOTAG_REQUIRED_MESSAGE, read_geotag, read_taken_at,
    distance_m, sha256_of, capture_flags,
)
from models import (
    School, User, Delivery, Implementation, MealPlanItem, MealPlan, Meal,
    Verification, Feedback
)

router = APIRouter(prefix="/school", tags=["Meal Quality"])

UPLOAD_ROOT = os.path.join(os.path.dirname(__file__), "uploads", "school_documents")
MAX_FILE_SIZE_BYTES = 10 * 1024 * 1024  # 10 MB

ALLOWED_PHOTO_TYPES = {"image/jpeg", "image/png", "image/webp"}

# A meal photo is flagged (still accepted) if taken this far from the school or this long before upload.
MEAL_MAX_DISTANCE_M = float(os.getenv("MEAL_PHOTO_MAX_DISTANCE_M", "500"))
MEAL_MAX_AGE_DAYS = int(os.getenv("MEAL_PHOTO_MAX_AGE_DAYS", "2"))

VALID_RECEIVED_STATUS = {"YES", "NO"}
VALID_SERVED_STATUS = {"YES", "NO"}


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


def _save_upload(user_id: int, subfolder: str, filename: str, contents: bytes) -> str:
    folder = os.path.join(UPLOAD_ROOT, str(user_id), subfolder)
    os.makedirs(folder, exist_ok=True)

    safe_name = os.path.basename(filename)
    file_path = os.path.join(folder, safe_name)

    with open(file_path, "wb") as f:
        f.write(contents)

    return file_path


# ============================================================
# Join-chain helpers
# verification -> delivery -> implementation -> school
# feedback -> meal_plan_item -> meal_plan -> school
# ============================================================

def _get_delivery_for_school(db: Session, school_id: int, delivery_id: int) -> Delivery:
    row = (
        db.query(Delivery)
        .join(Implementation, Delivery.implementation_id == Implementation.implementation_id)
        .filter(Implementation.school_id == school_id, Delivery.delivery_id == delivery_id)
        .first()
    )
    if not row:
        raise HTTPException(
            status_code=404,
            detail="Delivery not found for this school"
        )
    return row


def _get_meal_plan_item_for_school(db: Session, school_id: int, meal_plan_item_id: int) -> MealPlanItem:
    row = (
        db.query(MealPlanItem)
        .join(MealPlan, MealPlanItem.meal_plan_id == MealPlan.meal_plan_id)
        .filter(MealPlan.school_id == school_id, MealPlanItem.meal_plan_item_id == meal_plan_item_id)
        .first()
    )
    if not row:
        raise HTTPException(
            status_code=404,
            detail="Meal plan item not found for this school"
        )
    return row


# ============================================================
# GET /school/deliveries/{user_id}
# List this school's deliveries, so the frontend can pick one
# to verify. Includes whether it's already been verified.
# ============================================================

@router.get("/deliveries/{user_id}")
def list_deliveries(user_id: int, db: Session = Depends(get_db)):
    school = _get_school_or_404(db, user_id)

    rows = (
        db.query(Delivery)
        .join(Implementation, Delivery.implementation_id == Implementation.implementation_id)
        .filter(Implementation.school_id == school.school_id)
        .all()
    )

    planned_dates = {delivery.planned_date for delivery in rows if delivery.planned_date is not None}
    meals_by_date = {}
    if planned_dates:
        meal_rows = (
            db.query(MealPlanItem.date, Meal.meal_name)
            .join(MealPlan, MealPlan.meal_plan_id == MealPlanItem.meal_plan_id)
            .outerjoin(Meal, Meal.meal_id == MealPlanItem.meal_id)
            .filter(
                MealPlan.school_id == school.school_id,
                MealPlanItem.date.in_(planned_dates),
                or_(
                    MealPlan.status.is_(None),
                    func.lower(MealPlan.status).notin_(["cancelled", "canceled", "rejected"]),
                ),
            )
            .order_by(MealPlan.meal_plan_id.desc(), MealPlanItem.meal_plan_item_id.desc())
            .all()
        )
        for meal_date, meal_name in meal_rows:
            meals_by_date.setdefault(meal_date, meal_name)

    result = []
    for d in rows:
        verified = db.query(Verification).filter(Verification.delivery_id == d.delivery_id).first()
        result.append({
            "delivery_id": d.delivery_id,
            "planned_date": d.planned_date,
            "received_date": d.received_date,
            "delivery_status": d.delivery_status,
            "meal_name": meals_by_date.get(d.planned_date),
            "already_verified": verified is not None,
        })

    return {"school_id": school.school_id, "deliveries": result}


@router.post("/deliveries/{user_id}/{delivery_id}/receive")
def mark_delivery_received(user_id: int, delivery_id: int, db: Session = Depends(get_db)):
    school = _get_school_or_404(db, user_id)
    delivery = _get_delivery_for_school(db, school.school_id, delivery_id)
    status = (delivery.delivery_status or "").strip().lower()

    if status == "received":
        if delivery.received_date is None:
            delivery.received_date = date_type.today()
            db.commit()
            db.refresh(delivery)
        return {
            "success": True,
            "delivery_id": delivery.delivery_id,
            "delivery_status": delivery.delivery_status,
            "received_date": delivery.received_date,
        }
    if status != "dispatched":
        raise HTTPException(
            status_code=409,
            detail="Only dispatched deliveries can be marked received",
        )

    delivery.delivery_status = "received"
    if delivery.received_date is None:
        delivery.received_date = date_type.today()
    db.commit()
    db.refresh(delivery)
    return {
        "success": True,
        "delivery_id": delivery.delivery_id,
        "delivery_status": delivery.delivery_status,
        "received_date": delivery.received_date,
    }


# ============================================================
# GET /school/expected-meal/{user_id}?meal_plan_item_id=..&delivery_id=..
# What the system planned for this meal/delivery (menu + planned nutrition),
# so the school sees what it is verifying before taking the photo.
# ============================================================

@router.get("/expected-meal/{user_id}")
def expected_meal_for_delivery(
    user_id: int,
    delivery_id: Optional[int] = None,
    meal_plan_item_id: Optional[int] = None,
    db: Session = Depends(get_db)
):
    school = _get_school_or_404(db, user_id)
    delivery = _get_delivery_for_school(db, school.school_id, delivery_id) if delivery_id is not None else None
    return meal_verification.describe_expected(db, school.school_id, delivery, meal_plan_item_id)


# ============================================================
# POST /school/verify-meal/{user_id}
# Upload a meal photo + mark whether it was received/served.
# The photo must carry a GPS location (geotag), otherwise it is rejected.
# AI cross-checks the photo against the planned meal; if AI is unavailable
# the verification record is still saved.
# ============================================================

@router.post("/verify-meal/{user_id}")
async def verify_meal(
    user_id: int,
    meal_plan_item_id: Optional[int] = Form(None),
    delivery_id: Optional[int] = Form(None),
    received_status: str = Form(...),
    served_status: str = Form(...),
    remarks: Optional[str] = Form(None),
    photo: UploadFile = File(...),
    db: Session = Depends(get_db)
):
    school = _get_school_or_404(db, user_id)
    if meal_plan_item_id is None and delivery_id is None:
        raise HTTPException(status_code=400, detail="Provide meal_plan_item_id or delivery_id.")
    delivery = _get_delivery_for_school(db, school.school_id, delivery_id) if delivery_id is not None else None
    if meal_plan_item_id is not None:
        _get_meal_plan_item_for_school(db, school.school_id, meal_plan_item_id)

    received_status = received_status.upper()
    served_status = served_status.upper()

    if received_status not in VALID_RECEIVED_STATUS:
        raise HTTPException(status_code=400, detail="received_status must be YES or NO")
    if served_status not in VALID_SERVED_STATUS:
        raise HTTPException(status_code=400, detail="served_status must be YES or NO")

    if photo.content_type not in ALLOWED_PHOTO_TYPES:
        raise HTTPException(status_code=400, detail="Photo must be JPEG, PNG, or WEBP")

    contents = await photo.read()
    if len(contents) > MAX_FILE_SIZE_BYTES:
        raise HTTPException(status_code=400, detail="File too large. Max size is 10 MB.")

    # Only photos that carry a GPS location are accepted.
    geo = read_geotag(contents)
    if geo is None:
        raise HTTPException(status_code=400, detail=GEOTAG_REQUIRED_MESSAGE)
    lat, lon = geo

    if meal_plan_item_id is not None:
        existing = db.query(Verification).filter(Verification.meal_plan_item_id == meal_plan_item_id).first()
    else:
        existing = db.query(Verification).filter(Verification.delivery_id == delivery_id).first()

    # The same photo can't be reused for a different delivery/meal item.
    digest = sha256_of(contents)
    reused = db.query(VerificationGeotag).filter(
        VerificationGeotag.school_id == school.school_id,
        VerificationGeotag.sha256 == digest,
    )
    if existing:
        reused = reused.filter(VerificationGeotag.verification_id != existing.verification_id)
    if reused.first():
        raise HTTPException(status_code=400, detail="This exact photo was already used for another meal verification. Take a new photo.")

    dist = None
    if school.latitude is not None and school.longitude is not None:
        dist = distance_m(float(school.latitude), float(school.longitude), lat, lon)

    ref_tag = f"meal_{meal_plan_item_id}" if meal_plan_item_id is not None else f"delivery_{delivery_id}"
    file_path = _save_upload(
        user_id, "verification",
        f"{ref_tag}_{photo.filename}",
        contents
    )

    # AI analysis + cross-check with the planned meal (never blocks saving)
    try:
        ai = await meal_verification.analyze(
            db, school, delivery, contents, meal_plan_item_id,
            received_status, served_status, delivery_id,
        )
    except HTTPException:
        raise
    except Exception as exc:
        ai = {"available": False, "reason": f"Analysis failed: {type(exc).__name__}"}

    if existing:
        existing.delivery_id = delivery_id
        existing.meal_plan_item_id = meal_plan_item_id or existing.meal_plan_item_id
        existing.date = datetime.utcnow().date()
        existing.photo = file_path
        existing.received_status = received_status
        existing.served_status = served_status
        existing.remarks = remarks
        verification = existing
    else:
        verification = Verification(
            delivery_id=delivery_id,
            meal_plan_item_id=meal_plan_item_id,
            date=datetime.utcnow().date(),
            photo=file_path,
            received_status=received_status,
            served_status=served_status,
            remarks=remarks,
        )
        db.add(verification)
        db.flush()   # get verification_id before saving the geotag

    plan = ai.get("plan") or {}
    meal_verification.store(verification, ai, meal_plan_item_id or plan.get("meal_plan_item_id"))

    geotag = db.query(VerificationGeotag).filter(
        VerificationGeotag.verification_id == verification.verification_id
    ).first()
    if not geotag:
        geotag = VerificationGeotag(verification_id=verification.verification_id, school_id=school.school_id)
        db.add(geotag)
    geotag.latitude, geotag.longitude = lat, lon
    geotag.taken_at = read_taken_at(contents)
    geotag.distance_m = dist
    geotag.sha256 = digest
    geotag.recorded_at = datetime.utcnow()

    db.commit()
    verification_id = verification.verification_id

    return {
        "message": "Meal verification saved successfully.",
        "verification_id": verification_id,
        "meal_plan_item_id": verification.meal_plan_item_id,
        "delivery_id": delivery_id,
        "ai": ai,
    }


# ============================================================
# GET /school/verifications/{user_id}
# ============================================================

@router.get("/verifications/{user_id}")
def list_verifications(user_id: int, db: Session = Depends(get_db)):
    school = _get_school_or_404(db, user_id)

    rows = (
        db.query(Verification)
        .outerjoin(Delivery, Verification.delivery_id == Delivery.delivery_id)
        .outerjoin(Implementation, Delivery.implementation_id == Implementation.implementation_id)
        .outerjoin(MealPlanItem, Verification.meal_plan_item_id == MealPlanItem.meal_plan_item_id)
        .outerjoin(MealPlan, MealPlanItem.meal_plan_id == MealPlan.meal_plan_id)
        .filter((Implementation.school_id == school.school_id) | (MealPlan.school_id == school.school_id))
        .order_by(Verification.date.desc().nullslast(), Verification.verification_id.desc())
        .all()
    )

    geotags = {
        g.verification_id: g
        for g in db.query(VerificationGeotag).filter(VerificationGeotag.school_id == school.school_id).all()
    }

    def _geo(v):
        g = geotags.get(v.verification_id)
        if not g:   # verified before geotags were required
            return {"latitude": None, "longitude": None, "map_url": None, "distance_m": None, "flags": []}
        lat, lon = float(g.latitude), float(g.longitude)
        return {
            "latitude": lat,
            "longitude": lon,
            "map_url": f"https://www.google.com/maps?q={lat:.6f},{lon:.6f}",
            "distance_m": round(g.distance_m) if g.distance_m is not None else None,
            "flags": capture_flags(g.taken_at, g.distance_m, MEAL_MAX_DISTANCE_M, MEAL_MAX_AGE_DAYS),
        }

    def _ai_summary(v):
        ai = meal_verification.load(v) or {}
        expected = ai.get("expected") or {}
        return {
            "ai_score": float(v.ai_score) if v.ai_score is not None else None,
            "ai_status": v.ai_status,
            "meal_name": expected.get("meal_name"),
            "ai_flag_count": len(ai.get("flags") or []),
            "calories_estimate": (ai.get("nutrition_estimate") or {}).get("calories"),
            "ai": ai if ai else None,
        }

    return {
        "school_id": school.school_id,
        "verifications": [
            {
                "verification_id": v.verification_id,
                "delivery_id": v.delivery_id,
                "meal_plan_item_id": v.meal_plan_item_id,
                "date": v.date,
                "photo": v.photo,
                "received_status": v.received_status,
                "served_status": v.served_status,
                "remarks": v.remarks,
                **_geo(v),
                **_ai_summary(v),
            }
            for v in rows
        ]
    }


# ============================================================
# GET /school/verification/{user_id}/{verification_id}
# Full stored AI analysis of one verification.
# ============================================================

@router.get("/verification/{user_id}/{verification_id}")
def get_verification(user_id: int, verification_id: int, db: Session = Depends(get_db)):
    school = _get_school_or_404(db, user_id)
    v = (
        db.query(Verification)
        .outerjoin(Delivery, Verification.delivery_id == Delivery.delivery_id)
        .outerjoin(Implementation, Delivery.implementation_id == Implementation.implementation_id)
        .outerjoin(MealPlanItem, Verification.meal_plan_item_id == MealPlanItem.meal_plan_item_id)
        .outerjoin(MealPlan, MealPlanItem.meal_plan_id == MealPlan.meal_plan_id)
        .filter(
            (Implementation.school_id == school.school_id) | (MealPlan.school_id == school.school_id),
            Verification.verification_id == verification_id,
        )
        .first()
    )
    if not v:
        raise HTTPException(status_code=404, detail="Verification not found for this school")
    return {
        "verification_id": v.verification_id,
        "delivery_id": v.delivery_id,
        "meal_plan_item_id": v.meal_plan_item_id,
        "date": v.date,
        "received_status": v.received_status,
        "served_status": v.served_status,
        "remarks": v.remarks,
        "ai": meal_verification.load(v),
    }


# ============================================================
# Meal feedback — weekly, few questions
# ============================================================

class MealFeedbackRequest(BaseModel):
    meal_plan_item_id: int
    taste_rating: float = Field(..., ge=1, le=5)
    quality_rating: float = Field(..., ge=1, le=5)
    quantity_rating: float = Field(..., ge=1, le=5)
    issues: Optional[str] = None


# ============================================================
# GET /school/meal-plan-items/{user_id}
# So the frontend can pick which meal plan item this week's
# feedback is about.
# ============================================================

@router.get("/meal-plan-items/{user_id}")
def list_meal_plan_items(user_id: int, db: Session = Depends(get_db)):
    school = _get_school_or_404(db, user_id)

    rows = (
        db.query(MealPlanItem, Meal)
        .join(MealPlan, MealPlanItem.meal_plan_id == MealPlan.meal_plan_id)
        .outerjoin(Meal, MealPlanItem.meal_id == Meal.meal_id)
        .filter(MealPlan.school_id == school.school_id)
        .order_by(MealPlanItem.date.desc().nullslast(), MealPlanItem.meal_plan_item_id.desc())
        .all()
    )

    return {
        "school_id": school.school_id,
        "meal_plan_items": [
            {
                "meal_plan_item_id": item.meal_plan_item_id,
                "meal_id": item.meal_id,
                "meal_name": meal.meal_name if meal else "Planned meal",
                "meal_type": meal.meal_type if meal else None,
                "date": item.date,
                "expected_students": item.expected_students,
            }
            for item, meal in rows
        ]
    }


# ============================================================
# POST /school/meal-feedback/{user_id}
# One entry per submission — a new row each week, no replace.
# ============================================================

@router.post("/meal-feedback/{user_id}")
def submit_meal_feedback(
    user_id: int,
    data: MealFeedbackRequest,
    db: Session = Depends(get_db)
):
    school = _get_school_or_404(db, user_id)
    _get_meal_plan_item_for_school(db, school.school_id, data.meal_plan_item_id)

    feedback = Feedback(
        meal_plan_item_id=data.meal_plan_item_id,
        date=datetime.utcnow().date(),
        taste_rating=data.taste_rating,
        quality_rating=data.quality_rating,
        quantity_rating=data.quantity_rating,
        issues=data.issues,
    )
    db.add(feedback)
    db.commit()
    db.refresh(feedback)

    return {
        "message": "Feedback submitted successfully.",
        "feedback_id": feedback.feedback_id
    }


# ============================================================
# GET /school/meal-feedback/{user_id}
# ============================================================

@router.get("/meal-feedback/{user_id}")
def list_meal_feedback(user_id: int, db: Session = Depends(get_db)):
    school = _get_school_or_404(db, user_id)

    rows = (
        db.query(Feedback)
        .join(MealPlanItem, Feedback.meal_plan_item_id == MealPlanItem.meal_plan_item_id)
        .join(MealPlan, MealPlanItem.meal_plan_id == MealPlan.meal_plan_id)
        .filter(MealPlan.school_id == school.school_id)
        .all()
    )

    return {
        "school_id": school.school_id,
        "feedback": [
            {
                "feedback_id": f.feedback_id,
                "meal_plan_item_id": f.meal_plan_item_id,
                "date": f.date,
                "taste_rating": float(f.taste_rating) if f.taste_rating is not None else None,
                "quality_rating": float(f.quality_rating) if f.quality_rating is not None else None,
                "quantity_rating": float(f.quantity_rating) if f.quantity_rating is not None else None,
                "issues": f.issues,
            }
            for f in rows
        ]
    }
