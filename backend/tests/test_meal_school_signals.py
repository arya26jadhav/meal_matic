"""Run:  python -m pytest tests/test_meal_school_signals.py   (no database needed)
Covers the school-specific attendance / acceptance / wastage inputs of the optimizer."""
import os, sys
from datetime import date, timedelta
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from optimization import bands as B
from optimization import school_signals as G
from optimization import solver as S
if S.pywraplp is None:
    from tests import fake_pywraplp
    S.pywraplp = fake_pywraplp

D0 = date(2026, 10, 19)


def test_shrink_blends_small_samples_toward_the_prior():
    assert G.shrink(0, 0, 0.7) == 0.7 and G.shrink(0, 0, None) is None
    assert G.shrink(3.0, 3, None) == 1.0
    assert abs(G.shrink(0.0, 1, 0.8) - 0.6) < 1e-9          # one bad day moves a school only part-way
    assert G.shrink(0.0, 30, 0.8) < 0.08                    # lots of history dominates the prior


def test_grade_attendance_rates_per_class():
    att = {D0 + timedelta(days=i): {"2": 18, "8": 10} for i in range(10)}
    rates = G.grade_attendance_rates(att, lambda d: {"2": 20, "8": 20}, before=D0 + timedelta(days=30))
    assert abs(rates["2"] - 0.9) < 1e-9 and abs(rates["8"] - 0.5) < 1e-9
    assert G.grade_attendance_rates(att, lambda d: {"2": 20, "8": 20}, before=D0) == {}      # nothing before D0


def test_bands_weight_children_by_this_schools_class_attendance():
    rows = {1: [{"grade": "2", "boys": 50, "girls": 50, "att": 0.95},
                {"grade": "7", "boys": 50, "girls": 50, "att": 0.60}]}
    bands, _ = B.build_bands(rows, {1: {D0: 300}})
    prim = next(b for b in bands if b.key.startswith("primary"))
    upper = [b for b in bands if b.key.startswith("upper")]
    assert abs(prim.students[D0] + sum(b.students[D0] for b in upper) - 300) < 1e-6   # total still the forecast
    assert prim.students[D0] > 300 * 0.5                                              # more of the plate goes to the class that shows up
    flat, _ = B.build_bands({1: [dict(r, att=None) for r in rows[1]]}, {1: {D0: 300}})
    assert abs(next(b for b in flat if b.key.startswith("primary")).students[D0] - 150) < 1e-6


def test_dish_penalty_prefers_what_this_school_accepts_and_wastes_less():
    cost = {1: 5.0, 2: 5.0}
    demand = {10: {D0: 100}, 11: {D0: 100}}
    acc = {(10, 1): (0.4 * 20, 20)}                       # school 10 dislikes dish 1 (40% acceptance, 20 ratings)
    waste = {(10, 1): (0.3 * 10, 10), (11, 2): (0.05 * 10, 10)}
    pen, stats = G.dish_penalties(cost, demand, acc, {1: 0.8, 2: 0.8}, waste, {10: 0.1, 11: 0.1}, 2.0, 1.0)
    assert stats[(10, 1)]["acceptance"] < 0.5 and stats[(10, 1)]["waste_rate"] > 0.2
    assert pen[(1, D0)] > pen[(2, D0)]                    # dish 1 costs more to cook for these schools


def test_no_history_means_no_penalty():
    pen, stats = G.dish_penalties({1: 5.0}, {10: {D0: 100}}, {}, {}, {}, {}, 2.0, 1.0)
    assert pen == {} and stats == {}


def test_solver_avoids_the_dish_this_school_rejects():
    ing = {1: S.IngredientInfo(1, "Rice", {"calories": 350, "protein": 8}, 0, 9999, 40),
           2: S.IngredientInfo(2, "Dal", {"calories": 340, "protein": 22}, 0, 9999, 100)}
    recs = [S.Recipe(1, "Dish A", {1: .10, 2: .03}), S.Recipe(2, "Dish B", {1: .10, 2: .03})]   # identical nutrition and cost
    days = [D0 + timedelta(days=i) for i in range(4)]
    pen = {(1, d): 5000.0 for d in days}                  # this school's children reject A
    p = S.Problem(days=days, students={d: 100 for d in days}, recipes=recs, ingredients=ing,
                  targets={"calories": 450, "protein": 12}, budget=10**7, max_repeats=4, allow_consecutive=True,
                  dish_penalty=pen)
    r = S.solve(p)
    assert [row["meal_id"] for row in r["plan"]] == [2, 2, 2, 2]


def test_school_day_details_and_forecast_summary():
    fc = {"schools": [{"school_id": 7,
                       "attendance": [{"date": D0.isoformat(), "predicted_rate": 0.9}],
                       "wastage": {"days": [
                           {"date": D0.isoformat(), "is_working_day": True, "expected_present": 270, "expected_demand": 250,
                            "recommended_prepared": 270, "planned_prepared": 320, "predicted_waste_rate": 0.15,
                            "waste_rate_at_recommended": 0.05, "predicted_waste_meals": 48,
                            "waste_meals_at_recommended": 14, "potential_savings_meals": 34},
                           {"date": (D0 + timedelta(days=1)).isoformat(), "is_working_day": False,
                            "recommended_prepared": None}]}}]}
    det = G.school_day_details(fc)
    assert list(det[7]) == [D0] and det[7][D0]["predicted_attendance_rate"] == 0.9
    out = G.forecast_summary(det, {D0}, 12.0)
    assert out["recommended_prepared"] == 270 and out["potential_savings_meals"] == 34
    assert out["estimated_waste_saving_rs"] == 408.0
