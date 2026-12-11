from datetime import date

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import func, or_
from sqlalchemy.orm import Session
from typing import List

from database import SessionLocal
from models import (
    Delivery,
    Implementation,
    Meal,
    MealPlan,
    MealPlanItem,
    Organization,
    OrganizationSchoolAssignment,
    School,
    SupplyDelivery,
    User,
)
from schemas import (
    SupplyDeliveryCreate,
    SupplyDeliveryUpdate,
    SupplyDeliveryOut
)


router = APIRouter(
    prefix="/supply-delivery",
    tags=["supply-delivery"]
)


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def _get_organization_for_user(db: Session, organization_id: int, user_id: int) -> Organization:
    user = db.query(User).filter(User.user_id == user_id).first()
    if not user:
        raise HTTPException(status_code=404, detail="User not found")
    if user.role != "ORGANIZATION":
        raise HTTPException(status_code=403, detail="User is not an ORGANIZATION role")

    organization = db.query(Organization).filter(
        Organization.organization_id == organization_id,
        Organization.user_id == user_id,
    ).first()
    if not organization:
        raise HTTPException(status_code=404, detail="Organization not found for this user")
    return organization


def _active_organization_schools(db: Session, organization_id: int, today: date):
    return (
        db.query(OrganizationSchoolAssignment, School)
        .join(School, School.school_id == OrganizationSchoolAssignment.school_id)
        .filter(
            OrganizationSchoolAssignment.organization_id == organization_id,
            func.lower(OrganizationSchoolAssignment.service_status) == "active",
            OrganizationSchoolAssignment.operation_start_date <= today,
            or_(
                OrganizationSchoolAssignment.operation_end_date.is_(None),
                OrganizationSchoolAssignment.operation_end_date >= today,
            ),
        )
        .all()
    )


# CREATE DELIVERY
@router.post(
    "/",
    response_model=SupplyDeliveryOut
)
def create_delivery(
    payload: SupplyDeliveryCreate,
    db: Session = Depends(get_db)
):

    delivery = SupplyDelivery(
        **payload.model_dump()
    )

    db.add(delivery)
    db.commit()
    db.refresh(delivery)

    return delivery


# GET ALL DELIVERIES
@router.get(
    "/",
    response_model=List[SupplyDeliveryOut]
)
def get_deliveries(
    db: Session = Depends(get_db)
):

    return db.query(SupplyDelivery).all()


# GET ONE DELIVERY
@router.get("/organization/{organization_id}", response_model=List[SupplyDeliveryOut])
def get_organization_deliveries(organization_id: int, db: Session = Depends(get_db)):
    school_ids = [r.school_id for r in db.query(OrganizationSchoolAssignment.school_id).filter(
        OrganizationSchoolAssignment.organization_id == organization_id
    ).all()]
    if not school_ids:
        return []
    return db.query(SupplyDelivery).join(
        Implementation, Implementation.implementation_id == SupplyDelivery.implementation_id
    ).filter(Implementation.school_id.in_(school_ids)).order_by(SupplyDelivery.planned_date.desc().nullslast()).all()


@router.get(
    "/organization/{organization_id}/meal-deliveries",
)
def get_organization_meal_deliveries(
    organization_id: int,
    user_id: int,
    db: Session = Depends(get_db),
):
    _get_organization_for_user(db, organization_id, user_id)
    today = date.today()
    school_rows = _active_organization_schools(db, organization_id, today)
    school_ids = [school.school_id for _, school in school_rows]
    if not school_ids:
        return []

    implementation_rows = (
        db.query(Implementation)
        .filter(Implementation.school_id.in_(school_ids))
        .order_by(Implementation.implementation_id.asc())
        .all()
    )
    implementation_by_school = {}
    for implementation in implementation_rows:
        implementation_by_school.setdefault(implementation.school_id, implementation)

    meal_rows = (
        db.query(MealPlanItem, MealPlan, Meal)
        .join(MealPlan, MealPlan.meal_plan_id == MealPlanItem.meal_plan_id)
        .outerjoin(Meal, Meal.meal_id == MealPlanItem.meal_id)
        .filter(
            MealPlan.school_id.in_(school_ids),
            MealPlanItem.date >= today,
            or_(
                MealPlan.status.is_(None),
                func.lower(MealPlan.status).notin_(["cancelled", "canceled", "rejected"]),
            ),
        )
        .order_by(MealPlan.meal_plan_id.desc(), MealPlanItem.meal_plan_item_id.desc())
        .all()
    )
    meals_by_school_date = {}
    for item, plan, meal in meal_rows:
        key = (plan.school_id, item.date)
        meals_by_school_date.setdefault(
            key,
            {
                "implementation_id": getattr(
                    implementation_by_school.get(plan.school_id),
                    "implementation_id",
                    None,
                ),
                "meal_name": meal.meal_name if meal else None,
            },
        )

    rows = []
    existing_school_dates = set()
    existing_deliveries = (
        db.query(Delivery, Implementation, School)
        .join(Implementation, Implementation.implementation_id == Delivery.implementation_id)
        .join(School, School.school_id == Implementation.school_id)
        .filter(School.school_id.in_(school_ids))
        .order_by(Delivery.planned_date.desc().nullslast(), Delivery.delivery_id.desc())
        .all()
    )
    for delivery, implementation, school in existing_deliveries:
        meal = meals_by_school_date.get((school.school_id, delivery.planned_date), {})
        rows.append({
            "delivery_id": delivery.delivery_id,
            "implementation_id": delivery.implementation_id,
            "school_id": school.school_id,
            "school_name": school.school_name,
            "planned_date": delivery.planned_date,
            "dispatch_date": delivery.dispatch_date,
            "received_date": delivery.received_date,
            "shortage_quantity": delivery.shortage_quantity,
            "delay_days": delivery.delay_days,
            "delivery_status": delivery.delivery_status,
            "meal_name": meal.get("meal_name"),
        })
        if delivery.planned_date is not None:
            existing_school_dates.add((school.school_id, delivery.planned_date))

    for (school_id, planned_date), meal in meals_by_school_date.items():
        if (school_id, planned_date) in existing_school_dates:
            continue
        school = next(school for _, school in school_rows if school.school_id == school_id)
        rows.append({
            "delivery_id": None,
            "implementation_id": meal["implementation_id"],
            "school_id": school.school_id,
            "school_name": school.school_name,
            "planned_date": planned_date,
            "dispatch_date": None,
            "received_date": None,
            "shortage_quantity": 0,
            "delay_days": 0,
            "delivery_status": "planned",
            "meal_name": meal["meal_name"],
        })

    rows.sort(key=lambda row: row["school_name"].casefold())
    rows.sort(key=lambda row: row["planned_date"] or date.min, reverse=True)
    return rows


