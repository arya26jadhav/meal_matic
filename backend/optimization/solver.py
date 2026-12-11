"""
Meal-plan optimizer — pure Python + Google OR-Tools (no database access here).

WHAT IT DECIDES
  For every meal-service day in the horizon, which recipe (from the organization's
  own recipe book) to cook, so that the whole plan:
    * costs as little cash as possible (only what must be BOUGHT; stock is free),
    * meets the nutrition targets (soft: a shortfall is allowed but heavily
      penalised and always reported -- we never silently return an invalid meal),
    * stays within the budget (soft for the same reason),
    * never needs more of an ingredient than stock + what suppliers can deliver,
    * does not repeat the same recipe too often / on consecutive days,
    * prefers recipes the children actually accept.

MODEL (MIP, solved with SCIP through ortools.linear_solver.pywraplp)
  x[m,d]   binary   recipe m is cooked on day d           (exactly one per day)
  buy[i]   >= 0     kg of ingredient i to procure for the horizon
  short[n,b,d] >= 0 shortfall of nutrient n for age/gender band b on day d (per student)
  over     >= 0     budget overrun

  Season is decided PER DAY (x[m,d] is fixed to 0 when recipe m is out of season on day d).
  One dish is cooked per day, but every band is served its own PORTION of it
  (portion multiplier = band calorie target / dish calories, clamped), so the same dish
  feeds a Class 1 child and a Class 8 child differently.  See portion_multiplier().

UNITS (assumptions -- see UnitConfig, change them if your data differs)
  quantity_per_student : kg of ingredient per student per meal
  nutrition columns    : per 100 g of ingredient (kcal / g / mg)
  price_per_unit       : per kg
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
from typing import Dict, List, Optional, Sequence, Set, Tuple

from optimization.seasons import recipe_in_season, recipe_seasons, season_of

try:  # the real thing
    from ortools.linear_solver import pywraplp
except ImportError:  # pragma: no cover - lets unit tests inject a stand-in
    pywraplp = None

NUTRIENTS = ("calories", "protein", "iron", "calcium")


@dataclass
class UnitConfig:
    qty_kg_per_unit: float = 1.0      # quantity_per_student is in kg
    nutrition_basis_g: float = 100.0  # nutrition values are per 100 g


@dataclass
class Weights:
    """Relative importance inside the objective. Cost is in rupees, so the other
    terms are expressed as 'rupees you would pay to avoid it'."""
    nutrition_shortfall: float = 5000.0   # per unit of *fractional* shortfall, per student-day
    budget_overrun: float = 10.0          # per rupee over budget
    low_acceptance: float = 2.0           # per student per unit (1 - acceptance)
    waste_cost: float = 1.0               # x predicted waste rate x dish cost, per student (school-specific history)
    full_cost_tiebreak: float = 0.01      # small push toward cheaper recipes even when stock covers them
    substitution_penalty: float = 0.05    # prefer original recipes over substituted variants when both work
    # relative importance of each nutrient's shortfall
    nutrient_weight: Dict[str, float] = field(default_factory=lambda: {
        "calories": 1.0, "protein": 1.0, "iron": 0.6, "calcium": 0.5})


@dataclass
class Recipe:
    meal_id: int
    name: str
    per_student_kg: Dict[int, float]      # ingredient_id -> kg per student
    acceptance: Optional[float] = None    # 0..1, from feedback/wastage history
    region_ok: bool = True
    region_note: str = ""                 # why region_ok is False (shown to the user)
    season: str = "all"                   # all/summer/monsoon/winter
    meal_type: str = "lunch"              # breakfast/lunch/snack
    prep_time_min: Optional[int] = None   # recipe preparation duration in minutes
    substitutions_applied: List[dict] = field(default_factory=list)


@dataclass
class IngredientInfo:
    ingredient_id: int
    name: str
    nutrition_per_100g: Dict[str, float] = field(default_factory=dict)
    stock_kg: float = 0.0                 # usable stock (current - reserved)
    purchasable_kg: float = 0.0           # what suppliers can deliver in the horizon
    price_per_kg: Optional[float] = None
    forbidden: bool = False               # regional / dietary / is_allowed hard rule
    seasonal_reason: Optional[str] = None # ingredient_region_season exclusion note
    dietary_conflict: Optional[str] = None  # school allergen/dietary restriction conflict
    reorder_level_kg: Optional[float] = None
    min_order_qty_kg: Optional[float] = None


@dataclass
class BandSpec:
    """One age/gender group. Built by optimization.bands; plain data here so the solver stays DB-free."""
    key: str
    label: str
    targets: Dict[str, float]             # per child per meal
    students: Dict[date, float]           # children of this band served per day
    advisory: Set[str] = field(default_factory=set)   # reported, never makes the plan infeasible


@dataclass
class Problem:
    days: List[date]
    students: Dict[date, int]             # expected (recommended-prep) students per day
    recipes: List[Recipe]
    ingredients: Dict[int, IngredientInfo]
    targets: Dict[str, float]             # per student per meal, e.g. {"calories":450,"protein":12}
    budget: Optional[float] = None        # total cash for the horizon
    max_repeats: int = 2                  # one recipe at most this many times in the horizon
    allow_consecutive: bool = False
    kitchen_capacity_per_day: Optional[int] = None
    previous_meal_id: Optional[int] = None  # last cooked recipe before the horizon
    units: UnitConfig = field(default_factory=UnitConfig)
    weights: Weights = field(default_factory=Weights)
    time_limit_s: int = 20
    current_season: str = "all"           # legacy: one season for the whole plan (used if season_by_day is None)
    season_by_day: Optional[Dict[date, str]] = None   # per-day season; overrides current_season
    bands: Optional[List[BandSpec]] = None            # None -> one band using `targets` and `students`
    portion_scaling: bool = False         # scale each band's portion to its calorie target
    portion_limits: Tuple[float, float] = (0.5, 2.0)
    # school-specific acceptance + wastage cost of cooking recipe m on day d (rupees). None -> legacy global acceptance.
    dish_penalty: Optional[Dict[Tuple[int, date], float]] = None
    hard_budget: bool = False             # True -> spend <= budget is a hard constraint (never overspends)
    meal_types: Optional[List[str]] = None  # e.g. ["breakfast", "lunch"]; None -> one meal per day
    max_prep_time_min: Optional[float] = None  # max allowed prep minutes from kitchen capacity


# --------------------------------------------------------------------------
def recipe_nutrition(r: Recipe, ing: Dict[int, IngredientInfo], u: UnitConfig) -> Dict[str, float]:
    """Nutrition of ONE serving of the recipe."""
    out = {n: 0.0 for n in NUTRIENTS}
    for iid, kg in r.per_student_kg.items():
        info = ing.get(iid)
        if not info:
            continue
        grams = kg * u.qty_kg_per_unit * 1000.0
        for n in NUTRIENTS:
            out[n] += grams / u.nutrition_basis_g * float(info.nutrition_per_100g.get(n) or 0.0)
    return out


def recipe_cost_per_student(r: Recipe, ing: Dict[int, IngredientInfo], u: UnitConfig) -> Optional[float]:
    total = 0.0
    for iid, kg in r.per_student_kg.items():
        info = ing.get(iid)
        if info is None or info.price_per_kg is None:
            return None
        total += kg * u.qty_kg_per_unit * info.price_per_kg
    return total


def _missing_stock_ingredients(r: Recipe, p: Problem) -> List[int]:
    """Return ingredient_ids in `r` that cannot be sourced (missing stock/purchasable/price)."""
    missing = []
    for iid in r.per_student_kg:
        info = p.ingredients.get(iid)
        if info is None:
            continue
        if (info.price_per_kg is None and info.stock_kg <= 0) or (
            info.stock_kg <= 0 and info.purchasable_kg <= 0
        ):
            missing.append(iid)
    return missing


def _eligible(r: Recipe, p: Problem) -> Optional[str]:
    """Return None if the recipe can be used, else the reason it cannot."""
    if not r.region_ok:
        return ("region: " + r.region_note) if r.region_note else "not allowed in this region"
    if p.max_prep_time_min and r.prep_time_min and float(r.prep_time_min) > float(p.max_prep_time_min):
        return f"prep_time: requires {r.prep_time_min} min (kitchen limit is {int(p.max_prep_time_min)} min)"
    if p.season_by_day is None:                       # legacy single-season check
        active_season = (p.current_season or "all").strip().lower()
        if active_season != "all" and not recipe_in_season(r.season, active_season):
            return f"season: recipe is tagged {r.season}, but plan season is {active_season}"
    if not r.per_student_kg:
        return "recipe has no ingredients"
    for iid in r.per_student_kg:
        info = p.ingredients.get(iid)
        if info is None:
            return f"ingredient {iid} unknown"
        if info.forbidden:
            return f"forbidden: uses {info.name}, which is not allowed (is_allowed=false)"
        if info.dietary_conflict:
            return f"dietary/allergen: {info.dietary_conflict}"
        if info.seasonal_reason:
            return info.seasonal_reason
        if info.price_per_kg is None and info.stock_kg <= 0:
            return f"no price and no stock for {info.name}"
        if info.stock_kg <= 0 and info.purchasable_kg <= 0:
            return f"{info.name} is neither in stock nor purchasable"
    return None



def _bands(p: Problem) -> List[BandSpec]:
    if p.bands:
        return p.bands
    return [BandSpec("all", "All students", dict(p.targets), dict(p.students))]


def portion_multiplier(nut: Dict[str, float], band: BandSpec, p: Problem) -> float:
    """How much of ONE standard serving this band gets: its calorie target / the dish's calories."""
    if not p.portion_scaling:
        return 1.0
    cal_t, cal = band.targets.get("calories") or 0.0, nut.get("calories") or 0.0
    if cal_t <= 0 or cal <= 0:
        return 1.0
    lo, hi = p.portion_limits
    return max(lo, min(hi, cal_t / cal))


