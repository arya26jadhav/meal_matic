"""Saving / loading trained models and deciding when to retrain."""

from __future__ import annotations

import os
import threading
from datetime import datetime, timezone
from typing import Dict, Optional, Tuple

import joblib
from sqlalchemy.orm import Session

from ml import attendance_model, config, waste_model
from ml.data import data_signature, load_school_data

_LOCK = threading.RLock()


def _path(kind: str) -> str:
    return os.path.join(config.ARTIFACT_DIR, f"{kind}_model.joblib")


def load(kind: str) -> Optional[dict]:
    path = _path(kind)
    if not os.path.exists(path):
        return None
    try:
        return joblib.load(path)
    except Exception:
        # e.g. saved with a different scikit-learn version -> just retrain
        return None


def save(kind: str, artifact: dict) -> None:
    os.makedirs(config.ARTIFACT_DIR, exist_ok=True)
    tmp = _path(kind) + ".tmp"
    joblib.dump(artifact, tmp)
    os.replace(tmp, _path(kind))


def _age_minutes(artifact: dict) -> float:
    try:
        trained = datetime.fromisoformat(artifact["trained_at"])
    except Exception:
        return float("inf")
    return (datetime.now(timezone.utc) - trained).total_seconds() / 60.0


def _needs_retrain(artifact: Optional[dict], signature: Dict[str, int], rows_key: str) -> bool:
    if artifact is None:
        return True
    age = _age_minutes(artifact)
    if age < config.RETRAIN_MIN_INTERVAL_MIN:
        return False
    if age > config.RETRAIN_AFTER_HOURS * 60:
        return True
    before = (artifact.get("data_signature") or {}).get(rows_key, 0)
    grew = signature.get(rows_key, 0) - before
    return grew >= max(config.RETRAIN_GROWTH_MIN_ROWS, config.RETRAIN_GROWTH_FRACTION * before)


def train_and_store(db: Session) -> Tuple[dict, dict]:
    """Train both models on every school's data and save them."""
    with _LOCK:
        schools = load_school_data(db)
        sig = data_signature(db)
        att = attendance_model.train(schools)
        waste = waste_model.train(schools)
        for art in (att, waste):
            art["data_signature"] = sig
        save("attendance", att)
        save("wastage", waste)
        return att, waste


def get_models(db: Session, force: bool = False) -> Tuple[dict, dict]:
    """Return (attendance_artifact, wastage_artifact), training first if needed."""
    with _LOCK:
        att, waste = load("attendance"), load("wastage")
        if not force:
            sig = data_signature(db)
            stale = (_needs_retrain(att, sig, "attendance_rows")
                     or _needs_retrain(waste, sig, "wastage_rows"))
            if not stale and att is not None and waste is not None:
                return att, waste
        return train_and_store(db)


def describe(artifact: Optional[dict]) -> dict:
    """The parts of an artifact that are safe and useful to show in the API."""
    if not artifact:
        return {"status": "not_trained"}
    return {
        "status": artifact.get("status", "ok"),
        "reason": artifact.get("reason"),
        "model_type": artifact.get("model_type"),
        "model_name": artifact.get("model_name"),
        "trained_at": artifact.get("trained_at"),
        "n_samples": artifact.get("n_samples"),
        "n_schools": artifact.get("n_schools"),
        "metrics": artifact.get("metrics") or {},
    }
