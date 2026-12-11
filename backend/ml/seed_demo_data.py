"""
OPTIONAL: fill a school with realistic *demo* attendance and wastage history so the
prediction models have something to learn from before real data has been collected.

Run from the backend folder:

    python -m ml.seed_demo_data --school-id 1 --days 90 --create-missing
    python -m ml.train                       # optional, the API also trains on demand
    python -m ml.seed_demo_data --school-id 1 --purge     # remove the demo rows again

Every demo row is tagged (attendance.verification_status = 'DEMO_SEED',
wastage.reason = 'DEMO_SEED'), real rows are never overwritten, and --purge deletes
only the tagged rows. Do not leave demo data in a production database: predictions
made from it describe the demo, not your schools.
"""

from __future__ import annotations

import argparse
import random
from datetime import date, timedelta
from typing import Dict

from sqlalchemy.orm import Session

from models import Attendance, Enrollment, Implementation, School, Wastage

MARK = "DEMO_SEED"
GRADES = ["1", "2", "3", "4", "5", "6", "7", "8"]


def _ensure_enrollment(db: Session, school_id: int, on: date, rng: random.Random) -> None:
    if db.query(Enrollment).filter(Enrollment.school_id == school_id).first():
        return
    start = on.year if on.month >= 6 else on.year - 1
    label = f"{start}-{str(start + 1)[-2:]}"
    for g in GRADES:
        boys, girls = rng.randint(18, 32), rng.randint(18, 32)
        db.add(Enrollment(school_id=school_id, academic_year=label, class_grade=g,
                          age_group=None, boys_count=boys, girls_count=girls))
    db.flush()


def _ensure_implementation(db: Session, school_id: int) -> Implementation:
    impl = db.query(Implementation).filter(Implementation.school_id == school_id).first()
    if not impl:
        impl = Implementation(school_id=school_id)
        db.add(impl)
        db.flush()
    return impl


def purge(db: Session, school_id: int) -> Dict[str, int]:
    impl_ids = [i.implementation_id for i in
                db.query(Implementation).filter(Implementation.school_id == school_id).all()]
    a = db.query(Attendance).filter(Attendance.school_id == school_id,
                                    Attendance.verification_status == MARK).delete()
    w = 0
    if impl_ids:
        w = db.query(Wastage).filter(Wastage.implementation_id.in_(impl_ids),
                                     Wastage.reason == MARK).delete(synchronize_session=False)
    db.commit()
    return {"attendance_deleted": a, "wastage_deleted": w}


def generate(db: Session, school_id: int, days: int = 90, end: date | None = None,
             seed: int = 7, create_missing: bool = False) -> Dict[str, int]:
    rng = random.Random(seed)
    end = end or date.today()

    if not db.query(School).filter(School.school_id == school_id).first():
        raise SystemExit(f"School {school_id} does not exist.")

    if create_missing:
        _ensure_enrollment(db, school_id, end, rng)
        _ensure_implementation(db, school_id)
    enroll = {e.class_grade: (e.boys_count or 0) + (e.girls_count or 0)
              for e in db.query(Enrollment).filter(Enrollment.school_id == school_id).all()}
    impl = db.query(Implementation).filter(Implementation.school_id == school_id).first()
    if not enroll:
        raise SystemExit("This school has no enrollment rows. Upload enrollment first, or use --create-missing.")
    if not impl:
        raise SystemExit("This school has no implementation record. Use --create-missing to create one.")

    have_att = {r.date for r in db.query(Attendance.date).filter(Attendance.school_id == school_id).all()}
    have_waste = {r.date for r in db.query(Wastage.date)
                  .filter(Wastage.implementation_id == impl.implementation_id).all()}

    noise, last_open = 0.0, None
    n_att = n_waste = 0
    for offset in range(days - 1, -1, -1):
        d = end - timedelta(days=offset)
        if d.weekday() == 6:                       # Sunday
            continue
        if d.weekday() == 5 and rng.random() < 0.6:   # most Saturdays closed
            continue
        if rng.random() < 0.05:                    # an occasional unplanned closure
            continue

        base = 0.89
        base += {0: -0.035, 4: -0.02, 5: -0.03}.get(d.weekday(), 0.0)
        base += -0.03 if d.month in (7, 8) else 0.0        # monsoon
        if last_open is not None and (d - last_open).days >= 3:
            base -= 0.05                                    # first day back after a break
        noise = 0.6 * noise + rng.gauss(0, 0.02)
        rate = min(max(base + noise, 0.55), 0.99)
        last_open = d

        total_present = 0
        for g, size in enroll.items():
            present = int(round(min(size, max(0, size * (rate + rng.gauss(0, 0.02))))))
            total_present += present
            if d not in have_att:
                db.add(Attendance(school_id=school_id, date=d, class_grade=g,
                                  present_count=present, verification_status=MARK))
                n_att += 1

        if d not in have_waste:
            prep_ratio = min(max(rng.gauss(1.10, 0.05), 1.0), 1.25)
            uptake = min(max(rng.gauss(0.95, 0.02), 0.85), 1.0)
            if rng.random() < 0.06:                         # a menu the children did not like
                uptake -= rng.uniform(0.08, 0.18)
            prepared = round(total_present * prep_ratio)
            served = min(prepared, round(total_present * uptake))
            wasted = max(prepared - served, 0)
            kg = round(wasted * max(rng.gauss(0.22, 0.03), 0.1), 1)
            db.add(Wastage(implementation_id=impl.implementation_id, date=d,
                           prepared_quantity=prepared, served_quantity=served,
                           leftover_quantity=kg, reason=MARK))
            n_waste += 1

    db.commit()
    return {"attendance_rows_added": n_att, "wastage_rows_added": n_waste}


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--school-id", type=int, required=True)
    ap.add_argument("--days", type=int, default=90)
    ap.add_argument("--create-missing", action="store_true",
                    help="create demo enrollment / implementation rows if the school has none")
    ap.add_argument("--purge", action="store_true", help="delete previously seeded demo rows")
    args = ap.parse_args()

    from database import SessionLocal
    db = SessionLocal()
    try:
        result = purge(db, args.school_id) if args.purge else generate(
            db, args.school_id, args.days, create_missing=args.create_missing)
    finally:
        db.close()
    print(result)


if __name__ == "__main__":
    main()
