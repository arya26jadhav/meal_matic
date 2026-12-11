"""Run:  python -m pytest tests/test_meal_bands_seasons.py   (no database needed)
Covers per-day season, age/gender bands, portion scaling and per-school budget allocation."""
import os, sys
from datetime import date, timedelta
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from optimization import bands as B
from optimization import seasons as SE
from optimization import solver as S
from optimization.budget import allocate_school_spend
if S.pywraplp is None:
    from tests import fake_pywraplp
    S.pywraplp = fake_pywraplp

ING = {
    1: S.IngredientInfo(1, "Rice",  {"calories": 350, "protein": 7, "iron": 0.8, "calcium": 10}, 0, 5000, 42),
    2: S.IngredientInfo(2, "Dal",   {"calories": 340, "protein": 22, "iron": 5, "calcium": 70}, 0, 2000, 110),
    3: S.IngredientInfo(3, "Veg",   {"calories": 40, "protein": 2, "iron": 1.5, "calcium": 40}, 0, 2000, 30),
    4: S.IngredientInfo(4, "Wheat", {"calories": 340, "protein": 12, "iron": 4, "calcium": 40}, 0, 5000, 35),
}
def R(i, name, q, season="all"):
    return S.Recipe(i, name, q, 0.8, season=season)
RECIPES = [R(1, "Rice+Dal", {1: .10, 2: .03, 3: .05}), R(2, "Roti+Dal", {4: .10, 2: .03, 3: .05}),
           R(3, "Khichdi", {1: .08, 2: .05, 3: .05}), R(4, "Dal Rice 2", {1: .11, 2: .04})]


def days_from(d0, n):
    return [d0 + timedelta(days=i) for i in range(n)]


def problem(days, recipes=RECIPES, **kw):
    base = dict(days=days, students={d: 300 for d in days}, recipes=recipes, ingredients=ING,
                targets={"calories": 450, "protein": 12}, budget=10**7, max_repeats=3,
                season_by_day=SE.seasons_by_day(days))
    base.update(kw)
    return S.Problem(**base)


# ------------------------------------------------------------------ seasons
def test_season_is_decided_per_day():
    assert SE.season_of(date(2026, 9, 30)) == "monsoon" and SE.season_of(date(2026, 10, 1)) == "winter"
    assert SE.season_of(date(2026, 4, 10)) == "summer"
    assert SE.recipe_in_season("summer, monsoon", "monsoon") and not SE.recipe_in_season("winter", "summer")
    assert SE.recipe_in_season(None, "winter") and SE.recipe_in_season("all", "summer")


def test_recipes_follow_the_season_of_each_day():
    days = days_from(date(2026, 9, 28), 6)               # 28-30 Sep monsoon, 1-3 Oct winter
    recs = [R(1, "Rice+Dal", {1: .10, 2: .03, 3: .05}, "monsoon"), R(2, "Roti+Dal", {4: .10, 2: .03, 3: .05}, "winter"),
            R(3, "Khichdi", {1: .08, 2: .05, 3: .05}), R(4, "Dal Rice 2", {1: .11, 2: .04}, "all")]
    r = S.solve(problem(days, recs))
    for row in r["plan"]:
        tag = {1: "monsoon", 2: "winter"}.get(row["meal_id"])
        assert tag is None or tag == SE.season_of(date.fromisoformat(row["date"])), row
    assert {x["date"]: x["season"] for x in r["plan"]}["2026-09-30"] == "monsoon"


def test_recipe_out_of_season_for_whole_plan_is_excluded_with_reason():
    days = days_from(date(2026, 4, 6), 3)                # summer
    recs = RECIPES[:3] + [R(4, "Hot Soup", {1: .11, 2: .04}, "winter")]
    r = S.solve(problem(days, recs))
    assert any(e["meal_id"] == 4 and e["reason"].startswith("season") for e in r["excluded_recipes"])
    assert all(row["meal_id"] != 4 for row in r["plan"])


def test_day_with_no_seasonal_recipe_still_gets_a_meal_and_a_warning():
    days = days_from(date(2026, 4, 6), 3)
    recs = [R(1, "Only Winter A", {1: .10, 2: .03}, "winter"), R(2, "Only Winter B", {4: .10, 2: .03}, "winter")]
    r = S.solve(problem(days, recs, max_repeats=3))
    assert len(r["plan"]) == 3                                     # a meal is still served every day
    assert any("in season" in w for w in r["warnings"])


# ------------------------------------------------------------------ bands + portions
def two_bands(days, girls_iron=8.1):
    return [S.BandSpec("primary", "Primary", {"calories": 450, "protein": 12, "iron": 4.8},
                       {d: 200.0 for d in days}, {"iron"}),
            S.BandSpec("upper:girls", "Upper primary girls", {"calories": 700, "protein": 20, "iron": girls_iron},
                       {d: 100.0 for d in days}, {"iron"})]