def screen_recipes(p: Problem):
    """-> (usable recipes, excluded [{meal_id, meal_name, reason}], allowed_days {meal_id: set(days)}, season warnings)"""
    usable, excluded, warnings = [], [], []
    for r in p.recipes:
        why = _eligible(r, p)
        if why:
            entry = {"meal_id": r.meal_id, "meal_name": r.name, "reason": why}
            missing_ids = _missing_stock_ingredients(r, p)
            if missing_ids:
                entry["missing_ingredient_ids"] = missing_ids
            excluded.append(entry)
        else:
            usable.append(r)
    days = list(p.days)
    allowed = {r.meal_id: set(days) for r in usable}
    if p.season_by_day is not None and days:
        for r in usable:
            allowed[r.meal_id] = {d for d in days if recipe_in_season(r.season, p.season_by_day.get(d) or season_of(d))}
        out_of_season = [r for r in usable if not allowed[r.meal_id]]
        for r in out_of_season:
            tags = "/".join(sorted(recipe_seasons(r.season))) or r.season
            plan_seasons = "/".join(sorted({p.season_by_day.get(d) or season_of(d) for d in days}))
            excluded.append({"meal_id": r.meal_id, "meal_name": r.name,
                             "reason": f"season: recipe is tagged {tags}, but plan days are {plan_seasons}"})
        in_season = [r for r in usable if allowed[r.meal_id]]
        if not in_season and out_of_season:
            # nothing at all is in season: better a flagged out-of-season menu than no menu
            restored = {r.meal_id for r in out_of_season}
            excluded = [e for e in excluded if not (e["meal_id"] in restored and e["reason"].startswith("season"))]
            for r in out_of_season:
                allowed[r.meal_id] = set(days)
            warnings.append("No recipe in the recipe book is in season for these dates; out-of-season recipes are "
                            "used so a menu can still be planned. Add seasonal recipes to improve it.")
        else:
            usable = in_season
        # a day with no in-season recipe must still get a meal: fall back to any usable recipe, and say so
        for d in days:
            if usable and not any(d in allowed[r.meal_id] for r in usable):
                for r in usable:
                    allowed[r.meal_id].add(d)
                warnings.append(f"{d}: no recipe is in season ({p.season_by_day.get(d) or season_of(d)}); "
                                "out-of-season recipes allowed for this day. Add seasonal recipes to the recipe book.")
    return usable, excluded, allowed, warnings


