"""Builds an optimizer Problem from the organization's database records."""
from __future__ import annotations

from collections import defaultdict
from datetime import date, timedelta
from typing import Dict, List, Optional

from sqlalchemy import func, inspect as sa_inspect, or_
from sqlalchemy.orm import Session

from ml import registry, service
from ml.data import load_school_data
from ml.features import academic_year_start, normalize_grade, parse_year_start
from models import (BudgetTransaction, Enrollment, Feedback, Ingredient, IngredientAvailability, IngredientNutrition,
                    IngredientPrice, Inventory, Kitchen, KitchenCapacity, Meal, MealIngredient,
                    MealPlan, MealPlanItem, OrganizationSchoolAssignment, School, SchoolBudget)
from optimization import bands as bands_mod
from optimization import budget_slice as bslice
from optimization import regions as regions_mod
from optimization import school_signals as sig
from optimization import seasons as seasons_mod
from optimization import solver
from optimization import substitutes as subs_mod
from optimization import units as units_mod
from optimization.solver import IngredientInfo, Problem, Recipe, UnitConfig

# Default per-student, per-meal targets (PM POSHAN norms: primary classes 1-5, upper primary 6-8).
# VERIFY against the notification currently in force before relying on them; override per request.
DEFAULT_TARGETS = {"primary": {"calories": 450.0, "protein": 12.0},
                   "upper_primary": {"calories": 700.0, "protein": 20.0}}


class _Row(dict):
    __getattr__ = dict.get          # missing columns read as None


def fetch(db: Session, Model, names, filters=()):
    """SELECT only the columns of `Model` that really exist in the database.

    Older databases can lack columns the model declares (e.g. ingredient_availability.supplier_id),
    and loading the whole ORM entity then fails. `filters` is a list of (attribute, fn) pairs;
    a filter is skipped when its column is absent."""
    mapper = sa_inspect(Model)
    db_cols = {c["name"] for c in sa_inspect(db.get_bind()).get_columns(Model.__tablename__)}
    attrs = {a.key: a for a in mapper.column_attrs if a.columns[0].name in db_cols}
    got = [n for n in names if n in attrs]
    if not got:
        return []
    q = db.query(*[getattr(Model, n) for n in got])
    for attr, fn in filters:
        if attr in attrs:
            q = q.filter(fn(getattr(Model, attr)))
    return [_Row(zip(got, row)) for row in q.all()]


def _grade_number(g: str) -> Optional[int]:
    digits = "".join(c for c in str(g) if c.isdigit())
    return int(digits) if digits else None


def default_targets(db: Session, school_ids: List[int], on: Optional[date] = None) -> Dict[str, float]:
    """Headcount-weighted blend of primary / upper-primary norms for the assigned schools.

    Uses each school's enrollment for the academic year that contains `on` (the same rule the
    attendance forecast uses). Summing every year's rows would double-count children."""
    on = on or date.today()
    stage_targets = bands_mod.load_stage_targets(db=db)
    pri_norm = stage_targets.get("primary") or DEFAULT_TARGETS["primary"]
    upr_norm = stage_targets.get("upper_primary") or DEFAULT_TARGETS["upper_primary"]
    pri = upr = 0
    for sd in load_school_data(db, school_ids).values():
        for grade, n in sd.enrollment_for(on).items():
            g = _grade_number(grade)
            if g is not None and g >= 6:
                upr += n
            else:
                pri += n
    total = pri + upr
    if total == 0:
        return {k: pri_norm[k] for k in ("calories", "protein")}
    return {k: (pri * pri_norm[k] + upr * upr_norm[k]) / total
            for k in ("calories", "protein")}


def active_school_ids(db: Session, organization_id: int, only: Optional[List[int]] = None,
                      on: Optional[date] = None) -> List[int]:
    """Schools the organization serves on `on`: active status AND inside the assignment's service dates."""
    from assignment_status import refresh_assignment_statuses
    on = on or date.today()
    refresh_assignment_statuses(db, date.today())
    rows = fetch(db, OrganizationSchoolAssignment, ["school_id"],
                 [("organization_id", lambda c: c == organization_id),
                  ("service_status", lambda c: func.lower(c) == "active"),
                  ("operation_start_date", lambda c: or_(c.is_(None), c <= on)),
                  ("operation_end_date", lambda c: or_(c.is_(None), c >= on))])
    ids = sorted({r.school_id for r in rows})
    return [i for i in ids if i in only] if only else ids


