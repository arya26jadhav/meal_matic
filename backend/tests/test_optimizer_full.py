"""Comprehensive end-to-end tests for the meal optimization engine and all 16 parameters.
Run: python -m pytest tests/test_optimizer_full.py  (or via unittest/python runner)
"""
import os
import sys
import tempfile
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from fastapi import HTTPException
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

import main
from database import Base
from models import (
    Attendance,
    Calendar,
    Enrollment,
    Feedback,
    Implementation,
    Ingredient,
    IngredientAvailability,
    IngredientNutrition,
    IngredientPrice,
    Inventory,
    Meal,
    MealIngredient,
    MealNutritionTarget,
    MealPlan,
    MealPlanItem,
    NutritionMicronutrientNorm,
    Organization,
    OrganizationSchoolAssignment,
    School,
    SchoolBudget,
    Supplier,
    SupplierIngredient,
    Wastage,
)
from optimization import solver as solver_mod
from optimization import units as units_mod

if solver_mod.pywraplp is None:
    from tests import fake_pywraplp
    solver_mod.pywraplp = fake_pywraplp


def _make_test_db():
    fd, path = tempfile.mkstemp(suffix=".db")
    os.close(fd)
    eng = create_engine(f"sqlite:///{path}", connect_args={"check_same_thread": False})
    Base.metadata.create_all(bind=eng)
    Session = sessionmaker(autocommit=False, autoflush=False, bind=eng)
    return eng, path, Session


def _seed_norms(db):
    db.add_all([
        MealNutritionTarget(
            scheme_name="PM POSHAN", school_stage="bal_vatika_primary",
            calories_kcal=450, protein_g=12, food_grains_g=100, pulses_g=20, vegetables_g=50, oil_fat_g=5,
            iron_mg=3.9, calcium_mg=180, source_name="PM POSHAN", source_url="https://pmposhan.education.gov.in", status="official_reference",
        ),
        MealNutritionTarget(
            scheme_name="PM POSHAN", school_stage="primary",
            calories_kcal=450, protein_g=12, food_grains_g=100, pulses_g=20, vegetables_g=50, oil_fat_g=5,
            iron_mg=4.8, calcium_mg=180, source_name="PM POSHAN", source_url="https://pmposhan.education.gov.in", status="official_reference",
        ),
        MealNutritionTarget(
            scheme_name="PM POSHAN", school_stage="upper_primary",
            calories_kcal=700, protein_g=20, food_grains_g=150, pulses_g=30, vegetables_g=75, oil_fat_g=7.5,
            iron_mg=6.3, calcium_mg=240, source_name="PM POSHAN", source_url="https://pmposhan.education.gov.in", status="official_reference",
        ),
    ])
    for bracket, gender, fe, ca in [
        ("4-6", "boys", 13.0, 600.0), ("4-6", "girls", 13.0, 600.0),
        ("7-9", "boys", 16.0, 600.0), ("7-9", "girls", 16.0, 600.0),
        ("10-12", "boys", 21.0, 800.0), ("10-12", "girls", 27.0, 800.0),
        ("13-15", "boys", 32.0, 800.0), ("13-15", "girls", 27.0, 800.0),
    ]:
        db.add(NutritionMicronutrientNorm(
            scheme_name="ICMR-NIN RDA", age_bracket=bracket, gender=gender,
            iron_rda_mg=fe, calcium_rda_mg=ca, meal_share=0.30,
            iron_meal_mg=round(fe * 0.30, 2), calcium_meal_mg=round(ca * 0.30, 1),
            source_name="ICMR-NIN RDA (30% meal share)", source_url="https://nin.res.in", status="official_reference",
        ))
    db.flush()


