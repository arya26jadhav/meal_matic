"""
High-level functions the API calls: build the wastage forecast for one school
or for all schools of an organization.
"""

from __future__ import annotations

from datetime import date
from statistics import median
from typing import Dict, List, Optional

from sqlalchemy.orm import Session

from ml import attendance_model, registry, waste_model
from ml.data import SchoolData, load_school_data
from models import OrganizationSchoolAssignment


def _org_history_priors(db: Session, target_school_ids: List[int], start: date) -> tuple:
    """Compute organization-level attendance rate and waste/uptake priors from sibling schools."""
    if not target_school_ids:
        return None, {}
    try:
        org_ids = [
            r[0] for r in db.query(OrganizationSchoolAssignment.organization_id)
            .filter(OrganizationSchoolAssignment.school_id.in_(target_school_ids))
            .distinct()
            .all()
        ]
        if not org_ids:
            return None, {}
        sibling_ids = sorted({
            r[0] for r in db.query(OrganizationSchoolAssignment.school_id)
            .filter(OrganizationSchoolAssignment.organization_id.in_(org_ids))
            .all()
        })
        if not sibling_ids:
            return None, {}
        sib_data = load_school_data(db, sibling_ids)
    except Exception:
        return None, {}

    att_vals: List[float] = []
    uptake_vals: List[float] = []
    prep_vals: List[float] = []
    kg_vals: List[float] = []
    waste_vals: List[float] = []

    for sd in sib_data.values():
        for _, rate in sd.daily_rates(before=start):
            att_vals.append(rate)
        for rec in sd.waste_records(before=start):
            waste_vals.append(rec["waste_rate"])
            if rec.get("present_est") and rec["present_est"] > 0:
                uptake_vals.append(rec["served"] / rec["present_est"])
            if rec.get("prep_ratio"):
                prep_vals.append(rec["prep_ratio"])
            if rec.get("leftover_kg") and rec["leftover_kg"] > 0 and rec.get("wasted", 0) >= 5:
                kg_vals.append(rec["leftover_kg"] / rec["wasted"])

    org_mean_att = (sum(att_vals) / len(att_vals)) if att_vals else None
    org_priors = {
        "uptake": min(max(median(uptake_vals), 0.6), 1.1) if uptake_vals else None,
        "prep_ratio": median(prep_vals) if prep_vals else None,
        "kg_per_meal": median(kg_vals) if kg_vals else None,
        "waste_rate": (sum(waste_vals) / len(waste_vals)) if waste_vals else None,
    }
    return org_mean_att, org_priors


def _school_forecast(
    sd: SchoolData,
    att_art: dict,
    waste_art: dict,
    start: date,
    days: int,
    org_mean_att: Optional[float] = None,
    org_priors: Optional[dict] = None,
) -> dict:
    att = attendance_model.forecast(sd, att_art, start, days, org_mean_rate=org_mean_att)
    waste = waste_model.forecast(sd, waste_art, att, start, org_priors=org_priors)
    return {
        "school_id": sd.school_id,
        "school_name": sd.name,
        "enrolled_total": att["enrolled_total"],
        "attendance_basis": att["basis"],
        "attendance_history_days": att["history_days"],
        "attendance_confidence": att.get("confidence"),
        "warnings": list(dict.fromkeys(att["warnings"] + waste["warnings"])),
        "wastage": waste,
        "attendance": att["days"],
    }


def school_wastage_forecast(db: Session, school_id: int, start: date, days: int) -> dict:
    att_art, waste_art = registry.get_models(db)
    data = load_school_data(db, [school_id])
    sd = data.get(school_id) or SchoolData(school_id=school_id)
    org_mean_att, org_priors = _org_history_priors(db, [school_id], start)
    result = _school_forecast(sd, att_art, waste_art, start, days, org_mean_att=org_mean_att, org_priors=org_priors)
    result["model"] = registry.describe(waste_art)
    result["attendance_model"] = registry.describe(att_art)
    result["start_date"] = start.isoformat()
    result["days"] = days
    return result


def organization_wastage_forecast(db: Session, school_ids: List[int], start: date, days: int) -> dict:
    att_art, waste_art = registry.get_models(db)
    data = load_school_data(db, school_ids)
    org_mean_att, org_priors = _org_history_priors(db, school_ids, start)
    schools = [
        _school_forecast(
            data[sid], att_art, waste_art, start, days,
            org_mean_att=org_mean_att, org_priors=org_priors,
        )
        for sid in school_ids if sid in data
    ]

    # totals per calendar day across every school that has a prediction that day
    totals: Dict[str, dict] = {}
    for s in schools:
        for row in s["wastage"]["days"]:
            t = totals.setdefault(row["date"], {
                "date": row["date"], "weekday": row["weekday"], "schools_open": 0,
                "schools_with_waste_forecast": 0, "expected_present": 0,
                "recommended_prepared": 0, "planned_prepared": 0,
                "predicted_waste_meals": 0, "potential_savings_meals": 0,
                "predicted_leftover_kg": 0.0, "has_kg": False,
            })
            if not row["is_working_day"] or row["recommended_prepared"] is None:
                continue
            t["schools_open"] += 1
            t["expected_present"] += row["expected_present"] or 0
            t["recommended_prepared"] += row["recommended_prepared"]
            t["planned_prepared"] += row["planned_prepared"] or 0
            if row["predicted_waste_meals"] is not None:
                t["schools_with_waste_forecast"] += 1
                t["predicted_waste_meals"] += row["predicted_waste_meals"]
                t["potential_savings_meals"] += row["potential_savings_meals"] or 0
                if row["predicted_leftover_kg"] is not None:
                    t["predicted_leftover_kg"] += row["predicted_leftover_kg"]
                    t["has_kg"] = True

    daily = []
    for key in sorted(totals):
        t = totals[key]
        t["predicted_leftover_kg"] = round(t["predicted_leftover_kg"], 1) if t.pop("has_kg") else None
        daily.append(t)

    return {
        "start_date": start.isoformat(),
        "days": days,
        "model": registry.describe(waste_art),
        "attendance_model": registry.describe(att_art),
        "totals_by_day": daily,
        "schools": schools,
    }
