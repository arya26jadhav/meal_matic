"""
Government Portal - Budget Allocation page ("Set Budget for Schools").

- district_budget            : total budget of a district for a fiscal year
- government_school_budget   : amount set per school (draft -> submitted)
- On submit, every school that already has an active organization assignment
  also gets a school_budget row (budget_type="government"), so the
  Organization portal sees the money the government set for its schools.
"""
from datetime import datetime
from decimal import Decimal
from typing import List

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import func
from sqlalchemy.orm import Session

from models import (
    School, Enrollment, Organization, OrganizationSchoolAssignment as Assignment, SchoolBudget,
)
from government_models import DistrictBudget, GovernmentSchoolBudget
from government_common import (
    get_db, get_admin_profile_or_404, UnitTree, scope_of, current_fiscal_year, fiscal_period,
    RECOMMENDED_PER_STUDENT, MIN_SCHOOL_BUDGET, MAX_SCHOOL_BUDGET,
)

router = APIRouter(prefix="/government/budget", tags=["Government - Budget"])

GOVERNMENT_BUDGET_TYPE = "government"


class DistrictTotalRequest(BaseModel):
    district_id: int
    fiscal_year: int | None = None
    total_amount: Decimal = Field(..., ge=0)


class SchoolAmount(BaseModel):
    school_id: int
    amount: Decimal = Field(..., ge=0)


class BudgetSaveRequest(BaseModel):
    district_id: int
    fiscal_year: int | None = None
    allocations: List[SchoolAmount]


# ---------------- helpers ----------------

def _resolve_district(tree: UnitTree, profile, scope, district_id: int | None):
    """Pick the district to work on and make sure it is inside the admin's jurisdiction."""
    if district_id is not None:
        unit = tree.units.get(district_id)
        if not unit or (unit.unit_type or "").upper() != "DISTRICT":
            raise HTTPException(status_code=404, detail="District not found")
        if scope is not None and district_id not in scope and district_id not in {
            u.unit_id for u in tree.chain(profile.unit_id)
        }:
            raise HTTPException(status_code=403, detail="District is outside your jurisdiction")
        return unit

    for unit in tree.chain(profile.unit_id):  # admin sits in (or under) a district
        if (unit.unit_type or "").upper() == "DISTRICT":
            return unit
    districts = tree.districts(scope)
    if not districts:
        raise HTTPException(status_code=404, detail="No districts found in your jurisdiction")
    return districts[0]


def _district_schools(db: Session, tree: UnitTree, district_unit_id: int, scope):
    ids = tree.descendants(district_unit_id)
    if scope is not None:
        ids &= scope
    return db.query(School).filter(School.unit_id.in_(ids)).order_by(School.school_name.asc()).all()


def _student_counts(db: Session, school_ids: list[int]) -> dict[int, int]:
    """Students per school from the most recent academic_year in the enrollment table."""
    rows = db.query(Enrollment).filter(Enrollment.school_id.in_(school_ids or [-1])).all()
    latest_year: dict[int, str] = {}
    for r in rows:
        if r.school_id not in latest_year or (r.academic_year or "") > latest_year[r.school_id]:
            latest_year[r.school_id] = r.academic_year or ""
    counts: dict[int, int] = {}
    for r in rows:
        if (r.academic_year or "") == latest_year[r.school_id]:
            counts[r.school_id] = counts.get(r.school_id, 0) + (r.boys_count or 0) + (r.girls_count or 0)
    return counts


def _active_assignments_by_school(db: Session, school_ids: list[int], as_of=None) -> dict[int, list[tuple[int, str]]]:
    """Return every organization currently assigned to each school (stable ordering)."""
    as_of = as_of or datetime.utcnow().date()
    rows = (
        db.query(Assignment.school_id, Organization.organization_id, Organization.organization_name)
        .join(Organization, Organization.organization_id == Assignment.organization_id)
        .filter(
            func.lower(Assignment.service_status) == "active",
            Assignment.operation_start_date <= as_of,
            (Assignment.operation_end_date.is_(None) | (Assignment.operation_end_date >= as_of)),
            Assignment.school_id.in_(school_ids or [-1]),
        )
        .order_by(Assignment.school_id.asc(), Organization.organization_id.asc())
        .all()
    )
    out: dict[int, list[tuple[int, str]]] = {}
    for school_id, org_id, org_name in rows:
        out.setdefault(school_id, []).append((org_id, org_name))
    return out


def _district_total(db: Session, unit_id: int, fiscal_year: int) -> Decimal:
    row = db.query(DistrictBudget).filter(
        DistrictBudget.unit_id == unit_id, DistrictBudget.fiscal_year == fiscal_year
    ).first()
    return Decimal(row.total_amount) if row else Decimal("0")


