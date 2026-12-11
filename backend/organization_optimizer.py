"""
Meal optimization API (Google OR-Tools).

  POST /organization/{organization_id}/meal-plans/optimize
"""
from datetime import date as date_type, timedelta
import json
from typing import Dict, List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import func
from sqlalchemy.orm import Session

from database import SessionLocal
from ml import service as ml_service
from ml.data import load_school_data
from ml.features import normalize_grade
from models import Ingredient, MealPlan, MealPlanItem, Organization, OrganizationSchoolAssignment
from optimization import bands as bands_mod
from optimization import data as opt_data
from optimization import personalize, solver
from optimization import substitutes as subs_mod
from optimization.budget import allocate_school_spend
from optimization.school_signals import forecast_summary, grade_attendance_rates

router = APIRouter(prefix="/organization", tags=["organization-meal-optimizer"])


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


class OptimizeRequest(BaseModel):
    start_date: Optional[date_type] = None
    days: int = Field(7, ge=1, le=14)
    school_ids: Optional[List[int]] = None
    targets: Optional[Dict[str, float]] = None     # e.g. {"calories": 450, "protein": 12, "iron": 3}
    budget: Optional[float] = Field(None, gt=0)    # overrides the stored allocation
    max_repeats: int = Field(2, ge=1, le=14)
    allow_consecutive: bool = False
    region: Optional[str] = None
    # --- who is being fed -------------------------------------------------------------------------
    age_bands: bool = True                         # separate targets for pre-primary / primary / upper primary
    gender_bands: bool = True                      # split bands where boys/girls targets differ (iron)
    portion_scaling: bool = True                   # serve each band its own portion of the day's dish
    demand_basis: str = Field("recommended", pattern="^(recommended|expected)$")  # cook predicted attendance + safety margin, or lean
    school_history: bool = True                    # use each school's own dish acceptance and wastage history
    micronutrient_share: float = Field(0.3, ge=0, le=1)  # share of the day's iron/calcium need a meal should give; 0 = off
    meal_types: Optional[List[str]] = None         # e.g. ["lunch"] or ["breakfast", "lunch"]
    allow_substitutions: bool = True               # consider in-stock/purchasable substitutes when an ingredient is missing
    hard_budget: bool = True                       # enforce budget as a hard cap (report infeasibility instead of overspending)
    strict_inputs: bool = True                     # require enrollment, budget, and DB nutrition norms (no silent defaults)
    include_demo_budgets: bool = False             # explicit opt-in flag to include demo_active / annual_demo budgets
    per_school: bool = True                        # True = a personalised plan for EACH school; False = one shared menu
    save_as_draft: bool = False                    # False = preview only


def _attach_substitutes(result: dict, db: Optional[Session], organization_id: Optional[int], sub_cache: Optional[dict] = None):
    """Attach ranked substitute suggestions to recipes excluded for missing stock."""
    if db is None or organization_id is None:
        return
    excluded = result.get("excluded_recipes") or []
    if not excluded:
        return
    cache = sub_cache if sub_cache is not None else {}
    ing_names: Optional[Dict[int, str]] = None
    for item in excluded:
        missing_ids = item.get("missing_ingredient_ids") or []
        if not missing_ids:
            continue
        if ing_names is None:
            ing_names = {r.ingredient_id: r.name for r in db.query(Ingredient).all()}
        subs_by_missing = []
        for iid in missing_ids:
            if iid not in cache:
                cache[iid] = subs_mod.find_substitutes(db, organization_id, iid, limit=3)
            found = cache[iid]
            subs_by_missing.append({
                "ingredient_id": iid,
                "ingredient_name": ing_names.get(iid, f"Ingredient {iid}"),
                "substitutes": found.get("substitutes", []),
            })
        item["substitutes"] = subs_by_missing


