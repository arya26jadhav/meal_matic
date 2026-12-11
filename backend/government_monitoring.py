"""
Read-only data for the Government portal's School Monitoring and
Organization Monitoring pages (list + detail).

Everything is derived from existing tables - nothing new is stored:
  school detail    -> school, enrollment, attendance, meal_plan_item, verification,
                      meal_nutrition_target, delivery
  organization     -> school, enrollment, attendance, supply_delivery (via implementation),
                      organization_school_performance, feedback
  organizations    -> organization, organization_school_assignment + the same school data

Scope: only schools inside the logged-in admin's jurisdiction (their unit and every
administrative_unit below it). School-detail nutrition metrics with no source data are
returned as unavailable rather than replaced with stored yearly or default scores.
"""
import json
import math
import re
from collections import defaultdict
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import func, or_
from sqlalchemy.orm import Session

from database import SessionLocal
from models import (
    User, GovernmentAdminProfile, School, Organization, OrganizationSchoolAssignment,
    OrganizationSchoolPerformance, Enrollment, Attendance, Implementation, SupplyDelivery,
    Feedback, MealPlan, MealPlanItem, MealNutritionTarget, Verification, Delivery, AdministrativeUnit,
)

from organization_document_catalog import OrganizationDocument, document_out, completeness
from assignment_services import services_by_assignment
from organization_food_source_catalog import load_sources as load_food_sources, summarize as summarize_food_sources
from washroom_core import SchoolWashroomPhoto, photo_out as washroom_photo_out, summarize as washroom_summarize

router = APIRouter(prefix="/government", tags=["Government monitoring"])


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


# ------------------------------------------------------------------ helpers

# One set of targets for every screen. Change here only.
ATTENDANCE_TARGET = 85   # % of enrolled students present (30-day average)
NUTRITION_TARGET = 80    # nutrition score %, same as the alerts and the school detail checks
QUALITY_TARGET = 80      # % of expected past meal days with a passing photo verification


def _fmt(d):
    return d.strftime("%b %d, %Y") if d else ""


def _pct(x):
    return int(round(max(0, min(100, x or 0))))


def _normalize_address(address):
    parts = [part.strip() for part in (address or "").split(",") if part.strip()]
    normalized = []
    for part in parts:
        if not normalized or normalized[-1].casefold() != part.casefold():
            normalized.append(part)
    return ", ".join(normalized)


def _avg(values):
    values = [float(v) for v in values if v is not None]
    return sum(values) / len(values) if values else 0


def _scope(db: Session, user_id: int):
    user = db.query(User).filter(User.user_id == user_id).first()
    if not user:
        raise HTTPException(status_code=404, detail="User not found")
    if user.role != "GOVERNMENT":
        raise HTTPException(status_code=403, detail="User is not a GOVERNMENT role")
    profile = db.query(GovernmentAdminProfile).filter(
        GovernmentAdminProfile.user_id == user_id
    ).first()
    if not profile:
        raise HTTPException(status_code=400, detail="Please complete your government profile first.")

    units = {u.unit_id: u for u in db.query(AdministrativeUnit).all()}
    children = defaultdict(list)
    for u in units.values():
        children[u.parent_unit_id].append(u.unit_id)

    scope_ids, stack = set(), ([profile.unit_id] if profile.unit_id else [])
    while stack:
        x = stack.pop()
        if x in scope_ids:
            continue
        scope_ids.add(x)
        stack.extend(children.get(x, []))
    return units, scope_ids


def _ancestor(units, unit_id, kind):
    for _ in range(10):
        u = units.get(unit_id)
        if not u:
            return None
        if (u.unit_type or "").upper() == kind:
            return u
        unit_id = u.parent_unit_id
    return None


def _place(units, school):
    district = _ancestor(units, school.unit_id, "DISTRICT")
    state = _ancestor(units, school.unit_id, "STATE")
    parts = [p.unit_name for p in (district, state) if p]
    return ", ".join(parts) or (school.location or "")


def _delivery_status(d):
    s = (d.delivery_status or "").lower()
    if s in ("received", "delivered", "completed") or d.received_date:
        return "Delivered"
    if s in ("delayed", "late") or (d.delay_days or 0) > 0:
        return "Delayed"
    return "Pending"


def _delivery_compliance(d):
    if _delivery_status(d) != "Delivered":
        return None
    return _pct(100 - min(40, 5 * (d.delay_days or 0)) - min(30, d.shortage_quantity or 0))


def _delivery_date(d):
    """Date used for sorting/display: received, else dispatched, else planned."""
    return d.received_date or d.dispatch_date or d.planned_date


def _actual_delivery_date(d):
    """Only dates that have actually happened. A planned date is not an update."""
    return d.received_date or d.dispatch_date


def _delta(cur, prev):
    """Change in percentage points; None when there is nothing to compare against."""
    if cur is None or prev is None:
        return None
    return int(round(cur - prev))


def _pct_change(cur, prev):
    if not prev:
        return None
    return int(round((cur - prev) / prev * 100))


