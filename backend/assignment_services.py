"""
What each organization serves at a school.

A school can now have several organizations at the same time, each responsible for
a different part of the meal service (e.g. one makes rotis, another supplies plates
and glasses). The government picks the services when it allocates; the school and the
organization read them back.

Stored in a NEW table (assignment_service), one row per service of an
organization_school_assignment, so no existing table changes and no migration is
needed - the table is created by Base.metadata.create_all() because main.py imports
this module first.

Assignments created before this feature have no rows here; they are treated as
"Full meal service" (FULL_MEAL), i.e. the organization that used to do everything.
"""
from datetime import date

from sqlalchemy import Column, Integer, String, ForeignKey, func

from database import Base


class AssignmentService(Base):
    __tablename__ = "assignment_service"

    service_id = Column(Integer, primary_key=True, index=True)
    assignment_id = Column(
        Integer, ForeignKey("organization_school_assignment.assignment_id", ondelete="CASCADE"),
        nullable=False, index=True,
    )
    category = Column(String(30), nullable=False)      # key from SERVICE_CATEGORIES
    details = Column(String(300), nullable=True)       # e.g. "2 rotis per child"


# key -> (label, kind). "food" categories can clash with each other; "supply" ones are
# physical items that only clash with the same category.
SERVICE_CATEGORIES = {
    "FULL_MEAL": ("Full meal (cooked food)", "food"),
    "ROTI": ("Roti / chapati / bread", "food"),
    "RICE": ("Rice", "food"),
    "DAL_SABZI": ("Dal / curry / sabzi", "food"),
    "SNACKS": ("Snacks / sweets", "food"),
    "MILK_FRUIT": ("Milk / eggs / fruit", "food"),
    "PLATES": ("Plates / thalis", "supply"),
    "GLASSES": ("Glasses / cups", "supply"),
    "WATER": ("Drinking water", "supply"),
    "TRANSPORT": ("Transport / delivery only", "supply"),
    "OTHER": ("Other", "supply"),
}
DEFAULT_CATEGORY = "FULL_MEAL"


def label_of(category: str) -> str:
    return SERVICE_CATEGORIES.get(category, (category, "supply"))[0]


def category_options() -> list[dict]:
    return [{"key": k, "label": v[0], "kind": v[1]} for k, v in SERVICE_CATEGORIES.items()]


def normalize_services(items) -> list[dict]:
    """Validate a list of {category, details}; empty -> the default full-meal service.
    Raises ValueError with a user-facing message."""
    out, seen = [], set()
    for item in items or []:
        category = (item.get("category") if isinstance(item, dict) else getattr(item, "category", "")) or ""
        details = (item.get("details") if isinstance(item, dict) else getattr(item, "details", "")) or ""
        category = category.strip().upper()
        if category not in SERVICE_CATEGORIES:
            raise ValueError(f"Unknown service: {category or '(blank)'}.")
        if category in seen:
            continue
        seen.add(category)
        out.append({"category": category, "details": details.strip()[:300] or None})
    return out or [{"category": DEFAULT_CATEGORY, "details": None}]


def categories_clash(a: set, b: set) -> set:
    """Categories that two sets of services both claim. A full-meal service claims every
    food category (it already includes roti, rice, dal ...), but not plates / glasses."""
    def expand(s: set) -> set:
        if DEFAULT_CATEGORY in s:
            return s | {k for k, v in SERVICE_CATEGORIES.items() if v[1] == "food"}
        return s
    return expand(a) & expand(b)


def services_by_assignment(db, assignment_ids: list[int]) -> dict[int, list[dict]]:
    """{assignment_id: [{category, label, details}]}; assignments with no rows are full-meal."""
    out: dict[int, list[dict]] = {i: [] for i in assignment_ids}
    if assignment_ids:
        for row in db.query(AssignmentService).filter(
            AssignmentService.assignment_id.in_(assignment_ids)
        ).order_by(AssignmentService.service_id.asc()).all():
            out[row.assignment_id].append(
                {"category": row.category, "label": label_of(row.category), "details": row.details or ""}
            )
    for i, rows in out.items():
        if not rows:
            out[i] = [{"category": DEFAULT_CATEGORY, "label": label_of(DEFAULT_CATEGORY), "details": ""}]
    return out


def set_services(db, assignment_id: int, services: list[dict]) -> None:
    """Replace the services of one assignment (caller commits)."""
    db.query(AssignmentService).filter(AssignmentService.assignment_id == assignment_id).delete()
    for s in services:
        db.add(AssignmentService(assignment_id=assignment_id, category=s["category"], details=s["details"]))


def find_clashes(db, school_ids, start, end, categories: set, exclude_organization_id=None,
                 exclude_assignment_id=None):
    """Existing active/scheduled assignments at these schools that overlap [start, end] AND
    claim one of `categories`. Returns [(assignment, clashing_category_keys)]."""
    from models import OrganizationSchoolAssignment as A

    q = db.query(A).filter(
        A.school_id.in_(list(school_ids) or [-1]),
        func.lower(A.service_status).in_(["active", "scheduled"]),
        (A.operation_end_date.is_(None) | (A.operation_end_date >= start)),
    )
    if end is not None:
        q = q.filter(A.operation_start_date <= end)
    if exclude_organization_id is not None:
        q = q.filter(A.organization_id != exclude_organization_id)
    if exclude_assignment_id is not None:
        q = q.filter(A.assignment_id != exclude_assignment_id)
    rows = q.all()
    existing = services_by_assignment(db, [a.assignment_id for a in rows])
    out = []
    for a in rows:
        clash = categories_clash(categories, {s["category"] for s in existing[a.assignment_id]})
        if clash:
            out.append((a, clash))
    return out