def _finish(result, ctx, req, school_ids, db: Optional[Session] = None,
            organization_id: Optional[int] = None, sub_cache: Optional[dict] = None):
    """Per-day 'cooked for' detail, forecast summary and the school's own budget check."""
    result["notes"] = ctx["notes"]
    names = {i["school_id"]: i.get("school_name") for i in ctx["notes"].get("school_inputs", [])}
    details, dish_stats = ctx.get("details", {}), ctx.get("dish_stats", {})
    for row in result.get("plan", []):
        d = date_type.fromisoformat(row["date"])
        schools = []
        for sid, demand in ctx["per_school"].items():
            if not demand.get(d):
                continue
            det = details.get(sid, {}).get(d, {})
            st = dish_stats.get((sid, row["meal_id"]), {})
            schools.append({
                "school_id": sid, "school_name": names.get(sid) or f"School {sid}", "students": demand[d],
                "predicted_attendance_rate": det.get("predicted_attendance_rate"),
                "expected_present": det.get("expected_present"),
                "predicted_waste_rate": det.get("predicted_waste_rate_at_recommended"),
                "dish_acceptance_here": st.get("acceptance"), "dish_waste_rate_here": st.get("waste_rate"),
            })
        row["schools"] = schools
    result["school_ids"] = school_ids
    if result.get("plan"):
        n_students = sum(r["students"] for r in result["plan"]) or 1
        result["forecast_summary"] = forecast_summary(
            details, {date_type.fromisoformat(r["date"]) for r in result["plan"]},
            (result.get("total_full_cost") or 0.0) / n_students)
    budgets = ctx["notes"].get("budget_by_school")
    if budgets and req.budget is None and result.get("plan"):
        check = allocate_school_spend(result, ctx["per_school"], budgets, names)
        result["school_budget_check"] = check["rows"]
        result["warnings"].extend(check["warnings"])
    _attach_substitutes(result, db, organization_id, sub_cache)

    notes = ctx["notes"]
    kitchen_limits = notes.get("kitchen_limits") or {}
    storage_cap_kg = kitchen_limits.get("storage_capacity_kg")
    if storage_cap_kg is not None and result.get("ingredient_requirements"):
        total_req_kg = sum(float(r.get("required_kg") or 0) for r in result["ingredient_requirements"])
        if total_req_kg > float(storage_cap_kg):
            result.setdefault("warnings", []).append(
                f"Total plan ingredient volume ({total_req_kg:.1f} kg) exceeds kitchen storage capacity ({storage_cap_kg:.1f} kg)."
            )
    delivery_days = notes.get("delivery_days") or {}
    for p_item in result.get("procurement", []):
        dt = delivery_days.get(p_item.get("ingredient_id"))
        if dt is not None and dt > req.days:
            result.setdefault("warnings", []).append(
                f"Lead-time warning: {p_item.get('name')} takes {dt} day(s) to deliver, exceeding the {req.days}-day plan window."
            )

    binding_constraints = []
    if result.get("budget") is not None:
        binding_constraints.append(
            f"Budget cap: Rs {result['budget']:,.2f} ({'hard' if req.hard_budget else 'soft'} limit)"
        )
    if result.get("bands"):
        binding_constraints.append(
            f"Nutrition targets for {len(result['bands'])} age/gender band(s) across calories, protein, iron, calcium"
        )
    binding_constraints.append(
        f"Variety: max {req.max_repeats} repeats per recipe, consecutive repeats {'allowed' if req.allow_consecutive else 'blocked'}"
    )
    if notes.get("regions_served"):
        binding_constraints.append(
            f"Region filter: {', '.join(notes['regions_served'])}"
            + (" (region-neutral recipes only)" if len(notes["regions_served"]) > 1 else "")
        )
    if notes.get("seasons_in_plan"):
        binding_constraints.append(f"Seasonal filter: {', '.join(notes['seasons_in_plan'])}")
    if req.meal_types:
        binding_constraints.append(f"Meal types per day: {', '.join(req.meal_types)}")

    spend = float(result.get("total_purchase_cost") or 0.0)
    stock_val = float(result.get("total_stock_value_used") or 0.0)
    total_with_stock = float(result.get("total_cost_with_stock") or (spend + stock_val))
    bud = result.get("budget")
    result["explanation"] = {
        "inputs_used": {
            "schools": notes.get("school_inputs", []),
            "enrollment": notes.get("enrollment_by_school", {}),
            "nutrition_norms_source": notes.get("nutrition_norms_source"),
            "targets_by_band": notes.get("targets_used", {}),
            "budget_slices": notes.get("budget_slices", []),
            "budget_cap": bud,
            "seasons": notes.get("seasons_in_plan", []),
            "regions_served": notes.get("regions_served", []),
            "meal_types": result.get("meal_types") or ["single daily meal"],
            "school_history": notes.get("school_history"),
            "ingredient_seasonality_fallback": notes.get("ingredient_seasonality_fallback"),
            "parameters": req.model_dump(mode="json"),
        },
        "binding_constraints": binding_constraints,
        "shared_constraints": notes.get("shared_constraints"),
        "considered_recipes": result.get("considered_recipes", []),
        "excluded_recipes": result.get("excluded_recipes", []),
        "substitutions_used": result.get("substitutions_used", []),
        "low_stock_alerts": result.get("low_stock_alerts", []),
        "moq_adjustments": result.get("moq_adjustments", []),
        "budget_status": {
            "within_budget": (spend <= bud + 0.5) if bud is not None else None,
            "within_budget_including_stock": (total_with_stock <= bud + 0.5) if bud is not None else None,
            "budget": bud,
            "total_purchase_cost": spend,
            "total_stock_value_used": stock_val,
            "total_cost_with_stock": round(total_with_stock, 2),
            "utilization_pct": result.get("budget_utilization_pct"),
            "utilization_includes_stock": True,
        },
        "nutrition_status": {
            "all_targets_met": not bool(result.get("unmet_nutrition")),
            "unmet_nutrition": result.get("unmet_nutrition", []),
            "advisory_gaps": result.get("advisory_nutrition_gaps", []),
        },
    }
    return result


