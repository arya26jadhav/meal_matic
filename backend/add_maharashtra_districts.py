"""
Adds the 36 districts of Maharashtra to administrative_unit, under the state unit,
so they appear in the State / District dropdowns. Also points the Satara school
at the Satara district.

Run from the backend folder:
    python add_maharashtra_districts.py            dry run, shows what would change
    python add_maharashtra_districts.py --apply    writes the changes
"""
import argparse

from sqlalchemy import text

from database import engine

DISTRICTS = [
    "Ahilyanagar", "Akola", "Amravati", "Chhatrapati Sambhajinagar", "Beed",
    "Bhandara", "Buldhana", "Chandrapur", "Dharashiv", "Dhule", "Gadchiroli",
    "Gondia", "Hingoli", "Jalgaon", "Jalna", "Kolhapur", "Latur", "Mumbai City",
    "Mumbai Suburban", "Nagpur", "Nanded", "Nandurbar", "Nashik", "Palghar",
    "Parbhani", "Pune", "Raigad", "Ratnagiri", "Sangli", "Satara", "Sindhudurg",
    "Solapur", "Thane", "Wardha", "Washim", "Yavatmal",
]


def norm(name):
    s = (name or "").strip().lower()
    return s[:-len(" district")].strip() if s.endswith(" district") else s


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--apply", action="store_true")
    args = ap.parse_args()

    with engine.begin() as conn:
        states = conn.execute(text(
            "SELECT unit_id, unit_name FROM administrative_unit "
            "WHERE unit_type = 'STATE' AND unit_name ILIKE '%maharashtra%'"
        )).fetchall()
        if len(states) != 1:
            print("Expected one Maharashtra STATE unit, found:", states)
            return
        state_id = states[0][0]
        print(f"State unit: {states[0][1]} (id {state_id})")

        existing = conn.execute(text(
            "SELECT unit_id, unit_name FROM administrative_unit "
            "WHERE unit_type = 'DISTRICT' AND parent_unit_id = :sid"
        ), {"sid": state_id}).fetchall()
        have = {norm(n): uid for uid, n in existing}
        print(f"Districts already under Maharashtra: {len(existing)}")
        for uid, n in existing:
            print(f"   {uid}: {n}")

        to_add = [d for d in DISTRICTS if norm(d) not in have]
        print(f"Districts to add: {len(to_add)}")
        for d in to_add:
            print("   +", d)

        if args.apply:
            for d in to_add:
                conn.execute(text(
                    "INSERT INTO administrative_unit (unit_name, unit_type, parent_unit_id) "
                    "VALUES (:n, 'DISTRICT', :p)"
                ), {"n": d, "p": state_id})
            print("Districts added.")

        # Satara school: point it at the Satara district unit.
        satara = conn.execute(text(
            "SELECT unit_id FROM administrative_unit "
            "WHERE unit_type = 'DISTRICT' AND parent_unit_id = :sid AND unit_name ILIKE 'satara%'"
        ), {"sid": state_id}).fetchall()
        if args.apply:
            # Re-read ids after inserts.
            satara = conn.execute(text(
                "SELECT unit_id FROM administrative_unit "
                "WHERE unit_type = 'DISTRICT' AND parent_unit_id = :sid AND unit_name ILIKE 'satara%'"
            ), {"sid": state_id}).fetchall()
        schools = conn.execute(text(
            "SELECT school_id, school_name, unit_id, location FROM school "
            "WHERE school_name ILIKE '%satara%'"
        )).fetchall()
        for sid, name, unit, loc in schools:
            print(f"School {sid} '{name}': unit_id now {unit}, location '{loc}'")
        if satara and schools and args.apply:
            new_unit = satara[0][0]
            for sid, name, unit, loc in schools:
                conn.execute(text("UPDATE school SET unit_id = :u WHERE school_id = :s"),
                             {"u": new_unit, "s": sid})
                print(f"   set school {sid} unit_id to {new_unit} (Satara)")
        elif not args.apply:
            print("Dry run. Re-run with --apply to write the changes.")


if __name__ == "__main__":
    main()
