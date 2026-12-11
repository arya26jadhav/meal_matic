"""Tunable settings for the prediction models. Every value can be overridden
with an environment variable where it makes sense (see backend/.env)."""

import os

BACKEND_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# Where trained models are saved (joblib files).
ARTIFACT_DIR = os.getenv("ML_ARTIFACT_DIR", os.path.join(BACKEND_DIR, "ml_artifacts"))

# ---- retraining policy ---------------------------------------------------
# Models are trained automatically the first time they are needed and then
# refreshed when they are older than RETRAIN_AFTER_HOURS, or when enough new
# rows arrived. Never more often than RETRAIN_MIN_INTERVAL_MIN.
RETRAIN_AFTER_HOURS = float(os.getenv("ML_RETRAIN_HOURS", "24"))
RETRAIN_MIN_INTERVAL_MIN = float(os.getenv("ML_RETRAIN_MIN_INTERVAL_MIN", "10"))
RETRAIN_GROWTH_FRACTION = 0.20   # ...or when the data grew by 20 %
RETRAIN_GROWTH_MIN_ROWS = 10     # ...and by at least this many rows

# ---- minimum data ----------------------------------------------------------
# Below these sizes there is not enough data to validate a learned model, so
# the code falls back to a simple, transparent baseline.
MIN_ATT_TRAIN_ROWS = 40          # school-days across all schools
MIN_WASTE_TRAIN_ROWS = 30
MIN_SCHOOL_HISTORY_DAYS = 5      # a school needs this many days of its own history
MIN_SCHOOL_WASTE_RECORDS = 3

# ---- forecasting ------------------------------------------------------------
DEFAULT_ATTENDANCE_RATE = 0.85   # fallback only when a school & org have zero attendance history
DEFAULT_UPTAKE = 0.90            # fallback served / present when school & org have zero wastage history
DEFAULT_SIGMA_RATE = 0.06        # attendance-rate uncertainty when nothing better is known
MIN_SIGMA_RATE = 0.02
INTERVAL_Z = 1.28                # ~80 % prediction interval
SERVICE_LEVEL_Z = 0.84           # recommended prep covers ~80 % of likely demand
HORIZON_WIDENING = 0.08          # uncertainty grows 8 % per extra forecast day
MAX_HORIZON_DAYS = 14

VALIDATION_FRACTION = 0.25       # most recent 25 % of rows are held out to pick the model
MIN_IMPROVEMENT = 0.03           # a learned model must beat the baseline by 3 %
RANDOM_STATE = 42