class Data:
    """Per-school figures for a set of school ids, loaded with a handful of queries."""

    def __init__(self, db: Session, schools, *, completed_performance_only=False):
        self.schools = {s.school_id: s for s in schools}
        ids = list(self.schools)
        self.students = defaultdict(int)
        self.student_school_ids = set()
        self.daily = defaultdict(dict)       # school -> {date: present}
        self.perf = {}                       # school -> latest performance row
        self.sat = {}                        # school -> satisfaction %
        self.deliveries = defaultdict(list)  # school -> [SupplyDelivery]
        self.perf_rows = defaultdict(list)
        if not ids:
            return

        years = {}
        enrol = db.query(Enrollment).filter(Enrollment.school_id.in_(ids)).all()
        for e in enrol:
            years[e.school_id] = max(years.get(e.school_id, ""), e.academic_year or "")
        for e in enrol:
            if (e.academic_year or "") == years[e.school_id]:
                self.student_school_ids.add(e.school_id)
                self.students[e.school_id] += (e.boys_count or 0) + (e.girls_count or 0)

        for sid, dt, total in db.query(
            Attendance.school_id, Attendance.date, func.sum(Attendance.present_count)
        ).filter(Attendance.school_id.in_(ids)).group_by(Attendance.school_id, Attendance.date).all():
            self.daily[sid][dt] = int(total or 0)

        performance_query = db.query(OrganizationSchoolPerformance).filter(
            OrganizationSchoolPerformance.school_id.in_(ids)
        )
        if completed_performance_only:
            performance_query = performance_query.filter(
                OrganizationSchoolPerformance.period_end <= date.today()
            )
        for p in performance_query.order_by(OrganizationSchoolPerformance.period_end).all():
            self.perf[p.school_id] = p
            self.perf_rows[p.school_id].append(p)

        for sid, d in db.query(Implementation.school_id, SupplyDelivery).join(
            SupplyDelivery, SupplyDelivery.implementation_id == Implementation.implementation_id
        ).filter(Implementation.school_id.in_(ids)).all():
            self.deliveries[sid].append(d)

        ratings = defaultdict(list)
        for fb, sid in db.query(Feedback, MealPlan.school_id).join(
            MealPlanItem, Feedback.meal_plan_item_id == MealPlanItem.meal_plan_item_id
        ).join(MealPlan, MealPlanItem.meal_plan_id == MealPlan.meal_plan_id
               ).filter(MealPlan.school_id.in_(ids)).all():
            vals = [float(v) for v in (fb.taste_rating, fb.quality_rating, fb.quantity_rating) if v is not None]
            if vals:
                ratings[sid].append(sum(vals) / len(vals) * 20)  # 0-5 stars -> %
        self.sat = {sid: _avg(v) for sid, v in ratings.items()}

    # attendance over the 30 days up to the school's latest recorded day
    def attendance(self, sid, days=30):
        daily = self.daily.get(sid) or {}
        if not daily:
            return 0, 0
        last = max(daily)
        window = [v for dt, v in daily.items() if dt > last - timedelta(days=days)]
        students = self.students.get(sid) or 0
        rate = (sum(window) / len(window)) / students * 100 if students and window else 0
        return _pct(rate), sum(window)

    def period_stats(self, sids, days=30):
        """((attendance %, meals served) for the last `days`, same for the `days` before).
        Windows end on the latest attendance day recorded for these schools; a window with
        no data gives (None, 0)."""
        latest = [max(self.daily[s]) for s in sids if self.daily.get(s)]
        if not latest:
            return (None, 0), (None, 0)
        ref = max(latest)

        def window(lo, hi):
            rates, meals = [], 0
            for sid in sids:
                vals = [v for dt, v in self.daily.get(sid, {}).items() if lo < dt <= hi]
                if not vals:
                    continue
                meals += sum(vals)
                students = self.students.get(sid) or 0
                if students:
                    rates.append(sum(vals) / len(vals) / students * 100)
            return (_avg(rates) if rates else None), meals

        step = timedelta(days=days)
        return window(ref - step, ref), window(ref - 2 * step, ref - step)

    def nutrition_trend(self, sids):
        """Latest nutrition score vs the one before it, averaged over schools that have both."""
        now, before = [], []
        for sid in sids:
            rows = [p for p in self.perf_rows.get(sid, []) if p.nutrition_score is not None]
            if len(rows) >= 2:
                now.append(float(rows[-1].nutrition_score))
                before.append(float(rows[-2].nutrition_score))
        return _delta(_avg(now), _avg(before)) if now else None

    def trends(self, sids):
        (att, meals), (att_prev, meals_prev) = self.period_stats(sids)
        return {
            "attendance": _delta(att, att_prev),
            "meals": _pct_change(meals, meals_prev) if att_prev is not None else None,
            "nutrition": self.nutrition_trend(sids),
        }

    def nutrition(self, sid):
        p = self.perf.get(sid)
        return _pct(p.nutrition_score) if p and p.nutrition_score is not None else 0

    def quality(self, sid):
        p = self.perf.get(sid)
        return _pct(p.quality_score) if p and p.quality_score is not None else 0

    def last_update(self, sid):
        """Most recent recorded activity on or before today: attendance, a performance period
        that has already ended, or a delivery that has actually happened. Future dates
        (planned deliveries, fiscal-year period ends) are never reported as updates."""
        today = date.today()
        dates = list(self.daily.get(sid, {}))
        dates += [p.period_end for p in self.perf_rows.get(sid, []) if p.period_end]
        dates += [_actual_delivery_date(d) for d in self.deliveries.get(sid, [])]
        dates = [d for d in dates if d and d <= today]
        return max(dates) if dates else None

    def meals_status(self, sid):
        rows = sorted(self.deliveries.get(sid, []), key=lambda d: _delivery_date(d) or date.min)
        return _delivery_status(rows[-1]) if rows else "Pending"


