"""Tests for the organization dashboard's seven-day meal-plan window."""
import os
import sys
import tempfile
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from database import Base
from models import (
    Meal,
    MealPlan,
    MealPlanItem,
    Organization,
    OrganizationSchoolAssignment,
    School,
)
from organization_meal_plan import get_organization_meal_plans
from organization_school import get_organization_schools


@pytest.fixture
def meal_plan_db():
    handle, path = tempfile.mkstemp(suffix=".db")
    os.close(handle)
    engine = create_engine(f"sqlite:///{path}", connect_args={"check_same_thread": False})
    Base.metadata.create_all(bind=engine)
    session_factory = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    db = session_factory()
    today = datetime.now(ZoneInfo("Asia/Kolkata")).date()

    organization = Organization(organization_name="Seven Day Test Organization")
    current_school = School(school_name="Current School")
    expired_school = School(school_name="Expired School")
    future_school = School(school_name="Future School")
    meal = Meal(meal_name="Test Lunch")
    db.add_all([organization, current_school, expired_school, future_school, meal])
    db.flush()

    current_assignment = OrganizationSchoolAssignment(
        organization_id=organization.organization_id,
        school_id=current_school.school_id,
        operation_start_date=today - timedelta(days=10),
        operation_end_date=today + timedelta(days=1),
        service_status="active",
    )
    expired_assignment = OrganizationSchoolAssignment(
        organization_id=organization.organization_id,
        school_id=expired_school.school_id,
        operation_start_date=today - timedelta(days=10),
        operation_end_date=today - timedelta(days=1),
        service_status="active",
    )
    future_assignment = OrganizationSchoolAssignment(
        organization_id=organization.organization_id,
        school_id=future_school.school_id,
        operation_start_date=today + timedelta(days=1),
        operation_end_date=None,
        service_status="scheduled",
    )
    current_plan = MealPlan(school_id=current_school.school_id, status="APPROVED")
    cancelled_plan = MealPlan(school_id=current_school.school_id, status="CANCELLED")
    expired_plan = MealPlan(school_id=expired_school.school_id, status="APPROVED")
    future_plan = MealPlan(school_id=future_school.school_id, status="APPROVED")
    db.add_all([
        current_assignment,
        expired_assignment,
        future_assignment,
        current_plan,
        cancelled_plan,
        expired_plan,
        future_plan,
    ])
    db.flush()

    current_items = [
        MealPlanItem(meal_plan_id=current_plan.meal_plan_id, meal_id=meal.meal_id, date=today - timedelta(days=1)),
        MealPlanItem(meal_plan_id=current_plan.meal_plan_id, meal_id=meal.meal_id, date=today),
        MealPlanItem(meal_plan_id=current_plan.meal_plan_id, meal_id=meal.meal_id, date=today + timedelta(days=6)),
        MealPlanItem(meal_plan_id=current_plan.meal_plan_id, meal_id=meal.meal_id, date=today + timedelta(days=7)),
        MealPlanItem(meal_plan_id=cancelled_plan.meal_plan_id, meal_id=meal.meal_id, date=today),
        MealPlanItem(meal_plan_id=expired_plan.meal_plan_id, meal_id=meal.meal_id, date=today),
        MealPlanItem(meal_plan_id=future_plan.meal_plan_id, meal_id=meal.meal_id, date=today),
    ]
    db.add_all(current_items)
    db.commit()
    ids = {
        "organization_id": organization.organization_id,
        "current_plan_id": current_plan.meal_plan_id,
    }

    try:
        yield db, ids, today
    finally:
        db.close()
        engine.dispose()
        os.unlink(path)


def test_meal_plans_include_only_next_seven_days_for_currently_served_schools(meal_plan_db):
    db, ids, today = meal_plan_db

    plans = get_organization_meal_plans(ids["organization_id"], db)

    assert [plan["meal_plan_id"] for plan in plans] == [ids["current_plan_id"]]
    assert [item["date"] for item in plans[0]["items"]] == [
        today,
        today + timedelta(days=6),
    ]
    assert plans[0]["items"][0]["meal_name"] == "Test Lunch"

    schools = get_organization_schools(ids["organization_id"], db)
    assert [school["school_name"] for school in schools] == ["Current School"]


def test_meal_plans_return_empty_when_no_items_fall_in_window(meal_plan_db):
    db, ids, today = meal_plan_db
    db.query(MealPlanItem).filter(
        MealPlanItem.meal_plan_id == ids["current_plan_id"]
    ).update(
        {MealPlanItem.date: today + timedelta(days=7)},
        synchronize_session=False,
    )
    db.commit()

    assert get_organization_meal_plans(ids["organization_id"], db) == []
