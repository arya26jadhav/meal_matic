"""Tests for Step 4, Step 5, and Step 6 extensions:
- Ingredient.piece_weight_g + explicit missing-weight warning
- ML org-history priors vs explicit cold-start default warnings
- IngredientRegionSeason seasonal filtering + IngredientAvailability fallback
- Ingredient.is_allowed forbidden ingredient enforcement
- Kitchen prep time, storage/delivery capacity, supplier status, delivery lead time, inventory expiry
"""
import os
import sys
import tempfile
from datetime import date, timedelta

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from database import Base
from ml import service as ml_service
from models import (
    Attendance,
    Calendar,
    Enrollment,
    Implementation,
    Ingredient,
    IngredientAvailability,
    IngredientDietaryTag,
    IngredientNutrition,
    IngredientPrice,
    IngredientRegionSeason,
    IngredientSubstitution,
    Inventory,
    Kitchen,
    KitchenCapacity,
    Meal,
    MealIngredient,
    Organization,
    OrganizationSchoolAssignment,
    School,
    SchoolBudget,
    SchoolDietaryRestriction,
    StateProfile,
    Supplier,
    SupplierIngredient,
    Wastage,
)
from optimization import solver as solver_mod
from organization_optimizer import OptimizeRequest, get_ingredient_substitutes, optimize_meal_plan
from tests.test_optimizer_full import _seed_core

if solver_mod.pywraplp is None:
    from tests import fake_pywraplp
    solver_mod.pywraplp = fake_pywraplp


def _make_db():
    fd, path = tempfile.mkstemp(suffix=".db")
    os.close(fd)
    eng = create_engine(f"sqlite:///{path}", connect_args={"check_same_thread": False})
    Base.metadata.create_all(bind=eng)
    Session = sessionmaker(autocommit=False, autoflush=False, bind=eng)
    return eng, path, Session


def test_missing_piece_weight_warns_and_explicit_piece_weight_clears_warning():
    eng, path, Session = _make_db()
    start = date(2026, 4, 6)
    try:
        with Session() as db:
            ids = _seed_core(db, start)
            # Eggs has unit="pieces" and piece_weight_g=None -> optimizer must warn explicitly
            body1 = optimize_meal_plan(
                ids["org_id"],
                OptimizeRequest(start_date=start, days=5, allow_substitutions=False),
                db=db,
            )
            assert any("piece_weight_g" in w for w in body1["notes"]["forecast_warnings"])

            # Now set explicit piece_weight_g=50.0 on Eggs and give it stock
            egg = db.query(Ingredient).filter(Ingredient.ingredient_id == ids["eggs_id"]).first()
            egg.piece_weight_g = 50.0
            db.add(Inventory(organization_id=ids["org_id"], ingredient_id=ids["eggs_id"], current_quantity=5000))
            db.commit()

            body2 = optimize_meal_plan(
                ids["org_id"],
                OptimizeRequest(start_date=start, days=5, allow_substitutions=False),
                db=db,
            )
            assert not any("piece_weight_g" in w for w in body2["notes"]["forecast_warnings"])
    finally:
        eng.dispose()
        os.remove(path)