def _enrollment_stage(enrollment):
    grade = (enrollment.class_grade or "").strip().lower()
    age_group = (enrollment.age_group or "").strip().lower()
    if any(token in grade for token in ("bal", "pre-primary", "pre primary", "kindergarten", "lkg", "ukg")):
        return "bal_vatika_primary"

    grade_numbers = re.findall(r"\d+", grade)
    if grade_numbers:
        level = int(grade_numbers[0])
        if level <= 0:
            return "bal_vatika_primary"
        if level <= 5:
            return "primary"
        if level <= 8:
            return "upper_primary"
        return None

    ages = [int(value) for value in re.findall(r"\d+", age_group)]
    if ages:
        if max(ages) <= 6:
            return "bal_vatika_primary"
        if max(ages) <= 10:
            return "primary"
        if max(ages) <= 14:
            return "upper_primary"
    return None


def _numeric_value(value):
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return number if math.isfinite(number) and number >= 0 else None


def _verification_passed(verification):
    score = _numeric_value(verification.ai_score)
    return (
        bool(verification.photo)
        and (verification.received_status or "").strip().lower() in ("yes", "received", "true")
        and (verification.served_status or "").strip().lower() in ("yes", "served", "true")
        and score is not None
        and score >= QUALITY_TARGET
        and (verification.ai_status or "").strip().lower() == "good"
    )


