"""Budget slice for one plan: how much of a school's budget THIS plan may spend (pure Python, no database).

    slice = (allocated - net spent before the plan) x plan service days / remaining service days in the period

* "allocated"   the school's active allocation for the budget period. A "daily" budget is a rate per service
                day, so its allocation is rate x service days in the period.
* "net spent"   spend minus refunds recorded before the plan starts. Adjustments are informational and ignored,
                the same rule the budget summary endpoint uses.
* "service days" days the school is actually open (its calendar, else Sunday/Saturday rules). Weekends and
                holidays neither earn nor dilute budget.
* carry-over    comes for free: money left from a cheap week is spread over fewer remaining days, so the next
                slice grows; an overspend shrinks it. A school that is already overspent gets a slice of 0.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, timedelta
from typing import Callable, Dict, Iterable, List, Optional


@dataclass
class BudgetLine:
    """One school_budget row."""
    budget_id: int
    school_id: int
    start: date
    end: date
    amount: float
    kind: str = "monthly"            # daily / monthly / period / government ...


@dataclass
class SliceDetail:
    budget_id: int
    school_id: int
    period_start: date
    period_end: date
    allocated: float                 # total for the period (daily rate x service days when kind == daily)
    net_spent: float                 # spend - refunds dated before the plan
    remaining: float                 # allocated - net_spent (may be negative)
    plan_service_days: int           # service days of this plan inside the period
    remaining_service_days: int      # service days from the plan's first day in the period to period end
    slice: float                     # what this plan may spend
    note: Optional[str] = None
    ignored_future_transactions: int = 0

    def as_dict(self) -> dict:
        return {"budget_id": self.budget_id, "school_id": self.school_id,
                "period": [self.period_start.isoformat(), self.period_end.isoformat()],
                "allocated": round(self.allocated, 2), "net_spent_before_plan": round(self.net_spent, 2),
                "remaining": round(self.remaining, 2), "plan_service_days": self.plan_service_days,
                "remaining_service_days": self.remaining_service_days, "slice": round(self.slice, 2),
                "note": self.note, "ignored_future_transactions": self.ignored_future_transactions}


def _days(a: date, b: date) -> Iterable[date]:
    d = a
    while d <= b:
        yield d
        d += timedelta(days=1)


def service_days(is_open: Callable[[date], bool], a: date, b: date) -> int:
    return sum(1 for d in _days(a, b) if is_open(d)) if a <= b else 0


def net_spent(transactions: Iterable[tuple], before: date) -> tuple:
    """(net spent, number of transactions dated on/after `before` that were left out).

    transactions: (date, type, amount). spend adds, refund subtracts, anything else is ignored."""
    total, later = 0.0, 0
    for d, kind, amt in transactions:
        kind = str(kind or "").strip().lower()
        if kind not in ("spend", "refund"):
            continue
        if d >= before:
            later += 1
            continue
        total += float(amt) if kind == "spend" else -float(amt)
    return total, later


def slice_for(line: BudgetLine, transactions: Iterable[tuple], plan_start: date, plan_end: date,
              is_open: Callable[[date], bool]) -> Optional[SliceDetail]:
    """Slice of one budget row for the plan window, or None when the row gives this plan nothing
    (period outside the plan, or the school never opens inside the overlap)."""
    lo, hi = max(plan_start, line.start), min(plan_end, line.end)
    if lo > hi:
        return None
    plan_days = service_days(is_open, lo, hi)
    remaining_days = service_days(is_open, lo, line.end)          # includes this plan's own days
    period_days = service_days(is_open, line.start, line.end)
    if plan_days == 0:
        return None
    allocated = line.amount * period_days if (line.kind or "").lower() == "daily" else line.amount
    spent, later = net_spent(transactions, plan_start)
    remaining = allocated - spent
    note = None
    if remaining <= 0:
        sl, note = 0.0, "Budget for this period is already used up; nothing left to spend."
    else:
        sl = remaining * min(1.0, plan_days / max(1, remaining_days))
    return SliceDetail(line.budget_id, line.school_id, line.start, line.end, allocated, spent, remaining,
                       plan_days, remaining_days, sl, note, later)


def slices_by_school(lines: List[BudgetLine], transactions_by_budget: Dict[int, List[tuple]],
                     plan_start: date, plan_end: date,
                     is_open_for: Callable[[int], Callable[[date], bool]]) -> tuple:
    """({school_id: slice}, [SliceDetail]). Several rows for one school (e.g. a plan crossing two
    budget periods) add up."""
    per_school: Dict[int, float] = {}
    details: List[SliceDetail] = []
    for ln in lines:
        det = slice_for(ln, transactions_by_budget.get(ln.budget_id, []), plan_start, plan_end,
                        is_open_for(ln.school_id))
        if det is None:
            continue
        details.append(det)
        per_school[ln.school_id] = per_school.get(ln.school_id, 0.0) + det.slice
    return per_school, details


def warnings_for(details: List[SliceDetail], names: Optional[Dict[int, str]] = None) -> List[str]:
    out = []
    for d in details:
        who = (names or {}).get(d.school_id) or f"School {d.school_id}"
        if d.remaining <= 0:
            out.append(f"{who}: its budget for {d.period_start} to {d.period_end} is already spent "
                       f"(Rs {d.net_spent:,.0f} of Rs {d.allocated:,.0f}); this plan has no budget for it.")
        if d.ignored_future_transactions:
            out.append(f"{who}: {d.ignored_future_transactions} budget transaction(s) dated on or after the plan "
                       f"start were not counted as already spent.")
    return out
