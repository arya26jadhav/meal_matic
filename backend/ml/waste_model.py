"""
Wastage prediction.

Target:  waste rate of a school on a day = (meals prepared - meals served) / meals prepared.

Inputs:  how much is prepared per student present (prep_ratio), the day's
         attendance rate, weekday / month / breaks, and the school's recent waste.
         The model is constrained so that preparing more per student can never
         predict *less* waste.

From that one model the forecast answers two questions for every coming day:

  1. If the school keeps preparing as usual (its meal plan, or its recent habit),
     how many meals will be wasted?
  2. If it prepares the recommended amount (expected demand + a safety margin),
     how much waste is avoided?
"""

from __future__ import annotations

import math
from datetime import date
from statistics import median
from typing import Dict, List, Optional

from ml import config
from ml.data import SchoolData
from ml.features import WASTE_FEATURES, WASTE_MONOTONIC, baseline_waste, waste_features
from ml.modeling import predict_one, select_and_fit, utcnow_iso, waste_candidates


# ---------------------------------------------------------------------------
# Training
# ---------------------------------------------------------------------------

def build_training_rows(schools: Dict[int, SchoolData]) -> List[dict]:
    rows: List[dict] = []
    for sd in schools.values():
        cal = sd.calendar
        prev: List[float] = []
        for rec in sd.waste_records():
            f = waste_features(prev, rec["date"], cal, rec["prep_ratio"], rec["att_rate"])
            f.update(target=rec["waste_rate"], date=rec["date"], school_id=sd.school_id)
            rows.append(f)
            prev.append(rec["waste_rate"])
    return rows


def _median(vals: List[float]) -> Optional[float]:
    vals = [v for v in vals if v is not None and not math.isnan(v)]
    return median(vals) if vals else None


def train(schools: Dict[int, SchoolData]) -> dict:
    rows = build_training_rows(schools)
    all_records = [r for sd in schools.values() for r in sd.waste_records()]

    uptake_vals = [r["served"] / r["present_est"] for r in all_records
                   if r["present_est"] and r["present_est"] > 0]
    kg_vals = [r["leftover_kg"] / r["wasted"] for r in all_records
               if r["leftover_kg"] and r["leftover_kg"] > 0 and r["wasted"] >= 5]

    uptake = _median(uptake_vals)
    artifact = {
        "kind": "wastage",
        "features": list(WASTE_FEATURES),
        "trained_at": utcnow_iso(),
        "n_samples": len(rows),
        "n_schools": len({r["school_id"] for r in rows}),
        "global_mean_waste_rate": (sum(r["target"] for r in rows) / len(rows)) if rows else None,
        "global_uptake": min(max(uptake, 0.6), 1.1) if uptake is not None else None,
        "global_prep_ratio": _median([r["prep_ratio"] for r in all_records]),
        "global_kg_per_wasted_meal": _median(kg_vals),
        "model": None,
        "model_name": "baseline",
        "model_type": "baseline",
        "sigma": 0.05,
        "metrics": {},
        "status": "ok",
        "reason": None,
    }
    if len(rows) < config.MIN_WASTE_TRAIN_ROWS:
        artifact["status"] = "insufficient_data"
        artifact["reason"] = (
            f"{len(rows)} usable wastage records found; at least {config.MIN_WASTE_TRAIN_ROWS} "
            "are needed to train the model."
        )
        return artifact

    global_mean = artifact["global_mean_waste_rate"]
    result = select_and_fit(
        rows, WASTE_FEATURES, waste_candidates(WASTE_MONOTONIC),
        baseline_fn=lambda r: baseline_waste(r, global_mean),
    )
    artifact.update(result)
    return artifact


# ---------------------------------------------------------------------------
# Forecasting
# ---------------------------------------------------------------------------

def _structural_waste(prep_ratio: float, uptake: float) -> float:
    """Waste if a fraction `uptake` of every present student eats: 1 - eaten / prepared."""
    if prep_ratio <= 0:
        return 0.0
    return min(max(1.0 - uptake / prep_ratio, 0.0), 1.0)