class SchoolMealMetrics:
    """Rolling nutrition and photo-verification metrics for school detail pages."""

    def __init__(self, db: Session, schools, days=30, today=None):
        if days not in (7, 30, 90):
            raise ValueError("days must be 7, 30, or 90")
        self.today = today or datetime.now(ZoneInfo("Asia/Kolkata")).date()
        self.days = days
        self.start = self.today - timedelta(days=days - 1)
        self.school_ids = [school.school_id for school in schools]
        self.items = defaultdict(list)
        self.verifications = defaultdict(list)
        self.current_deliveries = defaultdict(list)
        self.stage_counts = defaultdict(lambda: defaultdict(int))
        self.unmapped_enrollment = set()

        if not self.school_ids:
            self.target_rows = []
            return

        item_rows = db.query(MealPlan.school_id, MealPlanItem).join(
            MealPlanItem, MealPlanItem.meal_plan_id == MealPlan.meal_plan_id
        ).filter(
            MealPlan.school_id.in_(self.school_ids),
            MealPlanItem.date >= self.start,
            MealPlanItem.date <= self.today,
            or_(MealPlan.status.is_(None), func.lower(MealPlan.status).notin_(("cancelled", "canceled", "deleted"))),
        ).all()
        item_school_date = {}
        for sid, item in item_rows:
            self.items[sid].append(item)
            item_school_date[item.meal_plan_item_id] = (sid, item.date)

        if item_school_date:
            for verification in db.query(Verification).filter(
                Verification.meal_plan_item_id.in_(item_school_date)
            ).all():
                sid, meal_date = item_school_date[verification.meal_plan_item_id]
                self.verifications[sid].append((verification, meal_date))

        legacy_rows = db.query(Implementation.school_id, Delivery, Verification).join(
            Delivery, Delivery.implementation_id == Implementation.implementation_id
        ).join(
            Verification, Verification.delivery_id == Delivery.delivery_id
        ).filter(
            Implementation.school_id.in_(self.school_ids),
            Verification.meal_plan_item_id.is_(None),
            or_(
                Delivery.planned_date.between(self.start, self.today),
                Delivery.dispatch_date.between(self.start, self.today),
                Delivery.received_date.between(self.start, self.today),
                Verification.date.between(self.start, self.today),
            ),
        ).all()
        for sid, delivery, verification in legacy_rows:
            meal_date = delivery.planned_date or delivery.received_date or verification.date
            if meal_date and self.start <= meal_date <= self.today:
                self.verifications[sid].append((verification, meal_date))

        for sid, delivery in db.query(Implementation.school_id, Delivery).join(
            Delivery, Delivery.implementation_id == Implementation.implementation_id
        ).filter(Implementation.school_id.in_(self.school_ids)).all():
            self.current_deliveries[sid].append(delivery)

        enrollments = db.query(Enrollment).filter(
            Enrollment.school_id.in_(self.school_ids)
        ).all()
        latest_year = {}
        for enrollment in enrollments:
            latest_year[enrollment.school_id] = max(
                latest_year.get(enrollment.school_id, ""),
                enrollment.academic_year or "",
            )
        for enrollment in enrollments:
            if (enrollment.academic_year or "") != latest_year[enrollment.school_id]:
                continue
            count = (enrollment.boys_count or 0) + (enrollment.girls_count or 0)
            if count <= 0:
                continue
            stage = _enrollment_stage(enrollment)
            if stage:
                self.stage_counts[enrollment.school_id][stage] += count
            else:
                self.unmapped_enrollment.add(enrollment.school_id)

        self.target_rows = db.query(MealNutritionTarget).filter(
            func.lower(MealNutritionTarget.scheme_name) == "pm poshan",
            or_(
                MealNutritionTarget.status.is_(None),
                func.lower(MealNutritionTarget.status) != "superseded",
            ),
        ).all()

    def _targets_for(self, school_id, meal_date):
        counts = self.stage_counts.get(school_id)
        if not counts or school_id in self.unmapped_enrollment:
            return None
        totals = {"calories": 0.0, "protein": 0.0}
        total_students = sum(counts.values())
        if total_students <= 0:
            return None

        for stage, students in counts.items():
            stages = (stage, "bal_vatika") if stage == "bal_vatika_primary" else (stage,)
            candidates = [
                row for row in self.target_rows
                if row.school_stage in stages
                and (row.effective_from is None or row.effective_from <= meal_date)
                and (row.effective_to is None or row.effective_to >= meal_date)
            ]
            if not candidates:
                return None
            exact = [row for row in candidates if row.school_stage == stage]
            row = max(
                exact or candidates,
                key=lambda target: target.effective_from or date.min,
            )
            calories = _numeric_value(row.calories_kcal)
            protein = _numeric_value(row.protein_g)
            if not calories or not protein:
                return None
            totals["calories"] += calories * students / total_students
            totals["protein"] += protein * students / total_students
        return totals

    def _nutrition_score(self, verification, meal_date, school_id):
        if (
            not verification.photo
            or (verification.received_status or "").strip().lower() not in ("yes", "received", "true")
            or (verification.served_status or "").strip().lower() not in ("yes", "served", "true")
        ):
            return None
        try:
            result = json.loads(verification.ai_result or "{}")
        except (TypeError, ValueError):
            return None
        estimate = result.get("nutrition_estimate") if isinstance(result, dict) else None
        targets = self._targets_for(school_id, meal_date)
        if not isinstance(estimate, dict) or not targets:
            return None
        calories = _numeric_value(estimate.get("calories"))
        protein = _numeric_value(estimate.get("protein"))
        if calories is None or protein is None:
            return None
        # A meal's nutrition score is the mean of its calorie and protein target
        # percentages, each capped at 100%; the school score averages verified meals.
        return (
            min(100, calories / targets["calories"] * 100)
            + min(100, protein / targets["protein"] * 100)
        ) / 2

    def summary(self, school_id, attendance=None):
        scheduled = {
            item.date for item in self.items.get(school_id, [])
            if item.date is not None
        }
        expected_dates = {meal_date for meal_date in scheduled if meal_date < self.today}
        today_scheduled = self.today in scheduled

        photo_verifications = [
            (verification, meal_date)
            for verification, meal_date in self.verifications.get(school_id, [])
            if verification.photo and meal_date and self.start <= meal_date <= self.today
        ]
        passing_dates = {
            meal_date for verification, meal_date in photo_verifications
            if meal_date in expected_dates and _verification_passed(verification)
        }
        verified_dates = {
            meal_date for _, meal_date in photo_verifications
            if meal_date in expected_dates
        }
        today_verified = any(
            meal_date == self.today for _, meal_date in photo_verifications
        )
        nutrition_records = []
        for verification, meal_date in photo_verifications:
            score = self._nutrition_score(verification, meal_date, school_id)
            if score is not None:
                nutrition_records.append((meal_date, score))

        nutrition = _pct(_avg([score for _, score in nutrition_records])) if nutrition_records else None
        quality = _pct(len(passing_dates) / len(expected_dates) * 100) if expected_dates else None
        if not photo_verifications:
            quality_status = "No verification data"
        elif expected_dates:
            quality_status = "Compliant" if quality >= QUALITY_TARGET else "Needs Attention"
        elif today_scheduled and not today_verified:
            quality_status = "Pending verification"
        else:
            quality_status = "Not enough data"

        if nutrition is None:
            nutrition_status = "Not enough data"
        else:
            nutrition_status = "Compliant" if nutrition >= NUTRITION_TARGET else "Needs Attention"

        # Overall uses the mean of attendance, nutrition, and photo-based quality.
        # It is unavailable unless all three underlying values are measurable.
        overall = (
            _pct((attendance + nutrition + quality) / 3)
            if attendance is not None and nutrition is not None and quality is not None
            else None
        )

        latest_photo_date = max(
            (verification.date or meal_date for verification, meal_date in photo_verifications),
            default=None,
        )
        first_week = self.start - timedelta(days=self.start.weekday())
        weekly = []
        week_start = first_week
        while week_start <= self.today:
            week_end = week_start + timedelta(days=6)
            scoped_start = max(self.start, week_start)
            scoped_end = min(self.today, week_end)
            week_expected = {
                day for day in expected_dates if scoped_start <= day <= scoped_end
            }
            week_passing = len(week_expected.intersection(passing_dates))
            week_nutrition = [
                score for meal_date, score in nutrition_records
                if scoped_start <= meal_date <= scoped_end
            ]
            weekly.append({
                "period": f"{_fmt(scoped_start)} - {_fmt(scoped_end)}",
                "startDate": scoped_start.isoformat(),
                "endDate": scoped_end.isoformat(),
                "nutrition": _pct(_avg(week_nutrition)) if week_nutrition else None,
                "quality": _pct(week_passing / len(week_expected) * 100) if week_expected else None,
                "expectedDays": len(week_expected),
            })
            week_start += timedelta(days=7)

        return {
            "periodStart": self.start.isoformat(),
            "periodEnd": self.today.isoformat(),
            "days": self.days,
            "nutrition": nutrition,
            "nutritionStatus": nutrition_status,
            "quality": quality,
            "qualityStatus": quality_status,
            "overall": overall,
            "lastUpdated": latest_photo_date.isoformat() if latest_photo_date else None,
            "expectedDays": len(expected_dates),
            "verifiedDays": len(verified_dates),
            "passingDays": len(passing_dates),
            "pendingDays": int(today_scheduled and not today_verified),
            "weekly": weekly,
        }

    def meals_status(self, school_id):
        rows = sorted(
            self.current_deliveries.get(school_id, []),
            key=lambda delivery: _delivery_date(delivery) or date.min,
        )
        return _delivery_status(rows[-1]) if rows else "No Data"


def _attendance_for_period(data, school_id, today, days=30):
    start = today - timedelta(days=days - 1)
    daily = data.daily.get(school_id) or {}
    values = [value for day, value in daily.items() if start <= day <= today]
    students = data.students.get(school_id) or 0
    if not values or not students:
        return None, sum(values)
    return _pct(sum(values) / len(values) / students * 100), sum(values)


