"""
Demo data for the SGBS Unnati Foundation (organization_id = 3):
  1. Kitchens and their capacity
  2. Food sources linked to those kitchens
  3. Supply deliveries for the schools assigned to SGBS (last 30 weekdays)
  4. Budget transactions for SGBS procurement orders (so budget and procurement agree)
  5. Two draft meal plans for those schools set to an approved status

Rules:
- Existing rows are never overwritten. Each block checks for its own duplicates first.
- Status-like values (delivery status, transaction type, meal plan status) are read from
  rows already in the database, so the new rows match what the app expects.
- Everything is fake and clearly named "DEMO" so it is easy to find and remove later.

Usage (from the backend folder, with your venv active):
    python seed_org_demo.py            # dry run, nothing written
    python seed_org_demo.py --apply    # writes and commits

Back up first:
    pg_dump -U postgres -d school_meal_db -F c -f backup_before_org_demo.dump
"""
import hashlib
import sys
from datetime import date, timedelta

from sqlalchemy import text

from database import engine

APPLY = "--apply" in sys.argv
ORG_ID = 3
DAYS = 30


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


def most_common(conn, sql, params=None):
    row = conn.execute(text(sql), params or {}).first()
    return row[0] if row else None


def say(msg):
    print(msg)


def main():
    say(f"Mode: {'APPLY' if APPLY else 'DRY RUN (nothing will be written)'}\n")

    with engine.connect() as conn:
        trans = conn.begin()
        try:
            school_ids = [r[0] for r in conn.execute(text(
                "SELECT school_id FROM organization_school_assignment WHERE organization_id = :o ORDER BY school_id"),
                {"o": ORG_ID})]
            if not school_ids:
                raise SystemExit(f"No schools assigned to organization {ORG_ID}.")
            say(f"Assigned schools: {school_ids}\n")

            # ================================================
            # 1. KITCHENS
            # ================================================
            say("1. Kitchens")
            kitchens = [
                ("DEMO Central Kitchen, Wagholi", "Wagholi, Pune, Maharashtra", 1200, 4000, 3, 6),
                ("DEMO Satellite Kitchen, Lulla Nagar", "Lulla Nagar, Pune, Maharashtra", 600, 1800, 2, 4),
            ]
            kitchen_ids = []
            for name, loc, cap, storage, prep_h, schools_cap in kitchens:
                exists = conn.execute(text(
                    "SELECT kitchen_id FROM kitchen WHERE organization_id = :o AND kitchen_name = :n"),
                    {"o": ORG_ID, "n": name}).first()
                if exists:
                    say(f"  skip (exists): {name}")
                    kitchen_ids.append(exists[0])
                    continue
                say(f"  add: {name}, capacity {cap}/day")
                if APPLY:
                    kid = conn.execute(text("""
                        INSERT INTO kitchen (organization_id, kitchen_name, location, status)
                        VALUES (:o, :n, :l, 'active') RETURNING kitchen_id"""),
                        {"o": ORG_ID, "n": name, "l": loc}).scalar()
                    conn.execute(text("""
                        INSERT INTO kitchen_capacity (kitchen_id, capacity_per_day, storage_capacity,
                            preparation_time_hours, delivery_capacity_schools, recorded_at)
                        VALUES (:k, :c, :s, :p, :d, now())"""),
                        {"k": kid, "c": cap, "s": storage, "p": prep_h, "d": schools_cap})
                    kitchen_ids.append(kid)
                else:
                    kitchen_ids.append(None)

            # ================================================
            # 2. FOOD SOURCES
            # ================================================
            say("\n2. Food sources")
            sources = [
                ("DEMO Shree Mauli Caterers", "CATERER", "Ramesh Patil", "9800011122",
                 "Wagholi, Pune", "Dal, rice, vegetables", 600, "11525010000123",
                 "SGBS/FS/2026/001", "2026-08-01", "2027-07-31", 0),
                ("DEMO Home Kitchen - Sunita Bhosale", "HOME_KITCHEN", "Sunita Bhosale", "9800033344",
                 "Lulla Nagar, Pune", "Chapati, sabzi", 250, "11525010000456",
                 "SGBS/FS/2026/002", "2026-09-01", "2027-08-31", 1),
            ]
            for i, (name, typ, owner, phone_no, addr, items, cap, fssai, contract, start, end, kidx) in enumerate(sources):
                exists = conn.execute(text(
                    "SELECT 1 FROM organization_food_source WHERE organization_id = :o AND source_name = :n"),
                    {"o": ORG_ID, "n": name}).first()
                if exists:
                    say(f"  skip (exists): {name}")
                    continue
                say(f"  add: {name} ({typ}), capacity {cap}/day")
                if APPLY:
                    kid = kitchen_ids[kidx] if kidx < len(kitchen_ids) else None
                    conn.execute(text("""
                        INSERT INTO organization_food_source (organization_id, kitchen_id, source_name, source_type,
                            owner_name, contact_phone, address, items_supplied, daily_capacity, fssai_number,
                            contract_reference, contract_start, contract_end, status, notes, created_at, updated_at)
                        VALUES (:o, :k, :n, :t, :ow, :ph, :a, :it, :cap, :fs, :cr, :cs, :ce, 'active',
                                'DEMO record', now(), now())"""),
                        {"o": ORG_ID, "k": kid, "n": name, "t": typ, "ow": owner, "ph": phone_no,
                         "a": addr, "it": items, "cap": cap, "fs": fssai, "cr": contract,
                         "cs": start, "ce": end})

            # ================================================
            # 3. SUPPLY DELIVERIES (for each school's implementation)
            # ================================================
            say("\n3. Supply deliveries")
            impl = {r.school_id: r.implementation_id for r in conn.execute(text(
                """SELECT DISTINCT ON (school_id) school_id, implementation_id FROM implementation
                   WHERE school_id = ANY(:ids) ORDER BY school_id, implementation_id"""),
                {"ids": school_ids})}
            delivered_status = most_common(conn,
                "SELECT delivery_status FROM supply_delivery WHERE delivery_status IS NOT NULL "
                "GROUP BY delivery_status ORDER BY COUNT(*) DESC LIMIT 1") or "DELIVERED"
            say(f"  delivery status used: {delivered_status}")
            added = 0
            for school_id, imp in impl.items():
                for d in weekdays_back(DAYS)[::3]:  # about every third weekday
                    exists = conn.execute(text(
                        "SELECT 1 FROM supply_delivery WHERE implementation_id = :i AND planned_date = :d"),
                        {"i": imp, "d": d}).first()
                    if exists:
                        continue
                    delay = 1 if rnd(f"{school_id}-{d}-delay", 0, 9) == 0 else 0
                    shortage = round(rnd(f"{school_id}-{d}-short", 0, 4) * 0.5, 2) if rnd(f"{school_id}-{d}-s2", 0, 4) == 0 else 0
                    received = d + timedelta(days=delay)
                    added += 1
                    if APPLY:
                        conn.execute(text("""
                            INSERT INTO supply_delivery (implementation_id, planned_date, dispatch_date, received_date,
                                shortage_quantity, delay_days, delivery_status)
                            VALUES (:i, :p, :dp, :r, :sh, :dl, :st)"""),
                            {"i": imp, "p": d, "dp": d, "r": received, "sh": shortage, "dl": delay,
                             "st": delivered_status})
            say(f"  deliveries to add: {added}")

            # ================================================
            # 4. BUDGET TRANSACTIONS for SGBS procurement orders
            # ================================================
            say("\n4. Budget transactions from procurement")
            budget_id = most_common(conn,
                "SELECT budget_id FROM school_budget WHERE organization_id = :o ORDER BY budget_id LIMIT 1",
                {"o": ORG_ID})
            txn_type = most_common(conn,
                "SELECT transaction_type FROM budget_transaction WHERE transaction_type IS NOT NULL "
                "GROUP BY transaction_type ORDER BY COUNT(*) DESC LIMIT 1") or "EXPENSE"
            say(f"  budget_id: {budget_id}, transaction type: {txn_type}")
            if budget_id is None:
                say("  no school_budget row for this organization; skipping budget transactions.")
            else:
                orders = conn.execute(text("""
                    SELECT po.order_id, po.order_date, SUM(pi.total_price) AS total
                    FROM procurement_order po
                    JOIN procurement_item pi ON pi.order_id = po.order_id
                    WHERE po.organization_id = :o
                    GROUP BY po.order_id, po.order_date"""), {"o": ORG_ID}).all()
                for order_id, order_date, total in orders:
                    desc = f"Procurement order #{order_id} (DEMO)"
                    exists = conn.execute(text(
                        "SELECT 1 FROM budget_transaction WHERE budget_id = :b AND description = :d"),
                        {"b": budget_id, "d": desc}).first()
                    if exists or not total:
                        continue
                    say(f"  add: {desc}, amount {total}")
                    if APPLY:
                        conn.execute(text("""
                            INSERT INTO budget_transaction (budget_id, date, transaction_type, amount, description)
                            VALUES (:b, :d, :t, :a, :de)"""),
                            {"b": budget_id, "d": order_date, "t": txn_type, "a": total, "de": desc})

            # ================================================
            # 5. APPROVE TWO DRAFT MEAL PLANS
            # ================================================
            say("\n5. Meal plans")
            approved_status = most_common(conn, """
                SELECT status FROM meal_plan
                WHERE LOWER(status) IN ('approved', 'active', 'confirmed', 'published')
                GROUP BY status ORDER BY COUNT(*) DESC LIMIT 1""") or "approved"
            say(f"  approved status used: {approved_status}")
            drafts = conn.execute(text("""
                SELECT meal_plan_id, school_id, status FROM meal_plan
                WHERE school_id = ANY(:ids) AND LOWER(status) NOT IN ('approved', 'active', 'confirmed', 'published', 'cancelled', 'canceled', 'rejected')
                ORDER BY meal_plan_id LIMIT 2"""), {"ids": school_ids}).all()
            if not drafts:
                say("  no draft plans for these schools to approve.")
            for mp_id, school_id, status in drafts:
                say(f"  plan {mp_id} (school {school_id}): {status} -> {approved_status}")
                if APPLY:
                    conn.execute(text("UPDATE meal_plan SET status = :s WHERE meal_plan_id = :m"),
                                 {"s": approved_status, "m": mp_id})

            if APPLY:
                trans.commit()
                say("\nCommitted.")
            else:
                trans.rollback()
                say("\nDry run finished. Run again with --apply to write these rows.")
        except SystemExit:
            trans.rollback()
            raise
        except Exception:
            trans.rollback()
            raise


if __name__ == "__main__":
    main()
