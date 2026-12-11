"""Keeps school-to-organization assignments honest as dates pass.

government_allocation creates an assignment as "scheduled" when its start date is in the future, and the
organization portal only lists "active" ones -- nothing ever promoted a scheduled assignment. This
promotes scheduled -> active once the start date arrives and completes active ones whose end date has
passed. Cheap and idempotent: call it before reading a list of an organization's schools.
"""
from __future__ import annotations

from datetime import date
from typing import Optional


def refresh_assignment_statuses(db, today: Optional[date] = None) -> int:
    from sqlalchemy import func
    from models import OrganizationSchoolAssignment as A

    today = today or date.today()
    changed = 0
    try:
        for row in db.query(A).filter(func.lower(A.service_status) == "scheduled",
                                      A.operation_start_date <= today).all():
            if row.operation_end_date is not None and row.operation_end_date < today:
                row.service_status = "completed"
            else:
                row.service_status = "active"
            changed += 1
        for row in db.query(A).filter(func.lower(A.service_status) == "active",
                                      A.operation_end_date.isnot(None), A.operation_end_date < today).all():
            row.service_status = "completed"
            changed += 1
        if changed:
            db.commit()
    except Exception:
        db.rollback()
        return 0
    return changed