def _school_row(units, data: Data, s, meal_metrics=None):
    reference_day = meal_metrics.today if meal_metrics else datetime.now(ZoneInfo("Asia/Kolkata")).date()
    attendance, _ = _attendance_for_period(data, s.school_id, reference_day)
    nutrition_summary = meal_metrics.summary(s.school_id, attendance) if meal_metrics else None
    nutrition = nutrition_summary["nutrition"] if nutrition_summary else data.nutrition(s.school_id)
    quality = nutrition_summary["quality"] if nutrition_summary else data.quality(s.school_id)
    meals = meal_metrics.meals_status(s.school_id) if meal_metrics else data.meals_status(s.school_id)
    last = data.last_update(s.school_id)
    # Missing data is "No Data", never a pass. The status is calculated from the
    # thresholds below; there is no inspection record in the database.
    if attendance is None or nutrition is None or quality is None:
        status = "No Data"
    elif (
        attendance >= ATTENDANCE_TARGET
        and nutrition >= NUTRITION_TARGET
        and quality >= QUALITY_TARGET
        and meals != "Delayed"
    ):
        status = "Compliant"
    else:
        status = "Needs Attention"
    return {
        "id": s.school_id,
        "name": s.school_name,
        "code": s.udise_code or "",
        "location": _place(units, s),
        "students": data.students.get(s.school_id, 0),
        "attendance": attendance,
        "meals": meals,
        "nutrition": nutrition,
        "quality": quality,
        "status": status,
        "statusBasis": "calculated",
        "overall": nutrition_summary["overall"] if nutrition_summary else (
            _pct((attendance + nutrition) / 2) if attendance is not None and nutrition else None
        ),
        "nutritionSummary": nutrition_summary,
        "lastInspection": None,  # no inspection records exist yet
        "lastUpdate": last.isoformat() if last else None,
    }


def _scoped_schools(db, scope_ids, *, include_demo=False):
    if not scope_ids:
        return []
    query = db.query(School).filter(School.unit_id.in_(scope_ids))
    if not include_demo:
        query = query.filter(
            or_(
                School.status.is_(None),
                func.lower(func.trim(School.status)) != "demo_seed",
            )
        )
    return query.order_by(School.school_name).all()


# ------------------------------------------------------------------ schools

@router.get("/schools/{user_id}")
def list_schools(user_id: int, db: Session = Depends(get_db)):
    units, scope_ids = _scope(db, user_id)
    schools = _scoped_schools(db, scope_ids)
    data = Data(db, schools)
    meal_metrics = SchoolMealMetrics(db, schools)
    rows = [_school_row(units, data, s, meal_metrics) for s in schools]

    served = sum(_attendance_for_period(data, s.school_id, meal_metrics.today)[1] for s in schools)
    with_att = [r["attendance"] for r in rows if r["attendance"] is not None]
    with_nut = [r["nutrition"] for r in rows if r["nutrition"] is not None]
    trends = data.trends(list(data.schools))
    # None = not enough history to compare (the pages hide the arrow). There is no
    # registration-date column, so school / student growth cannot be derived.
    stats = {
        "totalSchools": len(rows), "schoolsGrowth": None,
        "totalStudents": sum(r["students"] for r in rows), "studentsTrend": None,
        "attendanceRate": _pct(_avg(with_att)) if with_att else None, "attendanceTrend": trends["attendance"],
        "mealsDelivered": served, "mealsTrend": trends["meals"],
        "nutritionCompliance": _pct(_avg(with_nut)) if with_nut else None, "nutritionTrend": None,
        "needingAttention": sum(1 for r in rows if r["status"] == "Needs Attention"),
        "noData": sum(1 for r in rows if r["status"] == "No Data"), "attentionTrend": None,
    }
    return {"stats": stats, "schools": rows}


