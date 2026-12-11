"""Tests for the organization-to-school delivery receipt workflow."""
import os
import sys
import tempfile
from datetime import date

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pytest
from fastapi import HTTPException
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from database import Base
from models import (
    Delivery,
    Implementation,
    Meal,
    MealPlan,
    MealPlanItem,
    Organization,
    OrganizationSchoolAssignment,
    School,
    User,
)
from quality import list_deliveries, mark_delivery_received
from supply_delivery import (
    dispatch_planned_school_meal,
    get_organization_meal_deliveries,
)


@pytest.fixture
def delivery_db():
    handle, path = tempfile.mkstemp(suffix=".db")
    os.close(handle)
    engine = create_engine(f"sqlite:///{path}", connect_args={"check_same_thread": False})
    Base.metadata.create_all(bind=engine)
    session_factory = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    db = session_factory()

    organization_user = User(email="org@example.test", role="ORGANIZATION")
    school_user = User(email="school@example.test", role="SCHOOL")
    school = School(school_name="Receipt Test School")
    organization = Organization(organization_name="Receipt Test Organization")
    db.add_all([organization_user, school_user, school, organization])
    db.flush()
    organization.user_id = organization_user.user_id
    school.user_id = school_user.user_id

    assignment = OrganizationSchoolAssignment(
        organization_id=organization.organization_id,
        school_id=school.school_id,
        operation_start_date=date.today(),
        service_status="active",
    )
    implementation = Implementation(school_id=school.school_id)
    db.add_all([assignment, implementation])
    db.flush()
    meal = Meal(meal_name="Receipt Test Lunch")
    plan = MealPlan(school_id=school.school_id, status="APPROVED")
    db.add_all([meal, plan])
    db.flush()
    db.add(MealPlanItem(meal_plan_id=plan.meal_plan_id, meal_id=meal.meal_id, date=date.today()))
    delivery = Delivery(
        implementation_id=implementation.implementation_id,
        planned_date=date.today(),
        delivery_status="planned",
    )
    db.add(delivery)
    db.commit()

    ids = {
        "organization_id": organization.organization_id,
        "organization_user_id": organization_user.user_id,
        "school_id": school.school_id,
        "school_user_id": school_user.user_id,
        "delivery_id": delivery.delivery_id,
    }
    try:
        yield db, ids
    finally:
        db.close()
        engine.dispose()
        os.unlink(path)


def test_dispatch_and_school_receipt_share_delivery_record(delivery_db):
    db, ids = delivery_db

    rows = get_organization_meal_deliveries(
        ids["organization_id"], ids["organization_user_id"], db
    )
    assert len(rows) == 1
    assert rows[0]["delivery_status"] == "planned"
    assert rows[0]["delivery_id"] == ids["delivery_id"]
    assert rows[0]["meal_name"] == "Receipt Test Lunch"

    dispatched = dispatch_planned_school_meal(
        ids["organization_id"],
        ids["school_id"],
        date.today(),
        ids["organization_user_id"],
        db,
    )
    assert dispatched.delivery_status == "dispatched"
    assert dispatched.dispatch_date == date.today()

    school_deliveries = list_deliveries(ids["school_user_id"], db)
    assert school_deliveries["deliveries"][0]["meal_name"] == "Receipt Test Lunch"
    received = mark_delivery_received(ids["school_user_id"], ids["delivery_id"], db)
    assert received["delivery_status"] == "received"
    assert received["received_date"] == date.today()
    assert mark_delivery_received(ids["school_user_id"], ids["delivery_id"], db) == received

    organization_rows = get_organization_meal_deliveries(
        ids["organization_id"], ids["organization_user_id"], db
    )
    assert organization_rows[0]["delivery_status"] == "received"


def test_school_cannot_receive_another_schools_delivery(delivery_db):
    db, ids = delivery_db
    other_user = User(email="other-school@example.test", role="SCHOOL")
    other_school = School(school_name="Other School")
    db.add_all([other_user, other_school])
    db.flush()
    other_school.user_id = other_user.user_id
    db.commit()

    with pytest.raises(HTTPException) as exc:
        mark_delivery_received(other_user.user_id, ids["delivery_id"], db)
    assert exc.value.status_code == 404


def test_school_cannot_receive_a_delivery_before_dispatch(delivery_db):
    db, ids = delivery_db
    with pytest.raises(HTTPException) as exc:
        mark_delivery_received(ids["school_user_id"], ids["delivery_id"], db)
    assert exc.value.status_code == 409


def test_organization_cannot_update_another_organizations_delivery(delivery_db):
    db, ids = delivery_db
    other_user = User(email="other-org@example.test", role="ORGANIZATION")
    db.add(other_user)
    db.commit()

    with pytest.raises(HTTPException) as exc:
        get_organization_meal_deliveries(
            ids["organization_id"], other_user.user_id, db
        )
    assert exc.value.status_code == 404


def test_organization_dispatch_endpoint_only_sets_dispatched_status(delivery_db):
    db, ids = delivery_db
    dispatched = dispatch_planned_school_meal(
        ids["organization_id"],
        ids["school_id"],
        date.today(),
        ids["organization_user_id"],
        db,
    )
    assert dispatched.delivery_status == "dispatched"
    assert dispatched.received_date is None


def test_organization_gets_a_distinct_delivery_for_each_served_school(delivery_db):
    db, ids = delivery_db
    other_school = School(school_name="Second Receipt Test School")
    db.add(other_school)
    db.flush()
    db.add(OrganizationSchoolAssignment(
        organization_id=ids["organization_id"],
        school_id=other_school.school_id,
        operation_start_date=date.today(),
        service_status="active",
    ))
    other_implementation = Implementation(school_id=other_school.school_id)
    db.add(other_implementation)
    other_plan = MealPlan(school_id=other_school.school_id, status="APPROVED")
    db.add(other_plan)
    db.flush()
    meal = db.query(Meal).filter_by(meal_name="Receipt Test Lunch").first()
    db.add(MealPlanItem(
        meal_plan_id=other_plan.meal_plan_id,
        meal_id=meal.meal_id,
        date=date.today(),
    ))
    db.commit()

    pending = get_organization_meal_deliveries(
        ids["organization_id"], ids["organization_user_id"], db
    )
    assert {row["school_name"] for row in pending} == {
        "Receipt Test School",
        "Second Receipt Test School",
    }

    first = dispatch_planned_school_meal(
        ids["organization_id"],
        db.query(School).filter_by(school_name="Receipt Test School").first().school_id,
        date.today(),
        ids["organization_user_id"],
        db,
    )
    second = dispatch_planned_school_meal(
        ids["organization_id"],
        other_school.school_id,
        date.today(),
        ids["organization_user_id"],
        db,
    )
    assert first.delivery_id != second.delivery_id
    assert first.implementation_id != second.implementation_id
    assert db.query(Delivery).count() == 2

