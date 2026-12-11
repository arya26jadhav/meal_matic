"""
Loading the data the models learn from.

Reads the tables the portal already fills in:

    enrollment  - how many students each class has
    calendar    - working days / holidays
    attendance  - students present per class per day
    wastage     - meals prepared / served and leftover food per day
    meal_plan   - the expected students the organization planned for

and turns them into one SchoolData object per school.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
from typing import Dict, Iterable, List, Optional, Tuple

from sqlalchemy import func
from sqlalchemy.orm import Session

from ml.features import (
    SchoolCalendar, academic_year_start, normalize_grade, parse_year_start,
)
from models import (
    Attendance, Calendar, Enrollment, Implementation, MealPlan, MealPlanItem,
    School, Wastage,
)

# Attendance rates outside this range are treated as data-entry mistakes.
MIN_VALID_RATE = 0.05
MAX_VALID_RATE = 1.10

_CANCELLED_PLAN = {"cancelled", "canceled", "rejected"}


@dataclass
class SchoolData:
    school_id: int
    name: Optional[str] = None
    # academic-year start -> {normalized grade: students enrolled}
    enrollment: Dict[int, Dict[str, int]] = field(default_factory=dict)
    calendar_rows: Dict[date, str] = field(default_factory=dict)
    # date -> {class grade: students present}
    attendance: Dict[date, Dict[str, int]] = field(default_factory=dict)
    # date -> (prepared meals, served meals, leftover kg or None)
    wastage: Dict[date, Tuple[float, float, Optional[float]]] = field(default_factory=dict)
    # date -> students expected in the organization's meal plan
    planned: Dict[date, int] = field(default_factory=dict)

    # ------------------------------------------------------------------
    @property
    def calendar(self) -> SchoolCalendar:
        return SchoolCalendar(self.calendar_rows, self.attendance.keys())

    def enrollment_for(self, on: date) -> Dict[str, int]:
        """Class-wise enrollment for the academic year that contains `on`."""
        if not self.enrollment:
            return {}
        want = academic_year_start(on)
        if want in self.enrollment:
            return self.enrollment[want]
        earlier = [y for y in self.enrollment if y <= want]
        if earlier:
            return self.enrollment[max(earlier)]
        return self.enrollment[min(self.enrollment)]

    def enrolled_total(self, on: date) -> int:
        return int(sum(self.enrollment_for(on).values()))

    # ------------------------------------------------------------------
    def daily_rates(self, before: Optional[date] = None) -> List[Tuple[date, float]]:
        """
        [(date, attendance rate)] in date order, where rate = present / enrolled
        for the classes that reported that day. Days that cannot be matched to
        enrollment, or look like typing mistakes, are skipped.
        """
        out: List[Tuple[date, float]] = []
        for d in sorted(self.attendance):
            if before is not None and d >= before:
                break
            rate = self._rate_on(d)
            if rate is not None:
                out.append((d, rate))
        return out

    def _rate_on(self, d: date) -> Optional[float]:
        enr = self.enrollment_for(d)
        if not enr:
            return None
        classes = self.attendance[d]

        present = enrolled = 0
        all_matched = True
        for grade, count in classes.items():
            key = normalize_grade(grade)
            if key in enr:
                present += count
                enrolled += enr[key]
            else:
                all_matched = False

        if not (all_matched and enrolled > 0):
            # Class names do not line up with enrollment: only trust the day if
            # every class of the school reported, then compare with the school total.
            total = sum(enr.values())
            if total > 0 and len(classes) >= len(enr):
                present, enrolled = sum(classes.values()), total
            else:
                return None

        rate = present / enrolled
        if rate < MIN_VALID_RATE or rate > MAX_VALID_RATE:
            return None
        return min(rate, 1.0)

    def waste_records(self, before: Optional[date] = None) -> List[dict]:
        """
        One dict per day with a usable wastage record:
        date, prepared, served, waste_rate, att_rate, present_est, prep_ratio, leftover_kg.
        """
        rates = dict(self.daily_rates())
        out = []
        for d in sorted(self.wastage):
            if before is not None and d >= before:
                break
            prepared, served, leftover = self.wastage[d]
            if prepared is None or prepared <= 0 or served is None or served < 0:
                continue
            wasted = max(prepared - served, 0.0)
            att = rates.get(d)
            present_est = att * self.enrolled_total(d) if att is not None else None
            out.append({
                "date": d,
                "prepared": prepared,
                "served": min(served, prepared),
                "wasted": wasted,
                "waste_rate": min(max(wasted / prepared, 0.0), 1.0),
                "att_rate": att,
                "present_est": present_est,
                "prep_ratio": (prepared / present_est) if present_est and present_est > 0 else None,
                "leftover_kg": leftover,
            })
        return out


# ---------------------------------------------------------------------------
# Database loading
# ---------------------------------------------------------------------------

def _f(x) -> Optional[float]:
    return float(x) if x is not None else None


def load_school_data(db: Session, school_ids: Optional[Iterable[int]] = None) -> Dict[int, SchoolData]:
    """Load everything the models need for the given schools (all schools when None)."""
    ids = None if school_ids is None else sorted(set(school_ids))
    if ids is not None and not ids:
        return {}

    def scoped(query, column):
        return query if ids is None else query.filter(column.in_(ids))

    schools: Dict[int, SchoolData] = {}
    for sid, name in scoped(db.query(School.school_id, School.school_name), School.school_id).all():
        schools[sid] = SchoolData(school_id=sid, name=name)

    for sid, year, grade, boys, girls in scoped(
        db.query(Enrollment.school_id, Enrollment.academic_year, Enrollment.class_grade,
                 Enrollment.boys_count, Enrollment.girls_count),
        Enrollment.school_id,
    ).all():
        if sid not in schools:
            continue
        y = parse_year_start(year) or 0
        total = int(boys or 0) + int(girls or 0)
        schools[sid].enrollment.setdefault(y, {})[normalize_grade(grade)] = total

    for sid, d, kind in scoped(
        db.query(Calendar.school_id, Calendar.date, Calendar.day_type), Calendar.school_id,
    ).all():
        if sid in schools:
            schools[sid].calendar_rows[d] = kind

    for sid, d, grade, present in scoped(
        db.query(Attendance.school_id, Attendance.date, Attendance.class_grade, Attendance.present_count),
        Attendance.school_id,
    ).all():
        if sid in schools and present is not None:
            schools[sid].attendance.setdefault(d, {})[str(grade)] = int(present)

    waste_q = db.query(
        Implementation.school_id, Wastage.date, Wastage.prepared_quantity,
        Wastage.served_quantity, Wastage.leftover_quantity,
    ).join(Implementation, Implementation.implementation_id == Wastage.implementation_id)
    for sid, d, prepared, served, leftover in scoped(waste_q, Implementation.school_id).all():
        if sid not in schools or prepared is None or served is None:
            continue
        p, s, l = float(prepared), float(served), _f(leftover)
        old = schools[sid].wastage.get(d)
        if old:  # several implementations for one school on the same day: add them up
            l = (old[2] or 0.0) + (l or 0.0) if (old[2] is not None or l is not None) else None
            p, s = p + old[0], s + old[1]
        schools[sid].wastage[d] = (p, s, l)

    plan_q = db.query(
        MealPlan.school_id, MealPlanItem.date, MealPlanItem.expected_students, MealPlan.status,
    ).join(MealPlan, MealPlan.meal_plan_id == MealPlanItem.meal_plan_id)
    for sid, d, expected, status in scoped(plan_q, MealPlan.school_id).all():
        if sid not in schools or d is None or expected is None:
            continue
        if str(status or "").lower() in _CANCELLED_PLAN:
            continue
        # A day can have several items (e.g. two courses) for the same students.
        schools[sid].planned[d] = max(schools[sid].planned.get(d, 0), int(expected))

    return schools


def data_signature(db: Session) -> Dict[str, int]:
    """Cheap row counts, used to decide whether new data justifies retraining."""
    return {
        "attendance_rows": int(db.query(func.count(Attendance.attendance_id)).scalar() or 0),
        "wastage_rows": int(db.query(func.count(Wastage.wastage_id)).scalar() or 0),
    }