@router.get("/schools/{user_id}/{school_id}")
def school_detail(user_id: int, school_id: int, days: int = 30, db: Session = Depends(get_db)):
    if days not in (7, 30, 90):
        raise HTTPException(status_code=422, detail="days must be 7, 30, or 90")
    units, scope_ids = _scope(db, user_id)
    schools = _scoped_schools(db, scope_ids)
    school = next((s for s in schools if s.school_id == school_id), None)
    if not school:
        raise HTTPException(status_code=404, detail="School not found in your jurisdiction")

    data = Data(db, schools)
    meal_metrics = SchoolMealMetrics(db, schools, days=days)
    row = _school_row(units, data, school, meal_metrics)
    sid = school.school_id
    _, served = _attendance_for_period(data, sid, meal_metrics.today)

    alerts = []
    period_label = f"{_fmt(meal_metrics.start)} - {_fmt(meal_metrics.today)}"
    if row["nutrition"] is not None and row["nutrition"] < NUTRITION_TARGET:
        alerts.append({
            "text": f"Nutrition score below {NUTRITION_TARGET}% ({row['nutrition']}%)",
            "school": row["name"], "when": period_label, "kind": "nutrition",
        })
    if row["nutritionSummary"]["qualityStatus"] == "No verification data":
        alerts.append({
            "text": "No meal verification data",
            "school": row["name"], "when": period_label, "kind": "quality",
        })
    elif row["quality"] is not None and row["quality"] < QUALITY_TARGET:
        alerts.append({
            "text": f"Meal quality below {QUALITY_TARGET}% ({row['quality']}%)",
            "school": row["name"], "when": period_label, "kind": "quality",
        })
    if row["meals"] == "Delayed":
        alerts.append({"text": "Meal delivery delayed", "school": row["name"], "when": "Latest delivery", "kind": "delivery"})
    if row["attendance"] is not None and row["attendance"] < ATTENDANCE_TARGET:
        alerts.append({"text": f"Attendance below {ATTENDANCE_TARGET}%", "school": row["name"], "when": "Last 30 days", "kind": "attendance"})
    alerts = alerts[:3]

    events = []
    for d in meal_metrics.current_deliveries.get(sid, []):
        events.append((_delivery_date(d), {"Delivered": "Meal delivery confirmed", "Delayed": "Meal delivery delayed"}.get(_delivery_status(d), "Meal delivery scheduled")))
    for dt in data.daily.get(sid, {}):
        events.append((dt, "Attendance submitted"))
    for verification, meal_date in meal_metrics.verifications.get(sid, []):
        if verification.photo:
            events.append((verification.date or meal_date, "Meal photo verification submitted"))
    events = sorted(
        [e for e in events if e[0] and e[0] <= meal_metrics.today],
        key=lambda e: e[0], reverse=True,
    )[:4]
    activity = [{"text": t, "school": school.school_name, "when": _fmt(d)} for d, t in events]

    students = data.students.get(sid) or 0
    nutrition_summary = row["nutritionSummary"]
    weekly_metrics = []
    weekly_meal_counts = []
    for week in nutrition_summary["weekly"]:
        week_start = date.fromisoformat(week["startDate"])
        week_end = date.fromisoformat(week["endDate"])
        week_attendance_values = [
            value for day, value in data.daily.get(sid, {}).items()
            if week_start <= day <= week_end
        ]
        week_attendance = (
            _pct(_avg(week_attendance_values) / students * 100)
            if week_attendance_values and students else None
        )
        weekly_meal_counts.append(sum(week_attendance_values) if week_attendance_values else None)
        nutrition_log_row = {
            "period": week["period"],
            "nutrition": week["nutrition"],
            "quality": week["quality"],
            "overall": (
                _pct((week_attendance + week["nutrition"] + week["quality"]) / 3)
                if week_attendance is not None and week["nutrition"] is not None and week["quality"] is not None
                else None
            ),
        }
        week["attendance"] = week_attendance
        week["overall"] = nutrition_log_row["overall"]
        weekly_metrics.append((week, week_attendance, nutrition_log_row))

    attendance_start = meal_metrics.today - timedelta(days=29)
    attendance_log = [
        {"date": _fmt(dt), "present": v, "rate": _pct(v / students * 100) if students else None}
        for dt, v in sorted(data.daily.get(sid, {}).items(), reverse=True)
        if attendance_start <= dt <= meal_metrics.today
    ]
    delivery_log = [
        {"date": _fmt(_delivery_date(d)), "status": _delivery_status(d),
         "delayDays": d.delay_days or 0, "shortage": d.shortage_quantity or 0,
         "compliance": _delivery_compliance(d)}
        for d in sorted(
            meal_metrics.current_deliveries.get(sid, []),
            key=lambda d: _delivery_date(d) or date.min,
            reverse=True,
        )[:20]
    ]
    nutrition_log = [row for _, _, row in reversed(weekly_metrics)]

    washroom_photos = db.query(SchoolWashroomPhoto).filter(
        SchoolWashroomPhoto.school_id == sid
    ).order_by(SchoolWashroomPhoto.uploaded_at.desc()).all()
    washroom_summary = washroom_summarize(washroom_photos)

    period = f"{_fmt(meal_metrics.start)} - {_fmt(meal_metrics.today)}"
    has_delivery = bool(meal_metrics.current_deliveries.get(sid))
    has_delay = row["meals"] == "Delayed"
    nutrition_values = [
        week["nutrition"] for week, _, _ in weekly_metrics
        if week["nutrition"] is not None
    ]
    attendance_values = [
        value for _, value, _ in weekly_metrics if value is not None
    ]
    meal_values = [value for value in weekly_meal_counts if value is not None]
    row.update({
        "schoolType": school.school_type or "",
        "affiliatedTo": "",
        "principal": school.headmaster_name or "",
        "phone": school.school_contact or school.headmaster_contact or "",
        "email": school.school_email or school.headmaster_email or "",
        "mealsDeliveredCount": served,
        "nutritionSummary": nutrition_summary,
        "trends": {
            "students": None,
            "attendance": _delta(attendance_values[-1], attendance_values[-2]) if len(attendance_values) >= 2 else None,
            "meals": _pct_change(meal_values[-1], meal_values[-2]) if len(meal_values) >= 2 else None,
            "nutrition": _delta(nutrition_values[-1], nutrition_values[-2]) if len(nutrition_values) >= 2 else None,
        },
        "compliance": [
            {"label": "Meal Quality", "ok": row["quality"] is not None and row["quality"] >= QUALITY_TARGET,
             "status": nutrition_summary["qualityStatus"]},
            {"label": "Nutrition Standards", "ok": row["nutrition"] is not None and row["nutrition"] >= NUTRITION_TARGET,
             "status": nutrition_summary["nutritionStatus"]},
            {"label": "Attendance Records", "ok": row["attendance"] is not None and row["attendance"] >= ATTENDANCE_TARGET,
             "status": "Not enough data" if row["attendance"] is None else ("Compliant" if row["attendance"] >= ATTENDANCE_TARGET else "Needs Attention")},
            {"label": "Documentation", "ok": bool(school.udise_code) and students > 0,
             "status": "Compliant" if bool(school.udise_code) and students > 0 else "Needs Attention"},
            {"label": "Supply Records", "ok": has_delivery and not has_delay,
             "status": "Not enough data" if not has_delivery else ("Needs Attention" if has_delay else "Compliant")},
            {"label": "Washroom Photos", "ok": washroom_summary["complete"],
             "status": "Compliant" if washroom_summary["complete"] else ("Not enough data" if not washroom_summary["total"] else "Needs Attention")},
        ],
        "alerts": alerts,
        "activity": activity,
        "washroom": {"summary": washroom_summary, "photos": [washroom_photo_out(p) for p in washroom_photos]},
        "attendanceLog": attendance_log,
        "deliveries": delivery_log,
        "nutritionHistory": nutrition_log,
        "reports": [
            {"title": "School Performance Report", "period": period},
            {"title": "Nutrition Compliance Report", "period": period},
            {"title": "Meal Delivery Report", "period": period},
            {"title": "Attendance Summary", "period": period},
        ],
        "performance": {
            "labels": [
                date.fromisoformat(week["startDate"]).strftime("%d %b")
                for week, _, _ in weekly_metrics
            ],
            "attendance": [attendance for _, attendance, _ in weekly_metrics],
            "nutrition": [week["nutrition"] for week, _, _ in weekly_metrics],
            "compliance": [week["quality"] for week, _, _ in weekly_metrics],
        },
    })
    return row


