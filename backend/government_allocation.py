"""
Government Portal - School Allocation page.

Allocation = a row in organization_school_assignment (same table the
Organization portal reads through GET /organization/{id}/schools), so a
school allocated here shows up in that organization's portal immediately.
"""
from datetime import date
from typing import List

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy import func
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from models import (
    Organization, OrganizationSchoolAssignment as Assignment, School, Kitchen, KitchenCapacity,
)
from assignment_services import (
    normalize_services, set_services, services_by_assignment, find_clashes, label_of, category_options,
)
from government_common import (
    get_db, get_admin_profile_or_404, UnitTree, scope_of, scoped_school_query,
    DEFAULT_ORG_SCHOOL_CAPACITY, INACTIVE_ORG_STATUSES,
)

router = APIRouter(prefix="/government", tags=["Government - Allocation"])


class ServiceItem(BaseModel):
    category: str            # key from assignment_services.SERVICE_CATEGORIES
    details: str | None = None


class AllocateRequest(BaseModel):
    school_ids: List[int]
    start_date: date
    end_date: date
    # What this organization will serve at these schools (several organizations can share a
    # school, each with different services). Empty = full meal service, as before.
    services: List[ServiceItem] = []


class ServicesUpdate(BaseModel):
    services: List[ServiceItem]


def _active_assignments(db: Session):
    today = date.today()
    return db.query(Assignment).filter(
        func.lower(Assignment.service_status).in_(["active", "scheduled"]),
        Assignment.operation_start_date <= today,
        (Assignment.operation_end_date.is_(None) | (Assignment.operation_end_date >= today)),
    )


def _org_capacities(db: Session, org_ids: list[int]) -> dict[int, int]:
    """Schools an organization can serve = sum of its kitchens' latest delivery_capacity_schools."""
    if not org_ids:
        return {}
    kitchens = db.query(Kitchen).filter(Kitchen.organization_id.in_(org_ids)).all()
    kitchen_org = {k.kitchen_id: k.organization_id for k in kitchens}
    caps: dict[int, int] = {}
    latest: dict[int, KitchenCapacity] = {}
    if kitchen_org:
        rows = (
            db.query(KitchenCapacity)
            .filter(KitchenCapacity.kitchen_id.in_(list(kitchen_org)))
            .order_by(KitchenCapacity.recorded_at.asc(), KitchenCapacity.capacity_id.asc())
            .all()
        )
        for row in rows:  # ascending, so the last one per kitchen wins
            latest[row.kitchen_id] = row
    for kitchen_id, row in latest.items():
        org_id = kitchen_org[kitchen_id]
        caps[org_id] = caps.get(org_id, 0) + (row.delivery_capacity_schools or 0)
    return caps


def _org_in_scope(org: Organization, scope) -> bool:
    """Any organization that is not inactive can be given schools.

    An organization is registered at one place but can serve schools elsewhere, so its own
    unit is NOT used to hide it here (that left admins with an empty list). What is limited
    to the admin's jurisdiction is the set of *schools* they can allocate."""
    return (org.status or "").upper() not in INACTIVE_ORG_STATUSES


# ============================================================
# GET /government/locations/{user_id}
# State / District / Block units this admin can see (frontend builds the dropdowns).
# ============================================================

@router.get("/locations/{user_id}")
def get_locations(user_id: int, db: Session = Depends(get_db)):
    profile = get_admin_profile_or_404(db, user_id)
    tree = UnitTree(db)
    scope = scope_of(profile, tree)

    visible = set(scope) if scope is not None else set(tree.units)
    for unit in tree.chain(profile.unit_id):  # include the admin's own ancestors (e.g. their state)
        visible.add(unit.unit_id)

    units = sorted(
        (tree.units[i] for i in visible if i in tree.units),
        key=lambda u: (u.unit_name or "").lower(),
    )
    return {
        "admin_unit_id": profile.unit_id,
        "units": [
            {"unit_id": u.unit_id, "unit_name": u.unit_name,
             "unit_type": (u.unit_type or "").upper(), "parent_unit_id": u.parent_unit_id}
            for u in units
        ],
    }


# ============================================================
# GET /government/allocation/{user_id}/organizations
# ============================================================

