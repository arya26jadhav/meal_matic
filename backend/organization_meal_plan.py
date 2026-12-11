import json
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from sqlalchemy import func
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import or_
from sqlalchemy.orm import Session
from database import SessionLocal
from assignment_status import refresh_assignment_statuses
from models import Organization, OrganizationSchoolAssignment, MealPlan, MealPlanItem, Meal, School

router = APIRouter(prefix="/organization", tags=["organization-meal-planning"])

def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()

@router.get("/{organization_id}/meal-plans")
def get_organization_meal_plans(organization_id: int, db: Session = Depends(get_db)):
    if not db.query(Organization).filter(Organization.organization_id == organization_id).first():
        raise HTTPException(status_code=404, detail="Organization not found")
    today = datetime.now(ZoneInfo("Asia/Kolkata")).date()
    next_week = today + timedelta(days=7)
    refresh_assignment_statuses(db, today)
    school_ids = [r.school_id for r in db.query(OrganizationSchoolAssignment).filter(
        OrganizationSchoolAssignment.organization_id == organization_id,
        func.lower(OrganizationSchoolAssignment.service_status) == "active",
        OrganizationSchoolAssignment.operation_start_date <= today,
        or_(OrganizationSchoolAssignment.operation_end_date.is_(None), OrganizationSchoolAssignment.operation_end_date >= today),
    ).all()]
    if not school_ids:
        return []
    plans = db.query(MealPlan, School).join(School, School.school_id == MealPlan.school_id).filter(
        MealPlan.school_id.in_(school_ids),
        or_(
            MealPlan.status.is_(None),
            func.lower(MealPlan.status).notin_(["cancelled", "canceled", "rejected"]),
        ),
    ).order_by(School.school_name.asc(), MealPlan.meal_plan_id.desc()).all()
    result = []
    for plan, school in plans:
        items = db.query(MealPlanItem, Meal).outerjoin(Meal, Meal.meal_id == MealPlanItem.meal_id).filter(
            MealPlanItem.meal_plan_id == plan.meal_plan_id,
            MealPlanItem.date >= today,
            MealPlanItem.date < next_week,
        ).order_by(MealPlanItem.date.asc().nullslast()).all()
        if not items:
            continue
        result.append({
            "meal_plan_id": plan.meal_plan_id,
            "school_id": school.school_id,
            "school_name": school.school_name,
            "assignment_id": plan.assignment_id,
            "start_date": plan.start_date,
            "end_date": plan.end_date,
            "total_budget": plan.total_budget,
            "expected_students": plan.expected_students,
            "status": plan.status,
            "optimization_inputs": json.loads(plan.inputs_snapshot) if getattr(plan, "inputs_snapshot", None) else None,
            "items": [
                {
                    "meal_plan_item_id": item.meal_plan_item_id,
                    "meal_id": item.meal_id,
                    "meal_name": meal.meal_name if meal else None,
                    "meal_type": meal.meal_type if meal else None,
                    "date": item.date,
                    "expected_students": item.expected_students,
                    "quantity_required": item.quantity_required,
                    "estimated_cost": item.estimated_cost,
                }
                for item, meal in items
            ],
        })
    return result


# ------------------------------------------------------------------
# Approve / cancel a plan.  The optimizer saves menus as DRAFT; the school portal shows them as
# "suggested by the meal optimization engine" until the organization approves them here.
# ------------------------------------------------------------------
from pydantic import BaseModel  # noqa: E402

_ALLOWED = {"DRAFT": {"APPROVED", "CANCELLED"}, "APPROVED": {"CANCELLED"}}


class MealPlanStatusUpdate(BaseModel):
    status: str


@router.put("/{organization_id}/meal-plans/{meal_plan_id}/status")
def set_meal_plan_status(organization_id: int, meal_plan_id: int, payload: MealPlanStatusUpdate,
                         db: Session = Depends(get_db)):
    plan = db.query(MealPlan).filter(MealPlan.meal_plan_id == meal_plan_id).first()
    served = db.query(OrganizationSchoolAssignment.school_id).filter(
        OrganizationSchoolAssignment.organization_id == organization_id,
        OrganizationSchoolAssignment.school_id == (plan.school_id if plan else -1)).first()
    if not plan or not served:
        raise HTTPException(status_code=404, detail="Meal plan not found for this organization")
    new = (payload.status or "").strip().upper()
    old = (plan.status or "DRAFT").strip().upper()
    if new not in _ALLOWED.get(old, set()):
        raise HTTPException(status_code=400, detail=f"A {old.lower()} plan cannot be changed to {new.lower()}.")
    plan.status = new
    db.commit()
    return {"meal_plan_id": plan.meal_plan_id, "status": plan.status}