def test_ml_cold_start_uses_org_history_or_warns_on_fallback_default():
    eng, path, Session = _make_db()
    start = date(2026, 4, 6)
    try:
        with Session() as db:
            org = Organization(organization_name="Cold Start Org", status="ACTIVE")
            db.add(org)
            db.flush()
            s_hist = School(school_name="Sibling With History", region="Maharashtra", status="ACTIVE")
            s_new = School(school_name="Brand New School", region="Maharashtra", status="ACTIVE")
            db.add_all([s_hist, s_new])
            db.flush()
            for s in (s_hist, s_new):
                db.add(OrganizationSchoolAssignment(
                    organization_id=org.organization_id, school_id=s.school_id,
                    operation_start_date=start - timedelta(days=30), service_status="active",
                ))
                db.add(Enrollment(school_id=s.school_id, academic_year="2026-27", class_grade="3", age_group="8-9", boys_count=50, girls_count=50))
            db.commit()

            # 1) Neither school has history -> must emit default warnings (85% and 90% uptake)
            fc_cold = ml_service.organization_wastage_forecast(db, [s_new.school_id], start, 5)
            w_cold = fc_cold["schools"][0]["warnings"]
            assert fc_cold["schools"][0]["attendance_basis"] == "assumed"
            assert any("fallback default (85%)" in w for w in w_cold), w_cold
            assert any("fallback default (90% uptake)" in w for w in w_cold), w_cold

            # 2) Add attendance & wastage history to sibling school in the SAME org (approx 70% attendance, 80% uptake)
            imp = Implementation(school_id=s_hist.school_id)
            db.add(imp)
            db.flush()
            for d_off in range(1, 10):
                d = start - timedelta(days=d_off)
                db.add(Attendance(school_id=s_hist.school_id, date=d, class_grade="3", present_count=70))
                db.add(Wastage(implementation_id=imp.implementation_id, date=d, prepared_quantity=80, served_quantity=56, leftover_quantity=24))
            db.commit()

            fc_org = ml_service.organization_wastage_forecast(db, [s_new.school_id], start, 5)
            s_res = fc_org["schools"][0]
            assert s_res["attendance_basis"] == "org_average"
            assert s_res["wastage"]["uptake_basis"] == "org"
            assert not any("fallback default" in w for w in s_res["warnings"]), s_res["warnings"]
    finally:
        eng.dispose()
        os.remove(path)


def test_seasonal_ingredient_region_season_and_fallback_and_forbidden_ingredient():
    eng, path, Session = _make_db()
    start_summer = date(2026, 4, 6)   # April = summer
    start_winter = date(2026, 1, 12)  # January = winter
    try:
        with Session() as db:
            ids = _seed_core(db, start_winter)
            # Extend budget + calendar through April too
            db.add(SchoolBudget(
                organization_id=ids["org_id"], school_id=ids["s1_id"],
                budget_period_start=date(2026, 1, 1), budget_period_end=date(2026, 12, 31),
                allocated_amount=500000, budget_type="annual", status="active",
            ))
            for i in range(10):
                d = start_summer + timedelta(days=i)
                if d.weekday() < 5:
                    db.add(Calendar(school_id=ids["s1_id"], date=d, day_type="WORKING"))
            # Add state_profile + ingredient_region_season: Spinach ONLY in winter (Nov..Feb) in Maharashtra
            mh = StateProfile(state_code="MH", state_name="Maharashtra")
            db.add(mh)
            db.flush()
            db.add(IngredientRegionSeason(
                ingredient_id=ids["spinach_id"], state_id=mh.state_id,
                season_name="winter", available_from_month=11, available_to_month=2,
                availability_level="seasonal", evidence_status="official",
            ))
            db.commit()

            # A) Summer run with allow_substitutions=False: recipes using Spinach must be excluded for out-of-season
            res_summer = optimize_meal_plan(
                ids["org_id"],
                OptimizeRequest(start_date=start_summer, days=5, allow_substitutions=False, max_repeats=5, allow_consecutive=True),
                db=db,
            )
            excl = {e["meal_id"]: e["reason"] for e in res_summer["excluded_recipes"]}
            assert ids["m_ragi_id"] in excl and "ingredient_region_season" in excl[ids["m_ragi_id"]]
            assert res_summer["notes"].get("ingredient_seasonality_fallback")

            # B) Winter run: Spinach IS in season, so Ragi Moong Khichdi is eligible
            res_winter = optimize_meal_plan(
                ids["org_id"],
                OptimizeRequest(start_date=start_winter, days=5, allow_substitutions=False),
                db=db,
            )
            excl_w = {e["meal_id"]: e["reason"] for e in res_winter["excluded_recipes"]}
            assert ids["m_ragi_id"] not in excl_w
            assert res_winter["plan"]

            # C) Forbidden ingredient: mark Ragi as is_allowed=False; even with allow_substitutions=True,
            #    recipes containing Ragi are excluded with "forbidden:" and Ragi never appears in plan or substitutes.
            ragi = db.query(Ingredient).filter(Ingredient.ingredient_id == ids["ragi_id"]).first()
            ragi.is_allowed = False
            db.commit()

            sub_res = get_ingredient_substitutes(ids["org_id"], ids["eggs_id"], limit=10, db=db)
            assert all(s["ingredient_id"] != ids["ragi_id"] for s in sub_res["substitutes"])

            res_forb = optimize_meal_plan(
                ids["org_id"],
                OptimizeRequest(start_date=start_winter, days=5, allow_substitutions=True),
                db=db,
            )
            excl_f = {e["meal_id"]: e["reason"] for e in res_forb["excluded_recipes"]}
            assert ids["m_ragi_id"] in excl_f and "forbidden" in excl_f[ids["m_ragi_id"]].lower()
            assert all(req["ingredient_id"] != ids["ragi_id"] for req in res_forb["ingredient_requirements"])
    finally:
        eng.dispose()
        os.remove(path)


