"""
DEMO DATA ONLY. Generates synthetic daily attendance so the attendance forecast
has enough history to train an ML model. These numbers are NOT real attendance.

Every row is written with verification_status = "demo" so it can be found and
removed later:
    python demo_attendance.py --remove          (dry run)
    python demo_attendance.py --remove --apply  (deletes demo rows)

Run from the backend folder:
    python demo_attendance.py                   dry run: shows what would be written
    python demo_attendance.py --apply           writes demo rows, then retrains
    python demo_attendance.py --apply --days 180
"""
import argparse
import math
import random
from datetime import date, timedelta

from sqlalchemy import text
from sqlalchemy.orm import sessionmaker

from database import engine

DEMO_STATUS = "demo"


def school_list(conn):
    rows = conn.execute(text(
        "SELECT DISTINCT school_id FROM enrollment ORDER BY school_id"
    )).fetchall()
    return [r[0] for r in rows]


def enrollment_for(conn, school_id):
    """Latest academic year's class strengths for one school: {grade: students}."""
    rows = conn.execute(text(
        """
        SELECT class_grade, boys_count, girls_count, academic_year
        FROM enrollment WHERE school_id = :sid
        """
    ), {"sid": school_id}).fetchall()
    if not rows:
        return {}
    latest = max(r[3] for r in rows)
    out = {}
    for grade, boys, girls, year in rows:
        if year == latest:
            out[str(grade)] = int((boys or 0) + (girls or 0))
    return out


def closed_dates(conn, school_id, start, end):
    """Dates the calendar marks as not working. Working days need no row."""
    rows = conn.execute(text(
        """
        SELECT date, day_type FROM calendar
        WHERE school_id = :sid AND date BETWEEN :s AND :e
        """
    ), {"sid": school_id, "s": start, "e": end}).fetchall()
    return {r[0] for r in rows if str(r[1]).strip().lower() not in ("working", "working day", "open")}


def existing_days(conn, school_id, start, end):
    rows = conn.execute(text(
        """
        SELECT DISTINCT date FROM attendance
        WHERE school_id = :sid AND date BETWEEN :s AND :e
        """
    ), {"sid": school_id, "s": start, "e": end}).fetchall()
    return {r[0] for r in rows}


def daily_rate(rng, base, d):
    """A realistic-looking attendance rate for one school on one day."""
    weekday_effect = {0: -0.02, 1: 0.0, 2: 0.0, 3: 0.0, 4: -0.01, 5: -0.03}.get(d.weekday(), 0.0)
    # Gentle seasonal dip in the cold months, recovers by spring.
    season = -0.01 * math.cos((d.timetuple().tm_yday / 365.0) * 2 * math.pi)
    rate = base + weekday_effect + season + rng.gauss(0, 0.02)
    return max(0.60, min(0.99, rate))


def build_rows(conn, days, seed):
    rng = random.Random(seed)
    end = date.today() - timedelta(days=1)
    start = end - timedelta(days=days - 1)
    rows = []
    summary = []

    for sid in school_list(conn):
        enr = enrollment_for(conn, sid)
        if not enr:
            summary.append((sid, "no enrollment, skipped"))
            continue

        base = rng.uniform(0.88, 0.95)
        closed = closed_dates(conn, sid, start, end)
        have = existing_days(conn, sid, start, end)

        added_days = 0
        d = start
        while d <= end:
            skip = d.weekday() == 6 or d in closed or d in have
            if not skip:
                rate = daily_rate(rng, base, d)
                for grade, strength in enr.items():
                    class_rate = max(0.55, min(1.0, rate + rng.gauss(0, 0.02)))
                    present = int(round(strength * class_rate))
                    rows.append({
                        "sid": sid, "date": d, "grade": grade,
                        "present": present, "status": DEMO_STATUS,
                    })
                added_days += 1
            d += timedelta(days=1)
        summary.append((sid, f"{added_days} school-day(s) to add, base rate {base:.1%}"))

    return rows, summary, (start, end)


def apply_rows(session, rows):
    for r in rows:
        session.execute(text(
            """
            INSERT INTO attendance (school_id, date, class_grade, present_count, verification_status)
            VALUES (:sid, :date, :grade, :present, :status)
            """
        ), r)
    session.commit()


def remove_demo(session, apply):
    n = session.execute(text(
        "SELECT COUNT(*) FROM attendance WHERE verification_status = :s"
    ), {"s": DEMO_STATUS}).scalar()
    print(f"Demo rows in the database: {n}")
    if apply:
        session.execute(text("DELETE FROM attendance WHERE verification_status = :s"), {"s": DEMO_STATUS})
        session.commit()
        print("Deleted.")
    else:
        print("Dry run. Add --apply to delete them.")


def retrain(session):
    from ml import registry
    att, waste = registry.train_and_store(session)
    print("Retrained attendance model:", att.get("status"), att.get("model_type"),
          "| samples:", att.get("n_samples"))
    m = att.get("metrics") or {}
    print("  MAE baseline:", m.get("baseline_mae_pct_points"),
          "| best candidates:", m.get("candidates_mae_pct_points"))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--days", type=int, default=150, help="how many days of history to add")
    ap.add_argument("--seed", type=int, default=7)
    ap.add_argument("--apply", action="store_true", help="actually write rows and retrain")
    ap.add_argument("--remove", action="store_true", help="remove demo rows instead of adding")
    args = ap.parse_args()

    Session = sessionmaker(bind=engine)

    if args.remove:
        with Session() as s:
            remove_demo(s, args.apply)
        return

    with engine.connect() as conn:
        rows, summary, (start, end) = build_rows(conn, args.days, args.seed)

    print(f"Window: {start} to {end}")
    for sid, msg in summary:
        print(f"  school {sid}: {msg}")
    print(f"Rows to write: {len(rows)}  (status='{DEMO_STATUS}')")

    if not args.apply:
        print("Dry run. Nothing written. Re-run with --apply to write and retrain.")
        return

    with Session() as s:
        apply_rows(s, rows)
        print("Rows written.")
        retrain(s)


if __name__ == "__main__":
    main()
