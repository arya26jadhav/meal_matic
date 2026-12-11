"""
Wastage prediction API.

  GET  /school/wastage-forecast/{user_id}                 one school (School portal)
  GET  /organization/{organization_id}/wastage-forecast   every active school (Organization portal)
  GET  /ml/status                                         how the models were trained and how well they score
  POST /ml/train                                          retrain now (needs X-Admin-Key if ML_ADMIN_KEY is set)
"""

import hmac
import os
from datetime import date as date_type
from typing import Optional

from fastapi import APIRouter, Depends, Header, HTTPException, Query
from sqlalchemy import func
from sqlalchemy.orm import Session

from database import SessionLocal
from ml import config, registry, service
from models import Organization, OrganizationSchoolAssignment, School, User

router = APIRouter(tags=["Wastage Prediction"])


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


@router.get("/school/wastage-forecast/{user_id}")
def school_wastage_forecast(
    user_id: int,
    days: int = Query(7, ge=1, le=config.MAX_HORIZON_DAYS),
    start_date: Optional[date_type] = None,
    db: Session = Depends(get_db),
):
    school = _get_school_or_404(db, user_id)
    return service.school_wastage_forecast(db, school.school_id, start_date or date_type.today(), days)


@router.get("/organization/{organization_id}/wastage-forecast")
def organization_wastage_forecast(
    organization_id: int,
    days: int = Query(7, ge=1, le=config.MAX_HORIZON_DAYS),
    start_date: Optional[date_type] = None,
    db: Session = Depends(get_db),
):
    if not db.query(Organization).filter(Organization.organization_id == organization_id).first():
        raise HTTPException(status_code=404, detail="Organization not found")

    school_ids = [
        r.school_id for r in db.query(OrganizationSchoolAssignment).filter(
            OrganizationSchoolAssignment.organization_id == organization_id,
            func.lower(OrganizationSchoolAssignment.service_status) == "active",
        ).all()
    ]
    return service.organization_wastage_forecast(
        db, school_ids, start_date or date_type.today(), days
    )


@router.get("/ml/status")
def ml_status(db: Session = Depends(get_db)):
    att, waste = registry.get_models(db)
    return {"wastage_model": registry.describe(waste), "attendance_model": registry.describe(att)}


@router.post("/ml/train")
def ml_train(x_admin_key: Optional[str] = Header(None), db: Session = Depends(get_db)):
    required = os.getenv("ML_ADMIN_KEY")
    app_env = os.getenv("APP_ENV", "production").strip().lower()
    if not required and app_env == "production":
        raise HTTPException(status_code=503, detail="ML_ADMIN_KEY is not configured")
    if required and (
        x_admin_key is None
        or not hmac.compare_digest(x_admin_key.encode("utf-8"), required.encode("utf-8"))
    ):
        raise HTTPException(status_code=403, detail="Invalid admin key")
    att, waste = registry.train_and_store(db)
    return {"wastage_model": registry.describe(waste), "attendance_model": registry.describe(att)}