def test_newly_considered_schema_inputs_change_plan_cost_and_warnings():
    eng, path, Session = _make_db()
    start = date(2026, 4, 6)
    try:
        with Session() as db:
            ids = _seed_core(db, start)
            # 1) Kitchen prep time & delivery/storage limits
            k = Kitchen(organization_id=ids["org_id"], kitchen_name="Central Kitchen", status="active")
            db.add(k)
            db.flush()
            db.add(KitchenCapacity(
                kitchen_id=k.kitchen_id,
                capacity_per_day=500,
                storage_capacity=1.0,              # tiny 1 kg storage -> triggers storage warning
                preparation_time_hours=1.0,        # 60 minutes max
                delivery_capacity_schools=0,       # 0 schools -> triggers delivery capacity warning
            ))
            m_varan = db.query(Meal).filter(Meal.meal_id == ids["m_varan_id"]).first()
            m_varan.preparation_time = 90          # exceeds 60 min kitchen limit
            # 2) Expiry date warning on Rice stock + inactive expensive second supplier + slow lead time on Agro Supply
            inv_rice = db.query(Inventory).filter(Inventory.ingredient_id == ids["rice_id"]).first()
            inv_rice.expiry_date = start + timedelta(days=1)  # expires before plan end -> skipped with warning
            sup_slow = db.query(Supplier).first()
            sup_slow.delivery_time = 10            # > 5 plan days -> triggers lead-time warning when purchasing
            sup_inactive = Supplier(supplier_name="Suspended Cheap Co", status="inactive")
            db.add(sup_inactive)
            db.flush()
            si_inact = SupplierIngredient(
                supplier_id=sup_inactive.supplier_id, ingredient_id=ids["toor_id"],
                rate=10, available_quantity=5000,
            )
            db.add(si_inact)
            db.flush()
            db.add(IngredientPrice(supplier_ingredient_id=si_inact.supplier_ingredient_id, price_per_unit=10, effective_date=start))
            db.commit()

            body = optimize_meal_plan(
                ids["org_id"],
                OptimizeRequest(start_date=start, days=5, allow_substitutions=False),
                db=db,
            )
            excl = {e["meal_id"]: e["reason"] for e in body["excluded_recipes"]}
            # Prep time excluded m_varan
            assert ids["m_varan_id"] in excl and "prep_time" in excl[ids["m_varan_id"]]
            # Inactive cheap supplier Rs 10 was NOT picked over active Agro Supply Rs 125
            toor_proc = next((p for p in body["procurement"] if p["ingredient_id"] == ids["toor_id"]), None)
            if toor_proc:
                assert toor_proc["unit_price"] == 125.0
            # Warnings capture expired stock, storage capacity, delivery school capacity, and supplier lead time
            all_warnings = " | ".join(body["warnings"] + body["notes"]["forecast_warnings"]).lower()
            assert "expires" in all_warnings
            assert "storage capacity" in all_warnings
            assert "delivery capacity" in all_warnings
            if body["procurement"]:
                assert "lead-time" in all_warnings
    finally:
        eng.dispose()
        os.remove(path)