# ------------------------------------------------------------------ organizations

def _org_assignments(db, scope_school_ids):
    by_org = defaultdict(list)
    if not scope_school_ids:
        return by_org
    for a in db.query(OrganizationSchoolAssignment).filter(
        OrganizationSchoolAssignment.school_id.in_(scope_school_ids)
    ).all():
        if (a.service_status or "active").lower() == "active":
            by_org[a.organization_id].append(a)
    return by_org


def _org_status(o):
    s = (o.status or "").strip().lower().replace("_", " ")
    known = {
        "active": "Active",
        "under review": "Under Review",
        "review": "Under Review",
        "pending": "Pending Verification",
        "pending verification": "Pending Verification",
        "demo seed": "Pending Verification",
    }
    return known.get(s, s.title() if s else "Other")


def _org_summary(units, data: Data, org, assignments):
    sids = [a.school_id for a in assignments if a.school_id in data.schools]
    schools = [data.schools[i] for i in sids]
    district_names = []
    for s in schools:
        d = _ancestor(units, s.unit_id, "DISTRICT")
        if d and d.unit_name not in district_names:
            district_names.append(d.unit_name)
    state = next((st.unit_name for st in (_ancestor(units, s.unit_id, "STATE") for s in schools) if st), "")

    deliveries = [d for sid in sids for d in data.deliveries.get(sid, [])]
    delivered = [d for d in deliveries if _delivery_status(d) == "Delivered"]
    on_time = _pct(100 * sum(1 for d in delivered if not d.delay_days) / len(delivered)) if delivered else None

    today = date.today()
    perfs = []
    for sid in sids:
        completed = [
            row for row in data.perf_rows.get(sid, [])
            if row.period_end and row.period_end <= today
        ]
        if completed:
            perfs.append(completed[-1])

    def score_average(field):
        scores = [float(getattr(perf, field)) for perf in perfs if getattr(perf, field) is not None]
        return _pct(sum(scores) / len(scores)) if scores else None

    # Meal quality is the recorded quality_score; performance is the recorded overall_score.
    # Never substitute a different metric or a future/in-progress period when either is missing.
    nutrition = score_average("nutrition_score")
    compliance = score_average("quality_score")
    overall = score_average("overall_score")
    satisfaction_scores = [data.sat[sid] for sid in sids if sid in data.sat]
    sat = _pct(_avg(satisfaction_scores)) if satisfaction_scores else None
    student_counts = [
        data.students[sid] for sid in sids
        if sid in data.student_school_ids
    ]

    events = [(_actual_delivery_date(d), f"Supply delivered to {data.schools[sid].school_name}")
              for sid in sids for d in data.deliveries.get(sid, []) if _delivery_status(d) == "Delivered"]
    events += [(a.operation_start_date, f"School registered: {data.schools[a.school_id].school_name}")
               for a in assignments if a.school_id in data.schools]
    events = sorted([e for e in events if e[0] and e[0] <= today], key=lambda e: e[0], reverse=True)[:5]

    return {
        "id": org.organization_id,
        "code": f"ORG-{org.organization_id:05d}",
        "name": org.organization_name,
        "type": org.organization_type or "",
        "location": ", ".join(p for p in (district_names[0] if district_names else "", state) if p) or _normalize_address(org.address),
        "schools": len(schools),
        "districts": len(district_names),
        "students": sum(student_counts) if student_counts else None,
        "status": _org_status(org),
        "isDemo": (org.status or "").strip().lower() == "demo_seed",
        "compliance": compliance,
        "performance": overall,
        "onTimeDelivery": on_time,
        "nutritionCompliance": nutrition,
        "satisfaction": sat,
        "phone": org.organization_contact or org.contact_person_contact or "",
        "email": org.organization_email or org.contact_person_email or "",
        "address": _normalize_address(org.address),
        "contactPerson": org.contact_person_name or "",
        "activity": [{"text": t, "time": _fmt(d)} for d, t in events],
        "lastInspection": None,  # no inspection records exist yet
        "lastUpdate": events[0][0].isoformat() if events else None,
        # used by the detail page
        "_districts": district_names, "_state": state, "_sids": sids, "_deliveries": deliveries,
    }


def _public(d):
    return {k: v for k, v in d.items() if not k.startswith("_")}


