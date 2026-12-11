"""Per-school planning helpers (pure Python, no database).

Each school is optimised on its OWN inputs (region, class/age/gender mix, budget slice, attendance and
wastage forecast, dish acceptance history, calendar and season). The schools still draw on ONE
organisation: one store room, one supplier list. So before solving we split the shared stock and
supplier availability between schools by the meals each one serves, which keeps the plans jointly
feasible (no sack of rice is planned twice). After solving, the purchases are consolidated into one
order where the pooled stock is netted once.
"""
from __future__ import annotations

from collections import defaultdict
from typing import Dict, List, Optional


def meals_served(problem) -> float:
    return float(sum(problem.students.values()))


def split_shared_resources(problems: Dict[int, object]) -> Dict[int, float]:
    """Scale each problem's stock and supplier availability to its school's share of all meals served.

    Mutates `problems` ({school_id: Problem}); returns {school_id: share}. Every problem was built from
    the same organisation data, so each starts with the FULL stock; after this the shares sum to the full
    stock."""
    totals = {sid: meals_served(p) for sid, p in problems.items()}
    grand = sum(totals.values())
    n = len(problems)
    shares = {sid: (totals[sid] / grand if grand > 0 else 1.0 / max(1, n)) for sid in problems}
    for sid, p in problems.items():
        for info in p.ingredients.values():
            info.stock_kg = info.stock_kg * shares[sid]
            info.purchasable_kg = info.purchasable_kg * shares[sid]
        p.kitchen_capacity_per_day = None            # checked once for the whole organisation instead
    return shares


def consolidate(results: Dict[int, dict], full_stock: Dict[int, float], prices: Dict[int, float],
                names: Dict[int, str]) -> dict:
    """One purchase order for all schools: total need per ingredient minus the whole stock, once."""
    need: Dict[int, float] = defaultdict(float)
    separate_cost = 0.0
    for r in results.values():
        separate_cost += float(r.get("total_purchase_cost") or 0.0)
        for row in r.get("ingredient_requirements", []):
            need[row["ingredient_id"]] += float(row["required_kg"])
    rows, total = [], 0.0
    for i, kg in sorted(need.items()):
        to_buy = max(0.0, kg - full_stock.get(i, 0.0))
        if to_buy <= 1e-6:
            continue
        price = prices.get(i)
        cost = to_buy * (price or 0.0)
        total += cost
        rows.append({"ingredient_id": i, "name": names.get(i, f"ingredient {i}"), "quantity_kg": round(to_buy, 2),
                     "unit_price": price, "estimated_cost": round(cost, 2)})
    return {"procurement": rows, "total_purchase_cost": round(total, 2),
            "sum_of_school_purchases": round(separate_cost, 2),
            "saving_from_pooling_stock": round(max(0.0, separate_cost - total), 2)}


def kitchen_warnings(results: Dict[int, dict], capacity: Optional[int]) -> List[str]:
    if not capacity:
        return []
    per_day: Dict[str, int] = defaultdict(int)
    for r in results.values():
        for row in r.get("plan", []):
            per_day[row["date"]] += int(row.get("students") or 0)
    return [f"{d}: {n} meals across all schools exceed the kitchen capacity of {capacity}/day."
            for d, n in sorted(per_day.items()) if n > capacity]


def school_profile(notes: dict, result: dict, school_id: int) -> dict:
    """What THIS school's plan was personalised on, in one place for the UI."""
    inp = next((i for i in notes.get("school_inputs", []) if i.get("school_id") == school_id), {})
    hist = notes.get("school_history") or {}
    return {
        "region": inp.get("region"), "region_source": inp.get("region_source"),
        "enrolled": inp.get("enrolled"), "service_days": inp.get("service_days"),
        "closed_days": inp.get("closed_days", []),
        "attendance_basis": inp.get("attendance_basis"), "attendance_confidence": inp.get("attendance_confidence"),
        "age_gender_groups": [{"label": b["label"], "children_per_day_avg": b["children_per_day_avg"],
                               "targets": b["targets"]} for b in result.get("bands", [])],
        "seasons": notes.get("seasons_in_plan"),
        "budget_for_plan": result.get("budget"),
        "budget_working": notes.get("budget_slices") or [],
        "class_attendance_rates": (notes.get("class_attendance_rates") or {}).get(school_id)
                                  or (notes.get("class_attendance_rates") or {}).get(str(school_id)),
        "dish_history": {"dishes_scored_from_this_school": hist.get("dishes_scored"),
                         "has_feedback": bool(hist.get("schools_with_dish_feedback")),
                         "has_waste_history": bool(hist.get("schools_with_dish_waste_history"))},
    }