def demand_by_day(db: Session, school_ids: List[int], start: date, days: int, basis: str = "recommended"):
    """Per-school meals to prepare, from each school's OWN attendance + wastage forecast.

    basis "recommended": predicted attendance x uptake + a safety margin (the waste model's advice) -- default
    basis "expected":    predicted attendance x uptake, no safety margin (leanest, risks running short)"""
    fc = service.organization_wastage_forecast(db, school_ids, start, days)
    field_name = "expected_demand" if basis == "expected" else "recommended_prepared"
    per_school: Dict[int, Dict[date, int]] = {}
    total: Dict[date, int] = defaultdict(int)
    for s in fc["schools"]:
        per_school[s["school_id"]] = {}
        for row in s["wastage"]["days"]:
            if not row["is_working_day"] or row.get(field_name) is None:
                continue
            d = date.fromisoformat(row["date"])
            per_school[s["school_id"]][d] = int(row[field_name])
            total[d] += int(row[field_name])
    return dict(sorted(total.items())), per_school, fc


def load_dish_history(db: Session, school_ids: List[int], before: date, school_data: dict):
    """What each school's own children made of each dish: acceptance (all feedback ratings) and wastage (leftovers)."""
    acceptance: Dict[tuple, tuple] = {}
    try:
        rows = db.query(
            MealPlan.school_id, MealPlanItem.meal_id,
            Feedback.taste_rating, Feedback.quality_rating, Feedback.quantity_rating,
        ).join(MealPlanItem, MealPlanItem.meal_plan_id == MealPlan.meal_plan_id
               ).join(Feedback, Feedback.meal_plan_item_id == MealPlanItem.meal_plan_item_id
                      ).filter(MealPlan.school_id.in_(school_ids), MealPlanItem.meal_id.isnot(None),
                               or_(Feedback.date.is_(None), Feedback.date < before)
                               ).all()
        agg: Dict[tuple, list] = defaultdict(lambda: [0.0, 0.0])
        for sid, mid, t, q, qty in rows:
            vals = [float(x) for x in (t, q, qty) if x is not None]
            if not vals:
                continue
            agg[(sid, mid)][0] += (sum(vals) / len(vals)) / 5.0
            agg[(sid, mid)][1] += 1.0
        acceptance = {k: tuple(v) for k, v in agg.items()}
    except Exception:
        db.rollback()

    waste: Dict[tuple, list] = defaultdict(lambda: [0.0, 0.0])
    school_waste: Dict[int, float] = {}
    try:
        meal_on: Dict[tuple, int] = {}
        for sid, d, mid, status in db.query(MealPlan.school_id, MealPlanItem.date, MealPlanItem.meal_id, MealPlan.status
                                            ).join(MealPlanItem, MealPlanItem.meal_plan_id == MealPlan.meal_plan_id
                                                   ).filter(MealPlan.school_id.in_(school_ids),
                                                            MealPlanItem.meal_id.isnot(None),
                                                            MealPlanItem.date.isnot(None),
                                                            MealPlanItem.date < before).all():
            if str(status or "").strip().lower() in ("draft", "cancelled", "canceled", "rejected"):
                continue                                # never cooked
            meal_on[(sid, d)] = mid
        for sid, sd in school_data.items():
            recs = sd.waste_records(before=before)
            if recs:
                school_waste[sid] = sum(r["waste_rate"] for r in recs) / len(recs)
            for r in recs:
                m = meal_on.get((sid, r["date"]))
                if m is not None:
                    waste[(sid, m)][0] += r["waste_rate"]
                    waste[(sid, m)][1] += 1
    except Exception:
        db.rollback()
    return acceptance, {k: tuple(v) for k, v in waste.items()}, school_waste


def load_enrollment_rows(db: Session, school_ids: List[int], on: date,
                         att_rates: Optional[Dict[int, Dict[str, float]]] = None) -> Dict[int, List[dict]]:
    """Class-wise boys/girls counts per school for the academic year containing `on`
    (falls back to the latest earlier year, then the earliest year on record)."""
    rows = fetch(db, Enrollment, ["school_id", "academic_year", "class_grade", "age_group", "boys_count", "girls_count"],
                 [("school_id", lambda c: c.in_(school_ids))])
    by_school_year: Dict[int, Dict[int, List[dict]]] = defaultdict(lambda: defaultdict(list))
    for r in rows:
        y = parse_year_start(r.academic_year)
        if y is None:
            continue
        by_school_year[r.school_id][y].append({
            "grade": r.class_grade, "age_group": r.age_group, "boys": r.boys_count or 0, "girls": r.girls_count or 0,
            "att": ((att_rates or {}).get(r.school_id) or {}).get(normalize_grade(r.class_grade))})
    want, out = academic_year_start(on), {}
    for sid, years in by_school_year.items():
        earlier = [y for y in years if y <= want]
        pick = want if want in years else (max(earlier) if earlier else min(years))
        out[sid] = years[pick]
    return out


