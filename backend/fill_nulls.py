"""
Fills NULL / empty columns in the `school` and `organization` tables.

- Only columns that are NULL or blank are touched. Existing values are never changed.
- Values are DEMO values (example.edu.in / example.org style emails, DEMO-REG numbers).
  Replace them later with real data through the app or your own SQL.

Usage (from the backend folder, with your venv active):
    python fill_nulls.py            # dry run: prints what would change, changes nothing
    python fill_nulls.py --apply    # writes the changes and commits

Back up first if you care about the data:
    pg_dump -U <user> -d school_meal_db -F c -f backup_before_fill.dump
"""
import hashlib
import sys

from sqlalchemy import text

from database import engine

APPLY = "--apply" in sys.argv


def phone(seed: int) -> str:
    """Deterministic 10-digit mobile number starting with 9."""
    return "9" + str((seed * 7919) % 1_000_000_000).zfill(9)


def jitter(seed: int, span: float) -> float:
    """Deterministic offset in [-span/2, span/2], so each row gets its own coordinates."""
    h = int(hashlib.md5(str(seed).encode()).hexdigest()[:8], 16)
    return (h / 0xFFFFFFFF - 0.5) * span


# ---------------------------------------------------------------
# school
# ---------------------------------------------------------------
SCHOOL_COLS = [
    "school_type", "location", "school_contact", "school_email",
    "headmaster_name", "headmaster_contact", "headmaster_email",
    "udise_code", "latitude", "longitude", "status", "region",
]


def school_defaults(school_id: int) -> dict:
    return {
        "school_type": "Government",
        "location": "Pune, Maharashtra",
        "school_contact": phone(school_id),
        "school_email": f"school{school_id}@example.edu.in",
        "headmaster_name": f"Headmaster {school_id}",
        "headmaster_contact": phone(school_id + 5000),
        "headmaster_email": f"headmaster{school_id}@example.edu.in",
        "udise_code": f"DEMO{school_id:06d}",
        # Pune area, spread a little so the map markers do not overlap
        "latitude": round(18.5204 + jitter(school_id, 0.12), 6),
        "longitude": round(73.8567 + jitter(school_id + 1, 0.12), 6),
        "status": "active",
        "region": "Maharashtra",
    }


# ---------------------------------------------------------------
# organization
# ---------------------------------------------------------------
ORG_COLS = [
    "organization_type", "registration_number", "address",
    "organization_contact", "organization_email",
    "contact_person_name", "contact_person_contact", "contact_person_email",
    "status",
]


def org_defaults(organization_id: int) -> dict:
    return {
        "organization_type": "NON_PROFIT",
        "registration_number": f"DEMO-REG-{organization_id:05d}",
        "address": "Pune, Maharashtra",
        "organization_contact": phone(organization_id + 1000),
        "organization_email": f"org{organization_id}@example.org",
        "contact_person_name": f"Contact Person {organization_id}",
        "contact_person_contact": phone(organization_id + 2000),
        "contact_person_email": f"contact{organization_id}@example.org",
        "status": "active",
    }


# ---------------------------------------------------------------
def fill_table(conn, table: str, pk: str, cols: list, defaults_fn) -> int:
    rows = conn.execute(text(f"SELECT {pk}, {', '.join(cols)} FROM {table}")).mappings().all()
    changed = 0
    for row in rows:
        row_id = row[pk]
        defaults = defaults_fn(row_id)
        updates = {}
        for c in cols:
            current = row[c]
            is_empty = current is None or str(current).strip() == ""
            if is_empty and defaults.get(c) is not None:
                updates[c] = defaults[c]
        if not updates:
            continue
        changed += 1
        print(f"  {table} {pk}={row_id}: " + ", ".join(f"{k}={v}" for k, v in updates.items()))
        if APPLY:
            sets = ", ".join(f"{k} = :{k}" for k in updates)
            conn.execute(
                text(f"UPDATE {table} SET {sets} WHERE {pk} = :_pk"),
                {**updates, "_pk": row_id},
            )
    return changed


def main():
    mode = "APPLY" if APPLY else "DRY RUN (no changes will be written)"
    print(f"Mode: {mode}\n")

    with engine.connect() as conn:
        trans = conn.begin()
        try:
            print("school:")
            n_school = fill_table(conn, "school", "school_id", SCHOOL_COLS, school_defaults)
            print(f"  -> {n_school} school row(s) with empty columns\n")

            print("organization:")
            n_org = fill_table(conn, "organization", "organization_id", ORG_COLS, org_defaults)
            print(f"  -> {n_org} organization row(s) with empty columns\n")

            if APPLY:
                trans.commit()
                print("Committed.")
            else:
                trans.rollback()
                print("Dry run finished. Run again with --apply to write these changes.")
        except Exception:
            trans.rollback()
            raise


if __name__ == "__main__":
    main()
