"""Run:  python -m pytest tests/test_meal_optimizer.py
Uses real OR-Tools when installed, otherwise a scipy stand-in (see fake_pywraplp.py)."""
import os, sys
from datetime import date, timedelta
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from optimization import solver as S
if S.pywraplp is None:
    from tests import fake_pywraplp
    S.pywraplp = fake_pywraplp

# nutrition per 100 g: kcal, protein g, iron mg, calcium mg
ING = {
    1: S.IngredientInfo(1, "Rice",   {"calories": 350, "protein": 7, "iron": 0.8, "calcium": 10}, 500, 1000, 42),
    2: S.IngredientInfo(2, "Dal",    {"calories": 340, "protein": 22, "iron": 5, "calcium": 70}, 15, 100, 110),
    3: S.IngredientInfo(3, "Veg",    {"calories": 40, "protein": 2, "iron": 1.5, "calcium": 40}, 50, 200, 30),
    4: S.IngredientInfo(4, "Wheat",  {"calories": 340, "protein": 12, "iron": 4, "calcium": 40}, 200, 500, 35),
    5: S.IngredientInfo(5, "Eggs",   {"calories": 150, "protein": 13, "iron": 1.8, "calcium": 50}, 0, 0, 12),
}
RECIPES = [
    S.Recipe(1, "Rice+Dal+Veg",   {1: .10, 2: .03, 3: .05}, 0.85),
    S.Recipe(2, "Khichdi+Veg",    {1: .08, 2: .05, 3: .05}, 0.70),
    S.Recipe(3, "Roti+Dal+Veg",   {4: .10, 2: .03, 3: .05}, 0.80),
    S.Recipe(4, "Rice+Dal",       {1: .11, 2: .03}, 0.60),
    S.Recipe(5, "Egg Rice",       {1: .10, 5: .05}, 0.9),      # eggs: no stock, not purchasable -> excluded
]
DAYS = [date(2026, 10, 19) + timedelta(days=i) for i in range(5)]

def problem(**kw):
    base = dict(days=DAYS, students={d: 400 for d in DAYS}, recipes=RECIPES, ingredients=ING,
                targets={"calories": 450, "protein": 12}, budget=200000, max_repeats=2)
    base.update(kw)
    return S.Problem(**base)

def test_basic_plan_is_valid():
    r = S.solve(problem())
    assert r["plan"] and len(r["plan"]) == 5
    meals = [p["meal_id"] for p in r["plan"]]
    assert all(meals.count(m) <= 2 for m in set(meals))                  # repetition cap
    assert all(a != b for a, b in zip(meals, meals[1:]))                 # no back-to-back repeat
    assert 5 not in meals                                                # excluded recipe never used
    assert any(e["meal_id"] == 5 for e in r["excluded_recipes"])
    assert r["feasible"] and not r["unmet_nutrition"]

def test_stock_is_respected_and_procurement_covers_shortfall():
    r = S.solve(problem())
    need = {row["ingredient_id"]: row for row in r["ingredient_requirements"]}
    proc = {row["ingredient_id"]: row["quantity_kg"] for row in r["procurement"]}
    for i, row in need.items():
        assert row["required_kg"] <= ING[i].stock_kg + proc.get(i, 0) + 1e-6
        assert proc.get(i, 0) <= ING[i].purchasable_kg + 1e-6

def test_tight_budget_is_reported_not_hidden():
    r = S.solve(problem(budget=100))
    assert r["plan"]
    assert not r["feasible"] and any("over budget" in w for w in r["warnings"])

def test_unreachable_nutrition_is_reported():
    r = S.solve(problem(targets={"calories": 450, "protein": 40}))
    assert r["plan"] and r["unmet_nutrition"] and not r["feasible"]

def test_too_few_recipes_gives_clear_message():
    r = S.solve(problem(recipes=RECIPES[:1]))
    assert not r["plan"] and "recipe" in r["warnings"][0].lower()

def test_dal_stock_limit_forces_variety():
    # stock 15 kg + purchasable 100 kg caps dal at 115 kg
    r = S.solve(problem())
    dal = next(x for x in r["ingredient_requirements"] if x["ingredient_id"] == 2)
    assert dal["required_kg"] <= 115 + 1e-6
