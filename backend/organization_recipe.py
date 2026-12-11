from decimal import Decimal
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from typing import List

from database import SessionLocal
from models import Ingredient, IngredientNutrition, Meal, MealIngredient, Organization
from optimization.substitutes import NUTRIENTS, load_org_ingredient_market
from optimization import units as units_mod
from schemas import (
    MealCreate, MealUpdate, MealOut,
    MealIngredientCreate, MealIngredientUpdate, MealIngredientOut,
)

router = APIRouter(prefix="/organization", tags=["organization-recipe"])


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def _get_organization_or_404(db: Session, organization_id: int) -> Organization:
    organization = db.query(Organization).filter(
        Organization.organization_id == organization_id
    ).first()
    if not organization:
        raise HTTPException(status_code=404, detail="Organization not found")
    return organization


def _get_meal_or_404(db: Session, organization_id: int, meal_id: int) -> Meal:
    meal = db.query(Meal).filter(Meal.meal_id == meal_id).first()
    if not meal:
        raise HTTPException(status_code=404, detail="Meal/recipe not found")
    return meal


def _compute_meal_metrics(db: Session, organization_id: int, meal_ids: List[int]) -> dict:
    """Compute per-student cost and nutrition for each meal_id using org prices & ingredient nutrition."""
    if not meal_ids:
        return {}
    links = db.query(MealIngredient).filter(MealIngredient.meal_id.in_(meal_ids)).all()
    if not links:
        return {}
    ing_ids = {l.ingredient_id for l in links}
    ings = {i.ingredient_id: i for i in db.query(Ingredient).filter(Ingredient.ingredient_id.in_(ing_ids)).all()}
    market = load_org_ingredient_market(db, organization_id, ing_ids)
    prices = market["price"]
    nut_rows = db.query(IngredientNutrition).filter(IngredientNutrition.ingredient_id.in_(ing_ids)).all()
    nut_map = {
        r.ingredient_id: {n: float(getattr(r, n) or 0.0) for n in NUTRIENTS}
        for r in nut_rows
    }

    by_meal: dict = {}
    for l in links:
        m = by_meal.setdefault(l.meal_id, {"cost": 0.0, "has_price": False, "nutrition": {n: 0.0 for n in NUTRIENTS}})
        ing = ings.get(l.ingredient_id)
        qty_kg, _ = units_mod.quantity_to_kg(
            float(l.quantity_per_student or 0.0),
            getattr(l, "unit", None) or (ing.unit if ing else "kg"),
            ing.name if ing else None,
            piece_weight_g=float(ing.piece_weight_g) if (ing and getattr(ing, "piece_weight_g", None) is not None) else None,
        )
        p = prices.get(l.ingredient_id)
        if p is not None:
            m["cost"] += qty_kg * p
            m["has_price"] = True
        nut = nut_map.get(l.ingredient_id)
        if nut:
            grams = qty_kg * 1000.0
            for n in NUTRIENTS:
                m["nutrition"][n] += (grams / 100.0) * nut[n]
    for m in by_meal.values():
        m["cost"] = round(m["cost"], 2) if m["has_price"] else None
        m["nutrition"] = {n: round(v, 1) for n, v in m["nutrition"].items()}
    return by_meal


def _enrich_meal_ingredients(db: Session, organization_id: int, rows: List[MealIngredient]) -> List[dict]:
    if not rows:
        return []
    ing_ids = {r.ingredient_id for r in rows}
    ings = {i.ingredient_id: i for i in db.query(Ingredient).filter(Ingredient.ingredient_id.in_(ing_ids)).all()}
    nuts = {
        n.ingredient_id: {k: float(getattr(n, k) or 0.0) for k in NUTRIENTS}
        for n in db.query(IngredientNutrition).filter(IngredientNutrition.ingredient_id.in_(ing_ids)).all()
    }
    market = load_org_ingredient_market(db, organization_id, ing_ids)
    out = []
    for r in rows:
        ing = ings.get(r.ingredient_id)
        stk = float(market["stock"].get(r.ingredient_id, 0.0))
        pur = float(market["purchasable"].get(r.ingredient_id, 0.0))
        prc = market["price"].get(r.ingredient_id)
        out.append({
            "meal_ingredient_id": r.meal_ingredient_id,
            "meal_id": r.meal_id,
            "ingredient_id": r.ingredient_id,
            "quantity_per_student": r.quantity_per_student,
            "unit": r.unit or (ing.unit if ing else "kg"),
            "ingredient_name": ing.name if ing else f"Ingredient {r.ingredient_id}",
            "category": ing.category if ing else None,
            "stock_kg": round(stk, 3),
            "purchasable_kg": round(pur, 3),
            "in_stock": stk > 0,
            "purchasable": pur > 0,
            "price_per_unit": round(prc, 2) if prc is not None else None,
            "nutrition_per_100g": nuts.get(r.ingredient_id),
        })
    return out


# ============================================================
# MEALS / RECIPES
# Gives the optimizer a set of feasible meals to choose from.
# ============================================================

@router.post("/{organization_id}/meals", response_model=MealOut)
def create_meal(organization_id: int, payload: MealCreate, db: Session = Depends(get_db)):
    _get_organization_or_404(db, organization_id)

    meal = Meal(**payload.model_dump())
    db.add(meal)
    db.commit()
    db.refresh(meal)
    return meal


