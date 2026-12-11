"""Read-only: lists organizations and their school assignments, so you can pick real IDs for the planner.

Run from the backend folder with the venv active:
  python list_assignments.py
"""
from database import SessionLocal
from models import Organization, OrganizationSchoolAssignment, School


def main():
    db = SessionLocal()
    try:
        orgs = db.query(Organization).order_by(Organization.organization_id).all()
        if not orgs:
            print("No organizations in the database.")
            return
        for o in orgs:
            print(f"\nOrganization {o.organization_id}: {o.organization_name} (status: {o.status})")
            rows = (db.query(OrganizationSchoolAssignment, School)
                    .join(School, School.school_id == OrganizationSchoolAssignment.school_id)
                    .filter(OrganizationSchoolAssignment.organization_id == o.organization_id)
                    .order_by(OrganizationSchoolAssignment.school_id).all())
            if not rows:
                print("  (no school assignments)")
            for a, s in rows:
                print(f"  school_id {s.school_id} | {s.school_name} | status {a.service_status} | "
                      f"{a.operation_start_date} to {a.operation_end_date or 'open'}")
    finally:
        db.close()


if __name__ == "__main__":
    main()
