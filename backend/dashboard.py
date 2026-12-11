import calendar as _pycal
from datetime import date as date_type, timedelta
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import func, or_
from sqlalchemy.orm import Session

from database import SessionLocal
from assignment_services import services_by_assignment
from models import (
    School, User, Enrollment, Calendar, Attendance,
    Implementation, Delivery, Wastage, Verification,
    MealPlan, MealPlanItem, Meal, MealIngredient, IngredientNutrition,
    Organization, OrganizationSchoolAssignment, OrganizationSchoolPerformance,
)

router = APIRouter(prefix="/school", tags=["School Dashboard"])


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


# ============================================================
# Meal plan helpers
# The meal optimization engine saves its menu as a MealPlan (+ items) per
# school (POST /organization/{id}/meal-plans/optimize with save_as_draft).
# These helpers read those rows back for the school portal.
# ============================================================


def _live_plan():
    """SQL condition: the plan was not cancelled/rejected (the optimizer cancels the drafts a new run replaces)."""
    return or_(MealPlan.status.is_(None), func.lower(MealPlan.status).notin_(["cancelled", "canceled", "rejected"]))


_NUTRIENTS = ("calories", "protein", "fat", "carbohydrates", "iron", "calcium")


def _nutrition_by_meal(db: Session, meal_ids):
    """Per-student nutrition of each meal.

    meal_ingredient.quantity_per_student is in kg and ingredient_nutrition is
    per 100 g (same convention the optimizer uses). A nutrient with no data
    for any ingredient comes back as None, never as a made-up 0.
    """
    meal_ids = [m for m in set(meal_ids) if m is not None]
    if not meal_ids:
        return {}
    try:
        from optimization.data import fetch  # tolerant of older DB schemas
        ings = fetch(db, MealIngredient, ["meal_id", "ingredient_id", "quantity_per_student"],
                     [("meal_id", lambda c: c.in_(meal_ids))])
        ing_ids = {r.ingredient_id for r in ings}
        nrows = fetch(db, IngredientNutrition, ["ingredient_id", *_NUTRIENTS],
                      [("ingredient_id", lambda c: c.in_(ing_ids))]) if ing_ids else []
    except Exception:
        db.rollback()
        return {}

    nut = {r.ingredient_id: r for r in nrows}
    out = {}
    for mid in meal_ids:
        totals = {k: 0.0 for k in _NUTRIENTS}
        seen = {k: False for k in _NUTRIENTS}
        for r in ings:
            if r.meal_id != mid:
                continue
            n = nut.get(r.ingredient_id)
            if not n:
                continue
            grams = float(r.quantity_per_student or 0) * 1000.0
            for k in _NUTRIENTS:
                v = n.get(k)
                if v is not None:
                    totals[k] += grams / 100.0 * float(v)
                    seen[k] = True
        out[mid] = {k: (round(totals[k], 1) if seen[k] else None) for k in _NUTRIENTS}
    return out