@router.get("/allocation/{user_id}/organizations")
def list_organizations(
    user_id: int,
    search: str | None = None,
    org_type: str | None = None,
    state_id: int | None = None,
    district_id: int | None = None,
    db: Session = Depends(get_db),
):
    profile = get_admin_profile_or_404(db, user_id)
    tree = UnitTree(db)
    scope = scope_of(profile, tree)

    orgs = [o for o in db.query(Organization).all() if _org_in_scope(o, scope)]

    if search:
        orgs = [o for o in orgs if search.lower() in (o.organization_name or "").lower()]
    if org_type and org_type.lower() != "all":
        orgs = [o for o in orgs if (o.organization_type or "").lower() == org_type.lower()]
    for unit_id in (state_id, district_id):
        if unit_id is not None:
            allowed = tree.descendants(unit_id)
            orgs = [o for o in orgs if o.unit_id in allowed]

    org_ids = [o.organization_id for o in orgs]
    assigned = dict(
        _active_assignments(db)
        .filter(Assignment.organization_id.in_(org_ids or [-1]))
        .with_entities(Assignment.organization_id, func.count(Assignment.assignment_id))
        .group_by(Assignment.organization_id)
        .all()
    )
    capacities = _org_capacities(db, org_ids)

    result = []
    for o in sorted(orgs, key=lambda o: (o.organization_name or "").lower()):
        n_assigned = assigned.get(o.organization_id, 0)
        total = capacities.get(o.organization_id) or DEFAULT_ORG_SCHOOL_CAPACITY
        total = max(total, n_assigned)
        result.append({
            "organization_id": o.organization_id,
            "code": f"ORG-{o.organization_id:05d}",
            "name": o.organization_name,
            "type": o.organization_type,
            "assigned": n_assigned,
            "total": total,
        })
    return result


# ============================================================
# GET /government/allocation/{user_id}/schools
# ============================================================

@router.get("/allocation/{user_id}/schools")
def list_schools(
    user_id: int,
    search: str | None = None,
    state_id: int | None = None,
    district_id: int | None = None,
    db: Session = Depends(get_db),
):
    profile = get_admin_profile_or_404(db, user_id)
    tree = UnitTree(db)
    scope = scope_of(profile, tree)

    # Government allocation registry is global; optional State/District filters below narrow it.
    query = db.query(School)
    if search:
        query = query.filter(School.school_name.ilike(f"%{search}%"))
    for unit_id in (state_id, district_id):
        if unit_id is not None:
            query = query.filter(School.unit_id.in_(tree.descendants(unit_id)))
    schools = query.order_by(School.school_name.asc()).all()

    rows = (
        _active_assignments(db)
        .join(Organization, Organization.organization_id == Assignment.organization_id)
        .with_entities(Assignment, Organization.organization_name)
        .order_by(Organization.organization_name.asc())
        .all()
    )
    svc = services_by_assignment(db, [a.assignment_id for a, _ in rows])
    current: dict[int, list[dict]] = {}
    for a, org_name in rows:
        current.setdefault(a.school_id, []).append({
            "assignment_id": a.assignment_id,
            "organization_id": a.organization_id,
            "organization_name": org_name,
            "services": svc[a.assignment_id],
            "start_date": a.operation_start_date,
            "end_date": a.operation_end_date,
            "service_status": a.service_status,
        })

    result = []
    for s in schools:
        loc = tree.location(s.unit_id)
        orgs_here = current.get(s.school_id, [])
        first = orgs_here[0] if orgs_here else None
        result.append({
            "school_id": s.school_id,
            "udise_code": s.udise_code,
            "school_name": s.school_name,
            "state": loc["state"],
            "district": loc["district"],
            "block": loc["block"],
            # every organization currently serving this school, with what each serves
            "organizations": orgs_here,
            # kept for older callers: the first organization only
            "organization_id": first["organization_id"] if first else None,
            "organization_name": first["organization_name"] if first else None,
        })
    return result


# ============================================================
# POST /government/allocation/{user_id}/organizations/{organization_id}/allocate
# ============================================================

@router.get("/allocation/{user_id}/service-categories")
def service_categories(user_id: int, db: Session = Depends(get_db)):
    get_admin_profile_or_404(db, user_id)
    return category_options()


