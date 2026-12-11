"""
Read-only. Lists every organization assignment for the Satara school and the
services each one holds, so we can see which record blocks drinking water.

Run from the backend folder:
    python check_satara_assignments.py
"""
from sqlalchemy import text

from database import engine

SQL = """
SELECT a.assignment_id, a.organization_id, o.organization_name,
       a.service_status, a.operation_start_date, a.operation_end_date,
       s.category, s.details
FROM organization_school_assignment a
JOIN school sc ON sc.school_id = a.school_id
LEFT JOIN organization o ON o.organization_id = a.organization_id
LEFT JOIN assignment_service s ON s.assignment_id = a.assignment_id
WHERE sc.school_name ILIKE '%satara%'
ORDER BY a.assignment_id, s.category
"""

with engine.connect() as conn:
    rows = conn.execute(text(SQL)).fetchall()

if not rows:
    print("No assignments found for a school matching 'satara'.")
for r in rows:
    print(
        f"assignment {r[0]} | org {r[1]} {r[2]} | status {r[3]} | "
        f"{r[4]} to {r[5]} | service: {r[6]} {r[7] or ''}"
    )