def _planned_days(db: Session, school_id: int, start: date_type, days: int):
    """One entry per calendar day in [start, start+days). Days without a planned
    meal have meal_name=None. If several plans cover a date (the optimizer was
    run more than once) the newest plan wins."""
    end = start + timedelta(days=days - 1)
    rows = (
        db.query(MealPlanItem, MealPlan, Meal)
        .join(MealPlan, MealPlan.meal_plan_id == MealPlanItem.meal_plan_id)
        .outerjoin(Meal, Meal.meal_id == MealPlanItem.meal_id)
        .filter(
            MealPlan.school_id == school_id,
            MealPlanItem.date >= start,
            MealPlanItem.date <= end,
            _live_plan(),
        )
        .order_by(MealPlan.meal_plan_id.asc(), MealPlanItem.meal_plan_item_id.asc())
        .all()
    )
    by_date = {item.date: (item, plan, meal) for item, plan, meal in rows}
    nutrition = _nutrition_by_meal(db, [i.meal_id for i, _, _ in by_date.values()])

    result = []
    for offset in range(days):
        d = start + timedelta(days=offset)
        entry = {
            "date": d.isoformat(),
            "weekday": d.strftime("%A"),
            "meal_plan_item_id": None,
            "meal_id": None,
            "meal_name": None,
            "meal_type": None,
            "expected_students": None,
            "estimated_cost": None,
            "plan_status": None,
            "nutrition": None,
        }
        hit = by_date.get(d)
        if hit:
            item, plan, meal = hit
            entry.update({
                "meal_plan_item_id": item.meal_plan_item_id,
                "meal_id": item.meal_id,
                "meal_name": meal.meal_name if meal else None,
                "meal_type": meal.meal_type if meal else None,
                "expected_students": item.expected_students,
                "estimated_cost": float(item.estimated_cost) if item.estimated_cost is not None else None,
                "plan_status": plan.status,
                "nutrition": nutrition.get(item.meal_id),
            })
        result.append(entry)
    return result


def _school_plan_dates(db: Session, school_id: int):
    return db.query(
        func.min(MealPlanItem.date), func.max(MealPlanItem.date)
    ).join(MealPlan, MealPlan.meal_plan_id == MealPlanItem.meal_plan_id).filter(
        MealPlan.school_id == school_id, _live_plan()
    ).first()


def _current_meal(db: Session, school_id: int):
    """Today's planned meal, or the next upcoming one if today has none."""
    today = date_type.today()
    next_date = db.query(func.min(MealPlanItem.date)).join(
        MealPlan, MealPlan.meal_plan_id == MealPlanItem.meal_plan_id
    ).filter(
        MealPlan.school_id == school_id, MealPlanItem.date >= today, _live_plan()
    ).scalar()
    if not next_date:
        return None
    day = _planned_days(db, school_id, next_date, 1)[0]
    day["is_today"] = next_date == today
    return day


def _range(vals):
    vals = [v for v in vals if v is not None]
    return [min(vals), max(vals)] if vals else None


def _avg(vals):
    vals = [v for v in vals if v is not None]
    return round(sum(vals) / len(vals), 1) if vals else None


def _get_school_or_404(db: Session, user_id: int) -> School:
    user = db.query(User).filter(User.user_id == user_id).first()
    if not user:
        raise HTTPException(status_code=404, detail="User not found")

    if user.role != "SCHOOL":
        raise HTTPException(status_code=403, detail="User is not a SCHOOL role")

    school = db.query(School).filter(School.user_id == user_id).first()
    if not school:
        raise HTTPException(
            status_code=400,
            detail="Complete the school profile before using this feature"
        )
    return school


# ============================================================
# GET /school/dashboard/{user_id}
# Single aggregated view for the School dashboard. Fields whose
# upstream module isn't built yet return 0 / null / "PENDING"
# rather than erroring, so the frontend can render this now and
# have real values fill in as later modules land.
# ============================================================