@router.post("/allocation/{user_id}/organizations/{organization_id}/allocate")
def allocate_schools(
    user_id: int,
    organization_id: int,
    data: AllocateRequest,
    db: Session = Depends(get_db),
):
    profile = get_admin_profile_or_404(db, user_id)
    tree = UnitTree(db)
    scope = scope_of(profile, tree)

    org = db.query(Organization).filter(Organization.organization_id == organization_id).first()
    if not org or not _org_in_scope(org, scope):
        raise HTTPException(status_code=404, detail="Organization not found")

    school_ids = list(dict.fromkeys(data.school_ids))  # de-duplicate, keep order
    if data.end_date < data.start_date:
        raise HTTPException(status_code=400, detail="End date must be on or after the start date.")
    if not school_ids:
        raise HTTPException(status_code=400, detail="No schools selected.")
    try:
        services = normalize_services(data.services)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    wanted = {s["category"] for s in services}

    # Validate selected IDs against the same global school registry shown in the allocation UI.
    schools = db.query(School).filter(School.school_id.in_(school_ids)).all()
    if len(schools) != len(school_ids):
        raise HTTPException(status_code=400, detail="One or more selected schools are outside your jurisdiction or do not exist.")
    school_name = {s.school_id: s.school_name for s in schools}

    # A school may have SEVERAL organizations at once. Another organization only blocks this
    # allocation when it already covers the same service in an overlapping period
    # (e.g. two organizations both making rotis); plates + rotis can sit side by side.
    clashes = find_clashes(db, school_ids, data.start_date, data.end_date, wanted,
                           exclude_organization_id=organization_id)
    if clashes:
        org_names = {o.organization_id: o.organization_name for o in db.query(Organization).filter(
            Organization.organization_id.in_({a.organization_id for a, _ in clashes})).all()}
        lines = sorted({
            f"{school_name[a.school_id]}: {', '.join(label_of(c) for c in sorted(cl))} already covered by {org_names.get(a.organization_id, 'another organization')}"
            for a, cl in clashes
        })
        raise HTTPException(status_code=409, detail="Service already allocated - " + "; ".join(lines))

    # The same organization already at the school in an overlapping period.
    mine = db.query(Assignment).filter(
        Assignment.school_id.in_(school_ids),
        Assignment.organization_id == organization_id,
        func.lower(Assignment.service_status).in_(["active", "scheduled"]),
        Assignment.operation_start_date <= data.end_date,
        (Assignment.operation_end_date.is_(None) | (Assignment.operation_end_date >= data.start_date)),
    ).all()
    mine_by_school = {a.school_id: a for a in mine}
    different_dates = [school_name[sid] for sid, a in mine_by_school.items()
                       if not (a.operation_start_date == data.start_date and a.operation_end_date == data.end_date)]
    if different_dates:
        raise HTTPException(status_code=409, detail="This organization already has an overlapping assignment at: " + ", ".join(different_dates)
                            + ". Edit its services instead, or use the same dates.")

    existing = list(mine_by_school.values())          # identical period -> just update the services
    to_add = [s for s in schools if s.school_id not in mine_by_school]

    today = date.today()
    requested_status = "active" if data.start_date <= today else "scheduled"
    n_assigned = _active_assignments(db).filter(Assignment.organization_id == organization_id).count()
    capacity = _org_capacities(db, [organization_id]).get(organization_id) or DEFAULT_ORG_SCHOOL_CAPACITY
    capacity = max(capacity, n_assigned)
    remaining = capacity - n_assigned
    if len(to_add) > remaining:
        raise HTTPException(
            status_code=400,
            detail=f"{org.organization_name} can take {remaining} more school(s) but {len(to_add)} were selected.",
        )

    for a in existing:
        set_services(db, a.assignment_id, services)

    for s in to_add:
        # Reactivate only an identical historical assignment; otherwise retain a separate period.
        earlier = db.query(Assignment).filter(
            Assignment.organization_id == organization_id,
            Assignment.school_id == s.school_id,
            Assignment.operation_start_date == data.start_date,
        ).first()
        if earlier and earlier.operation_end_date == data.end_date:
            earlier.service_status = requested_status
            set_services(db, earlier.assignment_id, services)
        elif earlier:
            raise HTTPException(status_code=409, detail=f"An assignment already exists for {s.school_name} with this start date. Choose another start date.")
        else:
            row = Assignment(
                organization_id=organization_id,
                school_id=s.school_id,
                operation_start_date=data.start_date,
                operation_end_date=data.end_date,
                service_status=requested_status,
            )
            db.add(row)
            db.flush()                      # need the new assignment_id for its services
            set_services(db, row.assignment_id, services)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=409, detail="Those schools were just allocated by someone else. Refresh and try again.")

    served = ", ".join(label_of(c) for c in sorted(wanted))
    return {
        "message": f"{len(to_add)} school(s) scheduled for {org.organization_name} ({served}) from {data.start_date.isoformat()} to {data.end_date.isoformat()}"
                   + (f"; services updated at {len(existing)} school(s) already assigned." if existing else "."),
        "start_date": data.start_date,
        "end_date": data.end_date,
        "service_status": requested_status,
        "services": services,
        "allocated": len(to_add),
        "already_assigned": len(existing),
        "assigned": n_assigned + len(to_add),
        "total": capacity,
        "remaining": capacity - n_assigned - len(to_add),
    }


