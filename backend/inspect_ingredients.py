"""Read-only check of ingredient categories and dietary tags. Changes nothing.

Run from the backend folder with the venv active:
  python inspect_ingredients.py
"""
from sqlalchemy import text

from database import SessionLocal


def show(db, title, sql):
    print(f"\n== {title} ==")
    rows = db.execute(text(sql)).fetchall()
    if not rows:
        print("  (no rows)")
    for r in rows:
        print("  " + " | ".join(str(v) for v in r))


def main():
    db = SessionLocal()
    try:
        show(db, "ingredient categories",
             "SELECT COALESCE(category, '(blank)') AS category, COUNT(*) AS n "
             "FROM ingredient GROUP BY category ORDER BY n DESC")
        show(db, "dietary tags",
             "SELECT tag_type, tag_value, COUNT(*) AS n "
             "FROM ingredient_dietary_tag GROUP BY tag_type, tag_value ORDER BY n DESC")
        show(db, "school dietary restrictions",
             "SELECT restriction_type, restriction_value, COUNT(*) AS n "
             "FROM school_dietary_restriction GROUP BY restriction_type, restriction_value ORDER BY n DESC")
    finally:
        db.close()


if __name__ == "__main__":
    main()