def _seed_core(db, start: date, seed_norms: bool = True) -> dict:
    if seed_norms:
        _seed_norms(db)
    org = Organization(organization_name="Akshaya Test Org", status="ACTIVE")
    db.add(org)
    db.flush()

    s1 = School(school_name="Pune Primary", region="Maharashtra", status="ACTIVE")
    db.add(s1)
    db.flush()
    db.add(OrganizationSchoolAssignment(
        organization_id=org.organization_id, school_id=s1.school_id,
        operation_start_date=start - timedelta(days=30), service_status="active",
    ))
    db.add(Enrollment(school_id=s1.school_id, academic_year="2026-27", class_grade="3", age_group="8-9", boys_count=50, girls_count=50))
    db.add(Enrollment(school_id=s1.school_id, academic_year="2026-27", class_grade="7", age_group="12-13", boys_count=25, girls_count=25))

    for i in range(10):
        d = start + timedelta(days=i)
        if d.weekday() < 5:
            db.add(Calendar(school_id=s1.school_id, date=d, day_type="WORKING"))
        else:
            db.add(Calendar(school_id=s1.school_id, date=d, day_type="HOLIDAY"))

    db.add(SchoolBudget(
        organization_id=org.organization_id, school_id=s1.school_id,
        budget_period_start=start, budget_period_end=start + timedelta(days=30),
        allocated_amount=150000, budget_type="monthly", status="active",
    ))

    # Rich nutrition ingredients so calories, protein, iron, and calcium can all be met
    rice = Ingredient(name="Rice", category="grain", unit="kg", status="active")
    ragi = Ingredient(name="Ragi", category="grain", unit="kg", status="active")
    moong = Ingredient(name="Moong dal", category="pulse", unit="kg", status="active")
    toor = Ingredient(name="Toor dal", category="pulse", unit="kg", status="active")
    spinach = Ingredient(name="Spinach", category="vegetable", unit="kg", status="active")
    oil = Ingredient(name="Groundnut oil", category="oil", unit="l", status="active")
    eggs = Ingredient(name="Eggs", category="protein", unit="pieces", status="active")
    db.add_all([rice, ragi, moong, toor, spinach, oil, eggs])
    db.flush()

    db.add_all([
        IngredientNutrition(ingredient_id=rice.ingredient_id, calories=360, protein=7.0, iron=0.8, calcium=10),
        IngredientNutrition(ingredient_id=ragi.ingredient_id, calories=336, protein=7.3, iron=3.9, calcium=344),
        IngredientNutrition(ingredient_id=moong.ingredient_id, calories=347, protein=24.0, iron=6.7, calcium=124),
        IngredientNutrition(ingredient_id=toor.ingredient_id, calories=335, protein=22.3, iron=5.0, calcium=73),
        IngredientNutrition(ingredient_id=spinach.ingredient_id, calories=23, protein=2.9, iron=2.7, calcium=99),
        IngredientNutrition(ingredient_id=oil.ingredient_id, calories=884, protein=0.0, iron=0.0, calcium=0.0),
        IngredientNutrition(ingredient_id=eggs.ingredient_id, calories=150, protein=13.0, iron=1.8, calcium=50),
    ])

    db.add(Inventory(organization_id=org.organization_id, ingredient_id=rice.ingredient_id, current_quantity=500, reserved_quantity=0, reorder_level=100))
    db.add(Inventory(organization_id=org.organization_id, ingredient_id=ragi.ingredient_id, current_quantity=500, reserved_quantity=0, reorder_level=450))
    db.add(Inventory(organization_id=org.organization_id, ingredient_id=moong.ingredient_id, current_quantity=50, reserved_quantity=0, reorder_level=20))
    # Toor dal is not in stock but purchasable; Eggs are neither in stock nor purchasable (missing!)
    sup = Supplier(supplier_name="Agro Supply", status="active")
    db.add(sup)
    db.flush()
    for ing, rate in [(rice, 42), (ragi, 48), (moong, 115), (toor, 125), (spinach, 35), (oil, 160)]:
        si = SupplierIngredient(supplier_id=sup.supplier_id, ingredient_id=ing.ingredient_id, rate=rate, available_quantity=1000)
        db.add(si)
        db.flush()
        db.add(IngredientPrice(supplier_ingredient_id=si.supplier_ingredient_id, price_per_unit=rate, effective_date=start))
        db.add(IngredientAvailability(organization_id=org.organization_id, ingredient_id=ing.ingredient_id, available_quantity=1000, availability_status="available"))

    # Recipes (neutral + Maharashtra + winter-only + missing-stock)
    m_ragi = Meal(meal_name="Ragi Moong Khichdi", meal_type="lunch", region="Maharashtra", season="all")
    m_varan = Meal(meal_name="Varan Bhaat Spinach", meal_type="lunch", region="Maharashtra", season="all")
    m_neutral = Meal(meal_name="Pan-India Ragi Dal", meal_type="lunch", region="all", season="all")
    m_neutral2 = Meal(meal_name="Pan-India Rice Dal Greens", meal_type="lunch", region="all", season="all")
    m_winter = Meal(meal_name="Winter Bajra Soup", meal_type="lunch", region="Maharashtra", season="winter")
    m_egg = Meal(meal_name="Egg Rice Bowl", meal_type="lunch", region="Maharashtra", season="all")
    m_bfast = Meal(meal_name="Morning Ragi Malt", meal_type="breakfast", region="all", season="all")
    db.add_all([m_ragi, m_varan, m_neutral, m_neutral2, m_winter, m_egg, m_bfast])
    db.flush()

    db.add_all([
        MealIngredient(meal_id=m_ragi.meal_id, ingredient_id=ragi.ingredient_id, unit="g", quantity_per_student=100),
        MealIngredient(meal_id=m_ragi.meal_id, ingredient_id=moong.ingredient_id, unit="kg", quantity_per_student=0.05),
        MealIngredient(meal_id=m_ragi.meal_id, ingredient_id=spinach.ingredient_id, unit="g", quantity_per_student=80),
        MealIngredient(meal_id=m_ragi.meal_id, ingredient_id=oil.ingredient_id, unit="ml", quantity_per_student=10),

        MealIngredient(meal_id=m_varan.meal_id, ingredient_id=rice.ingredient_id, unit="kg", quantity_per_student=0.08),
        MealIngredient(meal_id=m_varan.meal_id, ingredient_id=ragi.ingredient_id, unit="kg", quantity_per_student=0.05),
        MealIngredient(meal_id=m_varan.meal_id, ingredient_id=toor.ingredient_id, unit="kg", quantity_per_student=0.05),
        MealIngredient(meal_id=m_varan.meal_id, ingredient_id=spinach.ingredient_id, unit="kg", quantity_per_student=0.10),
        MealIngredient(meal_id=m_varan.meal_id, ingredient_id=oil.ingredient_id, unit="l", quantity_per_student=0.01),

        MealIngredient(meal_id=m_neutral.meal_id, ingredient_id=ragi.ingredient_id, unit="kg", quantity_per_student=0.10),
        MealIngredient(meal_id=m_neutral.meal_id, ingredient_id=moong.ingredient_id, unit="kg", quantity_per_student=0.05),
        MealIngredient(meal_id=m_neutral.meal_id, ingredient_id=spinach.ingredient_id, unit="kg", quantity_per_student=0.08),
        MealIngredient(meal_id=m_neutral.meal_id, ingredient_id=oil.ingredient_id, unit="l", quantity_per_student=0.01),

        MealIngredient(meal_id=m_neutral2.meal_id, ingredient_id=rice.ingredient_id, unit="kg", quantity_per_student=0.08),
        MealIngredient(meal_id=m_neutral2.meal_id, ingredient_id=ragi.ingredient_id, unit="kg", quantity_per_student=0.05),
        MealIngredient(meal_id=m_neutral2.meal_id, ingredient_id=toor.ingredient_id, unit="kg", quantity_per_student=0.05),
        MealIngredient(meal_id=m_neutral2.meal_id, ingredient_id=spinach.ingredient_id, unit="kg", quantity_per_student=0.10),

        MealIngredient(meal_id=m_winter.meal_id, ingredient_id=rice.ingredient_id, unit="kg", quantity_per_student=0.10),
        MealIngredient(meal_id=m_winter.meal_id, ingredient_id=toor.ingredient_id, unit="kg", quantity_per_student=0.04),

        MealIngredient(meal_id=m_egg.meal_id, ingredient_id=rice.ingredient_id, unit="kg", quantity_per_student=0.10),
        MealIngredient(meal_id=m_egg.meal_id, ingredient_id=eggs.ingredient_id, unit="pieces", quantity_per_student=2),

        MealIngredient(meal_id=m_bfast.meal_id, ingredient_id=ragi.ingredient_id, unit="g", quantity_per_student=60),
        MealIngredient(meal_id=m_bfast.meal_id, ingredient_id=moong.ingredient_id, unit="g", quantity_per_student=20),
    ])
    db.commit()
    return {
        "org_id": org.organization_id,
        "s1_id": s1.school_id,
        "rice_id": rice.ingredient_id,
        "ragi_id": ragi.ingredient_id,
        "moong_id": moong.ingredient_id,
        "toor_id": toor.ingredient_id,
        "spinach_id": spinach.ingredient_id,
        "oil_id": oil.ingredient_id,
        "eggs_id": eggs.ingredient_id,
        "m_ragi_id": m_ragi.meal_id,
        "m_varan_id": m_varan.meal_id,
        "m_neutral_id": m_neutral.meal_id,
        "m_neutral2_id": m_neutral2.meal_id,
        "m_winter_id": m_winter.meal_id,
        "m_egg_id": m_egg.meal_id,
        "m_bfast_id": m_bfast.meal_id,
    }