@router.post(
    "/organization/{organization_id}/meal-deliveries/schools/{school_id}/{planned_date}/dispatch",
    response_model=SupplyDeliveryOut,
)
def dispatch_planned_school_meal(
    organization_id: int,
    school_id: int,
    planned_date: date,
    user_id: int,
    db: Session = Depends(get_db),
):
    _get_organization_for_user(db, organization_id, user_id)
    today = date.today()
    assignment = (
        db.query(OrganizationSchoolAssignment)
        .filter(
            OrganizationSchoolAssignment.organization_id == organization_id,
            OrganizationSchoolAssignment.school_id == school_id,
            func.lower(OrganizationSchoolAssignment.service_status) == "active",
            OrganizationSchoolAssignment.operation_start_date <= today,
            or_(
                OrganizationSchoolAssignment.operation_end_date.is_(None),
                OrganizationSchoolAssignment.operation_end_date >= today,
            ),
        )
        .first()
    )
    if not assignment:
        raise HTTPException(status_code=404, detail="School is not actively served by this organization")

    meal_item = (
        db.query(MealPlanItem)
        .join(MealPlan, MealPlan.meal_plan_id == MealPlanItem.meal_plan_id)
        .filter(
            MealPlan.school_id == school_id,
            MealPlanItem.date == planned_date,
            or_(
                MealPlan.status.is_(None),
                func.lower(MealPlan.status).notin_(["cancelled", "canceled", "rejected"]),
            ),
        )
        .first()
    )
    if not meal_item:
        raise HTTPException(status_code=404, detail="No planned meal exists for this school and date")

    implementations = (
        db.query(Implementation)
        .filter(Implementation.school_id == school_id)
        .order_by(Implementation.implementation_id.asc())
        .all()
    )
    if not implementations:
        raise HTTPException(status_code=409, detail="The school needs an implementation record before dispatch")
    implementation_ids = [item.implementation_id for item in implementations]
    delivery = (
        db.query(Delivery)
        .filter(
            Delivery.implementation_id.in_(implementation_ids),
            Delivery.planned_date == planned_date,
        )
        .order_by(Delivery.delivery_id.desc())
        .first()
    )
    if delivery:
        status = (delivery.delivery_status or "").strip().lower()
        if status in {"received", "complete", "completed", "cancelled"}:
            raise HTTPException(status_code=409, detail="This meal delivery can no longer be dispatched")
    else:
        delivery = Delivery(
            implementation_id=implementations[0].implementation_id,
            planned_date=planned_date,
        )
        db.add(delivery)

    delivery.delivery_status = "dispatched"
    if delivery.dispatch_date is None:
        delivery.dispatch_date = today
    db.commit()
    db.refresh(delivery)
    return delivery


@router.get(
    "/{delivery_id}",
    response_model=SupplyDeliveryOut
)
def get_delivery(
    delivery_id: int,
    db: Session = Depends(get_db)
):

    delivery = db.query(SupplyDelivery).filter(
        SupplyDelivery.delivery_id == delivery_id
    ).first()

    if not delivery:
        raise HTTPException(
            status_code=404,
            detail="Delivery not found"
        )

    return delivery


@router.put(
    "/{delivery_id}",
    response_model=SupplyDeliveryOut
)
def update_delivery(
    delivery_id: int,
    payload: SupplyDeliveryUpdate,
    db: Session = Depends(get_db)
):

    delivery = db.query(SupplyDelivery).filter(
        SupplyDelivery.delivery_id == delivery_id
    ).first()

    if not delivery:
        raise HTTPException(
            status_code=404,
            detail="Delivery not found"
        )

    update_data = payload.model_dump(
        exclude_unset=True
    )

    for key, value in update_data.items():
        setattr(delivery, key, value)

    db.commit()
    db.refresh(delivery)

    return delivery


# DELETE DELIVERY
@router.delete(
    "/{delivery_id}"
)
def delete_delivery(
    delivery_id: int,
    db: Session = Depends(get_db)
):

    delivery = db.query(SupplyDelivery).filter(
        SupplyDelivery.delivery_id == delivery_id
    ).first()

    if not delivery:
        raise HTTPException(
            status_code=404,
            detail="Delivery not found"
        )

    db.delete(delivery)
    db.commit()

    return {
        "success": True,
        "message": "Delivery deleted successfully"
    }