@router.get("/{organization_id}/nutrition-norms")
def get_nutrition_norms(organization_id: int, db: Session = Depends(get_db)):
    if not db.query(Organization).filter(Organization.organization_id == organization_id).first():
        raise HTTPException(404, "Organization not found")
    stage_targets, norm_meta = bands_mod.load_stage_targets_with_source(db=db)
    return {
        "organization_id": organization_id,
        "source": norm_meta["source"],
        "source_label": norm_meta["source_label"],
        "stage_targets": stage_targets,
        "norms": norm_meta["rows"],
        "icmr_micronutrients": bands_mod.icmr_micronutrient_norms(bands_mod.MICRO_MEAL_SHARE, db=db),
    }


@router.get("/{organization_id}/ingredients/{ingredient_id}/substitutes")
def get_ingredient_substitutes(
    organization_id: int,
    ingredient_id: int,
    limit: int = Query(5, ge=1, le=20),
    include_out_of_stock: bool = False,
    db: Session = Depends(get_db),
):
    if not db.query(Organization).filter(Organization.organization_id == organization_id).first():
        raise HTTPException(404, "Organization not found")
    res = subs_mod.find_substitutes(
        db, organization_id, ingredient_id, limit=limit, include_out_of_stock=include_out_of_stock
    )
    if not res["found"]:
        raise HTTPException(404, "Ingredient not found")
    return {"organization_id": organization_id, **res}


