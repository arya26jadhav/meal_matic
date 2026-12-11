"""
Read-only report: for every table, shows the row count and every column that
has NULL or blank values. Nothing is written.

Usage (from the backend folder, with your venv active):
    python null_report.py                 # all tables
    python null_report.py school          # only tables whose names contain 'school'
"""
import sys

from sqlalchemy import text
from sqlalchemy import inspect

from database import engine

FILTER = sys.argv[1].lower() if len(sys.argv) > 1 else None


def main():
    insp = inspect(engine)
    tables = sorted(insp.get_table_names())
    if FILTER:
        tables = [t for t in tables if FILTER in t.lower()]

    with engine.connect() as conn:
        for table in tables:
            total = conn.execute(text(f'SELECT COUNT(*) FROM "{table}"')).scalar()
            if total == 0:
                print(f"{table}: empty table (0 rows)")
                continue

            cols = insp.get_columns(table)
            problems = []
            for col in cols:
                name = col["name"]
                # blank text counts as empty too; the cast works for any column type
                sql = (
                    f'SELECT COUNT(*) FROM "{table}" '
                    f'WHERE "{name}" IS NULL OR CAST("{name}" AS TEXT) = \'\''
                )
                empty = conn.execute(text(sql)).scalar()
                if empty:
                    pct = empty * 100 // total
                    problems.append((name, empty, pct))

            if not problems:
                print(f"{table}: {total} rows, no empty columns")
                continue

            print(f"{table}: {total} rows")
            for name, empty, pct in problems:
                flag = "  <- all rows empty" if pct == 100 else ""
                print(f"    {name}: {empty} empty ({pct}%){flag}")
            print()


if __name__ == "__main__":
    main()
