"""
Model selection shared by the attendance and wastage models.

For each model we compare a few candidates against a simple baseline on the
most recent slice of history (a time-ordered hold-out, so the model is always
tested on days it has not seen and that come after its training days).
A learned model is only used if it clearly beats the baseline; otherwise the
baseline is used and the API says so.
"""

from __future__ import annotations

import math
from datetime import datetime, timezone
from typing import Callable, Dict, List

import numpy as np
import pandas as pd
from sklearn.ensemble import HistGradientBoostingRegressor, RandomForestRegressor
from sklearn.impute import SimpleImputer
from sklearn.linear_model import Ridge
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

from ml import config


def utcnow_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def frame(rows: List[dict], features: List[str]) -> pd.DataFrame:
    return pd.DataFrame(rows)[features].astype(float)


def attendance_candidates() -> Dict[str, object]:
    rs = config.RANDOM_STATE
    return {
        "ridge": make_pipeline(SimpleImputer(strategy="median"), StandardScaler(), Ridge(alpha=3.0)),
        "gradient_boosting": HistGradientBoostingRegressor(
            max_depth=3, learning_rate=0.06, max_iter=150, min_samples_leaf=8,
            l2_regularization=1.0, random_state=rs),
        "random_forest": make_pipeline(
            SimpleImputer(strategy="median"),
            RandomForestRegressor(n_estimators=200, min_samples_leaf=4, max_features=0.7,
                                  random_state=rs, n_jobs=1)),
    }


def waste_candidates(monotonic_cst: List[int]) -> Dict[str, object]:
    rs = config.RANDOM_STATE
    return {
        "gradient_boosting_shallow": HistGradientBoostingRegressor(
            max_depth=2, learning_rate=0.06, max_iter=150, min_samples_leaf=6,
            l2_regularization=1.0, monotonic_cst=monotonic_cst, random_state=rs),
        "gradient_boosting": HistGradientBoostingRegressor(
            max_depth=3, learning_rate=0.06, max_iter=150, min_samples_leaf=8,
            l2_regularization=1.0, monotonic_cst=monotonic_cst, random_state=rs),
    }


def select_and_fit(rows: List[dict], features: List[str], candidates: Dict[str, object],
                   baseline_fn: Callable[[dict], float]) -> dict:
    """
    rows: dicts holding every feature plus 'target' and 'date'.
    Returns {'model', 'model_name', 'model_type', 'sigma', 'metrics'}.
    """
    rows = sorted(rows, key=lambda r: r["date"])
    n = len(rows)
    n_val = max(10, int(round(n * config.VALIDATION_FRACTION)))
    train_rows, val_rows = rows[:-n_val], rows[-n_val:]

    X_tr, y_tr = frame(train_rows, features), np.array([r["target"] for r in train_rows])
    X_va, y_va = frame(val_rows, features), np.array([r["target"] for r in val_rows])

    base_pred = np.array([baseline_fn(r) for r in val_rows], dtype=float)
    scores = {"baseline": float(np.mean(np.abs(y_va - base_pred)))}
    preds = {"baseline": base_pred}

    for name, est in candidates.items():
        try:
            est.fit(X_tr, y_tr)
            preds[name] = np.clip(est.predict(X_va), 0.0, 1.0)
            scores[name] = float(np.mean(np.abs(y_va - preds[name])))
        except Exception:  # a candidate failing must never break training
            continue

    learned = {k: v for k, v in scores.items() if k != "baseline"}
    best_name, use_ml = "baseline", False
    if learned:
        best_name = min(learned, key=learned.get)
        use_ml = learned[best_name] < scores["baseline"] * (1.0 - config.MIN_IMPROVEMENT)
    chosen = best_name if use_ml else "baseline"

    residual = y_va - preds[chosen]
    rmse = float(math.sqrt(np.mean(residual ** 2)))

    model = None
    if use_ml:  # refit the winner on all history before saving it
        model = candidates[best_name]
        model.fit(frame(rows, features), np.array([r["target"] for r in rows]))

    base_mae = scores["baseline"]
    return {
        "model": model,
        "model_name": chosen,
        "model_type": "ml" if use_ml else "baseline",
        "sigma": max(rmse, config.MIN_SIGMA_RATE),
        "metrics": {
            "mae_pct_points": round(scores[chosen] * 100, 2),
            "baseline_mae_pct_points": round(base_mae * 100, 2),
            "rmse_pct_points": round(rmse * 100, 2),
            "improvement_over_baseline_pct": round((base_mae - scores[chosen]) / base_mae * 100, 1) if base_mae > 0 else 0.0,
            "n_train": len(train_rows),
            "n_validation": len(val_rows),
            "candidates_mae_pct_points": {k: round(v * 100, 2) for k, v in scores.items()},
        },
    }


def predict_one(artifact: dict, feats: dict) -> float:
    """Run a fitted model on one feature dict (the artifact must contain a model)."""
    X = pd.DataFrame([feats])[artifact["features"]].astype(float)
    return float(np.clip(artifact["model"].predict(X)[0], 0.0, 1.0))
