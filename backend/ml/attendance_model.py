"""
Attendance prediction.

Target:  attendance rate of a school on a day = students present / students enrolled.
         (A rate, not a head-count, so one model can learn from schools of very
         different sizes. The count is rate x enrolled.)

Inputs:  weekday, month, distance from holidays / breaks, and the school's own
         recent rates (yesterday, 5-day and 20-day averages, same weekday last week ...).

The model is trained on every school's history together, then applied to one
school at a time, feeding its own recent attendance in.
"""

from __future__ import annotations

import math
from datetime import date, timedelta
from typing import Dict, List, Optional

from ml import config
from ml.data import SchoolData
from ml.features import ATT_FEATURES, att_features, baseline_rate
from ml.modeling import (
    attendance_candidates, predict_one, select_and_fit, utcnow_iso,
)


def build_training_rows(schools: Dict[int, SchoolData]) -> List[dict]:
    rows: List[dict] = []
    for sd in schools.values():
        cal = sd.calendar
        prev: List[tuple] = []
        for d, rate in sd.daily_rates():
            if prev:  # the first record of a school has no history to learn from
                f = att_features(prev, d, cal)
                f.update(target=rate, date=d, school_id=sd.school_id)
                rows.append(f)
            prev.append((d, rate))
    return rows


def train(schools: Dict[int, SchoolData]) -> dict:
    rows = build_training_rows(schools)
    artifact = {
        "kind": "attendance",
        "features": list(ATT_FEATURES),
        "trained_at": utcnow_iso(),
        "n_samples": len(rows),
        "n_schools": len({r["school_id"] for r in rows}),
        "global_mean_rate": (sum(r["target"] for r in rows) / len(rows)) if rows else None,
        "model": None,
        "model_name": "baseline",
        "model_type": "baseline",
        "sigma": config.DEFAULT_SIGMA_RATE,
        "metrics": {},
        "status": "ok",
        "reason": None,
    }
    if len(rows) < config.MIN_ATT_TRAIN_ROWS:
        artifact["status"] = "insufficient_data"
        artifact["reason"] = (
            f"{len(rows)} usable attendance days found; at least {config.MIN_ATT_TRAIN_ROWS} "
            "are needed to train the model. Using a simple recent-average estimate meanwhile."
        )
        return artifact

    global_mean = artifact["global_mean_rate"]
    result = select_and_fit(
        rows, ATT_FEATURES, attendance_candidates(),
        baseline_fn=lambda r: baseline_rate(r, global_mean),
    )
    artifact.update(result)
    return artifact


def forecast(sd: SchoolData, artifact: Optional[dict], start: date, days: int,
             org_mean_rate: Optional[float] = None) -> dict:
    """Forecast `days` days starting at `start` for one school."""
    artifact = artifact or {}
    cal = sd.calendar
    history = sd.daily_rates(before=start)          # only what is known before the forecast starts
    known_rates = [r for _, r in history]
    actual_by_day = {d: r for d, r in sd.daily_rates()}

    global_mean = artifact.get("global_mean_rate")
    warnings: List[str] = []

    # --- which estimator applies to this school? -------------------------
    have_history = len(history) >= config.MIN_SCHOOL_HISTORY_DAYS
    model = artifact.get("model")
    use_ml = bool(model is not None and have_history)

    if have_history:
        fallback = sum(known_rates[-20:]) / len(known_rates[-20:])
        basis = "ml" if use_ml else "school_recent_average"
    elif known_rates:
        fallback = sum(known_rates) / len(known_rates)
        basis = "school_recent_average"
        warnings.append(
            f"Only {len(history)} day(s) of attendance recorded; forecast is a rough recent average."
        )
    elif org_mean_rate is not None:
        fallback, basis = org_mean_rate, "org_average"
        warnings.append(
            "No attendance recorded for this school yet; using the organization's historical average from sibling schools."
        )
    elif global_mean is not None:
        fallback, basis = global_mean, "all_schools_average"
        warnings.append("No attendance recorded for this school yet; using the average of other schools.")
    else:
        fallback, basis = config.DEFAULT_ATTENDANCE_RATE, "assumed"
        warnings.append(
            f"No attendance history exists for this school or organization; fallback default ({config.DEFAULT_ATTENDANCE_RATE:.0%}) is in use."
        )

    if sd.enrolled_total(start) <= 0:
        warnings.append("No enrollment data uploaded; attendance counts cannot be calculated.")

    # --- uncertainty ------------------------------------------------------
    sigma = artifact.get("sigma") or config.DEFAULT_SIGMA_RATE
    if len(known_rates) >= 8:
        recent = known_rates[-20:]
        m = sum(recent) / len(recent)
        school_std = math.sqrt(sum((x - m) ** 2 for x in recent) / len(recent))
        sigma = 0.5 * sigma + 0.5 * school_std
    sigma = max(sigma, config.MIN_SIGMA_RATE)

    confidence = "low"
    if basis == "ml" and len(history) >= 30:
        confidence = "high"
    elif basis in ("ml", "school_recent_average") and len(history) >= 10:
        confidence = "medium"

    # --- day by day (recursive: each predicted day feeds the next) ---------
    prev = list(history)
    out: List[dict] = []
    step = 0
    for i in range(days):
        d = start + timedelta(days=i)
        working, why_closed = cal.is_working(d)
        enrolled = sd.enrolled_total(d)
        row = {
            "date": d.isoformat(),
            "weekday": d.strftime("%a"),
            "is_working_day": working,
            "closed_reason": why_closed,
            "enrolled": enrolled,
            "predicted_rate": None, "predicted_present": None,
            "lower": None, "upper": None,
            "actual_present": None,
        }
        if d in actual_by_day and enrolled:
            row["actual_present"] = int(round(actual_by_day[d] * enrolled))
        if not working:
            out.append(row)
            continue

        step += 1
        feats = att_features(prev, d, cal)
        rate = predict_one(artifact, feats) if use_ml else baseline_rate(feats, fallback)
        rate = min(max(rate, 0.0), 1.0)
        prev.append((d, rate))

        s = sigma * (1.0 + config.HORIZON_WIDENING * (step - 1))
        lo = max(rate - config.INTERVAL_Z * s, 0.0)
        hi = min(rate + config.INTERVAL_Z * s, 1.0)
        row.update(
            predicted_rate=round(rate, 4),
            predicted_present=int(round(rate * enrolled)),
            lower=int(round(lo * enrolled)),
            upper=int(round(hi * enrolled)),
            sigma_rate=round(s, 4),
        )
        out.append(row)

    return {
        "basis": basis,
        "confidence": confidence,
        "history_days": len(history),
        "enrolled_total": sd.enrolled_total(start),
        "warnings": warnings,
        "days": out,
    }