def budget_by_school(db: Session, organization_id: int, school_ids: List[int], start: date, end: date,
                     school_data: Optional[dict] = None, include_demo: bool = False):
    """Each school's cash slice for the plan window, plus the working behind it.

    slice = (allocated - net spent before the plan) x plan service days / remaining service days in the
    budget period. Service days come from each school's calendar, spend comes from budget_transaction.
    Live planning restricts to status == 'active' and non-demo budget_type unless `include_demo=True`.
    Returns ({school_id: slice}, [detail dict, ...])."""
    filters = [
        ("organization_id", lambda c: c == organization_id),
        ("school_id", lambda c: c.in_(school_ids)),
        ("budget_period_end", lambda c: c >= start),
        ("budget_period_start", lambda c: c <= end),
    ]
    if include_demo:
        filters.append(("status", lambda c: func.lower(c).in_(("active", "demo_active"))))
    else:
        filters.append(("status", lambda c: func.lower(c) == "active"))
        filters.append(("budget_type", lambda c: ~func.lower(func.coalesce(c, "monthly")).like("%demo%")))
    rows = fetch(db, SchoolBudget, ["budget_id", "school_id", "budget_period_start", "budget_period_end",
                                    "allocated_amount", "budget_type"], filters)
    lines = [bslice.BudgetLine(r.budget_id, r.school_id, r.budget_period_start, r.budget_period_end,
                               float(r.allocated_amount), r.budget_type or "monthly")
             for r in rows if r.budget_id is not None]
    tx: Dict[int, List[tuple]] = defaultdict(list)
    if lines:
        try:
            ids = [ln.budget_id for ln in lines]
            for t in fetch(db, BudgetTransaction, ["budget_id", "date", "transaction_type", "amount"],
                           [("budget_id", lambda c: c.in_(ids))]):
                tx[t.budget_id].append((t.date, t.transaction_type, t.amount or 0))
        except Exception:
            db.rollback()                       # no transaction table: treat as nothing spent yet

    cals = {sid: sd.calendar for sid, sd in (school_data or {}).items()}

    def is_open_for(sid: int):
        cal = cals.get(sid)
        if cal is not None:
            return lambda d: cal.is_working(d)[0]
        return lambda d: d.weekday() < 5        # no calendar data: Monday-Friday

    per, details = bslice.slices_by_school(lines, tx, start, end, is_open_for)
    return per, details


def budget_for_horizon(db: Session, organization_id: int, school_ids: List[int], start: date, end: date,
                       school_data: Optional[dict] = None):
    """Pooled budget slice of the selected schools for the plan (None when no allocation exists)."""
    per, _ = budget_by_school(db, organization_id, school_ids, start, end, school_data)
    return sum(per.values()) if per else None


def school_context(db: Session, school_ids: List[int], fc: dict, meal_regions: List[str],
                   override: Optional[str]):
    """Region per school + a plain summary of what each school contributed to the plan."""
    rows = fetch(db, School, ["school_id", "school_name", "region", "location"],
                 [("school_id", lambda c: c.in_(school_ids))])
    per_region, how = regions_mod.resolve_school_regions(
        [{"school_id": r.school_id, "region": r.region, "location": r.location} for r in rows],
        meal_regions, override)
    by_id = {r.school_id: r for r in rows}

    inputs = []
    for s in fc["schools"]:
        sid = s["school_id"]
        days = s.get("attendance", [])
        inputs.append({
            "school_id": sid,
            "school_name": s["school_name"] or (by_id[sid].school_name if sid in by_id else None),
            "region": per_region.get(sid),
            "region_source": how.get(sid, "unknown"),
            "enrolled": s["enrolled_total"],
            "attendance_basis": s["attendance_basis"],
            "attendance_confidence": s["attendance_confidence"],
            "service_days": sum(1 for d in days if d["is_working_day"]),
            "closed_days": [{"date": d["date"], "reason": d["closed_reason"]}
                            for d in days if not d["is_working_day"]],
        })
    return per_region, inputs


def partial_closure_warnings(fc: dict, n_schools: int) -> List[str]:
    out = []
    for t in fc["totals_by_day"]:
        if 0 < t["schools_open"] < n_schools:
            out.append(f"{t['date']}: {n_schools - t['schools_open']} of {n_schools} schools are closed; "
                       f"meals are planned only for the {t['schools_open']} open school(s).")
    return out


