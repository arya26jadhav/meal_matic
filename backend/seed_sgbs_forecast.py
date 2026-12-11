"""
Seeds enrollment, attendance and wastage history for the schools assigned to one
organization (SGBS Unnati Foundation, organization_id = 3 by default), so the
Wastage Forecast has data to calculate from.

- Only schools in organization_school_assignment for ORG_ID are touched.
- Existing rows are skipped (checked per school / date / class), nothing is overwritten.
- Academic year, class grades, age group and attendance status are copied from rows
  already in the database, so the new data matches the existing format.
- Weekdays only; weekends are skipped, like the forecast expects.
- ASSUMPTION: wastage quantities are in kg, and the prepared amount is about 150 g per
  student. Check this against your existing wastage rows before relying on the numbers.

Usage (from the backend folder, with your venv active):
    python seed_sgbs_forecast.py            # dry run, nothing written
    python seed_sgbs_forecast.py --apply    # writes and commits

Back up first:
    pg_dump -U <user> -d school_meal_db -F c -f backup_before_seed.dump
"""
import hashlib
import sys
from datetime import date, timedelta

from sqlalchemy import text

from database import engine

APPLY = "--apply" in sys.argv
ORG_ID = 3          # SGBS Unnati Foundation
DAYS = 90         # weekdays of history to create
KG_PER_STUDENT = 0.15


def rnd(seed, lo, hi):
    h = int(hashlib.md5(str(seed).encode()).hexdigest()[:8], 16)
    return lo + h % (hi - lo + 1)


def weekdays_back(n):
    d = date.today() - timedelta(days=1)
    out = []
    while len(out) < n:
        if d.weekday() < 5:
            out.append(d)
        d -= timedelta(days=1)
    return list(reversed(out))


def most_common(conn, sql):
    row = conn.execute(text(sql)).first()
    return row[0] if row else None