# PUT /government/allocation/{user_id}/assignments/{assignment_id}/services
# Change what an organization serves at one school without re-allocating it.
@router.put("/allocation/{user_id}/assignments/{assignment_id}/services")
def update_assignment_services(user_id: int, assignment_id: int, data: ServicesUpdate, db: Session = Depends(get_db)):
    get_admin_profile_or_404(db, user_id)
    row = db.query(Assignment).filter(Assignment.assignment_id == assignment_id).first()
    if not row:
        raise HTTPException(status_code=404, detail="Assignment not found")
    try:
        services = normalize_services(data.services)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))

    clashes = find_clashes(db, [row.school_id], row.operation_start_date, row.operation_end_date,
                           {s["category"] for s in services}, exclude_organization_id=row.organization_id)
    if clashes:
        names = {o.organization_id: o.organization_name for o in db.query(Organization).filter(
            Organization.organization_id.in_({a.organization_id for a, _ in clashes})).all()}
        raise HTTPException(status_code=409, detail="Already covered by another organization: " + "; ".join(
            sorted({f"{', '.join(label_of(c) for c in sorted(cl))} ({names.get(a.organization_id, 'another organization')})" for a, cl in clashes})))

    set_services(db, assignment_id, services)
    db.commit()
    return {"assignment_id": assignment_id, "services": services_by_assignment(db, [assignment_id])[assignment_id]}


# ============================================================
# DELETE /government/allocation/{user_id}/schools/{school_id}
# Ends the school's current allocation so it can be given to another organization.
# The row is kept (service_status "completed" + end date) like the organization portal's own
# "end assignment", so history stays; both portals stop treating it as active.
# ============================================================

@router.delete("/allocation/{user_id}/schools/{school_id}")
def remove_allocation(user_id: int, school_id: int, organization_id: int | None = None, db: Session = Depends(get_db)):
    profile = get_admin_profile_or_404(db, user_id)
    tree = UnitTree(db)
    scope = scope_of(profile, tree)

    school = db.query(School).filter(School.school_id == school_id).first()
    if not school:
        raise HTTPException(status_code=404, detail="School not found in your jurisdiction")

    # organization_id given -> end only that organization's allocation (a school can have
    # several); omitted -> end all of them, as before.
    q = _active_assignments(db).filter(Assignment.school_id == school_id)
    if organization_id is not None:
        q = q.filter(Assignment.organization_id == organization_id)
    rows = q.all()
    if not rows:
        raise HTTPException(status_code=400, detail=f"{school.school_name} is not allocated to any organization.")
    for row in rows:
        row.service_status = "completed"
        row.operation_end_date = min(row.operation_end_date, date.today()) if row.operation_end_date else date.today()
    db.commit()
    return {"message": f"{school.school_name} is no longer allocated.", "removed": len(rows)}


# ============================================================
# GET /government/allocation/{user_id}/summary
# ============================================================

@router.get("/allocation/{user_id}/summary")
def allocation_summary(user_id: int, db: Session = Depends(get_db)):
    profile = get_admin_profile_or_404(db, user_id)
    tree = UnitTree(db)
    scope = scope_of(profile, tree)

    # Same school registry as list_schools and allocate (global), so the totals match the list.
    school_ids = [s.school_id for s in db.query(School.school_id).all()]
    assigned_ids = {
        a.school_id for a in _active_assignments(db).filter(Assignment.school_id.in_(school_ids or [-1])).all()
    }
    orgs = list_organizations(user_id, db=db)

    return {
        "total_schools": len(school_ids),
        "assigned_schools": len(assigned_ids),
        "unassigned_schools": len(school_ids) - len(assigned_ids),
        "organizations": len(orgs),
        "fully_assigned": sum(1 for o in orgs if o["assigned"] >= o["total"]),
        "not_assigned": sum(1 for o in orgs if o["assigned"] == 0),
    }