def _last_cooked_meal_id(db: Session, school_ids: List[int], before: date) -> Optional[int]:
    """Most recent meal_id planned/cooked before `before` across the selected schools."""
    try:
        row = (
            db.query(MealPlanItem.meal_id, MealPlan.status)
            .join(MealPlan, MealPlan.meal_plan_id == MealPlanItem.meal_plan_id)
            .filter(
                MealPlan.school_id.in_(school_ids),
                MealPlanItem.meal_id.isnot(None),
                MealPlanItem.date.isnot(None),
                MealPlanItem.date < before,
            )
            .order_by(MealPlanItem.date.desc(), MealPlanItem.meal_plan_item_id.desc())
            .first()
        )
        if row and str(row[1] or "").strip().lower() not in ("cancelled", "canceled", "rejected"):
            return row[0]
    except Exception:
        db.rollback()
    return None


def build_problem(db: Session, organization_id: int, start: date, days: int,
                  school_ids: List[int], overrides: dict) -> tuple[Problem, dict]:
    end = start + timedelta(days=days - 1)
    strict = bool(overrides.get("strict_inputs", True))
    total, per_school, fc = demand_by_day(db, school_ids, start, days, overrides.get("demand_basis", "recommended"))
    notes: dict = {"forecast_warnings": sorted({w for s in fc["schools"] for w in s["warnings"]})}

    # Validate enrollment and working service days before building recipes
    school_names_map = {s["school_id"]: (s.get("school_name") or f"School {s['school_id']}") for s in fc.get("schools", [])}
    if strict:
        no_enr = [school_names_map.get(s["school_id"], f"School {s['school_id']}")
                  for s in fc.get("schools", []) if (s.get("enrolled_total") or 0) <= 0]
        if no_enr:
            raise ValueError("Missing class-wise enrollment for: " + ", ".join(no_enr) + ".")
        if not total:
            raise ValueError("No working service days found in the requested period for the selected school(s).")

    # recipes & ingredient units -> kg
    meals = fetch(db, Meal, ["meal_id", "meal_name", "meal_type", "region", "season", "preparation_time"])
    all_ing_rows = fetch(db, Ingredient, ["ingredient_id", "name", "piece_weight_g", "is_allowed"])
    all_ing_names = {i.ingredient_id: i.name for i in all_ing_rows}
    all_ing_piece_g = {
        i.ingredient_id: (float(i.piece_weight_g) if getattr(i, "piece_weight_g", None) is not None else None)
        for i in all_ing_rows
    }
    mi = defaultdict(dict)
    for r in fetch(db, MealIngredient, ["meal_id", "ingredient_id", "quantity_per_student", "unit"]):
        qty_kg, u_warn = units_mod.quantity_to_kg(
            float(r.quantity_per_student),
            getattr(r, "unit", None),
            all_ing_names.get(r.ingredient_id),
            piece_weight_g=all_ing_piece_g.get(r.ingredient_id),
        )
        if u_warn and u_warn not in notes["forecast_warnings"]:
            notes["forecast_warnings"].append(u_warn)
        mi[r.meal_id][r.ingredient_id] = qty_kg

    # acceptance from all feedback ratings (taste, quality, quantity averaged 1-5 -> 0..1)
    acceptance: Dict[int, float] = {}
    try:
        acc_rows = db.query(
            MealPlanItem.meal_id, Feedback.taste_rating, Feedback.quality_rating, Feedback.quantity_rating
        ).join(Feedback, Feedback.meal_plan_item_id == MealPlanItem.meal_plan_item_id
               ).filter(MealPlanItem.meal_id.isnot(None)).all()
        acc_agg: Dict[int, list] = defaultdict(lambda: [0.0, 0])
        for mid, t, q, qty in acc_rows:
            vals = [float(x) for x in (t, q, qty) if x is not None]
            if vals:
                acc_agg[mid][0] += (sum(vals) / len(vals)) / 5.0
                acc_agg[mid][1] += 1
        acceptance = {mid: tot / cnt for mid, (tot, cnt) in acc_agg.items() if cnt}
    except Exception:                       # feedback tables differ in this database: skip acceptance
        db.rollback()
        notes["acceptance"] = "Feedback ratings unavailable; recipe acceptance not used."

    per_region, school_inputs = school_context(
        db, school_ids, fc, sorted({m.region for m in meals if m.region}), overrides.get("region"))
    served = regions_mod.served_regions(per_region)
    notes["school_inputs"] = school_inputs
    notes["regions_served"] = sorted({r for r in per_region.values() if r})
    unknown = [i["school_name"] or f"school {i['school_id']}" for i in school_inputs if not i["region"]]
    if unknown and any(not regions_mod.is_neutral(m.region) for m in meals):
        notes["region_unknown_for"] = unknown
        notes["forecast_warnings"].append(
            "Region not set for " + ", ".join(unknown) + "; regional recipes are not restricted for "
            "them. Set the region on the school profile.")
    notes["forecast_warnings"].extend(partial_closure_warnings(fc, len(school_ids)))

    recipes = []
    for m in meals:
        ok, why = regions_mod.recipe_region_check(m.region, served)
        recipes.append(Recipe(m.meal_id, m.meal_name, mi.get(m.meal_id, {}), acceptance.get(m.meal_id),
                              region_ok=ok, region_note=why, season=(m.season or "all"),
                              meal_type=(getattr(m, "meal_type", None) or "lunch"),
                              prep_time_min=getattr(m, "preparation_time", None)))
    if len(served) > 1:
        notes["forecast_warnings"].append(
            "Schools span several regions (" + ", ".join(sorted(served)) + "); only region-neutral "
            "recipes can serve all of them. Run the plan per region (choose school_ids) for regional menus.")

    ing_ids = {i for r in recipes for i in r.per_student_kg}
    names = {i.ingredient_id: i.name for i in fetch(db, Ingredient, ["ingredient_id", "name"],
                                                    [("ingredient_id", lambda c: c.in_(ing_ids))])}
    wanted = ["calories", "protein", "iron", "calcium"]
    nrows = fetch(db, IngredientNutrition, ["ingredient_id"] + wanted,
                  [("ingredient_id", lambda c: c.in_(ing_ids))])
    nutrition = {r.ingredient_id: {k: float(r[k] or 0) for k in wanted if k in r} for r in nrows}
    seen_cols = set().union(*[set(r) for r in nrows]) if nrows else set()
    notes["nutrition_columns_missing_in_db"] = [k for k in wanted if nrows and k not in seen_cols]

    season_by_day = seasons_mod.seasons_by_day(total.keys())
    notes["seasons_in_plan"] = sorted(set(season_by_day.values()))

    market = subs_mod.load_org_ingredient_market(
        db,
        organization_id,
        ing_ids,
        start,
        end,
        served_regions=served,
        plan_days=list(total.keys()),
        plan_seasons=set(season_by_day.values()),
        school_ids=school_ids,
    )
    stock = market["stock"]
    avail = market["purchasable"]
    price = market["price"]
    reorder_map = market.get("reorder_level", {})
    moq_map = market.get("min_order_qty", {})
    forbidden_ids = market.get("forbidden_ids", set())
    dietary_conflicts = market.get("dietary_conflicts", {})
    seasonal_excluded = market.get("seasonal_excluded", {})
    fallback_avail_ids = market.get("availability_fallback_ids", set())
    for uw in market.get("unit_warnings", []):
        if uw not in notes["forecast_warnings"]:
            notes["forecast_warnings"].append(uw)
    if fallback_avail_ids:
        fb_msg = (
            f"ingredient_region_season has no entry for {len(fallback_avail_ids)} ingredient(s); "
            "used IngredientAvailability as seasonal/availability fallback."
        )
        notes["ingredient_seasonality_fallback"] = True
        notes["ingredient_seasonality_fallback_names"] = sorted(
            names.get(iid, f"ingredient {iid}") for iid in fallback_avail_ids
        )
        if fb_msg not in notes["forecast_warnings"]:
            notes["forecast_warnings"].append(fb_msg)
    else:
        notes["ingredient_seasonality_fallback"] = False
        notes["ingredient_seasonality_fallback_names"] = []

    ingredients = {
        i: IngredientInfo(
            i,
            names.get(i, f"ingredient {i}"),
            nutrition.get(i, {}),
            stock.get(i, 0.0),
            avail.get(i, 0.0),
            price.get(i),
            forbidden=(i in forbidden_ids),
            seasonal_reason=seasonal_excluded.get(i),
            dietary_conflict=dietary_conflicts.get(i),
            reorder_level_kg=reorder_map.get(i),
            min_order_qty_kg=moq_map.get(i),
        )
        for i in ing_ids
    }

    # Automatic substitution when a recipe is blocked only by missing stock/price/season and a substitute is available
    # Note: forbidden (is_allowed=False) or dietary-conflicting ingredients must never be substituted or used.
    allow_subs = bool(overrides.get("allow_substitutions", True))
    sub_cache: Dict[tuple, dict] = {}
    if allow_subs:
        extra_ing_ids: set[int] = set()
        substituted_recipes: List[Recipe] = []
        for r in recipes:
            if any(ingredients[iid].forbidden or ingredients[iid].dietary_conflict for iid in r.per_student_kg if iid in ingredients):
                substituted_recipes.append(r)
                continue
            missing_iids = [
                iid for iid in r.per_student_kg
                if iid in ingredients and (
                    ingredients[iid].seasonal_reason is not None
                    or (ingredients[iid].price_per_kg is None and ingredients[iid].stock_kg <= 0)
                    or (ingredients[iid].stock_kg <= 0 and ingredients[iid].purchasable_kg <= 0)
                )
            ]
            if not r.region_ok or not missing_iids:
                substituted_recipes.append(r)
                continue
            new_per_kg = dict(r.per_student_kg)
            applied = []
            can_replace_all = True
            for iid in missing_iids:
                ck = (iid, r.meal_id)
                if ck not in sub_cache:
                    sub_cache[ck] = subs_mod.find_substitutes(
                        db,
                        organization_id,
                        iid,
                        limit=3,
                        served_regions=served,
                        plan_days=list(total.keys()),
                        plan_seasons=set(season_by_day.values()),
                        school_ids=school_ids,
                        meal_id=r.meal_id,
                    )
                cands = [s for s in sub_cache[ck].get("substitutes", []) if s.get("price_per_unit") is not None or s.get("in_stock")]
                if not cands:
                    can_replace_all = False
                    break
                best = cands[0]
                sid_sub = best["ingredient_id"]
                ratio = max(0.5, min(2.0, float(best.get("recommended_quantity_ratio") or 1.0)))
                orig_qty = new_per_kg.pop(iid)
                sub_qty = round(orig_qty * ratio, 4)
                new_per_kg[sid_sub] = new_per_kg.get(sid_sub, 0.0) + sub_qty
                extra_ing_ids.add(sid_sub)
                applied.append({
                    "original_ingredient_id": iid,
                    "original_name": ingredients[iid].name,
                    "substitute_ingredient_id": sid_sub,
                    "substitute_name": best["name"],
                    "original_kg_per_student": round(orig_qty, 4),
                    "substitute_kg_per_student": round(sub_qty, 4),
                    "nutrition_similarity_pct": best.get("nutrition_similarity_pct"),
                    "price_per_kg": best.get("price_per_unit"),
                    "reason": best.get("reason"),
                })
            if can_replace_all and applied:
                substituted_recipes.append(Recipe(
                    r.meal_id, r.name, new_per_kg, r.acceptance,
                    region_ok=r.region_ok, region_note=r.region_note,
                    season=r.season, meal_type=r.meal_type,
                    prep_time_min=r.prep_time_min,
                    substitutions_applied=applied,
                ))
            else:
                substituted_recipes.append(r)
        recipes = substituted_recipes
        missing_extra = extra_ing_ids - set(ingredients.keys())
        if missing_extra:
            ex_names = {i.ingredient_id: i.name for i in fetch(db, Ingredient, ["ingredient_id", "name"], [("ingredient_id", lambda c: c.in_(missing_extra))])}
            ex_nrows = fetch(db, IngredientNutrition, ["ingredient_id"] + wanted, [("ingredient_id", lambda c: c.in_(missing_extra))])
            ex_nut = {r.ingredient_id: {k: float(r[k] or 0) for k in wanted if k in r} for r in ex_nrows}
            ex_mkt = subs_mod.load_org_ingredient_market(
                db, organization_id, missing_extra, start, end,
                served_regions=served, plan_days=list(total.keys()), plan_seasons=set(season_by_day.values()),
                school_ids=school_ids,
            )
            for eid in missing_extra:
                ingredients[eid] = IngredientInfo(
                    eid, ex_names.get(eid, f"ingredient {eid}"), ex_nut.get(eid, {}),
                    ex_mkt["stock"].get(eid, 0.0), ex_mkt["purchasable"].get(eid, 0.0),
                    ex_mkt["price"].get(eid),
                    forbidden=(eid in ex_mkt.get("forbidden_ids", set())),
                    seasonal_reason=ex_mkt.get("seasonal_excluded", {}).get(eid),
                    dietary_conflict=ex_mkt.get("dietary_conflicts", {}).get(eid),
                    reorder_level_kg=ex_mkt.get("reorder_level", {}).get(eid),
                    min_order_qty_kg=ex_mkt.get("min_order_qty", {}).get(eid),
                )

    for i, info in ingredients.items():
        if i not in info.nutrition_per_100g or not info.nutrition_per_100g:
            notes.setdefault("ingredients_without_nutrition", []).append(info.name)

    kitchen_cap = None
    max_prep_min = None
    storage_cap_kg = None
    deliv_schools_cap = None
    try:
        k_rows = db.query(
            KitchenCapacity.capacity_per_day,
            KitchenCapacity.storage_capacity,
            KitchenCapacity.preparation_time_hours,
            KitchenCapacity.delivery_capacity_schools,
        ).join(
            Kitchen, Kitchen.kitchen_id == KitchenCapacity.kitchen_id
        ).filter(
            Kitchen.organization_id == organization_id,
            func.lower(func.coalesce(Kitchen.status, "active")) == "active",
        ).all()
        if k_rows:
            cap_vals = [int(r[0]) for r in k_rows if r[0] is not None]
            st_vals = [float(r[1]) for r in k_rows if r[1] is not None]
            pt_vals = [float(r[2]) for r in k_rows if r[2] is not None and float(r[2]) > 0]
            ds_vals = [int(r[3]) for r in k_rows if r[3] is not None]
            kitchen_cap = sum(cap_vals) if cap_vals else None
            storage_cap_kg = sum(st_vals) if st_vals else None
            max_prep_min = max(pt_vals) * 60.0 if pt_vals else None
            deliv_schools_cap = sum(ds_vals) if ds_vals else None
            if deliv_schools_cap is not None and len(school_ids) > deliv_schools_cap:
                notes["forecast_warnings"].append(
                    f"Selected {len(school_ids)} school(s), exceeding active kitchen delivery capacity ({deliv_schools_cap} schools/day)."
                )
    except Exception:
        db.rollback()
        notes["kitchen"] = "Kitchen capacity could not be read; not enforced."
    notes["kitchen_limits"] = {
        "capacity_per_day": kitchen_cap,
        "max_prep_time_min": round(max_prep_min, 1) if max_prep_min is not None else None,
        "storage_capacity_kg": round(storage_cap_kg, 2) if storage_cap_kg is not None else None,
        "delivery_capacity_schools": deliv_schools_cap,
    }
    notes["delivery_days"] = market.get("delivery_days", {})

    # ---- this school's own history: class-wise attendance, dish acceptance and wastage -----------------
    school_data = load_school_data(db, school_ids)

    # ---- budget: what is left of each school's allocation, spread over its remaining service days ------
    budget = overrides.get("budget")
    budget_per_school, budget_details = {}, []
    if budget is None:
        include_demo = bool(overrides.get("include_demo_budgets", False))
        budget_per_school, budget_details = budget_by_school(
            db, organization_id, school_ids, start, end, school_data, include_demo=include_demo
        )
        missing_budget = [school_names_map.get(sid, f"School {sid}") for sid in school_ids if sid not in budget_per_school]
        if missing_budget:
            demo_hint = "" if include_demo else " (Demo budgets are excluded unless include_demo_budgets=true.)"
            if strict:
                raise ValueError("Missing active budget allocation for the selected period for: " + ", ".join(missing_budget) + "." + demo_hint)
            notes["forecast_warnings"].append(
                "Missing active real budget allocation for: " + ", ".join(missing_budget) + "." + demo_hint
            )
        if not budget_per_school:
            budget = None
            notes["budget"] = "No active budget allocation found; plan is not budget-limited."
        else:
            names_ = {i["school_id"]: i["school_name"] for i in school_inputs}
            notes["budget_slices"] = [d.as_dict() for d in budget_details]
            notes["forecast_warnings"].extend(bslice.warnings_for(budget_details, names_))
            if len(school_ids) > 1 and not overrides.get("per_school", True):
                # Shared menu: enforce the most restrictive school's per-student-meal budget across the shared plan
                school_meals = {sid: max(1, sum(per_school.get(sid, {}).values())) for sid in school_ids}
                rates = {sid: budget_per_school[sid] / school_meals[sid] for sid in school_ids if sid in budget_per_school}
                if rates:
                    gov_sid = min(rates, key=rates.get)
                    total_meals = sum(total.values())
                    budget = round(rates[gov_sid] * total_meals, 2)
                    notes["shared_constraints"] = {
                        "budget_rule": "most_restrictive_school",
                        "governing_school_id": gov_sid,
                        "governing_school_name": names_.get(gov_sid, f"School {gov_sid}"),
                        "governing_per_meal_budget": round(rates[gov_sid], 2),
                        "shared_budget_cap": budget,
                    }
            else:
                budget = sum(budget_per_school.values())
    att_rates = {sid: sig.grade_attendance_rates(sd.attendance, sd.enrollment_for, before=start, normalize=normalize_grade)
                 for sid, sd in school_data.items()}
    details = sig.school_day_details(fc)
    use_history = overrides.get("school_history", True)
    dish_penalty, dish_stats = None, {}
    if use_history:
        acc_hist, waste_hist, school_waste = load_dish_history(db, school_ids, start, school_data)
        cost_pp = {r.meal_id: (solver.recipe_cost_per_student(r, ingredients, UnitConfig()) or 0.0) for r in recipes}
        w0 = solver.Weights()
        dish_penalty, dish_stats = sig.dish_penalties(cost_pp, per_school, acc_hist, acceptance, waste_hist,
                                                      school_waste, w0.low_acceptance, w0.waste_cost)
        dish_penalty = dish_penalty or None
        notes["school_history"] = {
            "schools_with_dish_feedback": len({sid for sid, _ in acc_hist}),
            "schools_with_dish_waste_history": len({sid for sid, _ in waste_hist}),
            "dishes_scored": len({m for _, m in dish_stats}),
        }
    notes["class_attendance_rates"] = {sid: {g: round(v, 3) for g, v in r.items()} for sid, r in att_rates.items() if r}

    # ---- who is being fed: age/gender bands, each with its own targets -----------------------------
    stage_targets, norm_meta = bands_mod.load_stage_targets_with_source(db=db, strict=strict)
    notes["nutrition_norms_source"] = norm_meta["source_label"]
    notes["nutrition_norms"] = norm_meta
    micro_share = overrides.get("micronutrient_share")
    micro_share = bands_mod.MICRO_MEAL_SHARE if micro_share is None else float(micro_share)
    age_aware = overrides.get("age_bands", True)
    bands = None
    enr_rows = load_enrollment_rows(db, school_ids, start, att_rates)
    notes["enrollment_by_school"] = {
        sid: {
            "total_enrolled": sum((r.get("boys") or 0) + (r.get("girls") or 0) for r in rows),
            "classes": len(rows),
        }
        for sid, rows in enr_rows.items()
    }
    if age_aware:
        band_list, bnotes = bands_mod.build_bands(
            enr_rows, per_school, overrides.get("targets"),
            stage_targets=stage_targets, micro_share=micro_share,
            gender_aware=overrides.get("gender_bands", True),
            advisory_nutrients=set(),
            micro_norms=norm_meta.get("micro_norms"),
            strict_norms=strict,
            db_stages=set(norm_meta.get("db_stages", [])) if norm_meta.get("db_stages") else None,
        )
        bands = [solver.BandSpec(b.key, b.label, b.targets, b.students, b.advisory) for b in band_list] or None
        if bnotes["schools_without_class_data"]:
            if strict:
                miss_names = [school_names_map.get(sid, f"School {sid}") for sid in bnotes["schools_without_class_data"]]
                raise ValueError("Missing class-wise enrollment data for: " + ", ".join(miss_names) + ".")
            names = {i["school_id"]: i["school_name"] for i in school_inputs}
            miss = [names.get(sid) or f"school {sid}" for sid in bnotes["schools_without_class_data"]]
            notes["forecast_warnings"].append(
                "No class-wise enrolment for " + ", ".join(miss) + "; primary-class norms were used for them. "
                "Upload the enrolment sheet for age-wise targets.")
    if bands:
        targets = {}                       # per-band targets live in `bands`
        notes["targets_used"] = {b.key: b.targets for b in bands}
        if len(school_ids) > 1 and not overrides.get("per_school", True):
            max_targets = {n: max((b.targets.get(n) or 0.0) for b in bands) for n in solver.NUTRIENTS}
            sc = notes.setdefault("shared_constraints", {})
            sc["most_restrictive_nutrition_targets"] = {k: round(v, 2) for k, v in max_targets.items() if v > 0}
            sc["regions_rule"] = "region-neutral recipes only" if len(served) > 1 else (next(iter(served)) if served else "any region")
    else:
        targets = overrides.get("targets") or default_targets(db, school_ids, start)
        notes["targets_used"] = targets

    # ---- season is decided per service day ------------------------------------------------------------
    prev_meal_id = _last_cooked_meal_id(db, school_ids, start)

    problem = Problem(
        days=list(total.keys()),
        students=total,
        recipes=recipes,
        ingredients=ingredients,
        targets=targets,
        budget=budget,
        season_by_day=season_by_day,
        bands=bands,
        dish_penalty=dish_penalty,
        previous_meal_id=prev_meal_id,
        portion_scaling=bool(overrides.get("portion_scaling", True)) and bool(bands),
        max_repeats=overrides.get("max_repeats", 2),
        allow_consecutive=overrides.get("allow_consecutive", False),
        kitchen_capacity_per_day=int(kitchen_cap) if kitchen_cap else None,
        hard_budget=bool(overrides.get("hard_budget", True)),
        meal_types=overrides.get("meal_types"),
        max_prep_time_min=max_prep_min,
    )

    usable, excluded, _allowed, _w = solver.screen_recipes(problem)
    reasons: Dict[str, int] = defaultdict(int)
    for e in excluded:
        reasons[e["reason"]] += 1
    notes["recipe_eligibility"] = {"total": len(problem.recipes), "eligible": len(usable),
                                   "excluded_by_reason": dict(reasons)}
    if overrides.get("budget") is None:
        notes["budget_by_school"] = budget_per_school
    return problem, {"notes": notes, "per_school": per_school, "details": details, "dish_stats": dish_stats}

