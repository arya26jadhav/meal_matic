"""Import government nutrition norms into the tables the meal planner reads.

  --stage  stage_norms.csv          -> meal_nutrition_target          (calories, protein per school stage)
  --micro  micronutrient_norms.csv  -> nutrition_micronutrient_norm   (iron, calcium per age bracket and gender)

Run from the backend folder with the venv active:
  python import_norms.py --stage stage_norms.csv                       # check only, nothing saved
  python import_norms.py --stage stage_norms.csv --micro micronutrient_norms.csv --apply

Each saved row becomes the active one. The older active row for the same stage (or age bracket and
gender) is marked 'superseded', which the planner already ignores, so the history is kept.
"""
import argparse

from database import SessionLocal
from models import MealNutritionTarget, NutritionMicronutrientNorm
from norm_rules import ACTIVE, micro_row, parse_norm_csv, stage_row


def read(path, builder):
    with open(path, encoding="utf-8-sig", newline="") as f:
        return parse_norm_csv(f, builder, path)


def save(stage_rows, micro_rows, apply):
    db = SessionLocal()
    try:
        for s in stage_rows:
            db.query(MealNutritionTarget).filter(
                MealNutritionTarget.school_stage == s["school_stage"],
                MealNutritionTarget.scheme_name == s["scheme_name"],
                MealNutritionTarget.status != "superseded",
            ).update({"status": "superseded"}, synchronize_session=False)
            db.add(MealNutritionTarget(**s, status=ACTIVE))
        for m in micro_rows:
            db.query(NutritionMicronutrientNorm).filter(
                NutritionMicronutrientNorm.age_bracket == m["age_bracket"],
                NutritionMicronutrientNorm.gender == m["gender"],
                NutritionMicronutrientNorm.scheme_name == m["scheme_name"],
                NutritionMicronutrientNorm.status != "superseded",
            ).update({"status": "superseded"}, synchronize_session=False)
            db.add(NutritionMicronutrientNorm(**m, status=ACTIVE))
        if apply:
            db.commit()
        else:
            db.rollback()
    finally:
        db.close()


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--stage", help="stage_norms.csv")
    p.add_argument("--micro", help="micronutrient_norms.csv")
    p.add_argument("--apply", action="store_true", help="save to the database (default: check only)")
    args = p.parse_args()
    if not args.stage and not args.micro:
        p.print_help()
        return

    stage_rows, micro_rows, errors = [], [], []
    if args.stage:
        rows, errs = read(args.stage, stage_row)
        stage_rows, errors = rows, errors + errs
    if args.micro:
        rows, errs = read(args.micro, micro_row)
        micro_rows, errors = rows, errors + errs

    if errors:
        print("Fix these rows first (nothing was saved):")
        for e in errors:
            print("  " + e)
        return

    print(f"Stage norms ready: {len(stage_rows)}")
    for s in stage_rows:
        print(f"  {s['school_stage']:<14} calories {s['calories_kcal']}  protein {s['protein_g']} g  "
              f"iron {s['iron_mg']}  calcium {s['calcium_mg']}  ({s['source_url']})")
    print(f"Micronutrient norms ready: {len(micro_rows)}")
    for m in micro_rows:
        print(f"  {m['age_bracket']:<6} {m['gender']:<6} iron meal {m['iron_meal_mg']} mg  "
              f"calcium meal {m['calcium_meal_mg']} mg  share {m['meal_share']}")

    save(stage_rows, micro_rows, args.apply)
    print("Saved." if args.apply else "Preview only. Add --apply to save.")


if __name__ == "__main__":
    main()
