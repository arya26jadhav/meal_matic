"""
Retrain the models from the command line (run from the backend folder):

    python -m ml.train

The API also trains automatically when needed, so this is optional. Useful after
a large data import, or to see the validation scores.
"""

import json

from database import SessionLocal
from ml import registry


def main() -> None:
    db = SessionLocal()
    try:
        att, waste = registry.train_and_store(db)
    finally:
        db.close()
    print("Attendance model:")
    print(json.dumps(registry.describe(att), indent=2, default=str))
    print("\nWastage model:")
    print(json.dumps(registry.describe(waste), indent=2, default=str))
    print("\nSaved to the ml_artifacts folder.")


if __name__ == "__main__":
    main()