def _call_optimize(Session, org_id: int, payload: dict):
    from organization_optimizer import OptimizeRequest, optimize_meal_plan
    with Session() as db:
        try:
            body = optimize_meal_plan(organization_id=org_id, req=OptimizeRequest(**payload), db=db)
            return 200, body
        except HTTPException as exc:
            return exc.status_code, {"detail": exc.detail}


def _call_list_plans(Session, org_id: int):
    from organization_meal_plan import get_organization_meal_plans
    with Session() as db:
        return get_organization_meal_plans(organization_id=org_id, db=db)


def test_budget_too_small_reports_infeasible_without_overspending():
    eng, path, Session = _make_test_db()
    start = date(2026, 4, 6)  # Monday (summer)
    try:
        with Session() as db:
            ids = _seed_core(db, start)
            db.query(Inventory).delete()
            db.commit()
        status, body = _call_optimize(
            Session, ids["org_id"],
            {"start_date": start.isoformat(), "days": 5, "budget": 1.0, "hard_budget": True},
        )
        assert status == 200, body
        assert body["feasible"] is False
        assert body["plan"] == []
        assert body["total_purchase_cost"] <= 1.0
        assert any("budget" in w.lower() for w in body["warnings"])
    finally:
        eng.dispose()
        os.remove(path)


