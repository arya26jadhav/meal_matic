from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import func
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from typing import List, Optional
from datetime import date, datetime
from zoneinfo import ZoneInfo
from pydantic import BaseModel, Field

from database import SessionLocal
from assignment_status import refresh_assignment_statuses
from assignment_services import services_by_assignment, normalize_services, set_services, find_clashes, label_of
from models import OrganizationSchoolAssignment, OrganizationSchoolPerformance, SchoolOrganizationFeedback, School, Organization, User
from schemas import (
    SchoolAssignmentCreate, SchoolAssignmentOut,
    SchoolPerformanceCreate, SchoolPerformanceOut,
)

router = APIRouter(prefix="/organization", tags=["organization-school"])


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


@router.get("/{organization_id}/schools")
def get_organization_schools(organization_id: int, db: Session = Depends(get_db)):
    if not db.query(Organization).filter(Organization.organization_id == organization_id).first():
        raise HTTPException(status_code=404, detail="Organization not found")

    today = datetime.now(ZoneInfo("Asia/Kolkata")).date()
    refresh_assignment_statuses(db, today)
    rows = (
        db.query(OrganizationSchoolAssignment, School)
        .join(School, School.school_id == OrganizationSchoolAssignment.school_id)
        .filter(
            OrganizationSchoolAssignment.organization_id == organization_id,
            func.lower(OrganizationSchoolAssignment.service_status) == "active",
            OrganizationSchoolAssignment.operation_start_date <= today,
            (OrganizationSchoolAssignment.operation_end_date.is_(None) | (OrganizationSchoolAssignment.operation_end_date >= today)),
        )
        .order_by(School.school_name.asc())
        .all()
    )

    svc = services_by_assignment(db, [a.assignment_id for a, _ in rows])
    return [
        {
            "assignment_id": assignment.assignment_id,
            "services": svc[assignment.assignment_id],   # what THIS organization serves here
            "school_id": school.school_id,
            "school_name": school.school_name,
            "udise_code": school.udise_code,
            "school_type": school.school_type,
            "location": school.location,
            "region": getattr(school, "region", None),
            "school_contact": school.school_contact,
            "school_email": school.school_email,
            "headmaster_name": school.headmaster_name,
            "headmaster_contact": school.headmaster_contact,
            "operation_start_date": assignment.operation_start_date,
            "operation_end_date": assignment.operation_end_date,
            "service_status": assignment.service_status,
            "latitude": school.latitude,
            "longitude": school.longitude,
        }
        for assignment, school in rows
    ]


@router.get("/{organization_id}/schools/{school_id}")
def get_organization_school(organization_id: int, school_id: int, db: Session = Depends(get_db)):
    today = date.today()
    row = (
        db.query(OrganizationSchoolAssignment, School)
        .join(School, School.school_id == OrganizationSchoolAssignment.school_id)
        .filter(
            OrganizationSchoolAssignment.organization_id == organization_id,
            OrganizationSchoolAssignment.school_id == school_id,
            func.lower(OrganizationSchoolAssignment.service_status) == "active",
            OrganizationSchoolAssignment.operation_start_date <= today,
            (OrganizationSchoolAssignment.operation_end_date.is_(None) | (OrganizationSchoolAssignment.operation_end_date >= today)),
        )
        .first()
    )
    if not row:
        raise HTTPException(status_code=404, detail="School is not assigned to this organization")
    assignment, school = row
    my_services = services_by_assignment(db, [assignment.assignment_id])[assignment.assignment_id]
    # Other organizations serving the same school right now, and what they serve, so the
    # organizations can see who covers what.
    others = [(a, o) for a, o in _active_organization_assignments(db, school.school_id)
              if a.organization_id != organization_id]
    other_svc = services_by_assignment(db, [a.assignment_id for a, _ in others])
    return {
        "assignment_id": assignment.assignment_id,
        "services": my_services,
        "other_providers": [
            {"organization_id": o.organization_id, "organization_name": o.organization_name,
             "services": other_svc[a.assignment_id]} for a, o in others
        ],
        "school_id": school.school_id,
        "school_name": school.school_name,
        "udise_code": school.udise_code,
        "school_type": school.school_type,
        "location": school.location,
        "school_contact": school.school_contact,
        "school_email": school.school_email,
        "headmaster_name": school.headmaster_name,
        "headmaster_contact": school.headmaster_contact,
        "operation_start_date": assignment.operation_start_date,
        "operation_end_date": assignment.operation_end_date,
        "service_status": assignment.service_status,
    }