@router.get("/dashboard/{user_id}")
def get_dashboard(user_id: int, db: Session = Depends(get_db)):
    school = _get_school_or_404(db, user_id)

    # ---- attendance: most recent day's rows, summed across classes ----
    latest_attendance_date = (
        db.query(Attendance.date)
        .filter(Attendance.school_id == school.school_id)
        .order_by(Attendance.date.desc())
        .first()
    )

    attendance_summary = None
    if latest_attendance_date:
        rows = db.query(Attendance).filter(
            Attendance.school_id == school.school_id,
            Attendance.date == latest_attendance_date[0],
        ).all()
        attendance_summary = {
            "date": latest_attendance_date[0],
            "is_today": latest_attendance_date[0] == date_type.today(),
            "total_present": sum(r.present_count for r in rows),
            "classes_reported": len(rows),
        }

    # ---- delivery status: latest delivery for this school ----
    implementation = db.query(Implementation).filter(
        Implementation.school_id == school.school_id
    ).first()

    delivery_status = "PENDING"
    if implementation:
        latest_delivery = (
            db.query(Delivery)
            .filter(Delivery.implementation_id == implementation.implementation_id)
            .order_by(Delivery.planned_date.desc())
            .first()
        )
        if latest_delivery:
            delivery_status = latest_delivery.delivery_status or "PENDING"

    # ---- wastage: latest entry ----
    wastage_summary = None
    if implementation:
        latest_wastage = (
            db.query(Wastage)
            .filter(Wastage.implementation_id == implementation.implementation_id)
            .order_by(Wastage.date.desc())
            .first()
        )
        if latest_wastage:
            wastage_summary = {
                "date": latest_wastage.date,
                "prepared_quantity": float(latest_wastage.prepared_quantity) if latest_wastage.prepared_quantity is not None else None,
                "served_quantity": float(latest_wastage.served_quantity) if latest_wastage.served_quantity is not None else None,
                "leftover_quantity": float(latest_wastage.leftover_quantity) if latest_wastage.leftover_quantity is not None else None,
            }

    # ---- meal from the meal optimization engine (today's, else next upcoming) ----
    current_meal = _current_meal(db, school.school_id)

    # ---- expected meals: planned students for today; falls back to attendance ----
    if current_meal and current_meal["is_today"] and current_meal["expected_students"] is not None:
        expected_meals = current_meal["expected_students"]
    else:
        expected_meals = attendance_summary["total_present"] if attendance_summary else 0

    # ---- pending actions: computed from live data on every request ----
    # Each action is {id, title, text, path, cta}; the portal shows them as-is.
    today = date_type.today()
    pending_actions = []

    def add(action_id, title, text, path, cta):
        pending_actions.append(
            {"id": action_id, "title": title, "text": text, "path": path, "cta": cta}
        )

    if not db.query(Enrollment).filter(Enrollment.school_id == school.school_id).first():
        add("enrollment", "Upload enrollment data",
            "Class-wise enrollment is empty, so meals can't be planned",
            "/enrollment", "Go to Enrollment")

    today_cal = db.query(Calendar).filter(
        Calendar.school_id == school.school_id, Calendar.date == today
    ).first()
    if not db.query(Calendar).filter(Calendar.school_id == school.school_id).first():
        add("calendar", "Set up academic calendar",
            "No working days or holidays marked yet",
            "/calendar", "Go to Calendar")

    if not implementation:
        add("implementation", "Set up implementation record",
            "Your organization must set this up before wastage can be logged",
            "/school-profile", "View School Profile")

    # Is today a school day? Use the calendar if it has an entry, else Mon-Sat.
    if today_cal is not None:
        is_school_day = (today_cal.day_type or "").upper() == "WORKING"
    else:
        is_school_day = today.weekday() < 6

    attendance_today = db.query(Attendance).filter(
        Attendance.school_id == school.school_id, Attendance.date == today
    ).first() is not None

    if is_school_day and not attendance_today:
        add("attendance", "Submit today's attendance",
            f"No attendance recorded for {today.strftime('%d %b %Y')}",
            "/attendance", "Submit Now")

    if implementation and is_school_day and attendance_today:
        wastage_today = db.query(Wastage).filter(
            Wastage.implementation_id == implementation.implementation_id,
            Wastage.date == today,
        ).first() is not None
        if not wastage_today:
            add("wastage", "Log today's food wastage",
                "Attendance is in - record prepared, served and leftover meals",
                "/wastage", "Log Wastage")

    # ---- organizations the government allocated this school to (empty until allocated) ----
    # A school can have several at once, each serving something different (rotis, plates ...).
    assigned_rows = (
        db.query(OrganizationSchoolAssignment, Organization)
        .join(Organization, Organization.organization_id == OrganizationSchoolAssignment.organization_id)
        .filter(
            OrganizationSchoolAssignment.school_id == school.school_id,
            func.lower(OrganizationSchoolAssignment.service_status).in_(["active", "scheduled"]),
            OrganizationSchoolAssignment.operation_start_date <= today,
            (OrganizationSchoolAssignment.operation_end_date.is_(None) | (OrganizationSchoolAssignment.operation_end_date >= today)),
        )
        .order_by(Organization.organization_name.asc())
        .all()
    )
    svc = services_by_assignment(db, [a.assignment_id for a, _ in assigned_rows])
    assigned_organizations = [{
        "organization_id": org.organization_id,
        "name": org.organization_name,
        "type": org.organization_type,
        "contact_person": org.contact_person_name,
        "phone": org.organization_contact or org.contact_person_contact,
        "email": org.organization_email or org.contact_person_email,
        "since": assignment.operation_start_date,
        "until": assignment.operation_end_date,
        "service_status": assignment.service_status,
        "services": svc[assignment.assignment_id],
    } for assignment, org in assigned_rows]
    # older field: the first organization only
    assigned_organization = assigned_organizations[0] if assigned_organizations else None

    # ---- meals received (verified meals with received_status='YES') ----
    meals_received = (
        db.query(func.count(Verification.verification_id))
        .outerjoin(Delivery, Verification.delivery_id == Delivery.delivery_id)
        .outerjoin(Implementation, Delivery.implementation_id == Implementation.implementation_id)
        .outerjoin(MealPlanItem, Verification.meal_plan_item_id == MealPlanItem.meal_plan_item_id)
        .outerjoin(MealPlan, MealPlanItem.meal_plan_id == MealPlan.meal_plan_id)
        .filter(
            (Implementation.school_id == school.school_id) | (MealPlan.school_id == school.school_id),
            func.upper(Verification.received_status) == "YES",
        )
        .scalar()
    )

    # ---- nutrition status from latest performance or planned meal ----
    latest_perf = (
        db.query(OrganizationSchoolPerformance)
        .filter(OrganizationSchoolPerformance.school_id == school.school_id)
        .order_by(OrganizationSchoolPerformance.period_end.desc())
        .first()
    )
    nutrition_status = None
    if latest_perf and latest_perf.nutrition_score is not None:
        ns = float(latest_perf.nutrition_score)
        nutrition_status = "Compliant" if ns >= 80 else "Needs Attention"
    elif current_meal and current_meal.get("nutrition") and current_meal["nutrition"].get("calories") is not None:
        nutrition_status = "Planned"

    # ---- school score from OrganizationSchoolPerformance or AI verification score ----
    school_score = None
    if latest_perf and latest_perf.overall_score is not None:
        school_score = round(float(latest_perf.overall_score), 1)
    else:
        avg_ai = (
            db.query(func.avg(Verification.ai_score))
            .outerjoin(Delivery, Verification.delivery_id == Delivery.delivery_id)
            .outerjoin(Implementation, Delivery.implementation_id == Implementation.implementation_id)
            .outerjoin(MealPlanItem, Verification.meal_plan_item_id == MealPlanItem.meal_plan_item_id)
            .outerjoin(MealPlan, MealPlanItem.meal_plan_id == MealPlan.meal_plan_id)
            .filter(
                (Implementation.school_id == school.school_id) | (MealPlan.school_id == school.school_id),
                Verification.ai_score.isnot(None),
            )
            .scalar()
        )
        if avg_ai is not None:
            school_score = round(float(avg_ai), 1)

    return {
        "school": {
            "school_id": school.school_id,
            "school_name": school.school_name,
            "status": school.status,
        },
        "assigned_organization": assigned_organization,
        "assigned_organizations": assigned_organizations,
        "attendance": attendance_summary,
        "expected_meals": expected_meals,
        "meals_received": int(meals_received) if meals_received else 0,
        "delivery_status": delivery_status,
        "current_meal": current_meal,
        "nutrition_status": nutrition_status,
        "wastage": wastage_summary,
        "school_score": school_score,
        "pending_actions": pending_actions,
    }