def _slot_matches(recipe_type: Optional[str], slot: str) -> bool:
    rt = str(recipe_type or "lunch").strip().lower() or "lunch"
    return rt == slot


def solve(p: Problem) -> dict:
    if pywraplp is None:
        raise RuntimeError("ortools is not installed: pip install ortools")

    u = p.units
    days = list(p.days)
    warnings: List[str] = []

    recipes, excluded, allowed, season_warnings = screen_recipes(p)
    warnings.extend(season_warnings)

    if not days:
        return _empty("No meal-service days in the requested period.", excluded)
    if not recipes:
        return _empty("No usable recipes: " + (excluded[0]["reason"] if excluded else "recipe book is empty"), excluded)

    slots = [str(mt).strip().lower() for mt in (p.meal_types or []) if str(mt or "").strip()]
    if slots:
        slot_recipes = {sl: [r for r in recipes if _slot_matches(r.meal_type, sl)] for sl in slots}
        empty_slots = [sl for sl, lst in slot_recipes.items() if not lst]
        if empty_slots:
            return _empty(
                f"No usable recipes found for required meal type(s): {', '.join(empty_slots)}.",
                excluded,
                status="infeasible",
            )
    else:
        slots = ["meal"]
        slot_recipes = {"meal": recipes}

    if p.kitchen_capacity_per_day is not None:
        for d in days:
            if p.students[d] > p.kitchen_capacity_per_day:
                warnings.append(
                    f"{d}: {p.students[d]} meals exceed kitchen capacity "
                    f"({p.kitchen_capacity_per_day}/day) across the assigned schools.")

    bands = _bands(p)
    nutr = {r.meal_id: recipe_nutrition(r, p.ingredients, u) for r in recipes}
    used_ing = sorted({i for r in recipes for i in r.per_student_kg})

    # portion multiplier per (recipe, band) and the resulting "portion-weighted children" per (recipe, day):
    #   use[m,d] = sum_b students[b,d] * mult[m,b]     (a Class 8 child eats more of the same dish)
    mult = {(r.meal_id, b.key): portion_multiplier(nutr[r.meal_id], b, p) for r in recipes for b in bands}
    use = {(r.meal_id, d): sum(b.students.get(d, 0.0) * mult[r.meal_id, b.key] for b in bands)
           for r in recipes for d in days}
    capped: Set[str] = set()                           # bands whose CHOSEN portion hit a limit

    # ---------------- model ----------------
    s = pywraplp.Solver.CreateSolver("SCIP") or pywraplp.Solver.CreateSolver("CBC")
    if s is None:
        raise RuntimeError("No MIP solver available in this OR-Tools build")
    s.SetTimeLimit(p.time_limit_s * 1000)
    inf = s.infinity()

    x = {(r.meal_id, sl, d): s.BoolVar(f"x_{r.meal_id}_{sl}_{d}")
         for sl in slots for r in slot_recipes[sl] for d in days}
    for sl in slots:
        for r in slot_recipes[sl]:                      # out-of-season on that day -> cannot be cooked
            for d in days:
                if d not in allowed[r.meal_id]:
                    x[r.meal_id, sl, d].SetUb(0)
    buy = {i: s.NumVar(0.0, inf, f"buy_{i}") for i in used_ing}
    nut_names = [n for n in NUTRIENTS if any((b.targets.get(n) or 0) > 0 for b in bands)]
    short = {(n, b.key, d): s.NumVar(0.0, inf, f"short_{n}_{b.key}_{d}")
             for b in bands for n in nut_names if (b.targets.get(n) or 0) > 0 for d in days}
    over = s.NumVar(0.0, inf, "over")

    # one recipe per required meal slot per day; also a recipe can't fill two slots on the same day
    for d in days:
        for sl in slots:
            c = s.Constraint(1, 1, f"one_{sl}_{d}")
            for r in slot_recipes[sl]:
                c.SetCoefficient(x[r.meal_id, sl, d], 1)
        if len(slots) > 1:
            for r in recipes:
                matching = [sl for sl in slots if (r.meal_id, sl, d) in x]
                if len(matching) > 1:
                    c_day = s.Constraint(0, 1, f"daycap_{r.meal_id}_{d}")
                    for sl in matching:
                        c_day.SetCoefficient(x[r.meal_id, sl, d], 1)

    # repetition limits
    for r in recipes:
        vars_for_r = {d: [x[r.meal_id, sl, d] for sl in slots if (r.meal_id, sl, d) in x] for d in days}
        if not any(vars_for_r.values()):
            continue
        c = s.Constraint(0, p.max_repeats, f"rep_{r.meal_id}")
        for d in days:
            for var in vars_for_r[d]:
                c.SetCoefficient(var, 1)
        if not p.allow_consecutive:
            for d1, d2 in zip(days, days[1:]):
                c2 = s.Constraint(0, 1, f"consec_{r.meal_id}_{d1}")
                for var in vars_for_r[d1] + vars_for_r[d2]:
                    c2.SetCoefficient(var, 1)
    if p.previous_meal_id is not None and not p.allow_consecutive:
        for sl in slots:
            if (p.previous_meal_id, sl, days[0]) in x:
                x[p.previous_meal_id, sl, days[0]].SetUb(0)

    # ingredient balance: usage - buy <= stock ; buy <= purchasable
    for i in used_ing:
        info = p.ingredients[i]
        c = s.Constraint(-inf, info.stock_kg, f"stock_{i}")
        for sl in slots:
            for r in slot_recipes[sl]:
                q = r.per_student_kg.get(i)
                if not q:
                    continue
                for d in days:
                    c.SetCoefficient(x[r.meal_id, sl, d], q * u.qty_kg_per_unit * use[r.meal_id, d])
        c.SetCoefficient(buy[i], -1)
        buy[i].SetUb(max(0.0, info.purchasable_kg))

    # nutrition, per band and day: portion * sum_slots(dish nutrition) + shortfall >= band target
    for b in bands:
        for n in nut_names:
            target = b.targets.get(n) or 0.0
            if target <= 0:
                continue
            for d in days:
                c = s.Constraint(target, inf, f"nut_{n}_{b.key}_{d}")
                for sl in slots:
                    for r in slot_recipes[sl]:
                        c.SetCoefficient(x[r.meal_id, sl, d], nutr[r.meal_id][n] * mult[r.meal_id, b.key])
                c.SetCoefficient(short[n, b.key, d], 1)

    # budget: spend <= budget (hard) or spend - over <= budget (soft)
    spend_terms = {i: (p.ingredients[i].price_per_kg or 0.0) for i in used_ing}
    if p.budget is not None:
        c = s.Constraint(-inf, p.budget, "budget")
        for i in used_ing:
            c.SetCoefficient(buy[i], spend_terms[i])
        if p.hard_budget:
            over.SetUb(0.0)
        else:
            c.SetCoefficient(over, -1)

    # ---------------- objective ----------------
    obj = s.Objective()
    w = p.weights
    for i in used_ing:
        obj.SetCoefficient(buy[i], spend_terms[i])
    obj.SetCoefficient(over, w.budget_overrun)
    for (n, bk, d), var in short.items():
        band = next(b for b in bands if b.key == bk)
        # penalise FRACTIONAL shortfall so calories (hundreds) and iron (mg) weigh equally per child
        obj.SetCoefficient(var, w.nutrition_shortfall * band.students.get(d, 0.0) / band.targets[n] / 100.0
                           * w.nutrient_weight.get(n, 1.0))
    for sl in slots:
        for r in slot_recipes[sl]:
            full = recipe_cost_per_student(r, p.ingredients, u) or 0.0
            acc_pen = (1.0 - r.acceptance) if r.acceptance is not None else 0.0
            sub_pen = w.substitution_penalty * len(r.substitutions_applied)
            for d in days:
                taste = (p.dish_penalty.get((r.meal_id, d), 0.0) if p.dish_penalty is not None
                         else w.low_acceptance * acc_pen * p.students[d])
                obj.SetCoefficient(
                    x[r.meal_id, sl, d],
                    w.full_cost_tiebreak * full * use[r.meal_id, d] + taste + sub_pen * p.students[d],
                )
    obj.SetMinimization()

    status = s.Solve()
    names = {pywraplp.Solver.OPTIMAL: "optimal", pywraplp.Solver.FEASIBLE: "feasible (time limit)",
             pywraplp.Solver.INFEASIBLE: "infeasible"}
    if status not in (pywraplp.Solver.OPTIMAL, pywraplp.Solver.FEASIBLE):
        return _empty(_diagnose(p, recipes, days, slots=slots), excluded,
                      status=names.get(status, f"status {status}"), budget=p.budget)

    # ---------------- read back ----------------
    by_id = {r.meal_id: r for r in recipes}
    plan, usage = [], {i: 0.0 for i in used_ing}
    total_full_cost = 0.0
    unmet, advisory_gaps = [], []
    substitutions_used: List[dict] = []

    for d in days:
        chosen_day = []
        for sl in slots:
            mid = max(slot_recipes[sl], key=lambda r: x[r.meal_id, sl, d].solution_value()).meal_id
            chosen_day.append((sl, by_id[mid]))
        st = p.students[d]

        # Day-level aggregated nutrition across all meal slots on day d
        by_band, worst, avg_nut, headcount = [], {}, {n: 0.0 for n in NUTRIENTS}, 0.0
        day_kg_unit = 0.0
        for _, r in chosen_day:
            day_kg_unit += sum(q * u.qty_kg_per_unit for q in r.per_student_kg.values())

        for b in bands:
            got = {n: 0.0 for n in NUTRIENTS}
            n_b = b.students.get(d, 0.0)
            m_sum = 0.0
            for _, r in chosen_day:
                m = mult[r.meal_id, b.key]
                m_sum += m
                if p.portion_scaling and n_b > 0 and m in p.portion_limits:
                    capped.add(b.key)
                base_nut = nutr[r.meal_id]
                for n in NUTRIENTS:
                    got[n] += base_nut[n] * m
            m_avg = m_sum / len(chosen_day)
            comp_b = {n: round(100.0 * got[n] / t, 1) for n, t in b.targets.items() if n in nut_names and t > 0}
            _units_n = {"calories": "kcal", "protein": "g", "iron": "mg", "calcium": "mg"}
            for n, v in comp_b.items():
                worst[n] = min(worst.get(n, v), v) if n_b > 0 else worst.get(n, v)
                if v < 99.5 and n_b > 0:
                    tgt = float(b.targets[n])
                    ach = float(got[n])
                    row = {
                        "date": d.isoformat(),
                        "nutrient": n,
                        "compliance_pct": v,
                        "band": b.key,
                        "target": round(tgt, 2),
                        "achieved": round(ach, 2),
                        "shortfall": round(max(0.0, tgt - ach), 2),
                        "unit": _units_n.get(n, ""),
                    }
                    (advisory_gaps if n in b.advisory else unmet).append(row)
            for n in NUTRIENTS:
                avg_nut[n] += got[n] * n_b
            headcount += n_b
            by_band.append({
                "band": b.key, "label": b.label, "students": round(n_b, 1),
                "portion_multiplier": round(m_avg, 2), "portion_g_per_student": round(day_kg_unit * m_avg * 1000.0, 0),
                "nutrition_per_student": {n: round(v, 1) for n, v in got.items()},
                "targets": {n: round(t, 1) for n, t in b.targets.items()},
                "nutrition_compliance_pct": comp_b,
                "meets_targets": all(v >= 99.5 for n, v in comp_b.items() if n not in b.advisory),
            })
        avg_day = {n: round(v / headcount, 1) if headcount else 0.0 for n, v in avg_nut.items()}
        comp_day = {n: v for n, v in worst.items()}
        binding_ok = all(bb["meets_targets"] for bb in by_band if bb["students"] > 0)

        for sl, r in chosen_day:
            mid = r.meal_id
            eff = use[mid, d]
            for i, q in r.per_student_kg.items():
                usage[i] += q * u.qty_kg_per_unit * eff
            cost_unit = recipe_cost_per_student(r, p.ingredients, u)
            total_full_cost += (cost_unit or 0.0) * eff
            kg_unit = sum(q * u.qty_kg_per_unit for q in r.per_student_kg.values())
            if r.substitutions_applied:
                for sub in r.substitutions_applied:
                    substitutions_used.append({"date": d.isoformat(), "meal_id": mid, "meal_name": r.name, **sub})
            plan.append({
                "date": d.isoformat(),
                "meal_slot": sl,
                "meal_type": r.meal_type,
                "meal_id": mid,
                "meal_name": r.name,
                "students": st,
                "season": (p.season_by_day or {}).get(d) or season_of(d),
                "nutrition_per_student": avg_day if len(chosen_day) > 1 else {n: round(nutr[mid][n], 1) for n in NUTRIENTS} if not p.portion_scaling else avg_day,
                "nutrition_compliance_pct": comp_day,
                "meets_targets": binding_ok,
                "by_band": by_band,
                "estimated_cost": round((cost_unit or 0.0) * eff, 2),
                "quantity_required_kg": round(kg_unit * eff, 2),
                "substitutions_applied": r.substitutions_applied,
                "why": _explain(r, comp_day, p, mid, binding_ok, (p.season_by_day or {}).get(d)),
            })

    ingredient_rows, procurement, spend, stock_value_used, low_stock_alerts, moq_adjustments = [], [], 0.0, 0.0, [], []
    for i in used_ing:
        info = p.ingredients[i]
        need = usage[i]
        if need <= 1e-9:
            continue
        from_stock = min(need, max(0.0, info.stock_kg))
        stock_val = from_stock * (info.price_per_kg or 0.0)
        stock_value_used += stock_val

        to_buy_raw = max(0.0, need - info.stock_kg)
        moq = float(info.min_order_qty_kg or 0.0)
        moq_applied = bool(to_buy_raw > 1e-6 and moq > 0 and to_buy_raw < moq)
        to_buy = moq if moq_applied else to_buy_raw
        cost = to_buy * (info.price_per_kg or 0.0)
        spend += cost
        rem_stock = max(0.0, info.stock_kg - need)
        is_low = bool(info.reorder_level_kg is not None and rem_stock <= info.reorder_level_kg)
        if is_low:
            low_stock_alerts.append({
                "ingredient_id": i,
                "name": info.name,
                "in_stock_kg": round(info.stock_kg, 2),
                "remaining_after_plan_kg": round(rem_stock, 2),
                "reorder_level_kg": round(info.reorder_level_kg, 2),
            })
        if moq_applied:
            moq_adjustments.append({
                "ingredient_id": i,
                "name": info.name,
                "raw_shortfall_kg": round(to_buy_raw, 2),
                "min_order_qty_kg": round(moq, 2),
                "rounded_purchase_kg": round(to_buy, 2),
                "added_cost": round((to_buy - to_buy_raw) * (info.price_per_kg or 0.0), 2),
            })
        ingredient_rows.append({
            "ingredient_id": i, "name": info.name, "required_kg": round(need, 2),
            "in_stock_kg": round(info.stock_kg, 2),
            "stock_value_used": round(stock_val, 2),
            "shortfall_kg": round(to_buy_raw, 2),
            "purchase_kg": round(to_buy, 2),
            "min_order_qty_kg": round(moq, 2) if moq > 0 else None,
            "remaining_stock_kg": round(rem_stock, 2),
            "reorder_level_kg": round(info.reorder_level_kg, 2) if info.reorder_level_kg is not None else None,
            "low_stock": is_low,
        })
        if to_buy > 1e-6:
            procurement.append({
                "ingredient_id": i,
                "name": info.name,
                "quantity_kg": round(to_buy, 2),
                "raw_shortfall_kg": round(to_buy_raw, 2),
                "min_order_qty_kg": round(moq, 2) if moq > 0 else None,
                "moq_applied": moq_applied,
                "unit_price": info.price_per_kg,
                "estimated_cost": round(cost, 2),
            })

    overrun = max(0.0, spend - p.budget) if p.budget is not None else 0.0
    if p.hard_budget and p.budget is not None and overrun > 0.5:
        return _empty(
            f"Budget Rs {p.budget:,.2f} exceeded after minimum-order rounding (required purchase cost Rs {spend:,.2f}).",
            excluded,
            status="infeasible",
            budget=p.budget,
        )
    total_with_stock = spend + stock_value_used
    if capped:
        warnings.append("Portion size hit its limit for band(s) " + ", ".join(sorted(capped)) +
                        " on some days: the chosen dish is too light/heavy in calories for that age group.")
    if overrun > 0.5:
        warnings.append(f"Plan needs Rs {spend:,.0f} of purchases, Rs {overrun:,.0f} over budget "
                        f"(budget Rs {p.budget:,.0f}). Cheapest feasible option shown.")
    elif p.budget is not None and total_with_stock > p.budget + 0.5:
        warnings.append(
            f"Note: purchase cost (Rs {spend:,.0f}) plus consumed stock value (Rs {stock_value_used:,.0f}) = "
            f"Rs {total_with_stock:,.0f}, exceeding budget Rs {p.budget:,.0f}."
        )
    if moq_adjustments:
        names_moq = ", ".join(f"{m['name']} ({m['raw_shortfall_kg']} -> {m['rounded_purchase_kg']} kg)" for m in moq_adjustments[:4])
        warnings.append(f"Minimum order quantity rounded up for: {names_moq}.")
    if unmet:
        warnings.append("Some nutrition targets cannot be fully met with the current recipes, stock and budget.")
    if advisory_gaps:
        warnings.append("Advisory micronutrient targets fall short on some days; "
                        "add iron- and calcium-rich recipes (dal, greens, ragi, jaggery, milk/curd) to improve this.")
    if low_stock_alerts:
        names_low = ", ".join(a["name"] for a in low_stock_alerts[:5])
        warnings.append(f"Low stock alert after plan usage: {names_low}.")

    is_feasible = (not unmet) and (overrun <= 0.5)
    reported_status = "optimal" if is_feasible else ("partial" if plan else "infeasible")
    considered_recipes = [
        {
            "meal_id": r.meal_id,
            "meal_name": r.name,
            "meal_type": r.meal_type,
            "season": r.season,
            "nutrition_per_student": {n: round(nutr[r.meal_id][n], 1) for n in NUTRIENTS},
            "estimated_cost_per_student": round(recipe_cost_per_student(r, p.ingredients, u) or 0.0, 2),
        }
        for r in recipes
    ]

    return {
        "status": reported_status, "feasible": is_feasible, "plan": plan,
        "ingredient_requirements": ingredient_rows, "procurement": procurement,
        "low_stock_alerts": low_stock_alerts,
        "moq_adjustments": moq_adjustments,
        "substitutions_used": substitutions_used,
        "total_purchase_cost": round(spend, 2),
        "total_stock_value_used": round(stock_value_used, 2),
        "total_cost_with_stock": round(total_with_stock, 2),
        "total_full_cost": round(total_full_cost, 2),
        "budget": p.budget,
        "budget_utilization_pct": round(100.0 * total_with_stock / p.budget, 1) if p.budget else None,
        "budget_utilization_includes_stock": True,
        "unmet_nutrition": unmet, "advisory_nutrition_gaps": advisory_gaps,
        "bands": [{"band": b.key, "label": b.label, "targets": {n: round(t, 1) for n, t in b.targets.items()},
                   "advisory": sorted(b.advisory), "children_per_day_avg":
                   round(sum(b.students.values()) / max(1, len(days)), 1)} for b in bands],
        "portion_scaling": p.portion_scaling,
        "meal_types": slots if p.meal_types else None,
        "season_by_day": {d.isoformat(): (p.season_by_day or {}).get(d) or season_of(d) for d in days},
        "considered_recipes": considered_recipes,
        "excluded_recipes": excluded, "warnings": warnings,
        "objective_value": s.Objective().Value(),
    }


