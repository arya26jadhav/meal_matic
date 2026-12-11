"""Run:  python -m pytest tests/test_meal_regions.py   (no database needed)"""
import os, sys
from datetime import date, timedelta
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from optimization import regions as R
from optimization import solver as S
if S.pywraplp is None:
    from tests import fake_pywraplp
    S.pywraplp = fake_pywraplp

KNOWN = ["Maharashtra", "Tamil Nadu", "Gujarat", "All regions"]


def test_region_resolution_priority():
    schools = [
        {"school_id": 1, "region": "Gujarat", "location": "Hadapsar, Pune, Maharashtra"},   # profile wins
        {"school_id": 2, "region": None, "location": "Hadapsar, Pune, Maharashtra 411028"},   # from address
        {"school_id": 3, "region": None, "location": "Somewhere unlabelled"},                 # unknown
    ]
    out, how = R.resolve_school_regions(schools, KNOWN)
    assert out == {1: "Gujarat", 2: "Maharashtra", 3: None}
    assert how[1] == "school profile" and how[2].startswith("matched") and how[3] == "unknown"
    out, how = R.resolve_school_regions(schools, KNOWN, override="Tamil Nadu")
    assert set(out.values()) == {"Tamil Nadu"} and set(how.values()) == {"request"}


def test_region_match_is_whole_word_and_case_insensitive():
    assert R.match_region("chennai, TAMIL  NADU", KNOWN) == "Tamil Nadu"
    assert R.match_region("Gujaratinagar", KNOWN) is None        # not a whole word


def test_recipe_region_rules():
    served = {"maharashtra"}
    assert R.recipe_region_check(None, served)[0]
    assert R.recipe_region_check("All regions", served)[0]
    assert R.recipe_region_check("maharashtra", served)[0]       # case-insensitive
    ok, why = R.recipe_region_check("Gujarat", served)
    assert not ok and "Gujarat" in why
    assert R.recipe_region_check("Gujarat", set())[0]            # unknown school region: not restricted
    ok, why = R.recipe_region_check("Maharashtra", {"maharashtra", "gujarat"})
    assert not ok and "also serves" in why                       # mixed regions: only neutral recipes


def test_solver_never_picks_a_region_excluded_recipe_and_says_why():
    ing = {1: S.IngredientInfo(1, "Rice", {"calories": 350, "protein": 7}, 1000, 1000, 40),
           2: S.IngredientInfo(2, "Dal", {"calories": 340, "protein": 22}, 1000, 1000, 100)}
    served = {"maharashtra"}
    rec = []
    for mid, name, region in [(1, "Misal", "Maharashtra"), (2, "Thepla", "Gujarat"),
                              (3, "Khichdi", None), (4, "Varan Bhat", "Maharashtra")]:
        ok, why = R.recipe_region_check(region, served)
        rec.append(S.Recipe(mid, name, {1: .08, 2: .04}, 0.8, region_ok=ok, region_note=why))
    days = [date(2026, 10, 19) + timedelta(days=i) for i in range(3)]
    r = S.solve(S.Problem(days=days, students={d: 100 for d in days}, recipes=rec, ingredients=ing,
                          targets={"calories": 400, "protein": 10}, budget=None, max_repeats=1))
    used = {p["meal_id"] for p in r["plan"]}
    assert 2 not in used and used <= {1, 3, 4}
    ex = next(e for e in r["excluded_recipes"] if e["meal_id"] == 2)
    assert ex["reason"].startswith("region:") and "Gujarat" in ex["reason"]