# ============================================================
# GET /school/meal-plan/{user_id}?start=YYYY-MM-DD&days=7
# The school's menu as suggested by the meal optimization engine.
# Without `start` it shows the week beginning today, or - if the latest
# plan lies elsewhere - the week the latest plan starts.
# ============================================================

@router.get("/meal-plan/{user_id}")
def get_school_meal_plan(
    user_id: int,
    start: Optional[date_type] = None,
    days: int = 7,
    db: Session = Depends(get_db),
):
    school = _get_school_or_404(db, user_id)
    days = max(1, min(days, 14))

    first_date, last_date = _school_plan_dates(db, school.school_id)

    if start is None:
        start = date_type.today()
        covered = db.query(MealPlanItem.meal_plan_item_id).join(
            MealPlan, MealPlan.meal_plan_id == MealPlanItem.meal_plan_id
        ).filter(
            MealPlan.school_id == school.school_id,
            MealPlanItem.date >= start,
            MealPlanItem.date <= start + timedelta(days=days - 1),
            _live_plan(),
        ).first()
        if not covered:
            latest = db.query(MealPlan).filter(
                MealPlan.school_id == school.school_id, MealPlan.start_date.isnot(None), _live_plan()
            ).order_by(MealPlan.meal_plan_id.desc()).first()
            if latest:
                start = latest.start_date

    plan_days = _planned_days(db, school.school_id, start, days)
    planned = [d for d in plan_days if d["meal_name"]]
    nutri = [d["nutrition"] or {} for d in planned]

    return {
        "school_id": school.school_id,
        "start_date": start.isoformat(),
        "end_date": (start + timedelta(days=days - 1)).isoformat(),
        "has_plan": first_date is not None,
        "first_plan_date": first_date.isoformat() if first_date else None,
        "last_plan_date": last_date.isoformat() if last_date else None,
        "statuses": sorted({d["plan_status"] for d in planned if d["plan_status"]}),
        "days": plan_days,
        "summary": {
            "meals_planned": len(planned),
            "avg_calories": _avg([n.get("calories") for n in nutri]),
            "protein_range": _range([n.get("protein") for n in nutri]),
            "carbs_range": _range([n.get("carbohydrates") for n in nutri]),
            "fat_range": _range([n.get("fat") for n in nutri]),
        },
    }