def _upsert_school_budgets(db: Session, user_id: int, fiscal_year: int, amounts: dict[int, Decimal], status: str):
    existing = {
        b.school_id: b for b in db.query(GovernmentSchoolBudget).filter(
            GovernmentSchoolBudget.fiscal_year == fiscal_year,
            GovernmentSchoolBudget.school_id.in_(list(amounts) or [-1]),
        ).all()
    }
    now = datetime.utcnow()
    for school_id, amount in amounts.items():
        row = existing.get(school_id)
        if row:
            row.allocated_amount, row.status, row.updated_by, row.updated_at = amount, status, user_id, now
        else:
            db.add(GovernmentSchoolBudget(
                school_id=school_id, fiscal_year=fiscal_year, allocated_amount=amount,
                status=status, updated_by=user_id, updated_at=now,
            ))


def _split_amount_equally(amount: Decimal, count: int) -> list[Decimal]:
    """Split a school total into equal cent-accurate shares; remainder cents go in stable order."""
    if count <= 0:
        return []
    cents = int((amount.quantize(Decimal("0.01")) * 100).to_integral_value())
    base, remainder = divmod(cents, count)
    return [Decimal(base + (1 if i < remainder else 0)) / Decimal("100") for i in range(count)]


def _sync_to_organization_budgets(db: Session, fiscal_year: int, amounts: dict[int, Decimal]):
    """Publish each school's submitted total as per-organization shares without changing the school total."""
    start, end = fiscal_period(fiscal_year)
    assignments = _active_assignments_by_school(db, list(amounts))
    for school_id, amount in amounts.items():
        orgs = assignments.get(school_id, [])
        # Mark prior organization rows for this government-funded period inactive first.
        prior_rows = db.query(SchoolBudget).filter(
            SchoolBudget.school_id == school_id,
            SchoolBudget.budget_period_start == start,
            SchoolBudget.budget_period_end == end,
            SchoolBudget.budget_type == GOVERNMENT_BUDGET_TYPE,
        ).all()
        current_org_ids = {org_id for org_id, _ in orgs}
        for prior in prior_rows:
            prior.status = "active" if prior.organization_id in current_org_ids else "inactive"
        if not orgs:
            continue

        shares = _split_amount_equally(amount, len(orgs))
        for (org_id, _), share in zip(orgs, shares):
            row = next((r for r in prior_rows if r.organization_id == org_id), None)
            if row:
                row.allocated_amount = share
                row.status = "active"
            else:
                db.add(SchoolBudget(
                    organization_id=org_id, school_id=school_id,
                    budget_period_start=start, budget_period_end=end,
                    allocated_amount=share, budget_type=GOVERNMENT_BUDGET_TYPE,
                    status="active", created_at=datetime.utcnow(),
                ))


def _prepare(db: Session, user_id: int, data: BudgetSaveRequest):
    """Shared validation for save + submit. Returns (district, fiscal_year, schools_by_id, amounts)."""
    profile = get_admin_profile_or_404(db, user_id)
    tree = UnitTree(db)
    scope = scope_of(profile, tree)
    district = _resolve_district(tree, profile, scope, data.district_id)
    fiscal_year = data.fiscal_year or current_fiscal_year()

    schools = {s.school_id: s for s in _district_schools(db, tree, district.unit_id, scope)}
    amounts: dict[int, Decimal] = {}
    for item in data.allocations:
        if item.school_id not in schools:
            raise HTTPException(status_code=400, detail=f"School {item.school_id} is not in {district.unit_name} district.")
        amounts[item.school_id] = item.amount.quantize(Decimal("0.01"))
    if not amounts:
        raise HTTPException(status_code=400, detail="No allocations provided.")
    return district, fiscal_year, schools, amounts


# ============================================================
# GET /government/budget/{user_id}/schools
# ============================================================

@router.get("/{user_id}/schools")
def get_budget_schools(
    user_id: int,
    district_id: int | None = None,
    fiscal_year: int | None = None,
    organization_id: int | None = None,
    db: Session = Depends(get_db),
):
    profile = get_admin_profile_or_404(db, user_id)
    tree = UnitTree(db)
    scope = scope_of(profile, tree)
    district = _resolve_district(tree, profile, scope, district_id)
    fiscal_year = fiscal_year or current_fiscal_year()

    schools = _district_schools(db, tree, district.unit_id, scope)
    school_ids = [s.school_id for s in schools]
    students = _student_counts(db, school_ids)
    orgs = _active_assignments_by_school(db, school_ids)
    saved = {
        b.school_id: b for b in db.query(GovernmentSchoolBudget).filter(
            GovernmentSchoolBudget.fiscal_year == fiscal_year,
            GovernmentSchoolBudget.school_id.in_(school_ids or [-1]),
        ).all()
    }

    rows = []
    for s in schools:
        school_orgs = orgs.get(s.school_id, [])
        if organization_id is not None and not any(org_id == organization_id for org_id, _ in school_orgs):
            continue
        org = school_orgs[0] if school_orgs else None
        n = students.get(s.school_id, 0)
        recommended = (RECOMMENDED_PER_STUDENT * n).quantize(Decimal("0.01"))
        row = saved.get(s.school_id)
        rows.append({
            "school_id": s.school_id,
            "udise_code": s.udise_code,
            "school_name": s.school_name,
            "block": tree.location(s.unit_id)["block"],
            "students": n,
            "recommended": float(recommended),
            "allocated": float(row.allocated_amount) if row else float(recommended),
            "saved": row is not None,
            "status": row.status if row else "unsaved",
            "organization_id": org[0] if org else None,
            "organization_name": org[1] if org else None,
            "organizations": [{"organization_id": org_id, "organization_name": org_name}
                              for org_id, org_name in school_orgs],
        })

    total = _district_total(db, district.unit_id, fiscal_year)
    saved_total = sum((Decimal(b.allocated_amount) for b in saved.values()), Decimal("0"))
    start, end = fiscal_period(fiscal_year)

    return {
        "fiscal_year": fiscal_year,
        "period_start": start,
        "period_end": end,
        "district": {
            "unit_id": district.unit_id,
            "name": district.unit_name,
            "total_budget": float(total),
            "saved_allocated": float(saved_total),
            "school_count": len(schools),
        },
        "rules": {
            "min_per_school": float(MIN_SCHOOL_BUDGET),
            "max_per_school": float(MAX_SCHOOL_BUDGET),
            "per_student": float(RECOMMENDED_PER_STUDENT),
        },
        "schools": rows,
    }