def test_unmet_calcium_returns_non_optimal_with_shortfall_and_considered_recipes():
    eng, path, Session = _make_db()
    start = date(2026, 4, 6)
    try:
        with Session() as db:
            ids = _seed_core(db, start)
            # Keep only low-calcium recipes (Rice + Toor dal only; remove Ragi & Spinach recipes)
            db.query(Meal).filter(Meal.meal_id != ids["m_neutral2_id"]).delete()
            # Replace m_neutral2 ingredients with Rice + Toor dal only (very low calcium)
            db.query(MealIngredient).filter(MealIngredient.meal_id == ids["m_neutral2_id"]).delete()
            db.add_all([
                MealIngredient(meal_id=ids["m_neutral2_id"], ingredient_id=ids["rice_id"], unit="kg", quantity_per_student=0.12),
                MealIngredient(meal_id=ids["m_neutral2_id"], ingredient_id=ids["toor_id"], unit="kg", quantity_per_student=0.04),
            ])
            db.commit()

            body = optimize_meal_plan(
                ids["org_id"],
                OptimizeRequest(start_date=start, days=3, max_repeats=3, allow_consecutive=True, allow_substitutions=False),
                db=db,
            )
            assert body["status"] != "optimal"
            assert body["status"] in ("partial", "infeasible")
            assert body["feasible"] is False
            cal_unmet = [u for u in body["unmet_nutrition"] if u["nutrient"] == "calcium"]
            assert cal_unmet, body["unmet_nutrition"]
            assert cal_unmet[0]["shortfall"] > 0
            assert cal_unmet[0]["target"] > cal_unmet[0]["achieved"]
            assert any(r["meal_id"] == ids["m_neutral2_id"] for r in body["considered_recipes"])
            assert body["explanation"]["considered_recipes"]
    finally:
        eng.dispose()
        os.remove(path)


def test_demo_budget_only_is_blocked_unless_explicit_demo_flag_set():
    eng, path, Session = _make_db()
    start = date(2026, 4, 6)
    try:
        with Session() as db:
            ids = _seed_core(db, start)
            db.query(SchoolBudget).filter(SchoolBudget.school_id == ids["s1_id"]).delete()
            db.add(SchoolBudget(
                organization_id=ids["org_id"],
                school_id=ids["s1_id"],
                budget_period_start=start,
                budget_period_end=start + timedelta(days=30),
                allocated_amount=150000,
                budget_type="annual_demo",
                status="demo_active",
            ))
            db.commit()

            # 1) Live planning (include_demo_budgets=False) rejects demo-only school
            try:
                optimize_meal_plan(
                    ids["org_id"],
                    OptimizeRequest(start_date=start, days=5),
                    db=db,
                )
                assert False, "Expected HTTPException 400 for demo-only budget in live mode"
            except Exception as exc:
                assert getattr(exc, "status_code", None) == 400
                assert "demo" in str(getattr(exc, "detail", exc)).lower()

            # 2) Explicit include_demo_budgets=True permits the demo budget
            ok_body = optimize_meal_plan(
                ids["org_id"],
                OptimizeRequest(start_date=start, days=5, include_demo_budgets=True),
                db=db,
            )
            assert ok_body["plan"]
            assert ok_body["budget"] is not None
    finally:
        eng.dispose()
        os.remove(path)


def test_menu_covered_by_stock_reports_nonzero_stock_value_and_utilization():
    eng, path, Session = _make_db()
    start = date(2026, 4, 6)
    try:
        with Session() as db:
            ids = _seed_core(db, start)
            # Put ALL ingredients generously in stock so total_purchase_cost == 0.0
            for iid in (ids["moong_id"], ids["toor_id"], ids["spinach_id"], ids["oil_id"]):
                db.add(Inventory(organization_id=ids["org_id"], ingredient_id=iid, current_quantity=500, reserved_quantity=0))
            db.commit()

            body = optimize_meal_plan(
                ids["org_id"],
                OptimizeRequest(start_date=start, days=5, allow_substitutions=False),
                db=db,
            )
            assert body["plan"]
            assert body["total_purchase_cost"] == 0.0
            assert body["total_stock_value_used"] > 0.0
            assert body["total_cost_with_stock"] == body["total_stock_value_used"]
            assert body["budget_utilization_pct"] > 0.0
            assert body["budget_utilization_includes_stock"] is True
            assert body["explanation"]["budget_status"]["total_stock_value_used"] == body["total_stock_value_used"]
    finally:
        eng.dispose()
        os.remove(path)