# ============================================================
# GET /school/ml-data/{user_id}
# Handoff bundle for the demand-prediction pipeline:
# Enrollment + Calendar + Historical Attendance -> Organization.
# Plain data dump, no aggregation — the ML side decides how to
# use it.
# ============================================================

@router.get("/ml-data/{user_id}")
def get_ml_data(
    user_id: int,
    from_date: Optional[date_type] = None,
    to_date: Optional[date_type] = None,
    db: Session = Depends(get_db)
):
    school = _get_school_or_404(db, user_id)

    enrollment_rows = db.query(Enrollment).filter(
        Enrollment.school_id == school.school_id
    ).all()

    calendar_query = db.query(Calendar).filter(Calendar.school_id == school.school_id)
    if from_date:
        calendar_query = calendar_query.filter(Calendar.date >= from_date)
    if to_date:
        calendar_query = calendar_query.filter(Calendar.date <= to_date)
    calendar_rows = calendar_query.order_by(Calendar.date).all()

    attendance_query = db.query(Attendance).filter(Attendance.school_id == school.school_id)
    if from_date:
        attendance_query = attendance_query.filter(Attendance.date >= from_date)
    if to_date:
        attendance_query = attendance_query.filter(Attendance.date <= to_date)
    attendance_rows = attendance_query.order_by(Attendance.date).all()

    return {
        "school_id": school.school_id,
        "enrollment": [
            {
                "academic_year": r.academic_year,
                "class_grade": r.class_grade,
                "age_group": r.age_group,
                "boys_count": r.boys_count,
                "girls_count": r.girls_count,
            }
            for r in enrollment_rows
        ],
        "calendar": [
            {"date": r.date, "day_type": r.day_type}
            for r in calendar_rows
        ],
        "attendance": [
            {
                "date": r.date,
                "class_grade": r.class_grade,
                "present_count": r.present_count,
                "verification_status": r.verification_status,
            }
            for r in attendance_rows
        ],
    }