def main():
    mode = "APPLY" if APPLY else "DRY RUN (nothing will be written)"
    print(f"Mode: {mode}\n")

    with engine.connect() as conn:
        trans = conn.begin()
        try:
            # ---- which schools ----
            school_ids = [r[0] for r in conn.execute(
                text("SELECT school_id FROM organization_school_assignment WHERE organization_id = :o ORDER BY school_id"),
                {"o": ORG_ID},
            )]
            if not school_ids:
                raise SystemExit(f"No schools assigned to organization {ORG_ID}. Nothing to do.")
            print(f"Schools assigned to organization {ORG_ID}: {school_ids}")

            # one implementation per school (the wastage table links to implementation_id)
            impl = {r.school_id: r.implementation_id for r in conn.execute(
                text("""SELECT DISTINCT ON (school_id) school_id, implementation_id
                        FROM implementation WHERE school_id = ANY(:ids)
                        ORDER BY school_id, implementation_id"""),
                {"ids": school_ids},
            )}
            missing_impl = [s for s in school_ids if s not in impl]
            if missing_impl:
                print(f"  WARNING: no implementation row for school(s) {missing_impl}; wastage will be skipped for them.")

            # ---- values copied from existing data ----
            academic_year = most_common(conn,
                "SELECT academic_year FROM enrollment GROUP BY academic_year ORDER BY COUNT(*) DESC LIMIT 1")
            age_group = most_common(conn,
                "SELECT age_group FROM enrollment WHERE age_group IS NOT NULL GROUP BY age_group ORDER BY COUNT(*) DESC LIMIT 1")
            grades = [r[0] for r in conn.execute(text(
                "SELECT DISTINCT class_grade FROM enrollment WHERE class_grade IS NOT NULL ORDER BY class_grade LIMIT 6"))]
            att_status = most_common(conn,
                "SELECT verification_status FROM attendance WHERE verification_status IS NOT NULL GROUP BY verification_status ORDER BY COUNT(*) DESC LIMIT 1")
            wastage_reason = most_common(conn,
                "SELECT reason FROM wastage WHERE reason IS NOT NULL GROUP BY reason ORDER BY COUNT(*) DESC LIMIT 1")

            print(f"Academic year: {academic_year}")
            print(f"Age group: {age_group}")
            print(f"Class grades: {grades}")
            print(f"Attendance status: {att_status}")
            print(f"Wastage reason: {wastage_reason}\n")

            if not academic_year or not grades:
                raise SystemExit("Could not read academic year / class grades from the enrollment table. Stopping.")
            if not att_status:
                att_status = "VERIFIED"
                print("  NOTE: no attendance status in the database; using 'VERIFIED'.\n")

            days = weekdays_back(DAYS)
            counts = {"enrollment": 0, "attendance": 0, "wastage": 0}

            for school_id in school_ids:
                print(f"School {school_id}:")
                # ---- enrollment (one row per class) ----
                class_totals = {}
                for gi, grade in enumerate(grades):
                    exists = conn.execute(text(
                        "SELECT 1 FROM enrollment WHERE school_id = :s AND academic_year = :y AND class_grade = :g"),
                        {"s": school_id, "y": academic_year, "g": grade}).first()
                    boys = rnd(f"{school_id}-{gi}-b", 18, 28)
                    girls = rnd(f"{school_id}-{gi}-g", 16, 26)
                    class_totals[grade] = boys + girls
                    if exists:
                        continue
                    counts["enrollment"] += 1
                    print(f"  enrollment: grade {grade}, boys {boys}, girls {girls}")
                    if APPLY:
                        conn.execute(text("""
                            INSERT INTO enrollment (school_id, academic_year, class_grade, age_group, boys_count, girls_count)
                            VALUES (:s, :y, :g, :a, :b, :gi)"""),
                            {"s": school_id, "y": academic_year, "g": grade, "a": age_group, "b": boys, "gi": girls})

                school_total = sum(class_totals.values())

                for d in days:
                    for grade in grades:
                        exists = conn.execute(text(
                            "SELECT 1 FROM attendance WHERE school_id = :s AND date = :d AND class_grade = :g"),
                            {"s": school_id, "d": d, "g": grade}).first()
                        if exists:
                            continue
                        present = round(class_totals[grade] * rnd(f"{school_id}-{d}-{grade}-a", 85, 95) / 100)
                        counts["attendance"] += 1
                        if APPLY:
                            conn.execute(text("""
                                INSERT INTO attendance (school_id, date, class_grade, present_count, verification_status)
                                VALUES (:s, :d, :g, :p, :v)"""),
                                {"s": school_id, "d": d, "g": grade, "p": present, "v": att_status})

                    # ---- wastage (one row per implementation per day) ----
                    if school_id not in impl:
                        continue
                    imp = impl[school_id]
                    exists = conn.execute(text(
                        "SELECT 1 FROM wastage WHERE implementation_id = :i AND date = :d"),
                        {"i": imp, "d": d}).first()
                    if exists:
                        continue
                    prepared = round(school_total * KG_PER_STUDENT, 2)
                    served_pct = rnd(f"{school_id}-{d}-w", 88, 95)
                    served = round(prepared * served_pct / 100, 2)
                    leftover = round(prepared - served, 2)
                    counts["wastage"] += 1
                    if APPLY:
                        conn.execute(text("""
                            INSERT INTO wastage (implementation_id, date, prepared_quantity, served_quantity, leftover_quantity, reason)
                            VALUES (:i, :d, :p, :s, :l, :r)"""),
                            {"i": imp, "d": d, "p": prepared, "s": served, "l": leftover, "r": wastage_reason})

                print(f"  attendance and wastage checked for {len(days)} weekdays\n")

            print("Totals to write:", counts)

            if APPLY:
                trans.commit()
                print("Committed.")
            else:
                trans.rollback()
                print("Dry run finished. Run again with --apply to write these rows.")
        except SystemExit:
            trans.rollback()
            raise
        except Exception:
            trans.rollback()
            raise


if __name__ == "__main__":
    main()