def test_school_with_no_enrollment_returns_clear_error():
    eng, path, Session = _make_test_db()
    start = date(2026, 4, 6)
    try:
        with Session() as db:
            ids = _seed_core(db, start)
            db.query(Enrollment).filter(Enrollment.school_id == ids["s1_id"]).delete()
            db.commit()
        status, body = _call_optimize(
            Session, ids["org_id"],
            {"start_date": start.isoformat(), "days": 5},
        )
        assert status == 400, body
        assert "enrollment" in body["detail"].lower()
    finally:
        eng.dispose()
        os.remove(path)


def test_out_of_season_recipe_is_excluded_with_reason():
    eng, path, Session = _make_test_db()
    start = date(2026, 4, 6)  # summer
    try:
        with Session() as db:
            ids = _seed_core(db, start)
        status, body = _call_optimize(
            Session, ids["org_id"],
            {"start_date": start.isoformat(), "days": 5, "allow_substitutions": False},
        )
        assert status == 200, body
        excluded = {e["meal_id"]: e for e in body["excluded_recipes"]}
        assert ids["m_winter_id"] in excluded
        assert "season" in excluded[ids["m_winter_id"]]["reason"].lower()
        assert all(row["meal_id"] != ids["m_winter_id"] for row in body["plan"])
    finally:
        eng.dispose()
        os.remove(path)


