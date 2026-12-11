"""
Import REAL records from CSV files (e.g. exported from registers or Excel) into attendance / wastage.

    python -m ml.import_real_data --attendance att.csv --wastage waste.csv [--yes]

att.csv   columns: school_id, date (YYYY-MM-DD or DD-MM-YYYY), class_grade, present_count
waste.csv columns: school_id, date, prepared, served, leftover_kg   (leftover_kg optional)

Existing rows for the same school/date(/class) are left alone, so it is safe to re-run.
Imported rows are tagged verification_status = 'IMPORTED'. Use `python -m ml.train` afterwards.
"""
import argparse
import csv
from datetime import date, datetime

from sqlalchemy import select


def _d(s: str) -> date:
    for f in ("%Y-%m-%d", "%d-%m-%Y", "%d/%m/%Y"):
        try:
            return datetime.strptime(s.strip(), f).date()
        except ValueError:
            pass
    raise ValueError(f"unrecognised date: {s!r}")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--attendance")
    ap.add_argument("--wastage")
    ap.add_argument("--yes", action="store_true")
    a = ap.parse_args()
    from database import SessionLocal, engine
    from models import Attendance, Implementation, Wastage
    from ml.seed_synthetic import Writer

    print(f"Database: {engine.url.render_as_string(hide_password=True)}")
    if not a.yes and input("Import into this database? [y/N] ").lower() != "y":
        return
    db = SessionLocal()
    w = Writer(db)
    try:
        if a.attendance:
            have = {(r[0], r[1], str(r[2])) for r in db.execute(select(Attendance.school_id, Attendance.date, Attendance.class_grade))}
            rows, bad = [], 0
            for r in csv.DictReader(open(a.attendance, newline="", encoding="utf-8-sig")):
                try:
                    k = (int(r["school_id"]), _d(r["date"]), str(r["class_grade"]).strip())
                    if k in have:
                        continue
                    have.add(k)
                    rows.append({"school_id": k[0], "date": k[1], "class_grade": k[2],
                                 "present_count": int(float(r["present_count"])), "verification_status": "IMPORTED"})
                except (KeyError, ValueError):
                    bad += 1
            w.many(Attendance, rows)
            print(f"attendance: {len(rows)} added, {bad} unreadable rows skipped")
        if a.wastage:
            impl = {r[1]: r[0] for r in db.execute(select(Implementation.implementation_id, Implementation.school_id))}
            have = {(r[0], r[1]) for r in db.execute(select(Wastage.implementation_id, Wastage.date))}
            rows, bad = [], 0
            for r in csv.DictReader(open(a.wastage, newline="", encoding="utf-8-sig")):
                try:
                    sid = int(r["school_id"])
                    if sid not in impl:
                        impl[sid] = w.ids(Implementation, [{"school_id": sid}])[0]
                    k = (impl[sid], _d(r["date"]))
                    if k in have:
                        continue
                    have.add(k)
                    kg = r.get("leftover_kg")
                    rows.append({"implementation_id": k[0], "date": k[1], "prepared_quantity": float(r["prepared"]),
                                 "served_quantity": float(r["served"]),
                                 "leftover_quantity": float(kg) if kg not in (None, "") else None, "reason": "IMPORTED"})
                except (KeyError, ValueError):
                    bad += 1
            w.many(Wastage, rows)
            print(f"wastage: {len(rows)} added, {bad} unreadable rows skipped")
        db.commit()
    finally:
        db.close()


if __name__ == "__main__":
    main()
