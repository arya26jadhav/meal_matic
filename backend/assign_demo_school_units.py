"""Assign the demo schools that have no district to real districts, spread evenly.

Each school goes to the next state in turn, then to the next district within that state.
Schools that already have a district are not changed.

Put this file in the backend folder and run it from there:
  python assign_demo_school_units.py          # preview only, nothing is saved
  python assign_demo_school_units.py --apply  # save to the database
"""
import sys
from collections import Counter

from database import SessionLocal
from models import School
from government_common import UnitTree


def main():
    apply = "--apply" in sys.argv
    db = SessionLocal()
    try:
        tree = UnitTree(db)
        units = list(tree.units.values())

        states = sorted(
            [u for u in units if (u.unit_type or "").upper() == "STATE"],
            key=lambda u: u.unit_id,
        )
        districts_by_state = {
            s.unit_id: sorted(
                [d for d in units if (d.unit_type or "").upper() == "DISTRICT" and d.parent_unit_id == s.unit_id],
                key=lambda d: d.unit_id,
            )
            for s in states
        }
        states = [s for s in states if districts_by_state[s.unit_id]]
        if not states:
            print("No states with districts found. Check the administrative units table.")
            return

        schools = (
            db.query(School)
            .filter(School.unit_id.is_(None))
            .order_by(School.school_id)
            .all()
        )
        print(f"Schools with no district: {len(schools)}")
        print(f"States used: {len(states)}")

        plan = Counter()
        for i, school in enumerate(schools):
            state = states[i % len(states)]
            districts = districts_by_state[state.unit_id]
            district = districts[(i // len(states)) % len(districts)]
            school.unit_id = district.unit_id
            plan[(state.unit_name, district.unit_name)] += 1

        print("Planned split:")
        for (state_name, district_name), n in sorted(plan.items()):
            print(f"  {state_name} / {district_name}: {n}")

        if apply:
            db.commit()
            print("Saved.")
        else:
            db.rollback()
            print("Preview only. Run with --apply to save.")
    finally:
        db.close()


if __name__ == "__main__":
    main()