def test_missing_nutrient_norm_raises_clear_error():
    eng, path, Session = _make_test_db()
    start = date(2026, 4, 6)
    try:
        with Session() as db:
            ids = _seed_core(db, start, seed_norms=False)
        status, body = _call_optimize(
            Session, ids["org_id"],
            {"start_date": start.isoformat(), "days": 5},
        )
        assert status == 400, body
        assert "nutrition norms" in body["detail"].lower()
    finally:
        eng.dispose()
        os.remove(path)


def test_ingredient_in_stock_vs_missing_and_low_stock_flag():
    eng, path, Session = _make_test_db()
    start = date(2026, 4, 6)
    try:
        with Session() as db:
            ids = _seed_core(db, start)
        status, body = _call_optimize(
            Session, ids["org_id"],
            {"start_date": start.isoformat(), "days": 5, "allow_substitutions": False},
        )
        assert status == 200, body
        excluded = {e["meal_id"]: e for e in body["excluded_recipes"]}
        assert ids["m_egg_id"] in excluded
        assert excluded[ids["m_egg_id"]].get("substitutes")
        assert any(a["ingredient_id"] == ids["ragi_id"] for a in body["low_stock_alerts"])
    finally:
        eng.dispose()
        os.remove(path)


def test_substitution_is_applied_and_reported_when_ingredient_missing():
    eng, path, Session = _make_test_db()
    start = date(2026, 4, 6)
    try:
        with Session() as db:
            ids = _seed_core(db, start)
            db.query(Meal).filter(Meal.meal_id != ids["m_egg_id"]).delete()
            db.commit()
        status, body = _call_optimize(
            Session, ids["org_id"],
            {"start_date": start.isoformat(), "days": 3, "max_repeats": 3, "allow_consecutive": True, "allow_substitutions": True},
        )
        assert status == 200, body
        assert body["plan"], body
        assert body["substitutions_used"], body
        assert body["substitutions_used"][0]["original_name"] == "Eggs"
        assert body["explanation"]["substitutions_used"]
    finally:
        eng.dispose()
        os.remove(path)


def test_shared_menu_across_two_regions_uses_neutral_recipes_and_most_restrictive_budget():
    eng, path, Session = _make_test_db()
    start = date(2026, 4, 6)
    try:
        with Session() as db:
            ids = _seed_core(db, start)
            s2 = School(school_name="Bengaluru School", region="Karnataka", status="ACTIVE")
            db.add(s2)
            db.flush()
            db.add(OrganizationSchoolAssignment(
                organization_id=ids["org_id"], school_id=s2.school_id,
                operation_start_date=start - timedelta(days=30), service_status="active",
            ))
            db.add(Enrollment(school_id=s2.school_id, academic_year="2026-27", class_grade="3", age_group="8-9", boys_count=50, girls_count=50))
            for i in range(10):
                d = start + timedelta(days=i)
                if d.weekday() < 5:
                    db.add(Calendar(school_id=s2.school_id, date=d, day_type="WORKING"))
            # Tighter budget on s2 (Rs 15,000 -> ~Rs 3,261 5-day slice) governs shared cap (~Rs 8,150 vs Pune's Rs 32,608)
            db.add(SchoolBudget(
                organization_id=ids["org_id"], school_id=s2.school_id,
                budget_period_start=start, budget_period_end=start + timedelta(days=30),
                allocated_amount=15000, budget_type="monthly", status="active",
            ))
            db.commit()
        status, body = _call_optimize(
            Session, ids["org_id"],
            {"start_date": start.isoformat(), "days": 5, "per_school": False, "meal_types": ["lunch"], "max_repeats": 3, "allow_substitutions": False},
        )
        assert status == 200, body
        assert body["plan"], body
        excluded = {e["meal_id"]: e for e in body["excluded_recipes"]}
        assert ids["m_varan_id"] in excluded
        assert all(row["meal_id"] in (ids["m_neutral_id"], ids["m_neutral2_id"]) for row in body["plan"])
        sc = body["explanation"]["shared_constraints"]
        assert sc["budget_rule"] == "most_restrictive_school"
        assert sc["governing_school_name"] == "Bengaluru School"
        assert "region-neutral" in sc["regions_rule"]
        assert body["budget"] == sc["shared_budget_cap"]
    finally:
        eng.dispose()
        os.remove(path)


