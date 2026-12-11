"""What happens when a purchase order is RECEIVED.

1. Stock:  every item is added to the organisation's inventory (+ a 'restock' inventory transaction).
2. Money:  the order's value is booked as 'spend' against the budgets of the schools it feeds, so the
           meal optimizer's budget slice (allocation - money already spent) stays truthful.

Both steps run once per order (re-saving a received order does nothing).  The split of money between
schools is a pure function so it can be tested without a database.
"""
from __future__ import annotations

from datetime import date, datetime
from typing import Dict, List, Optional, Tuple

RECEIVED = "received"


def marker(order_id: int) -> str:
    return f"Procurement order #{order_id}"


def split_spend(total: float, weights: Dict[int, float]) -> Dict[int, float]:
    """Split `total` rupees across budget ids in proportion to `weights`; rounded to paise, sums exactly."""
    ids = sorted(weights)
    if total <= 0 or not ids:
        return {}
    w = sum(max(0.0, weights[i]) for i in ids)
    if w <= 0:
        weights = {i: 1.0 for i in ids}
        w = float(len(ids))
    out, running = {}, 0.0
    for i in ids[:-1]:
        part = round(total * max(0.0, weights[i]) / w, 2)
        out[i] = part
        running += part
    out[ids[-1]] = round(total - running, 2)
    return {i: v for i, v in out.items() if v > 0}


def apply_receipt(db, order, on: Optional[date] = None) -> dict:
    """Add stock and book spend for a received order. Safe to call twice (idempotent)."""
    from models import (BudgetTransaction, Inventory, InventoryTransaction, OrganizationSchoolAssignment,
                        ProcurementItem, SchoolBudget)
    from sqlalchemy import func

    db.flush()                          # sessions here run with autoflush off: make new items visible
    on = on or date.today()
    tag = marker(order.order_id)
    done = db.query(BudgetTransaction.transaction_id).filter(BudgetTransaction.description == tag).first()
    result = {"stock_added": 0, "spend_booked": 0.0, "budgets": []}

    items = db.query(ProcurementItem).filter(ProcurementItem.order_id == order.order_id).all()
    item_ids = [it.item_id for it in items]
    stocked = db.query(InventoryTransaction.transaction_id).filter(
        InventoryTransaction.reference_id.in_(item_ids or [-1]),
        InventoryTransaction.transaction_type == "restock").first()
    if not stocked:
        for it in items:
            inv = db.query(Inventory).filter(Inventory.organization_id == order.organization_id,
                                             Inventory.ingredient_id == it.ingredient_id).first()
            if inv is None:
                inv = Inventory(organization_id=order.organization_id, ingredient_id=it.ingredient_id,
                                current_quantity=0, reserved_quantity=0)
                db.add(inv)
                db.flush()
            inv.current_quantity = (inv.current_quantity or 0) + it.quantity
            inv.updated_at = datetime.utcnow()
            db.add(InventoryTransaction(inventory_id=inv.inventory_id, transaction_type="restock",
                                        quantity=it.quantity, date=on, reference_id=it.item_id))
            result["stock_added"] += 1

    if not done:
        total = float(sum((it.total_price if it.total_price is not None else
                           ((it.unit_price or 0) * it.quantity)) for it in items))
        school_ids = [r.school_id for r in db.query(OrganizationSchoolAssignment.school_id).filter(
            OrganizationSchoolAssignment.organization_id == order.organization_id,
            func.lower(OrganizationSchoolAssignment.service_status) == "active").all()]
        budgets = db.query(SchoolBudget).filter(
            SchoolBudget.organization_id == order.organization_id,
            SchoolBudget.school_id.in_(school_ids or [-1]),
            func.lower(SchoolBudget.status) == "active",
            SchoolBudget.budget_period_start <= on, SchoolBudget.budget_period_end >= on).all()
        parts = split_spend(total, {b.budget_id: float(b.allocated_amount or 0) for b in budgets})
        for bid, amt in parts.items():
            db.add(BudgetTransaction(budget_id=bid, date=on, transaction_type="spend", amount=amt, description=tag))
        result["spend_booked"] = round(sum(parts.values()), 2)
        result["budgets"] = sorted(parts)
    return result
