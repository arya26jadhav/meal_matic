"""
Meal verification: compare a photo of the served meal with the meal the SYSTEM planned.

  delivery (school + date)
      -> MealPlanItem for that school and date   (the plans the optimizer saves as drafts / approved plans)
      -> Meal + MealIngredient + IngredientNutrition   (what was expected, with its nutrition)
  photo -> vision analysis (meal_vision) -> deterministic score (meal_scoring)
"""
from __future__ import annotations

import json
import logging
from datetime import date
from typing import Dict, List, Optional

from fastapi import HTTPException
from sqlalchemy.orm import Session

import meal_photo
import meal_scoring
import meal_vision
from models import (Ingredient, IngredientNutrition, Meal, MealIngredient, MealPlan, MealPlanItem,
                    Verification)
from optimization.data import default_targets, fetch

log = logging.getLogger("meal_verification")

_CANCELLED = {"cancelled", "canceled", "rejected"}
_PREFERRED = {"approved": 0, "active": 0, "confirmed": 0, "published": 0}   # everything else (e.g. DRAFT) ranks after


def _delivery_dates(delivery) -> List[date]:
    out = []
    if delivery is not None:
        for d in (getattr(delivery, "planned_date", None), getattr(delivery, "received_date", None)):
            if d and d not in out:
                out.append(d)
    return out or [date.today()]


def candidate_plan_items(db: Session, school_id: int, on: date) -> List[tuple]:
    """[(MealPlanItem, MealPlan)] for that school and day, best plan first."""
    rows = (db.query(MealPlanItem, MealPlan)
            .join(MealPlan, MealPlan.meal_plan_id == MealPlanItem.meal_plan_id)
            .filter(MealPlan.school_id == school_id, MealPlanItem.date == on).all())
    rows = [r for r in rows if str(r[1].status or "").lower() not in _CANCELLED]
    rows.sort(key=lambda r: (_PREFERRED.get(str(r[1].status or "").lower(), 1), -r[1].meal_plan_id,
                             r[0].meal_plan_item_id))
    return rows


def resolve_plan_item(db: Session, school_id: int, delivery, meal_plan_item_id: Optional[int] = None):
    """-> (item, plan, candidates). An explicit id must belong to this school."""
    if meal_plan_item_id:
        row = (db.query(MealPlanItem, MealPlan)
               .join(MealPlan, MealPlan.meal_plan_id == MealPlanItem.meal_plan_id)
               .filter(MealPlan.school_id == school_id,
                       MealPlanItem.meal_plan_item_id == meal_plan_item_id).first())
        if not row:
            raise HTTPException(404, "Meal plan item not found for this school")
        return row[0], row[1], [row]
    for on in _delivery_dates(delivery):
        rows = candidate_plan_items(db, school_id, on)
        if rows:
            return rows[0][0], rows[0][1], rows
    return None, None, []


def expected_meal(db: Session, school_id: int, item) -> Optional[dict]:
    """What was planned, with per-student nutrition computed from the recipe. None if item has no recipe."""
    if item is None or item.meal_id is None:
        return None
    meal = fetch(db, Meal, ["meal_id", "meal_name", "region"], [("meal_id", lambda c: c == item.meal_id)])
    if not meal:
        return None
    links = fetch(db, MealIngredient, ["ingredient_id", "quantity_per_student"],
                  [("meal_id", lambda c: c == item.meal_id)])
    ids = {r.ingredient_id for r in links}
    names = {r.ingredient_id: r.name for r in
             fetch(db, Ingredient, ["ingredient_id", "name"], [("ingredient_id", lambda c: c.in_(ids))])} if ids else {}
    nrows = fetch(db, IngredientNutrition, ["ingredient_id", *meal_scoring.NUTRIENTS],
                  [("ingredient_id", lambda c: c.in_(ids))]) if ids else []
    per100 = {r.ingredient_id: {k: float(r[k] or 0) for k in meal_scoring.NUTRIENTS if k in r} for r in nrows}

    exp = meal_scoring.build_expected(
        meal[0].meal_name,
        [{"ingredient_id": r.ingredient_id, "name": names.get(r.ingredient_id, f"ingredient {r.ingredient_id}"),
          "kg_per_student": float(r.quantity_per_student or 0)} for r in links],
        per100, meal_id=item.meal_id)
    exp["without_nutrition_data"] = sorted(names.get(i, str(i)) for i in ids if i not in per100)
    try:
        exp["norm_targets"] = {k: round(v, 1) for k, v in default_targets(db, [school_id], item.date).items()}
    except Exception:
        exp["norm_targets"] = None
    return exp


def plan_summary(item, plan) -> Optional[dict]:
    if item is None:
        return None
    return {"meal_plan_item_id": item.meal_plan_item_id, "meal_plan_id": item.meal_plan_id,
            "plan_status": plan.status if plan else None, "date": item.date,
            "expected_students": item.expected_students, "meal_id": item.meal_id}