# ============================================================
# GET /school/monthly-report/{user_id}?month=YYYY-MM
# Everything on the Monthly Report page, computed from the school's own
# rows (calendar, attendance, wastage, enrollment, meal plan). Nothing is
# estimated: a figure with no data behind it comes back as null.
# ============================================================

def _month_bounds(year: int, month: int):
    first = date_type(year, month, 1)
    last = date_type(year, month, _pycal.monthrange(year, month)[1])
    return first, last


def _shift_month(year: int, month: int, delta: int):
    idx = year * 12 + (month - 1) + delta
    return idx // 12, idx % 12 + 1


def _pct(part, whole):
    return round(part / whole * 100, 1) if whole else None


def _month_stats(db: Session, school: School, implementation, year: int, month: int):
    first, last = _month_bounds(year, month)
    today = date_type.today()
    sid = school.school_id

    # ---- calendar ----
    cal = db.query(Calendar).filter(
        Calendar.school_id == sid, Calendar.date >= first, Calendar.date <= last
    ).all()
    working_days = sum(1 for c in cal if (c.day_type or "").upper() == "WORKING")
    working_to_date = sum(
        1 for c in cal if (c.day_type or "").upper() == "WORKING" and c.date <= today
    )
    holidays = sum(1 for c in cal if (c.day_type or "").upper() == "HOLIDAY")

    # ---- attendance (summed across classes, per day) ----
    att = (
        db.query(Attendance.date, func.sum(Attendance.present_count))
        .filter(Attendance.school_id == sid, Attendance.date >= first, Attendance.date <= last)
        .group_by(Attendance.date)
        .all()
    )
    days_reported = len(att)
    total_present = int(sum(int(p or 0) for _, p in att))
    avg_daily_present = round(total_present / days_reported) if days_reported else None

    # ---- wastage ----
    prepared = served = leftover = None
    wastage_days = 0
    if implementation:
        w = db.query(
            func.sum(Wastage.prepared_quantity),
            func.sum(Wastage.served_quantity),
            func.sum(Wastage.leftover_quantity),
            func.count(func.distinct(Wastage.date)),
        ).filter(
            Wastage.implementation_id == implementation.implementation_id,
            Wastage.date >= first, Wastage.date <= last,
        ).first()
        wastage_days = int(w[3] or 0)
        if wastage_days:
            prepared = float(w[0] or 0)
            served = float(w[1] or 0)
            leftover = float(w[2] or 0)

    if wastage_days and served:
        meals_served, meals_source = int(served), "wastage_log"
    elif days_reported:
        meals_served, meals_source = total_present, "attendance"
    else:
        meals_served, meals_source = None, None

    wasted_meals = (prepared - served) if prepared is not None else None

    # ---- meal plan: what was on the menu this month ----
    rows = (
        db.query(MealPlanItem, Meal)
        .join(MealPlan, MealPlan.meal_plan_id == MealPlanItem.meal_plan_id)
        .outerjoin(Meal, Meal.meal_id == MealPlanItem.meal_id)
        .filter(MealPlan.school_id == sid, MealPlanItem.date >= first, MealPlanItem.date <= last, _live_plan())
        .order_by(MealPlan.meal_plan_id.asc())
        .all()
    )
    by_date = {item.date: (item, meal) for item, meal in rows}  # newest plan wins
    nutrition = _nutrition_by_meal(db, [i.meal_id for i, _ in by_date.values()])
    by_type = {}
    for item, meal in by_date.values():
        t = (meal.meal_type if meal and meal.meal_type else "Meal")
        b = by_type.setdefault(t, {"meal_type": t, "days": 0, "expected_meals": 0})
        b["days"] += 1
        b["expected_meals"] += int(item.expected_students or 0)
    nuts = [nutrition.get(i.meal_id) or {} for i, _ in by_date.values()]

    return {
        "month": f"{year:04d}-{month:02d}",
        "working_days": working_days,
        "working_days_to_date": working_to_date,
        "holidays": holidays,
        "days_reported": days_reported,
        "avg_daily_present": avg_daily_present,
        "total_present": total_present,
        "meals_served": meals_served,
        "meals_source": meals_source,
        "reporting_compliance": (
            min(100.0, _pct(days_reported, working_to_date)) if working_to_date else None
        ),
        "wastage": {
            "days_logged": wastage_days,
            "prepared_meals": prepared,
            "served_meals": served,
            "wasted_meals": wasted_meals,
            "leftover_kg": leftover,
            "wastage_pct": _pct(wasted_meals, prepared) if prepared else None,
        },
        "meal_plan": {
            "days_planned": len(by_date),
            "by_type": sorted(by_type.values(), key=lambda b: -b["days"]),
            "avg_calories": _avg([n.get("calories") for n in nuts]),
            "avg_protein": _avg([n.get("protein") for n in nuts]),
            "avg_carbohydrates": _avg([n.get("carbohydrates") for n in nuts]),
            "avg_fat": _avg([n.get("fat") for n in nuts]),
        },
    }