@router.get("/{organization_id}/optimizer-inputs")
def get_optimizer_inputs(
    organization_id: int,
    start_date: Optional[date_type] = None,
    days: int = Query(7, ge=1, le=14),
    school_ids: Optional[str] = None,
    include_demo_budgets: bool = False,
    db: Session = Depends(get_db),
):
    """Pre-run inspection of each school's enrollment, attendance forecast, budget, and nutrition norms."""
    if not db.query(Organization).filter(Organization.organization_id == organization_id).first():
        raise HTTPException(404, "Organization not found")
    start = start_date or date_type.today()
    end = start + timedelta(days=days - 1)
    only_ids = None
    if school_ids:
        only_ids = [int(x) for x in school_ids.split(",") if x.strip().isdigit()]
    active_ids = opt_data.active_school_ids(db, organization_id, only_ids, start)

    stage_targets, norm_meta = bands_mod.load_stage_targets_with_source(db=db)
    icmr = bands_mod.icmr_micronutrient_norms(bands_mod.MICRO_MEAL_SHARE, db=db)

    if not active_ids:
        return {
            "organization_id": organization_id,
            "start_date": start.isoformat(),
            "end_date": end.isoformat(),
            "days": days,
            "nutrition_norms": {
                "source": norm_meta["source"],
                "source_label": norm_meta["source_label"],
                "norms": norm_meta["rows"],
                "icmr_micronutrients": icmr,
            },
            "schools": [],
        }

    school_data = load_school_data(db, active_ids)
    fc = ml_service.organization_wastage_forecast(db, active_ids, start, days)
    att_rates = {
        sid: grade_attendance_rates(sd.attendance, sd.enrollment_for, before=start, normalize=normalize_grade)
        for sid, sd in school_data.items()
    }
    enr_rows = opt_data.load_enrollment_rows(db, active_ids, start, att_rates)
    budget_per, budget_details = opt_data.budget_by_school(
        db, organization_id, active_ids, start, end, school_data, include_demo=include_demo_budgets
    )
    details_by_school = {}
    for det in budget_details:
        details_by_school.setdefault(det.school_id, []).append(det.as_dict())
    fc_by_sid = {s["school_id"]: s for s in fc.get("schools", [])}

    schools_out = []
    for sid in active_ids:
        s_fc = fc_by_sid.get(sid, {})
        rows = enr_rows.get(sid, [])
        bands, _ = bands_mod.enrolment_shares(rows, stage_targets=stage_targets)
        total_enrolled = sum(int(r.get("boys") or 0) + int(r.get("girls") or 0) for r in rows)
        working_days = [d for d in (s_fc.get("wastage", {}).get("days") or []) if d.get("is_working_day") and d.get("recommended_prepared") is not None]
        avg_forecast = round(sum(d["recommended_prepared"] for d in working_days) / len(working_days), 1) if working_days else None
        period_budget = budget_per.get(sid)

        missing = []
        if not rows or total_enrolled <= 0:
            missing.append("Class-wise enrollment")
        if not working_days:
            missing.append("Attendance forecast (no service days)")
        if period_budget is None:
            missing.append("Budget allocation for period")

        schools_out.append({
            "school_id": sid,
            "school_name": s_fc.get("school_name") or (school_data[sid].name if sid in school_data else f"School {sid}"),
            "total_enrolled": total_enrolled,
            "enrollment_groups": [
                {
                    "band": b.key,
                    "label": b.label,
                    "share_pct": round(b.share * 100, 1),
                    "students_est": round(total_enrolled * b.share),
                    "targets": b.targets,
                }
                for b in bands
            ],
            "attendance_forecast": {
                "service_days": len(working_days),
                "avg_recommended_meals": avg_forecast,
                "basis": s_fc.get("attendance_basis"),
                "confidence": s_fc.get("attendance_confidence"),
            },
            "budget": {
                "period_budget": round(period_budget, 2) if period_budget is not None else None,
                "slices": details_by_school.get(sid, []),
            },
            "missing_inputs": missing,
            "ready": len(missing) == 0,
        })

    return {
        "organization_id": organization_id,
        "start_date": start.isoformat(),
        "end_date": end.isoformat(),
        "days": days,
        "nutrition_norms": {
            "source": norm_meta["source"],
            "source_label": norm_meta["source_label"],
            "norms": norm_meta["rows"],
            "icmr_micronutrients": icmr,
        },
        "schools": schools_out,
    }


@router.post("/{organization_id}/meal-plans/optimize")
def optimize_meal_plan(organization_id: int, req: OptimizeRequest, db: Session = Depends(get_db)):
    if not db.query(Organization).filter(Organization.organization_id == organization_id).first():
        raise HTTPException(404, "Organization not found")
    start = req.start_date or date_type.today()
    school_ids = opt_data.active_school_ids(db, organization_id, req.school_ids, start)
    if not school_ids:
        raise HTTPException(400, "No schools are assigned to this organization for the chosen start date")

    if req.per_school and len(school_ids) > 1:
        return _optimize_each_school(db, organization_id, req, school_ids, start)

    try:
        problem, ctx = opt_data.build_problem(db, organization_id, start, req.days, school_ids, req.model_dump())
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    result = _finish(solver.solve(problem), ctx, req, school_ids, db=db, organization_id=organization_id)
    if req.save_as_draft and result["plan"]:
        result["saved_meal_plan_ids"] = _save_draft(db, organization_id, school_ids, result, ctx["per_school"], start, req.days, req=req)
    return result


