"""
School-specific signals for the meal optimizer (pure Python, no database access).

The attendance and wastage models already predict, for EACH school and day, how many children will
turn up and how many meals to cook.  This module turns the rest of that school's own history into
inputs the optimizer can use:

  * grade_attendance_rates   which classes of THIS school actually show up (older classes often don't)
  * dish_penalties           THIS school's acceptance of, and wastage on, each dish (shrunk toward the
                             organisation-wide figure when the school has little history)
  * school_day_details       per school and day: predicted attendance, meals to prepare, predicted waste
  * forecast_summary         what the plan saves versus cooking the way the school usually does
"""
from __future__ import annotations

from collections import defaultdict
from datetime import date
from typing import Callable, Dict, Optional, Tuple

PRIOR_WEIGHT = 3.0          # a school needs ~3 observations before its own history outweighs the prior
MIN_RATE, MAX_RATE = 0.05, 1.0


def shrink(total: float, n: float, prior: Optional[float], k: float = PRIOR_WEIGHT) -> Optional[float]:
    """Blend a school's own mean (total/n) with a prior mean; None when there is neither."""
    if n <= 0:
        return prior
    if prior is None:
        return total / n
    return (total + k * prior) / (n + k)


# ----------------------------------------------------------------------------- attendance by class
def grade_attendance_rates(attendance: Dict[date, Dict[str, int]],
                           enrollment_for: Callable[[date], Dict[str, int]],
                           before: Optional[date] = None, window_days: int = 90,
                           normalize: Callable[[str], str] = lambda g: str(g).strip().lower()
                           ) -> Dict[str, float]:
    """{normalised grade: present/enrolled} over the last `window_days` days with data."""
    days = sorted(d for d in attendance if before is None or d < before)[-window_days:]
    present: Dict[str, float] = defaultdict(float)
    enrolled: Dict[str, float] = defaultdict(float)
    for d in days:
        enr = enrollment_for(d) or {}
        for grade, count in attendance[d].items():
            key = normalize(grade)
            if enr.get(key, 0) > 0 and count is not None:
                present[key] += float(count)
                enrolled[key] += float(enr[key])
    return {g: min(max(present[g] / enrolled[g], MIN_RATE), MAX_RATE) for g in enrolled if enrolled[g] > 0}


# ----------------------------------------------------------------------------- dish history
def dish_penalties(cost_per_student: Dict[int, float], demand: Dict[int, Dict[date, float]],
                   acceptance: Dict[Tuple[int, int], Tuple[float, float]],
                   org_acceptance: Dict[int, float],
                   waste: Dict[Tuple[int, int], Tuple[float, float]],
                   school_waste: Dict[int, float],
                   w_low_acceptance: float, w_waste_cost: float
                   ) -> Tuple[Dict[Tuple[int, date], float], Dict[Tuple[int, int], dict]]:
    """
    cost_per_student : {meal_id: rupees of ingredients per child}
    demand           : {school_id: {date: meals to prepare}}
    acceptance       : {(school_id, meal_id): (sum of 0..1 acceptance scores, count)}
    waste            : {(school_id, meal_id): (sum of waste rates, count of cooked days)}
    returns ({(meal_id, date): penalty in rupees}, {(school_id, meal_id): {"acceptance", "waste_rate", ...}})
    """
    stats: Dict[Tuple[int, int], dict] = {}
    for sid in demand:
        for m in cost_per_student:
            a_sum, a_n = acceptance.get((sid, m), (0.0, 0.0))
            w_sum, w_n = waste.get((sid, m), (0.0, 0.0))
            acc = shrink(a_sum, a_n, org_acceptance.get(m))
            wr = shrink(w_sum, w_n, school_waste.get(sid))
            if acc is not None or wr is not None:
                stats[(sid, m)] = {"acceptance": None if acc is None else round(acc, 3),
                                   "waste_rate": None if wr is None else round(wr, 3),
                                   "feedback_obs": int(a_n), "waste_days": int(w_n)}
    pen: Dict[Tuple[int, date], float] = defaultdict(float)
    for sid, per_day in demand.items():
        for m, cost in cost_per_student.items():
            st = stats.get((sid, m))
            if not st:
                continue
            per_child = 0.0
            if st["acceptance"] is not None:
                per_child += w_low_acceptance * (1.0 - st["acceptance"])
            if st["waste_rate"] is not None:
                per_child += w_waste_cost * st["waste_rate"] * (cost or 0.0)
            if per_child:
                for d, n in per_day.items():
                    pen[(m, d)] += per_child * n
    return dict(pen), stats


# ----------------------------------------------------------------------------- forecast details
def school_day_details(fc: dict) -> Dict[int, Dict[date, dict]]:
    """Per school and working day: what the attendance and wastage models predicted."""
    out: Dict[int, Dict[date, dict]] = {}
    for s in fc.get("schools", []):
        att = {a["date"]: a for a in s.get("attendance", [])}
        per: Dict[date, dict] = {}
        for w in s["wastage"]["days"]:
            if not w.get("is_working_day") or w.get("recommended_prepared") is None:
                continue
            a = att.get(w["date"], {})
            per[date.fromisoformat(w["date"])] = {
                "predicted_attendance_rate": a.get("predicted_rate"),
                "expected_present": w.get("expected_present"),
                "expected_demand": w.get("expected_demand"),
                "recommended_prepared": w.get("recommended_prepared"),
                "planned_prepared": w.get("planned_prepared"),
                "predicted_waste_rate_usual": w.get("predicted_waste_rate"),
                "predicted_waste_rate_at_recommended": w.get("waste_rate_at_recommended"),
                "predicted_waste_meals_usual": w.get("predicted_waste_meals"),
                "predicted_waste_meals_at_recommended": w.get("waste_meals_at_recommended"),
                "potential_savings_meals": w.get("potential_savings_meals"),
            }
        out[s["school_id"]] = per
    return out


def forecast_summary(details: Dict[int, Dict[date, dict]], plan_dates, avg_cost_per_meal: float) -> dict:
    """Totals over the plan's days: meals to cook, and waste avoided versus the school's usual practice."""
    keys = {"expected_present": 0.0, "recommended_prepared": 0.0, "planned_prepared": 0.0,
            "predicted_waste_meals_usual": 0.0, "predicted_waste_meals_at_recommended": 0.0,
            "potential_savings_meals": 0.0}
    seen = {k: False for k in keys}
    for per in details.values():
        for d, row in per.items():
            if d not in plan_dates:
                continue
            for k in keys:
                if row.get(k) is not None:
                    keys[k] += float(row[k]); seen[k] = True
    out = {k: (round(v) if seen[k] else None) for k, v in keys.items()}
    sav = out["potential_savings_meals"]
    out["estimated_waste_saving_rs"] = round(sav * avg_cost_per_meal, 2) if sav is not None else None
    return out