@router.get("/{organization_id}/meals", response_model=List[MealOut])
def list_meals(organization_id: int, db: Session = Depends(get_db)):
    meals = db.query(Meal).order_by(Meal.meal_name.asc()).all()
    metrics = _compute_meal_metrics(db, organization_id, [m.meal_id for m in meals])
    out = []
    for m in meals:
        calc = metrics.get(m.meal_id, {})
        calc_cost = calc.get("cost")
        out.append({
            "meal_id": m.meal_id,
            "meal_name": m.meal_name,
            "meal_type": m.meal_type,
            "region": m.region,
            "season": m.season,
            "preparation_time": m.preparation_time,
            "estimated_cost": Decimal(str(calc_cost)) if calc_cost is not None else m.estimated_cost,
            "calculated_cost": Decimal(str(calc_cost)) if calc_cost is not None else None,
            "nutrition_per_student": calc.get("nutrition"),
        })
    return out


@router.put("/{organization_id}/meals/{meal_id}", response_model=MealOut)
def update_meal(organization_id: int, meal_id: int, payload: MealUpdate, db: Session = Depends(get_db)):
    meal = _get_meal_or_404(db, organization_id, meal_id)

    for key, value in payload.model_dump(exclude_unset=True).items():
        setattr(meal, key, value)

    db.commit()
    db.refresh(meal)
    return meal


@router.delete("/{organization_id}/meals/{meal_id}")
def delete_meal(organization_id: int, meal_id: int, db: Session = Depends(get_db)):
    meal = _get_meal_or_404(db, organization_id, meal_id)
    db.delete(meal)
    db.commit()
    return {"success": True, "message": "Meal deleted successfully"}


# ============================================================
# MEAL INGREDIENTS (recipe composition, per-student quantities)
# ============================================================

@router.post("/{organization_id}/meals/{meal_id}/ingredients", response_model=MealIngredientOut)
def add_meal_ingredient(organization_id: int, meal_id: int, payload: MealIngredientCreate, db: Session = Depends(get_db)):
    meal = _get_meal_or_404(db, organization_id, meal_id)
    if not db.query(Ingredient).filter(Ingredient.ingredient_id == payload.ingredient_id).first():
        raise HTTPException(status_code=404, detail="Ingredient not found")

    meal_ingredient = MealIngredient(meal_id=meal_id, **payload.model_dump())
    db.add(meal_ingredient)
    db.flush()
    calc = _compute_meal_metrics(db, organization_id, [meal_id]).get(meal_id, {})
    if calc.get("cost") is not None:
        meal.estimated_cost = Decimal(str(calc["cost"]))
    db.commit()
    db.refresh(meal_ingredient)
    return _enrich_meal_ingredients(db, organization_id, [meal_ingredient])[0]


@router.get("/{organization_id}/meals/{meal_id}/ingredients", response_model=List[MealIngredientOut])
def list_meal_ingredients(organization_id: int, meal_id: int, db: Session = Depends(get_db)):
    _get_meal_or_404(db, organization_id, meal_id)
    rows = db.query(MealIngredient).filter(MealIngredient.meal_id == meal_id).all()
    return _enrich_meal_ingredients(db, organization_id, rows)


@router.put("/{organization_id}/meals/{meal_id}/ingredients/{meal_ingredient_id}")
def update_meal_ingredient(
    organization_id: int,
    meal_id: int,
    meal_ingredient_id: int,
    payload: MealIngredientUpdate,
    db: Session = Depends(get_db),
):
    meal = _get_meal_or_404(db, organization_id, meal_id)
    meal_ingredient = db.query(MealIngredient).filter(
        MealIngredient.meal_ingredient_id == meal_ingredient_id,
        MealIngredient.meal_id == meal_id,
    ).first()
    if not meal_ingredient:
        raise HTTPException(status_code=404, detail="Meal ingredient not found")

    data = payload.model_dump(exclude_unset=True)
    if "ingredient_id" in data and data["ingredient_id"] is not None:
        if not db.query(Ingredient).filter(Ingredient.ingredient_id == data["ingredient_id"]).first():
            raise HTTPException(status_code=404, detail="Substitute ingredient not found")
    for key, value in data.items():
        if value is not None:
            setattr(meal_ingredient, key, value)

    db.flush()
    calc = _compute_meal_metrics(db, organization_id, [meal_id]).get(meal_id, {})
    if calc.get("cost") is not None:
        meal.estimated_cost = Decimal(str(calc["cost"]))
    db.commit()
    db.refresh(meal_ingredient)
    enriched = _enrich_meal_ingredients(db, organization_id, [meal_ingredient])[0]
    return {
        "ingredient": enriched,
        "meal_id": meal_id,
        "estimated_cost": float(meal.estimated_cost) if meal.estimated_cost is not None else calc.get("cost"),
        "nutrition_per_student": calc.get("nutrition"),
    }


@router.delete("/{organization_id}/meals/{meal_id}/ingredients/{meal_ingredient_id}")
def remove_meal_ingredient(organization_id: int, meal_id: int, meal_ingredient_id: int, db: Session = Depends(get_db)):
    meal = _get_meal_or_404(db, organization_id, meal_id)

    meal_ingredient = db.query(MealIngredient).filter(
        MealIngredient.meal_ingredient_id == meal_ingredient_id,
        MealIngredient.meal_id == meal_id,
    ).first()
    if not meal_ingredient:
        raise HTTPException(status_code=404, detail="Meal ingredient not found")

    db.delete(meal_ingredient)
    db.flush()
    calc = _compute_meal_metrics(db, organization_id, [meal_id]).get(meal_id, {})
    if calc.get("cost") is not None:
        meal.estimated_cost = Decimal(str(calc["cost"]))
    db.commit()
    return {"success": True, "message": "Ingredient removed from recipe"}