@router.post("/{organization_id}/assign-school", response_model=SchoolAssignmentOut)
def assign_school(organization_id: int, payload: SchoolAssignmentCreate, db: Session = Depends(get_db)):
    data = payload.model_dump()
    try:
        services = normalize_services(data.pop("services", None))
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    proposed_start, proposed_end = payload.operation_start_date, payload.operation_end_date

    # Several organizations may share a school; only the same service in the same period clashes.
    clashes = find_clashes(db, [payload.school_id], proposed_start, proposed_end,
                           {x["category"] for x in services}, exclude_organization_id=organization_id)
    if clashes:
        _, clash = clashes[0]
        raise HTTPException(status_code=409, detail="Another organization already covers " +
                            ", ".join(label_of(c) for c in sorted(clash)) + " at this school in that period.")
    same_org = db.query(OrganizationSchoolAssignment).filter(
        OrganizationSchoolAssignment.school_id == payload.school_id,
        OrganizationSchoolAssignment.organization_id == organization_id,
        func.lower(OrganizationSchoolAssignment.service_status) != "cancelled",
        (OrganizationSchoolAssignment.operation_end_date.is_(None) | (OrganizationSchoolAssignment.operation_end_date >= proposed_start)),
        OrganizationSchoolAssignment.operation_start_date <= (proposed_end or date.max),
    ).first()
    if same_org:
        raise HTTPException(status_code=409, detail="This school is already assigned to your organization.")

    assignment = OrganizationSchoolAssignment(organization_id=organization_id, **data)
    db.add(assignment)
    try:
        db.flush()
        set_services(db, assignment.assignment_id, services)
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=409, detail="This school already has an assignment with that start date for your organization.")
    db.refresh(assignment)
    return assignment


@router.get("/{organization_id}/assignments", response_model=List[SchoolAssignmentOut])
def get_assignments(organization_id: int, db: Session = Depends(get_db)):
    return db.query(OrganizationSchoolAssignment).filter(
        OrganizationSchoolAssignment.organization_id == organization_id
    ).all()


@router.put("/assignments/{assignment_id}/end", response_model=SchoolAssignmentOut)
def end_assignment(assignment_id: int, end_date: str, db: Session = Depends(get_db)):
    assignment = db.query(OrganizationSchoolAssignment).filter(
        OrganizationSchoolAssignment.assignment_id == assignment_id
    ).first()
    if not assignment:
        raise HTTPException(status_code=404, detail="Assignment not found")
    try:
        parsed_end = date.fromisoformat(str(end_date)[:10])
    except ValueError:
        raise HTTPException(status_code=422, detail="end_date must be YYYY-MM-DD")
    if parsed_end < assignment.operation_start_date:
        raise HTTPException(status_code=422, detail="End date cannot be before the assignment start date")
    assignment.operation_end_date = parsed_end
    assignment.service_status = "completed" if parsed_end < date.today() else "active"
    db.commit()
    db.refresh(assignment)
    return assignment


@router.post("/{organization_id}/feedback", response_model=SchoolPerformanceOut)
def submit_feedback(organization_id: int, payload: SchoolPerformanceCreate, db: Session = Depends(get_db)):
    performance = OrganizationSchoolPerformance(organization_id=organization_id, **payload.model_dump())
    db.add(performance)
    db.commit()
    db.refresh(performance)
    return performance


@router.get("/{organization_id}/feedback", response_model=List[SchoolPerformanceOut])
def get_feedback(organization_id: int, db: Session = Depends(get_db)):
    return db.query(OrganizationSchoolPerformance).filter(
        OrganizationSchoolPerformance.organization_id == organization_id
    ).all()


class SchoolOrganizationFeedbackCreate(BaseModel):
    organization_id: int
    overall_rating: int = Field(ge=1, le=5)
    service_support_rating: int = Field(ge=1, le=5)
    food_delivery_rating: int = Field(ge=1, le=5)
    timeliness_rating: int = Field(ge=1, le=5)
    comments: Optional[str] = Field(default=None, max_length=500)


