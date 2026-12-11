"""Per-school planning: resource split, consolidation, and genuinely different plans per school.
Run: python -m pytest tests/test_meal_personalize.py"""
import copy, os, sys
from datetime import date, timedelta
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from optimization import solver as S, personalize as P
if S.pywraplp is None:
    from tests import fake_pywraplp
    S.pywraplp = fake_pywraplp
from tests.test_meal_optimizer import ING, DAYS

SOUTH = S.Recipe(10, "Sambar Rice", {1: .10, 2: .04, 3: .05}, 0.9, region_ok=True)
NORTH = S.Recipe(11, "Roti Dal", {4: .10, 2: .04, 3: .05}, 0.9, region_ok=True)
SOUTH2 = S.Recipe(12, "Khichdi", {1: .08, 2: .05, 3: .05}, 0.8)
NORTH_ONLY = S.Recipe(11, "Roti Dal", {4: .10, 2: .04, 3: .05}, 0.9, region_ok=False, region_note="not for this state")


def prob(students, recipes, budget=200000, targets=None, bands=None):
    ing = copy.deepcopy(ING)
    return S.Problem(days=DAYS, students={d: students for d in DAYS}, recipes=recipes, ingredients=ing,
                     targets=targets or {"calories": 450, "protein": 12}, budget=budget, max_repeats=3,
                     kitchen_capacity_per_day=900, bands=bands)


def test_split_shares_sum_to_full_stock():
    ps = {1: prob(300, [SOUTH, SOUTH2]), 2: prob(100, [SOUTH, SOUTH2])}
    full = {i: x.stock_kg for i, x in ps[1].ingredients.items()}
    shares = P.split_shared_resources(ps)
    assert abs(shares[1] - 0.75) < 1e-9 and abs(shares[2] - 0.25) < 1e-9
    for i, f in full.items():
        assert abs(sum(p.ingredients[i].stock_kg for p in ps.values()) - f) < 1e-6
        assert abs(sum(p.ingredients[i].purchasable_kg for p in ps.values()) - ING[i].purchasable_kg) < 1e-6
    assert all(p.kitchen_capacity_per_day is None for p in ps.values())


def test_each_school_gets_its_own_menu_budget_and_targets():
    # school 1: regional restriction removes the roti dish; school 2: upper-primary targets, tight budget
    a = prob(200, [SOUTH, SOUTH2, NORTH_ONLY])
    b = prob(200, [SOUTH, SOUTH2, NORTH], budget=1.0, targets={"calories": 700, "protein": 20})
    ps = {1: a, 2: b}
    P.split_shared_resources(ps)
    ra, rb = S.solve(a), S.solve(b)
    assert ra["plan"] and 11 not in {r["meal_id"] for r in ra["plan"]}    # the other state's dish is never served here
    assert ra["budget"] == 200000 and rb["budget"] == 1.0                 # own budget each
    assert not rb["feasible"] and any("over budget" in w for w in rb["warnings"])
    assert ra["plan"][0]["nutrition_per_student"]["calories"] != rb["plan"][0]["nutrition_per_student"]["calories"] \
        or ra["plan"][0]["meal_id"] != rb["plan"][0]["meal_id"]


def test_plans_never_use_more_stock_than_exists():
    ps = {1: prob(200, [SOUTH, SOUTH2]), 2: prob(200, [SOUTH, SOUTH2])}
    full = {i: x.stock_kg for i, x in ps[1].ingredients.items()}
    P.split_shared_resources(ps)
    res = {sid: S.solve(p) for sid, p in ps.items()}
    assert all(r["plan"] for r in res.values())
    for i, f in full.items():
        used_from_stock = 0.0
        for r in res.values():
            for row in r["ingredient_requirements"]:
                if row["ingredient_id"] == i:
                    used_from_stock += min(row["required_kg"], row["in_stock_kg"])
        assert used_from_stock <= f + 1e-6


def test_consolidated_order_nets_stock_once_and_is_not_dearer():
    ps = {1: prob(300, [SOUTH, SOUTH2]), 2: prob(100, [SOUTH, SOUTH2])}
    full = {i: x.stock_kg for i, x in ps[1].ingredients.items()}
    prices = {i: x.price_per_kg for i, x in ps[1].ingredients.items()}
    P.split_shared_resources(ps)
    res = {sid: S.solve(p) for sid, p in ps.items()}
    assert all(r["plan"] for r in res.values())
    c = P.consolidate(res, full, prices, {i: x.name for i, x in ING.items()})
    assert c["total_purchase_cost"] <= c["sum_of_school_purchases"] + 0.01
    assert abs(c["saving_from_pooling_stock"] - (c["sum_of_school_purchases"] - c["total_purchase_cost"])) < 0.01


def test_kitchen_capacity_checked_across_schools():
    r = {1: {"plan": [{"date": "2026-10-19", "students": 600}]}, 2: {"plan": [{"date": "2026-10-19", "students": 500}]}}
    assert P.kitchen_warnings(r, 1000) and not P.kitchen_warnings(r, 1200) and not P.kitchen_warnings(r, None)