def test_unit_conversions_and_meal_types_and_saved_draft_snapshot():
    assert abs(units_mod.quantity_to_kg(100, "g")[0] - 0.1) < 1e-9
    assert abs(units_mod.quantity_to_kg(250, "ml")[0] - 0.25) < 1e-9
    qty_explicit, warn_explicit = units_mod.quantity_to_kg(2, "pieces", "Eggs", piece_weight_g=50.0)
    assert abs(qty_explicit - 0.10) < 1e-9 and warn_explicit is None
    qty_missing, warn_missing = units_mod.quantity_to_kg(2, "pieces", "Eggs", piece_weight_g=None)
    assert qty_missing > 0 and warn_missing and "piece_weight_g" in warn_missing
    assert abs(units_mod.price_to_per_kg(5.0, "pieces", "Eggs", piece_weight_g=50.0)[0] - 100.0) < 1e-9

    eng, path, Session = _make_test_db()
    start = datetime.now(ZoneInfo("Asia/Kolkata")).date()
    try:
        with Session() as db:
            ids = _seed_core(db, start)
        status, body = _call_optimize(
            Session, ids["org_id"],
            {
                "start_date": start.isoformat(), "days": 3,
                "meal_types": ["breakfast", "lunch"],
                "max_repeats": 3, "allow_consecutive": True,
                "save_as_draft": True,
            },
        )
        assert status == 200, body
        assert len(body["plan"]) == 6
        assert {r["meal_type"] for r in body["plan"]} == {"breakfast", "lunch"}
        assert body["saved_meal_plan_ids"]

        plans = _call_list_plans(Session, ids["org_id"])
        assert plans and plans[0]["optimization_inputs"] is not None
        assert plans[0]["optimization_inputs"]["inputs_used"]["nutrition_norms_source"]
    finally:
        eng.dispose()
        os.remove(path)


def test_waste_feedback_history_and_previous_meal_id_used():
    eng, path, Session = _make_test_db()
    start = date(2026, 4, 6)
    prev_day = start - timedelta(days=3)
    try:
        with Session() as db:
            ids = _seed_core(db, start)
            imp = Implementation(school_id=ids["s1_id"])
            db.add(imp)
            db.flush()

            # Past active plan where m_ragi was served on prev_day (with high waste & low feedback)
            mp = MealPlan(
                school_id=ids["s1_id"], start_date=prev_day - timedelta(days=5), end_date=prev_day,
                total_budget=5000, expected_students=150, status="ACTIVE",
            )
            db.add(mp)
            db.flush()
            mpi = MealPlanItem(meal_plan_id=mp.meal_plan_id, meal_id=ids["m_ragi_id"], date=prev_day, expected_students=150)
            db.add(mpi)
            db.flush()
            db.add(Feedback(
                meal_plan_item_id=mpi.meal_plan_item_id, date=prev_day,
                taste_rating=1.0, quality_rating=1.0, quantity_rating=1.0,
            ))
            db.add(Wastage(
                implementation_id=imp.implementation_id, date=prev_day,
                prepared_quantity=100, served_quantity=40, leftover_quantity=60,
            ))
            db.commit()

        status, body = _call_optimize(
            Session, ids["org_id"],
            {"start_date": start.isoformat(), "days": 5, "allow_substitutions": False},
        )
        assert status == 200, body
        assert body["plan"], body
        # Day 1 must NOT repeat the previous active plan's last meal (m_ragi_id)
        assert body["plan"][0]["meal_id"] != ids["m_ragi_id"]
        # Explanation and school history must confirm waste & feedback signals were read
        hist = body["explanation"]["inputs_used"]["school_history"]
        assert hist["schools_with_dish_feedback"] >= 1
        assert hist["schools_with_dish_waste_history"] >= 1
        assert hist["dishes_scored"] >= 1
    finally:
        eng.dispose()
        os.remove(path)