def _school_for_user(db: Session, user_id: int) -> School:
    user = db.query(User).filter(User.user_id == user_id).first()
    if not user:
        raise HTTPException(status_code=404, detail="User not found")
    if str(user.role or "").upper() != "SCHOOL":
        raise HTTPException(status_code=403, detail="Only school users can access this feedback form")
    school = db.query(School).filter(School.user_id == user_id).first()
    if not school:
        raise HTTPException(status_code=404, detail="School profile not found")
    return school


def _active_organization_assignments(db: Session, school_id: int):
    today = date.today()
    return (db.query(OrganizationSchoolAssignment, Organization)
        .join(Organization, Organization.organization_id == OrganizationSchoolAssignment.organization_id)
        .filter(OrganizationSchoolAssignment.school_id == school_id,
                func.lower(OrganizationSchoolAssignment.service_status) == "active",
                OrganizationSchoolAssignment.operation_start_date <= today,
                (OrganizationSchoolAssignment.operation_end_date.is_(None) | (OrganizationSchoolAssignment.operation_end_date >= today)))
        .order_by(Organization.organization_name.asc()).all())


@router.get("/school-user/{user_id}/allocated-organizations")
def get_school_allocated_organizations(user_id: int, db: Session = Depends(get_db)):
    school = _school_for_user(db, user_id)
    rows = _active_organization_assignments(db, school.school_id)
    svc = services_by_assignment(db, [a.assignment_id for a, _ in rows])
    return [{"organization_id": org.organization_id, "organization_name": org.organization_name,
             "organization_type": org.organization_type, "address": org.address,
             "contact": org.organization_contact, "email": org.organization_email,
             "services": svc[a.assignment_id],
             "since": a.operation_start_date, "until": a.operation_end_date,
             "status": "Active Partner"} for a, org in rows]


@router.post("/school-user/{user_id}/organization-feedback")
def create_school_organization_feedback(user_id: int, payload: SchoolOrganizationFeedbackCreate, db: Session = Depends(get_db)):
    school = _school_for_user(db, user_id)
    allowed = {org.organization_id for _, org in _active_organization_assignments(db, school.school_id)}
    if payload.organization_id not in allowed:
        raise HTTPException(status_code=403, detail="Feedback can only be sent to an organization currently allocated to your school")
    feedback = SchoolOrganizationFeedback(
        school_id=school.school_id, organization_id=payload.organization_id,
        overall_rating=payload.overall_rating, service_support_rating=payload.service_support_rating,
        food_delivery_rating=payload.food_delivery_rating, timeliness_rating=payload.timeliness_rating,
        comments=(payload.comments or "").strip() or None)
    db.add(feedback)
    db.commit()
    db.refresh(feedback)
    return {"message": "Feedback submitted successfully", "feedback_id": feedback.feedback_id}


@router.get("/{organization_id}/school-feedback")
def get_school_feedback_for_organization(organization_id: int, db: Session = Depends(get_db)):
    if not db.query(Organization).filter(Organization.organization_id == organization_id).first():
        raise HTTPException(status_code=404, detail="Organization not found")
    rows = (db.query(SchoolOrganizationFeedback, School)
        .join(School, School.school_id == SchoolOrganizationFeedback.school_id)
        .filter(SchoolOrganizationFeedback.organization_id == organization_id)
        .order_by(SchoolOrganizationFeedback.created_at.desc()).all())
    return [{"feedback_id": fb.feedback_id, "school_id": school.school_id,
             "school_name": school.school_name, "udise_code": school.udise_code,
             "overall_rating": fb.overall_rating, "service_support_rating": fb.service_support_rating,
             "food_delivery_rating": fb.food_delivery_rating, "timeliness_rating": fb.timeliness_rating,
             "comments": fb.comments, "created_at": fb.created_at.isoformat() if fb.created_at else None,
             "average_rating": round((fb.overall_rating + fb.service_support_rating + fb.food_delivery_rating + fb.timeliness_rating) / 4, 2)}
            for fb, school in rows]