def _load_orgs(db, units, scope_ids):
    schools = _scoped_schools(db, scope_ids, include_demo=True)
    data = Data(db, schools, completed_performance_only=True)
    by_org = _org_assignments(db, [s.school_id for s in schools])
    q = db.query(Organization)
    if scope_ids:
        q = q.filter(
            (Organization.organization_id.in_(list(by_org) or [-1])) | (Organization.unit_id.in_(scope_ids))
        )
    else:
        q = q.filter(Organization.organization_id == -1)
    return data, by_org, q.order_by(Organization.organization_name).all()


@router.get("/organizations/{user_id}")
def list_organizations(user_id: int, db: Session = Depends(get_db)):
    units, scope_ids = _scope(db, user_id)
    data, by_org, orgs = _load_orgs(db, units, scope_ids)
    return [_public(_org_summary(units, data, o, by_org.get(o.organization_id, []))) for o in orgs]


@router.get("/organizations/{user_id}/{org_id}")
def organization_detail(user_id: int, org_id: int, db: Session = Depends(get_db)):
    units, scope_ids = _scope(db, user_id)
    data, by_org, orgs = _load_orgs(db, units, scope_ids)
    org = next((o for o in orgs if o.organization_id == org_id), None)
    if not org:
        raise HTTPException(status_code=404, detail="Organization not found in your jurisdiction")

    s = _org_summary(units, data, org, by_org.get(org_id, []))
    coverage = defaultdict(int)
    for sid in s["_sids"]:
        d = _ancestor(units, data.schools[sid].unit_id, "DISTRICT")
        coverage[d.unit_name if d else "Other"] += 1

    rows = []
    for sid in s["_sids"]:
        school = data.schools[sid]
        district = _ancestor(units, school.unit_id, "DISTRICT")
        for d in data.deliveries.get(sid, []):
            dt = _delivery_date(d)
            present = data.daily.get(sid, {}).get(dt)
            rows.append((dt or date.min, {
                "date": _fmt(dt), "school": school.school_name,
                "district": district.unit_name if district else "",
                "meals": present, "status": _delivery_status(d), "compliance": _delivery_compliance(d),
            }))
    rows.sort(key=lambda r: r[0], reverse=True)

    org_assignments = by_org.get(org_id, [])
    svc_by_assignment = services_by_assignment(db, [a.assignment_id for a in org_assignments])
    services_by_school = {a.school_id: svc_by_assignment[a.assignment_id] for a in org_assignments}
    school_list = []
    for sid in s["_sids"]:
        school = data.schools[sid]
        row = _school_row(units, data, school)
        school_list.append({
            "id": sid, "name": row["name"], "code": row["code"], "location": row["location"],
            "students": row["students"], "attendance": row["attendance"], "nutrition": row["nutrition"],
            "status": row["status"], "meals": row["meals"],
            "services": services_by_school.get(sid, []),
            "satisfaction": _pct(data.sat[sid]) if sid in data.sat else None,
        })
    school_list.sort(key=lambda r: r["name"])

    by_month = defaultdict(lambda: {"delivered": 0, "delayed": 0, "pending": 0, "onTime": 0})
    for d in s["_deliveries"]:
        dt = _delivery_date(d)
        if not dt:
            continue
        m = by_month[(dt.year, dt.month)]
        st = _delivery_status(d)
        m[st.lower()] += 1
        if st == "Delivered" and not d.delay_days:
            m["onTime"] += 1
    monthly = [
        {"month": date(y, mo, 1).strftime("%B %Y"), **v,
         "total": v["delivered"] + v["delayed"] + v["pending"],
         "onTimeRate": _pct(100 * v["onTime"] / v["delivered"]) if v["delivered"] else None}
        for (y, mo), v in sorted(by_month.items(), reverse=True)[:12]
    ]

    proof_docs = db.query(OrganizationDocument).filter(
        OrganizationDocument.organization_id == org.organization_id
    ).order_by(OrganizationDocument.uploaded_at.desc()).all()
    doc_summary = completeness(org.organization_type, proof_docs)
    food_sources = load_food_sources(db, org.organization_id)

    checks = [
        {"label": "On-time Delivery", "value": s["onTimeDelivery"],
         "ok": s["onTimeDelivery"] is not None and s["onTimeDelivery"] >= 85},
        {"label": "Nutrition Standards", "value": s["nutritionCompliance"],
         "ok": s["nutritionCompliance"] is not None and s["nutritionCompliance"] >= NUTRITION_TARGET},
        {"label": "Meal Quality", "value": s["compliance"],
         "ok": s["compliance"] is not None and s["compliance"] >= QUALITY_TARGET},
        {"label": "Registration on File", "value": None, "ok": bool(org.registration_number)},
        {"label": "Required Documents Uploaded", "value": doc_summary["percent"], "ok": doc_summary["percent"] == 100},
        {"label": "Active Status", "value": None, "ok": s["status"] == "Active"},
    ]

    out = _public(s)
    out.update({
        "registrationNumber": org.registration_number or "",
        "state": s["_state"],
        "districts": s["_districts"],
        "districtCount": len(s["_districts"]),
        "coverage": [{"district": k, "schools": v} for k, v in sorted(coverage.items(), key=lambda kv: -kv[1])],
        "deliveries": [r[1] for r in rows[:50]],
        "schoolList": school_list,
        "monthly": monthly,
        "complianceChecks": checks,
        "documents": [document_out(d) for d in proof_docs],
        "documentSummary": doc_summary,
        "foodSources": food_sources,
        "foodSourceSummary": summarize_food_sources(food_sources),
    })
    return out