# ============================================================
# PUT /government/budget/{user_id}/district-total
# ============================================================

@router.put("/{user_id}/district-total")
def set_district_total(user_id: int, data: DistrictTotalRequest, db: Session = Depends(get_db)):
    profile = get_admin_profile_or_404(db, user_id)
    tree = UnitTree(db)
    scope = scope_of(profile, tree)
    district = _resolve_district(tree, profile, scope, data.district_id)
    fiscal_year = data.fiscal_year or current_fiscal_year()

    row = db.query(DistrictBudget).filter(
        DistrictBudget.unit_id == district.unit_id, DistrictBudget.fiscal_year == fiscal_year
    ).first()
    if row:
        row.total_amount, row.updated_by, row.updated_at = data.total_amount, user_id, datetime.utcnow()
    else:
        db.add(DistrictBudget(unit_id=district.unit_id, fiscal_year=fiscal_year,
                              total_amount=data.total_amount, updated_by=user_id))
    db.commit()
    return {"message": "District budget updated.", "district_id": district.unit_id,
            "fiscal_year": fiscal_year, "total_amount": float(data.total_amount)}


# ============================================================
# POST /government/budget/{user_id}/save     (draft - no rules enforced)
# POST /government/budget/{user_id}/submit   (enforces rules, syncs to organizations)
# ============================================================

@router.post("/{user_id}/save")
def save_budget(user_id: int, data: BudgetSaveRequest, db: Session = Depends(get_db)):
    district, fiscal_year, _, amounts = _prepare(db, user_id, data)
    _upsert_school_budgets(db, user_id, fiscal_year, amounts, status="draft")
    db.commit()
    return {"message": "Allocation saved.", "schools_saved": len(amounts), "fiscal_year": fiscal_year}


@router.post("/{user_id}/submit")
def submit_budget(user_id: int, data: BudgetSaveRequest, db: Session = Depends(get_db)):
    district, fiscal_year, schools, amounts = _prepare(db, user_id, data)

    out_of_range = [
        schools[sid].school_name for sid, amt in amounts.items()
        if amt < MIN_SCHOOL_BUDGET or amt > MAX_SCHOOL_BUDGET
    ]
    if out_of_range:
        raise HTTPException(
            status_code=400,
            detail=f"Budget per school must be between {MIN_SCHOOL_BUDGET:,.0f} and {MAX_SCHOOL_BUDGET:,.0f}. "
                   f"Fix: {', '.join(out_of_range)}",
        )

    total = _district_total(db, district.unit_id, fiscal_year)
    if total <= 0:
        raise HTTPException(status_code=400, detail="Set the district total budget before submitting.")

    # schools not in this request keep whatever is already saved
    others = db.query(GovernmentSchoolBudget).filter(
        GovernmentSchoolBudget.fiscal_year == fiscal_year,
        GovernmentSchoolBudget.school_id.in_([sid for sid in schools if sid not in amounts] or [-1]),
    ).all()
    grand_total = sum(amounts.values(), Decimal("0")) + sum((Decimal(o.allocated_amount) for o in others), Decimal("0"))
    if grand_total > total:
        raise HTTPException(
            status_code=400,
            detail=f"Allocated amount ({grand_total:,.0f}) exceeds the district budget ({total:,.0f}).",
        )

    _upsert_school_budgets(db, user_id, fiscal_year, amounts, status="submitted")
    _sync_to_organization_budgets(db, fiscal_year, amounts)
    db.commit()

    return {
        "message": "Allocation submitted successfully.",
        "schools_submitted": len(amounts),
        "allocated_total": float(grand_total),
        "remaining": float(total - grand_total),
        "fiscal_year": fiscal_year,
    }