def describe_expected(db: Session, school_id: int, delivery, meal_plan_item_id: Optional[int] = None) -> dict:
    """For the UI: what the system planned for this delivery, before any photo is taken."""
    item, plan, cands = resolve_plan_item(db, school_id, delivery, meal_plan_item_id)
    if item is None:
        return {"plan_found": False, "plan": None, "expected": None, "candidates": [],
                "message": "No meal plan exists for this school on the delivery date."}
    names = {r.meal_id: r.meal_name for r in fetch(db, Meal, ["meal_id", "meal_name"])}
    return {"plan_found": True, "plan": plan_summary(item, plan),
            "expected": expected_meal(db, school_id, item),
            "candidates": [{"meal_plan_item_id": i.meal_plan_item_id, "meal_name": names.get(i.meal_id),
                            "plan_status": p.status} for i, p in cands]}


async def analyze(db: Session, school, delivery, contents: bytes, meal_plan_item_id: Optional[int],
                  received_status: str, served_status: str, this_delivery_id: Optional[int] = None) -> dict:
    """Full pipeline. Never raises for AI problems: returns {"available": False, "reason": ...} instead,
    so the verification record and photo are still saved."""
    item, plan, cands = resolve_plan_item(db, school.school_id, delivery, meal_plan_item_id)
    expected = expected_meal(db, school.school_id, item)
    out: dict = {"available": True, "plan": plan_summary(item, plan), "expected": expected,
                 "other_planned_meals": max(0, len(cands) - 1)}

    comps = [c["name"] for c in meal_scoring.checkable_components(expected)] if expected else []
    try:
        observed = await meal_vision.analyze_meal_photo(
            contents, expected["meal_name"] if expected else None, comps)
        result = meal_scoring.score_meal(expected, observed, served_status, received_status)
    except HTTPException as exc:
        return {**out, "available": False, "reason": str(exc.detail)}
    except Exception as exc:
        log.exception("Meal photo analysis failed")
        return {**out, "available": False, "reason": f"Unexpected error: {type(exc).__name__}: {exc}"}

    out["observed"] = {"photo_type": observed["photo_type"], "image_quality": observed["image_quality"],
                       "portion": observed["portion"], "items": observed["items"], "notes": observed["notes"]}
    out["score"] = {k: result[k] for k in ("total", "status", "confidence", "breakdown")}
    out["components"] = result["components"]
    out["nutrition_comparison"] = result["nutrition_comparison"]
    out["nutrition_estimate"] = result["nutrition_estimate"]
    out["unexpected_items"] = observed["unexpected_items"]
    out["minor_ingredients_not_judged"] = result.get("minor_ingredients_not_judged", [])
    out["disclaimer"] = result["disclaimer"]
    flags = list(result["flags"])

    # ---- cross-checks that do not need the AI ----
    taken = meal_photo.photo_taken_on(contents)
    out["photo_taken_on"] = taken
    fresh = meal_photo.freshness_flag(taken, item.date if item else None)
    if fresh:
        flags.append(fresh)
    digest = meal_photo.photo_hash(contents)
    out["photo_hash"] = digest
    dup_q = db.query(Verification).filter(Verification.photo_hash == digest)
    if this_delivery_id is not None:
        dup_q = dup_q.filter(Verification.delivery_id != this_delivery_id)
    elif item is not None:
        dup_q = dup_q.filter(Verification.meal_plan_item_id != item.meal_plan_item_id)
    dup = dup_q.first()
    if dup:
        ref = f"delivery #{dup.delivery_id}" if dup.delivery_id else f"meal item #{dup.meal_plan_item_id}"
        flags.append({"severity": "high",
                      "message": f"This exact photo was already submitted for {ref}."})
    if expected and expected.get("without_nutrition_data"):
        flags.append({"severity": "low", "message": "No nutrition data on file for planned ingredient(s): "
                      + ", ".join(expected["without_nutrition_data"]) + "; planned nutrition is understated."})
    order = {"high": 0, "medium": 1, "low": 2}
    out["flags"] = sorted(flags, key=lambda f: order.get(f["severity"], 3))
    return out


def store(verification: Verification, ai: dict, item_id: Optional[int]) -> None:
    """Persist the analysis on the verification row."""
    verification.meal_plan_item_id = item_id
    verification.photo_hash = ai.get("photo_hash")
    verification.ai_result = json.dumps(ai, default=str)
    score = (ai.get("score") or {})
    verification.ai_score = score.get("total")
    verification.ai_status = score.get("status") if ai.get("available") else "UNAVAILABLE"


def load(verification: Verification) -> Optional[dict]:
    try:
        return json.loads(verification.ai_result) if verification.ai_result else None
    except ValueError:
        return None
