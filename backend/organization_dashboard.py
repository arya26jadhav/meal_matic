from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from sqlalchemy import func, or_
from datetime import date
from database import SessionLocal
from models import (
    Organization, User, OrganizationSchoolAssignment, MealPlan,
    SupplyDelivery, Inventory, OrganizationSchoolPerformance, Implementation
)

router = APIRouter(prefix="/organization", tags=["Organization Dashboard"])

def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()

def _get_organization_or_404(db: Session, user_id: int) -> Organization:
    user = db.query(User).filter(User.user_id == user_id).first()
    if not user:
        raise HTTPException(status_code=404, detail="User not found")
    if user.role != "ORGANIZATION":
        raise HTTPException(status_code=403, detail="User is not an ORGANIZATION role")
    organization = db.query(Organization).filter(Organization.user_id == user_id).first()
    if not organization:
        raise HTTPException(status_code=400, detail="Complete the organization profile before using this feature")
    return organization

@router.get("/dashboard/{user_id}")
def get_organization_dashboard(user_id: int, db: Session = Depends(get_db)):
    organization = _get_organization_or_404(db, user_id)
    org_id = organization.organization_id
    today = date.today()
    current_assignments = db.query(OrganizationSchoolAssignment).filter(
        OrganizationSchoolAssignment.organization_id == org_id,
        func.lower(OrganizationSchoolAssignment.service_status) == "active",
        OrganizationSchoolAssignment.operation_start_date <= today,
        or_(OrganizationSchoolAssignment.operation_end_date.is_(None), OrganizationSchoolAssignment.operation_end_date >= today),
    ).all()
    active_assignments = len(current_assignments)
    school_ids = sorted({r.school_id for r in current_assignments})
    active_meal_plans = db.query(MealPlan).filter(
        MealPlan.school_id.in_(school_ids) if school_ids else False,
        func.lower(MealPlan.status).in_(["active", "approved", "planned", "running"]) if school_ids else False,
    ).count()
    pending_deliveries = db.query(SupplyDelivery).join(
        Implementation,
        Implementation.implementation_id == SupplyDelivery.implementation_id
    ).filter(
        OrganizationSchoolAssignment.organization_id == org_id if False else True,
        func.lower(SupplyDelivery.delivery_status).notin_(["received", "complete", "completed", "delivered"]),
    ).count()
    latest_score = db.query(func.avg(OrganizationSchoolPerformance.overall_score)).filter(
        OrganizationSchoolPerformance.organization_id == org_id
    ).scalar()
    low_stock = db.query(Inventory).filter(
        Inventory.organization_id == org_id,
        Inventory.reorder_level.isnot(None),
        Inventory.current_quantity <= Inventory.reorder_level,
    ).count()
    pending_actions = []
    if not organization.unit_id:
        pending_actions.append("Assign an operating unit/region")
    if low_stock:
        pending_actions.append(f"Review {low_stock} low-stock inventory item(s)")
    return {
        "organization": {
            "organization_id": organization.organization_id,
            "organization_name": organization.organization_name,
            "organization_type": organization.organization_type,
            "status": organization.status,
        },
        "schools_managed": active_assignments,
        "assigned_schools": [{"school_id": a.school_id, "assignment_id": a.assignment_id,
            "start_date": a.operation_start_date.isoformat() if a.operation_start_date else None,
            "end_date": a.operation_end_date.isoformat() if a.operation_end_date else None,
            "service_status": a.service_status} for a in current_assignments],
        "active_meal_plans": active_meal_plans,
        "pending_deliveries": pending_deliveries,
        "organization_score": float(latest_score) if latest_score is not None else 0,
        "pending_actions": pending_actions,
    }