# --------------------------------------------------------------------------
def _explain(r: Recipe, comp: Dict[str, float], p: Problem, mid: int,
             binding_ok: bool = True, season: Optional[str] = None) -> List[str]:
    out = []
    if comp and binding_ok:
        out.append("Meets every binding nutrition target for every age group")
    else:
        low = [f"{n} {v:.0f}%" for n, v in comp.items() if v < 99.5]
        out.append("Closest feasible on: " + ", ".join(low))
    if season and recipe_seasons(r.season):
        out.append(f"In season ({season})")
    stocked = [p.ingredients[i].name for i in r.per_student_kg if p.ingredients[i].stock_kg > 0]
    if stocked:
        out.append("Uses stock on hand: " + ", ".join(stocked[:3]))
    if r.substitutions_applied:
        sub_txt = ", ".join(f"{s['original_name']} -> {s['substitute_name']}" for s in r.substitutions_applied)
        out.append(f"Substituted: {sub_txt}")
    if r.acceptance is not None and r.acceptance >= 0.75:
        out.append(f"Well accepted by children ({r.acceptance:.0%})")
    return out


def _diagnose(p: Problem, recipes: Sequence[Recipe], days: Sequence[date], slots: Optional[List[str]] = None) -> str:
    n_days, n_rec = len(days), len(recipes)
    need = -(-n_days // max(1, p.max_repeats))
    if n_rec < need:
        return (f"Only {n_rec} usable recipe(s) for {n_days} days with max {p.max_repeats} repeats each -- "
                f"add at least {need - n_rec} more recipe(s) or allow more repeats.")
    if not p.allow_consecutive and n_rec < 2 and n_days > 1:
        return "Need at least 2 recipes to avoid serving the same meal on consecutive days."
    if p.hard_budget and p.budget is not None:
        # Check whether relaxing budget makes a plan feasible so we can report the minimum required budget
        relaxed = Problem(
            days=p.days, students=p.students, recipes=p.recipes, ingredients=p.ingredients,
            targets=p.targets, budget=None, max_repeats=p.max_repeats,
            allow_consecutive=p.allow_consecutive, kitchen_capacity_per_day=p.kitchen_capacity_per_day,
            previous_meal_id=p.previous_meal_id, units=p.units, weights=p.weights,
            time_limit_s=min(5, p.time_limit_s), current_season=p.current_season,
            season_by_day=p.season_by_day, bands=p.bands, portion_scaling=p.portion_scaling,
            portion_limits=p.portion_limits, dish_penalty=p.dish_penalty,
            hard_budget=False, meal_types=p.meal_types,
        )
        probe = solve(relaxed)
        if probe.get("plan"):
            need_rs = probe.get("total_purchase_cost", 0.0)
            return (f"Budget Rs {p.budget:,.2f} is too small for any valid plan "
                    f"(minimum purchase cost needed is Rs {need_rs:,.2f}).")
    return ("No plan satisfies the ingredient-availability, budget, and repetition rules together. "
            "Check stock, supplier availability, and budget.")


def _empty(msg: str, excluded: list, status: str = "no_plan", budget: Optional[float] = None) -> dict:
    return {"status": status, "feasible": False, "plan": [], "ingredient_requirements": [], "procurement": [],
            "low_stock_alerts": [], "substitutions_used": [],
            "total_purchase_cost": 0.0, "total_stock_value_used": 0.0, "total_cost_with_stock": 0.0,
            "total_full_cost": 0.0, "budget": budget, "budget_utilization_includes_stock": True,
            "moq_adjustments": [], "unmet_nutrition": [],
            "advisory_nutrition_gaps": [], "considered_recipes": [], "excluded_recipes": excluded,
            "warnings": [msg]}