def forecast(sd: SchoolData, artifact: Optional[dict], att_forecast: dict, start: date,
             org_priors: Optional[dict] = None) -> dict:
    """
    Wastage forecast for one school, built on top of its attendance forecast
    (`att_forecast` is the dict returned by attendance_model.forecast).
    """
    artifact = artifact or {}
    org_priors = org_priors or {}
    cal = sd.calendar
    records = sd.waste_records(before=start)
    actual_by_day = {r["date"]: r for r in sd.waste_records()}
    n_rec = len(records)
    hist = [r["waste_rate"] for r in records]
    warnings: List[str] = []

    model = artifact.get("model")
    use_ml = model is not None
    can_predict = use_ml or n_rec >= config.MIN_SCHOOL_WASTE_RECORDS

    # --- this school's habits, falling back to org history, then global medians ----------
    up_vals = [r["served"] / r["present_est"] for r in records[-30:]
               if r["present_est"] and r["present_est"] > 0]
    if len(up_vals) >= 3:
        uptake, uptake_basis = min(max(median(up_vals), 0.6), 1.1), "school"
    elif org_priors.get("uptake") is not None:
        uptake, uptake_basis = org_priors["uptake"], "org"
    elif artifact.get("global_uptake") is not None:
        uptake, uptake_basis = artifact["global_uptake"], "all_schools"
    else:
        uptake, uptake_basis = config.DEFAULT_UPTAKE, "assumed"
    if uptake_basis != "school":
        if uptake_basis == "org":
            warnings.append(
                "Not enough wastage history for this school; demand uses the organization's historical uptake from sibling schools."
            )
        elif uptake_basis == "all_schools":
            warnings.append("Not enough wastage history for this school; demand uses a typical value from other schools.")
        else:
            warnings.append(
                f"No wastage history exists for this school or organization; fallback default ({config.DEFAULT_UPTAKE:.0%} uptake) is in use."
            )

    ratio_vals = [r["prep_ratio"] for r in records[-20:] if r["prep_ratio"]]
    if len(ratio_vals) >= 3:
        typical_ratio, ratio_basis = median(ratio_vals), "recent_practice"
    elif org_priors.get("prep_ratio"):
        typical_ratio, ratio_basis = org_priors["prep_ratio"], "org_practice"
    elif artifact.get("global_prep_ratio"):
        typical_ratio, ratio_basis = artifact["global_prep_ratio"], "all_schools_practice"
    else:
        typical_ratio, ratio_basis = None, None

    kg_vals = [r["leftover_kg"] / r["wasted"] for r in records
               if r["leftover_kg"] and r["leftover_kg"] > 0 and r["wasted"] >= 5]
    kg_per_meal = (
        median(kg_vals) if len(kg_vals) >= 3
        else (org_priors.get("kg_per_meal") if org_priors.get("kg_per_meal") is not None else artifact.get("global_kg_per_wasted_meal"))
    )

    if not can_predict:
        warnings.append(
            "Not enough wastage history yet to predict waste; showing recommended preparation only."
        )

    sigma = artifact.get("sigma") or 0.05
    if n_rec >= 8:
        recent = hist[-20:]
        m = sum(recent) / len(recent)
        sd_school = math.sqrt(sum((x - m) ** 2 for x in recent) / len(recent))
        sigma = 0.5 * sigma + 0.5 * sd_school
    sigma = max(sigma, 0.01)

    confidence = "low"
    if can_predict:
        if use_ml and n_rec >= 20:
            confidence = "high"
        elif n_rec >= 8:
            confidence = "medium"

    global_waste = artifact.get("global_mean_waste_rate")
    org_waste = org_priors.get("waste_rate")
    fallback_waste = (
        (sum(hist[-20:]) / len(hist[-20:])) if hist
        else (org_waste if org_waste is not None else (global_waste if global_waste is not None else 0.08))
    )

    # --- day by day ---------------------------------------------------------
    prev = list(hist)
    out: List[dict] = []
    for a in att_forecast["days"]:
        d = date.fromisoformat(a["date"])
        row = {
            "date": a["date"], "weekday": a["weekday"],
            "is_working_day": a["is_working_day"], "closed_reason": a["closed_reason"],
            "expected_present": a["predicted_present"],
            "expected_demand": None, "recommended_prepared": None,
            "planned_prepared": None, "prepared_basis": None,
            "predicted_waste_rate": None, "waste_rate_lower": None, "waste_rate_upper": None,
            "predicted_waste_meals": None, "predicted_leftover_kg": None,
            "waste_rate_at_recommended": None, "waste_meals_at_recommended": None,
            "potential_savings_meals": None,
            "actual_waste_rate": None, "actual_wasted_meals": None,
        }
        act = actual_by_day.get(d)
        if act:
            row["actual_waste_rate"] = round(act["waste_rate"], 4)
            row["actual_wasted_meals"] = int(round(act["wasted"]))

        present = a["predicted_present"]
        if not a["is_working_day"] or present is None or a["enrolled"] <= 0:
            out.append(row)
            continue

        att_rate = a["predicted_rate"]
        demand = present * uptake
        sigma_meals = a["sigma_rate"] * a["enrolled"] * uptake
        recommended = max(int(math.ceil(demand + config.SERVICE_LEVEL_Z * sigma_meals)), 0)
        row["expected_demand"] = int(round(demand))
        row["recommended_prepared"] = recommended

        # what the school would cook without the recommendation
        planned = sd.planned.get(d)
        if planned:
            planned_prepared, basis = float(planned), "meal_plan"
        elif typical_ratio:
            planned_prepared, basis = present * typical_ratio, ratio_basis
        else:
            planned_prepared, basis = None, None
        if planned_prepared:
            row["planned_prepared"] = int(round(planned_prepared))
            row["prepared_basis"] = basis

        if can_predict and planned_prepared and present > 0:
            ratio_bau = planned_prepared / present
            f_bau = waste_features(prev, d, cal, ratio_bau, att_rate)
            if use_ml:
                w_bau = predict_one(artifact, f_bau)
            else:
                w_bau = baseline_waste(f_bau, fallback_waste)
            w_bau = min(max(w_bau, 0.0), 1.0)

            # Waste at the recommended amount. The learned model has rarely seen schools
            # cooking this close to demand, so instead of extrapolating it we take the
            # mechanical estimate (1 - eaten / prepared) and add the extra waste the model
            # expects on this particular day beyond that mechanical estimate (rejected
            # menus, low-attendance days ...). Recommending less never adds waste.
            ratio_rec = recommended / present
            extra = min(max(w_bau - _structural_waste(ratio_bau, uptake), -0.05), 0.10)
            w_rec = _structural_waste(ratio_rec, uptake) + extra
            w_rec = min(max(w_rec, 0.0), w_bau)

            lo = max(w_bau - config.INTERVAL_Z * sigma, 0.0)
            hi = min(w_bau + config.INTERVAL_Z * sigma, 1.0)
            wasted_bau = w_bau * planned_prepared
            wasted_rec = w_rec * recommended
            row.update(
                predicted_waste_rate=round(w_bau, 4),
                waste_rate_lower=round(lo, 4),
                waste_rate_upper=round(hi, 4),
                predicted_waste_meals=int(round(wasted_bau)),
                waste_rate_at_recommended=round(w_rec, 4),
                waste_meals_at_recommended=int(round(wasted_rec)),
                potential_savings_meals=max(int(round(wasted_bau - wasted_rec)), 0),
            )
            if kg_per_meal:
                row["predicted_leftover_kg"] = round(wasted_bau * kg_per_meal, 1)
            prev.append(w_bau)
        out.append(row)

    working = [r for r in out if r["predicted_waste_meals"] is not None]
    summary = {
        "working_days": len([r for r in out if r["is_working_day"]]),
        "total_predicted_waste_meals": sum(r["predicted_waste_meals"] for r in working) if working else None,
        "total_potential_savings_meals": sum(r["potential_savings_meals"] for r in working) if working else None,
        "avg_predicted_waste_rate": (
            round(sum(r["predicted_waste_rate"] for r in working) / len(working), 4) if working else None
        ),
    }
    return {
        "status": "ok" if can_predict else "insufficient_data",
        "basis": "ml" if use_ml else ("school_recent_average" if can_predict else None),
        "confidence": confidence,
        "history_records": n_rec,
        "service_level": 0.80,
        "uptake": round(uptake, 3),
        "uptake_basis": uptake_basis,
        "warnings": warnings,
        "summary": summary,
        "days": out,
    }