def test_minimum_order_quantity_rounds_purchase_and_checks_budget():
    eng, path, Session = _make_db()
    start = date(2026, 4, 6)
    try:
        with Session() as db:
            ids = _seed_core(db, start)
            # Spinach has 0 stock, unit=kg, price=35/kg. Set MOQ=200 kg so small shortfall rounds up to 200 kg (= Rs 7,000)
            si_spinach = db.query(SupplierIngredient).filter(SupplierIngredient.ingredient_id == ids["spinach_id"]).first()
            si_spinach.minimum_order_quantity = 200
            db.commit()

            body = optimize_meal_plan(
                ids["org_id"],
                OptimizeRequest(start_date=start, days=5, allow_substitutions=False),
                db=db,
            )
            spin_proc = next((p for p in body["procurement"] if p["ingredient_id"] == ids["spinach_id"]), None)
            assert spin_proc is not None
            assert spin_proc["raw_shortfall_kg"] < 200
            assert spin_proc["quantity_kg"] == 200.0
            assert spin_proc["moq_applied"] is True
            assert spin_proc["estimated_cost"] == 7000.0
            assert body["moq_adjustments"]

            # Tight budget of Rs 5,000 (enough for raw shortfall, but NOT enough after Rs 7,000 MOQ rounding!)
            tight = optimize_meal_plan(
                ids["org_id"],
                OptimizeRequest(start_date=start, days=5, budget=5000.0, hard_budget=True, allow_substitutions=False),
                db=db,
            )
            assert tight["status"] == "infeasible"
            assert tight["feasible"] is False
            assert any("minimum-order rounding" in w.lower() for w in tight["warnings"])
    finally:
        eng.dispose()
        os.remove(path)


def test_allergens_and_dietary_restrictions_exclude_conflicting_recipes():
    eng, path, Session = _make_db()
    start = date(2026, 4, 6)
    try:
        with Session() as db:
            ids = _seed_core(db, start)
            # Make Eggs available in stock & priced, then tag Eggs as non_vegetarian and school as vegetarian_only
            egg = db.query(Ingredient).filter(Ingredient.ingredient_id == ids["eggs_id"]).first()
            egg.piece_weight_g = 50.0
            db.add(Inventory(organization_id=ids["org_id"], ingredient_id=ids["eggs_id"], current_quantity=5000))
            db.add(IngredientDietaryTag(
                ingredient_id=ids["eggs_id"], tag_type="dietary", tag_value="non_vegetarian"
            ))
            db.add(SchoolDietaryRestriction(
                school_id=ids["s1_id"], restriction_type="dietary", restriction_value="vegetarian_only", is_active=True
            ))
            db.commit()

            body = optimize_meal_plan(
                ids["org_id"],
                OptimizeRequest(start_date=start, days=5, allow_substitutions=True),
                db=db,
            )
            excl = {e["meal_id"]: e["reason"] for e in body["excluded_recipes"]}
            assert ids["m_egg_id"] in excl
            assert "vegetarian_only" in excl[ids["m_egg_id"]].lower()
            assert all(r["meal_id"] != ids["m_egg_id"] for r in body["plan"])
    finally:
        eng.dispose()
        os.remove(path)


def test_approved_ingredient_substitution_prioritized_over_similarity_ranking():
    eng, path, Session = _make_db()
    start = date(2026, 4, 6)
    try:
        with Session() as db:
            ids = _seed_core(db, start)
            # Eggs -> Rice has lower similarity than Spinach/other candidates, yet mark Eggs -> Rice as an
            # APPROVED ingredient_substitution in DB; it must rank #1 before similarity-based candidates.
            db.add(IngredientSubstitution(
                meal_id=ids["m_egg_id"],
                original_ingredient_id=ids["eggs_id"],
                substitute_ingredient_id=ids["rice_id"],
                season_name="all_year",
                original_quantity_g=100.0,
                substitute_quantity_g=85.0,
                reason="supply_shortage",
                requires_approval=True,
                approval_status="approved",
            ))
            # Also add a rejected substitution that must NOT be prioritized as approved
            db.add(IngredientSubstitution(
                original_ingredient_id=ids["eggs_id"],
                substitute_ingredient_id=ids["toor_id"],
                original_quantity_g=100.0,
                substitute_quantity_g=50.0,
                reason="cost",
                approval_status="rejected",
            ))
            db.commit()

            sub_res = get_ingredient_substitutes(ids["org_id"], ids["eggs_id"], limit=5, db=db)
            assert sub_res["substitutes"]
            first = sub_res["substitutes"][0]
            assert first["ingredient_id"] == ids["rice_id"]
            assert first["approved_substitution"] is True
            assert abs(first["recommended_quantity_ratio"] - 0.85) < 1e-6
    finally:
        eng.dispose()
        os.remove(path)