def _optimize_each_school(db, organization_id, req, school_ids, start) -> dict:
    """One plan per school from that school's own inputs; shared stock/suppliers are split between them."""
    over = req.model_dump()
    built, errors = {}, {}
    for sid in school_ids:
        try:
            built[sid] = opt_data.build_problem(db, organization_id, start, req.days, [sid], over)
        except Exception as e:                         # one school's bad data must not sink the others
            db.rollback()
            errors[sid] = f"Could not prepare this school's plan: {e}"

    problems = {sid: pc[0] for sid, pc in built.items()}
    first = next(iter(problems.values()), None)
    full_stock = {i: x.stock_kg for i, x in first.ingredients.items()} if first else {}
    prices = {i: x.price_per_kg for i, x in first.ingredients.items() if x.price_per_kg is not None} if first else {}
    names = {i: x.name for i, x in first.ingredients.items()} if first else {}
    kitchen_cap = first.kitchen_capacity_per_day if first else None
    shares = personalize.split_shared_resources(problems) if problems else {}
    sub_cache: dict = {}

    results, plans = {}, []
    for sid in school_ids:
        if sid in errors:
            plans.append({"school_id": sid, "school_name": f"School {sid}", "error": errors[sid]})
            continue
        problem, ctx = built[sid]
        sname = next((i.get("school_name") for i in ctx["notes"].get("school_inputs", []) if i["school_id"] == sid), None)
        try:
            res = _finish(solver.solve(problem), ctx, req, [sid], db=db, organization_id=organization_id, sub_cache=sub_cache)
        except Exception as e:
            plans.append({"school_id": sid, "school_name": sname or f"School {sid}", "error": f"Optimizer failed: {e}"})
            continue
        res["resource_share_pct"] = round(100 * shares.get(sid, 0), 1)
        res["personalized_on"] = personalize.school_profile(ctx["notes"], res, sid)
        results[sid] = res
        plan = {"school_id": sid, "school_name": sname or f"School {sid}", "result": res}
        if req.save_as_draft and res.get("plan"):
            res["saved_meal_plan_ids"] = _save_draft(db, organization_id, [sid], res, ctx["per_school"], start, req.days, req=req)
        plans.append(plan)

    combined = personalize.consolidate(results, full_stock, prices, names)
    combined["warnings"] = personalize.kitchen_warnings(results, kitchen_cap)
    combined["note"] = ("Stock and supplier availability were split between schools by meals served, so the plans "
                        "do not use the same stock twice. The consolidated order nets the whole stock once.")
    return {"mode": "per_school", "plans": plans, "combined": combined,
            "feasible": bool(results) and all(r.get("feasible") for r in results.values()),
            "stock_share_pct": {sid: round(100 * v, 1) for sid, v in shares.items()}}


def _save_draft(db, organization_id, school_ids, result, per_school, start, days, req: Optional[OptimizeRequest] = None) -> List[int]:
    """One DRAFT MealPlan per school: same menu, each school's own student count, plus saved input snapshot."""
    total_by_date = {r["date"]: r["students"] for r in result["plan"]}
    snapshot = json.dumps({
        "request": req.model_dump(mode="json") if req else None,
        "inputs_used": (result.get("explanation") or {}).get("inputs_used") or result.get("notes"),
        "shared_constraints": (result.get("explanation") or {}).get("shared_constraints"),
        "substitutions_used": result.get("substitutions_used", []),
        "budget": result.get("budget"),
        "total_purchase_cost": result.get("total_purchase_cost"),
    }, default=str)
    ids = []
    for sid in school_ids:
        demand = per_school.get(sid, {})
        if not demand:
            continue
        assign = db.query(OrganizationSchoolAssignment).filter_by(
            organization_id=organization_id, school_id=sid).filter(func.lower(OrganizationSchoolAssignment.service_status) == "active").first()
        end = start + timedelta(days=days - 1)
        # a fresh optimisation replaces this school's earlier unapproved drafts for the same dates
        for old_plan in db.query(MealPlan).filter(MealPlan.school_id == sid, MealPlan.status == "DRAFT",
                                                  MealPlan.start_date <= end, MealPlan.end_date >= start).all():
            old_plan.status = "CANCELLED"
        plan = MealPlan(school_id=sid, assignment_id=assign.assignment_id if assign else None,
                        start_date=start, end_date=end,
                        expected_students=max(demand.values()), status="DRAFT",
                        total_budget=result.get("budget") if len(school_ids) == 1 else None,
                        inputs_snapshot=snapshot)
        db.add(plan)
        db.flush()
        for row in result["plan"]:
            d = date_type.fromisoformat(row["date"])
            n = demand.get(d)
            if not n:
                continue
            share = n / total_by_date[row["date"]] if total_by_date[row["date"]] else 0
            db.add(MealPlanItem(meal_plan_id=plan.meal_plan_id, meal_id=row["meal_id"], date=d,
                                expected_students=n,
                                quantity_required=round(row["quantity_required_kg"] * share, 3),
                                estimated_cost=round(row["estimated_cost"] * share, 2)))
        ids.append(plan.meal_plan_id)
    db.commit()
    return ids
