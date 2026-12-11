"""Shared helpers for the government_* routers."""
import os
from collections import defaultdict
from datetime import date
from decimal import Decimal

from fastapi import HTTPException
from sqlalchemy.orm import Session

from database import SessionLocal
from models import User, GovernmentAdminProfile, School, AdministrativeUnit

# ---- Business rules (override with env vars if the policy changes) ----
RECOMMENDED_PER_STUDENT = Decimal(os.getenv("GOV_BUDGET_PER_STUDENT", "2000"))
MIN_SCHOOL_BUDGET = Decimal(os.getenv("GOV_MIN_SCHOOL_BUDGET", "300000"))
MAX_SCHOOL_BUDGET = Decimal(os.getenv("GOV_MAX_SCHOOL_BUDGET", "1000000"))
# Used for an organization that has no kitchen capacity recorded yet.
DEFAULT_ORG_SCHOOL_CAPACITY = int(os.getenv("GOV_DEFAULT_ORG_CAPACITY", "20"))

INACTIVE_ORG_STATUSES = {"INACTIVE", "REJECTED", "SUSPENDED"}


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def get_admin_profile_or_404(db: Session, user_id: int) -> GovernmentAdminProfile:
    """Same checks as government.py: user exists, role is GOVERNMENT, profile exists."""
    user = db.query(User).filter(User.user_id == user_id).first()
    if not user:
        raise HTTPException(status_code=404, detail="User not found")
    if user.role != "GOVERNMENT":
        raise HTTPException(status_code=403, detail="User is not a GOVERNMENT role")

    profile = db.query(GovernmentAdminProfile).filter(
        GovernmentAdminProfile.user_id == user_id
    ).first()
    if not profile:
        raise HTTPException(
            status_code=400,
            detail="No government admin profile has been set up for this user yet. Contact the superadmin."
        )
    return profile


# ---- Fiscal year (India: April - March) ----

def current_fiscal_year(today: date | None = None) -> int:
    today = today or date.today()
    return today.year if today.month >= 4 else today.year - 1


def fiscal_period(fiscal_year: int) -> tuple[date, date]:
    return date(fiscal_year, 4, 1), date(fiscal_year + 1, 3, 31)


# ---- State -> District -> Block hierarchy ----

class UnitTree:
    """In-memory view of administrative_unit (small table) for scope + name lookups."""

    def __init__(self, db: Session):
        self.units = {u.unit_id: u for u in db.query(AdministrativeUnit).all()}
        self.children = defaultdict(list)
        for u in self.units.values():
            if u.parent_unit_id is not None:
                self.children[u.parent_unit_id].append(u.unit_id)

    def descendants(self, root_id: int) -> set[int]:
        """root_id plus every unit below it."""
        seen, stack = set(), [root_id]
        while stack:
            uid = stack.pop()
            if uid in seen:
                continue
            seen.add(uid)
            stack.extend(self.children.get(uid, []))
        return seen

    def chain(self, unit_id: int | None) -> list:
        """The unit and its ancestors, nearest first (cycle-safe)."""
        out, seen = [], set()
        while unit_id is not None and unit_id in self.units and unit_id not in seen:
            seen.add(unit_id)
            unit = self.units[unit_id]
            out.append(unit)
            unit_id = unit.parent_unit_id
        return out

    def location(self, unit_id: int | None) -> dict:
        loc = {"state": None, "state_id": None, "district": None, "district_id": None,
               "block": None, "block_id": None}
        for unit in self.chain(unit_id):
            kind = (unit.unit_type or "").upper()
            if kind in ("STATE", "DISTRICT", "BLOCK"):
                key = kind.lower()
                loc[key] = unit.unit_name
                loc[f"{key}_id"] = unit.unit_id
        return loc

    def districts(self, scope: set[int] | None) -> list:
        rows = [u for u in self.units.values() if (u.unit_type or "").upper() == "DISTRICT"
                and (scope is None or u.unit_id in scope)]
        return sorted(rows, key=lambda u: (u.unit_name or "").lower())


def scope_of(profile: GovernmentAdminProfile, tree: UnitTree) -> set[int] | None:
    """Unit ids this admin may see. None = no restriction (admin has no unit set)."""
    if profile.unit_id is None:
        return None
    return tree.descendants(profile.unit_id)


def scoped_school_query(db: Session, scope: set[int] | None):
    query = db.query(School)
    if scope is not None:
        query = query.filter(School.unit_id.in_(scope))
    return query