def test_each_band_gets_its_own_portion_and_meets_its_own_calories():
    days = days_from(date(2026, 10, 19), 4)
    r = S.solve(problem(days, bands=two_bands(days), portion_scaling=True))
    assert r["plan"]
    for row in r["plan"]:
        prim, upper = row["by_band"]
        assert upper["portion_multiplier"] > prim["portion_multiplier"]
        assert upper["portion_g_per_student"] > prim["portion_g_per_student"]
        assert prim["nutrition_compliance_pct"]["calories"] >= 99.5
        assert upper["nutrition_compliance_pct"]["calories"] >= 99.5
    assert r["bands"] and {b["band"] for b in r["bands"]} == {"primary", "upper:girls"}


def test_ingredient_demand_uses_portion_weighted_headcount():
    days = days_from(date(2026, 10, 19), 3)
    scaled = S.solve(problem(days, bands=two_bands(days), portion_scaling=True, max_repeats=3))
    flat = S.solve(problem(days, bands=two_bands(days), portion_scaling=False, max_repeats=3))
    kg = lambda res: sum(x["required_kg"] for x in res["ingredient_requirements"])
    assert kg(scaled) > kg(flat)          # upper-primary children eat more than one standard serving


def test_iron_is_advisory_and_never_makes_the_plan_infeasible():
    days = days_from(date(2026, 10, 19), 3)
    bands = two_bands(days, girls_iron=40.0)             # impossible iron target
    r = S.solve(problem(days, bands=bands, portion_scaling=True))
    assert r["feasible"] and not r["unmet_nutrition"]
    assert r["advisory_nutrition_gaps"] and all(g["nutrient"] == "iron" for g in r["advisory_nutrition_gaps"])


def test_explicit_target_is_binding():
    days = days_from(date(2026, 10, 19), 3)
    bands = two_bands(days)
    bands[0].targets["protein"] = 60.0                    # unreachable, and not advisory
    r = S.solve(problem(days, bands=bands, portion_scaling=True))
    assert not r["feasible"] and any(u["band"] == "primary" and u["nutrient"] == "protein" for u in r["unmet_nutrition"])


def test_headline_compliance_is_the_worst_band():
    days = days_from(date(2026, 10, 19), 3)
    r = S.solve(problem(days, bands=two_bands(days), portion_scaling=False))
    for row in r["plan"]:
        worst = min(b["nutrition_compliance_pct"]["calories"] for b in row["by_band"])
        assert abs(row["nutrition_compliance_pct"]["calories"] - worst) < 0.11


# ------------------------------------------------------------------ band construction
def test_bands_split_by_stage_and_gender_and_match_demand():
    rows = {1: [{"grade": str(g), "boys": 20, "girls": 22} for g in range(1, 9)],
            2: [{"grade": "Class 3", "boys": 10, "girls": 10}]}
    d0 = date(2026, 10, 19)
    demand = {1: {d0: 300}, 2: {d0: 40}}
    bands, notes = B.build_bands(rows, demand)
    keys = {b.key for b in bands}
    assert "primary:7-9" in keys and "upper_primary:10-12:girls" in keys and "upper_primary:10-12:boys" in keys
    assert abs(sum(b.students[d0] for b in bands) - 340) < 1e-6          # nobody lost or double counted
    girls = next(b for b in bands if b.key.endswith("10-12:girls")); boys = next(b for b in bands if b.key.endswith("10-12:boys"))
    assert girls.targets["iron"] > boys.targets["iron"]                    # gender matters for iron
    assert girls.targets["calories"] == boys.targets["calories"] == 700
    prim = next(b for b in bands if b.key == "primary:7-9")
    assert prim.targets["calories"] == 450 and prim.targets["protein"] == 12


def test_school_without_class_data_falls_back_and_is_reported():
    d0 = date(2026, 10, 19)
    bands, notes = B.build_bands({}, {7: {d0: 100}})
    assert notes["schools_without_class_data"] == [7] and bands[0].targets["calories"] == 450 and not bands[0].advisory


def test_request_targets_override_and_become_binding():
    rows = {1: [{"grade": "2", "boys": 10, "girls": 10}]}
    bands, _ = B.build_bands(rows, {1: {date(2026, 10, 19): 20}}, override_targets={"iron": 9})
    assert bands[0].targets["iron"] == 9 and "iron" not in bands[0].advisory and "calcium" in bands[0].advisory


def test_grade_parsing():
    assert B.parse_grade("Class VI") == 6 and B.parse_grade("8th") == 8 and B.parse_grade("LKG") == 0
    assert B.parse_grade("??", "11-14") == 6 and B.parse_grade("??") is None


# ------------------------------------------------------------------ per-school budget
def test_school_spend_allocation_adds_up_and_flags_overruns():
    d1, d2 = date(2026, 10, 19), date(2026, 10, 20)
    result = {"total_purchase_cost": 1000.0,
              "plan": [{"date": d1.isoformat(), "estimated_cost": 600.0}, {"date": d2.isoformat(), "estimated_cost": 400.0}]}
    per_school = {1: {d1: 300, d2: 300}, 2: {d1: 100, d2: 100}}
    out = allocate_school_spend(result, per_school, {1: 900.0, 2: 100.0}, {1: "A", 2: "B"})
    assert abs(sum(r["allocated_cash_spend"] for r in out["rows"]) - 1000.0) < 0.05
    a, b = out["rows"]
    assert a["allocated_cash_spend"] == 750.0 and a["within_budget"] and not b["within_budget"]
    assert out["warnings"] and "B" in out["warnings"][0]