@router.get("/monthly-report/{user_id}")
def get_monthly_report(
    user_id: int,
    month: Optional[str] = None,
    db: Session = Depends(get_db),
):
    school = _get_school_or_404(db, user_id)
    today = date_type.today()

    if month:
        try:
            year, mon = (int(x) for x in month.split("-"))
            date_type(year, mon, 1)
        except Exception:
            raise HTTPException(status_code=400, detail="month must look like YYYY-MM")
    else:
        year, mon = today.year, today.month

    implementation = db.query(Implementation).filter(
        Implementation.school_id == school.school_id
    ).first()

    # ---- enrolment: latest academic year on file ----
    latest_year = db.query(func.max(Enrollment.academic_year)).filter(
        Enrollment.school_id == school.school_id
    ).scalar()
    enrolled = None
    if latest_year:
        boys, girls = db.query(
            func.sum(Enrollment.boys_count), func.sum(Enrollment.girls_count)
        ).filter(
            Enrollment.school_id == school.school_id,
            Enrollment.academic_year == latest_year,
        ).first()
        enrolled = int(boys or 0) + int(girls or 0)

    current = _month_stats(db, school, implementation, year, mon)
    py, pm = _shift_month(year, mon, -1)
    previous = _month_stats(db, school, implementation, py, pm)

    current["participation_pct"] = (
        min(100.0, _pct(current["avg_daily_present"], enrolled))
        if enrolled and current["avg_daily_present"] is not None else None
    )

    trend = []
    for back in range(5, -1, -1):
        ty, tm = _shift_month(year, mon, -back)
        st = current if back == 0 else _month_stats(db, school, implementation, ty, tm)
        trend.append({
            "month": st["month"],
            "label": date_type(ty, tm, 1).strftime("%b"),
            "wastage_pct": st["wastage"]["wastage_pct"],
        })

    return {
        "school_id": school.school_id,
        "school_name": school.school_name,
        "generated_on": today.isoformat(),
        "enrolled": enrolled,
        "academic_year": latest_year,
        "current": current,
        "previous": previous,
        "wastage_trend": trend,
    }
