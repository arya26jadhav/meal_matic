"""Per-school budget accounting for a shared menu (pure Python, no database access).

The solver enforces the POOLED cash budget of all selected schools (stock and purchases are shared).
This module answers the follow-up question "what does each school's share cost against ITS OWN budget?"
by allocating the cash spend to schools in proportion to the children each school fed, day by day,
weighted by that day's dish cost.
"""
from __future__ import annotations

from datetime import date
from typing import Dict, List, Optional


def allocate_school_spend(result: dict, per_school: Dict[int, Dict[date, int]],
                          budgets: Dict[int, float], names: Optional[Dict[int, str]] = None) -> dict:
    plan = result.get("plan") or []
    spend = float(result.get("total_purchase_cost") or 0.0)
    day_cost = {r["date"]: float(r.get("estimated_cost") or 0.0) for r in plan}
    total_cost = sum(day_cost.values())
    weight: Dict[int, float] = {}
    for sid, demand in per_school.items():
        w = 0.0
        for d, n in demand.items():
            day_total = sum(dem.get(d, 0) for dem in per_school.values())
            if day_total and d.isoformat() in day_cost:
                w += day_cost[d.isoformat()] * n / day_total
        weight[sid] = w
    rows, warnings = [], []
    for sid in sorted(set(per_school) | set(budgets)):
        share = (weight.get(sid, 0.0) / total_cost) if total_cost else 0.0
        alloc = round(spend * share, 2)
        full = round(weight.get(sid, 0.0), 2)
        bud = budgets.get(sid)
        over = round(max(0.0, alloc - bud), 2) if bud is not None else None
        name = (names or {}).get(sid) or f"School {sid}"
        rows.append({"school_id": sid, "school_name": name, "budget": None if bud is None else round(bud, 2),
                     "allocated_cash_spend": alloc, "menu_cost_at_market_price": full,
                     "over_budget_by": over, "within_budget": None if bud is None else (over or 0) <= 0.5})
        if over and over > 0.5:
            warnings.append(f"{name}: its share of the plan (Rs {alloc:,.0f}) exceeds its own budget "
                            f"(Rs {bud:,.0f}) by Rs {over:,.0f}. Run it as a separate plan or move budget.")
    return {"rows": rows, "warnings": warnings}
