"""
Ingredient stock/price/availability loading and nutrition+cost substitute ranking.

Shared by:
  - GET /organization/{organization_id}/ingredients/{ingredient_id}/substitutes
  - optimization/data.py (loading prices/availability + attaching substitutes to excluded recipes)
  - organization_recipe.py (recipe ingredient stock status, cost, and substitution)
"""
from __future__ import annotations

import math
from collections import defaultdict
from datetime import date
from typing import Dict, Iterable, List, Optional, Tuple

from sqlalchemy import func, inspect as sa_inspect
from sqlalchemy.orm import Session

from models import (
    Ingredient,
    IngredientAvailability,
    IngredientDietaryTag,
    IngredientNutrition,
    IngredientPrice,
    IngredientRegionSeason,
    IngredientSubstitution,
    Inventory,
    SchoolDietaryRestriction,
    StateProfile,
    Supplier,
    SupplierIngredient,
)
from optimization import regions as regions_mod
from optimization import units as units_mod

NUTRIENTS = ("calories", "protein", "iron", "calcium")
_NUTRIENT_SCALES = {"calories": 150.0, "protein": 10.0, "iron": 4.0, "calcium": 80.0}
_UNAVAILABLE_STATUSES = {"unavailable", "out_of_stock", "inactive", "disabled", "false", "0"}


def _table_columns(db: Session, tablename: str) -> set[str]:
    try:
        return {c["name"] for c in sa_inspect(db.get_bind()).get_columns(tablename)}
    except Exception:
        return set()


def _month_in_range(m: int, m_from: Optional[int], m_to: Optional[int]) -> bool:
    if m_from is None and m_to is None:
        return True
    lo = int(m_from or 1)
    hi = int(m_to or 12)
    if lo <= hi:
        return lo <= m <= hi
    return m >= lo or m <= hi


def _load_dietary_conflicts(db: Session, school_ids: Optional[Iterable[int]], ids: Optional[Iterable[int]]) -> Dict[int, str]:
    """Map ingredient_id -> conflict reason if any active SchoolDietaryRestriction conflicts with IngredientDietaryTag."""
    sids = sorted({int(s) for s in (school_ids or [])})
    if not sids:
        return {}
    try:
        restrictions = (
            db.query(SchoolDietaryRestriction)
            .filter(
                SchoolDietaryRestriction.school_id.in_(sids),
                SchoolDietaryRestriction.is_active == True,  # noqa: E712
            )
            .all()
        )
        if not restrictions:
            return {}
        t_q = db.query(IngredientDietaryTag)
        if ids is not None:
            t_q = t_q.filter(IngredientDietaryTag.ingredient_id.in_(list(ids)))
        tags = t_q.all()
        if not tags:
            return {}
    except Exception:
        return {}

    _BLOCKS = {
        "vegetarian": {"non_vegetarian", "meat", "fish", "poultry", "eggs"},
        "vegetarian_only": {"non_vegetarian", "meat", "fish", "poultry", "eggs"},
        "vegan": {"non_vegetarian", "meat", "fish", "poultry", "eggs", "dairy", "milk"},
        "eggetarian": {"meat", "fish", "poultry"},
        "halal": {"pork", "haram", "non_halal"},
    }
    conflicts: Dict[int, str] = {}
    for t in tags:
        tv = str(t.tag_value or "").strip().lower()
        for r in restrictions:
            rv = str(r.restriction_value or "").strip().lower()
            blocked_vals = _BLOCKS.get(rv, {rv})
            if tv == rv or tv in blocked_vals:
                conflicts[t.ingredient_id] = f"conflicts with school {r.restriction_type} restriction '{r.restriction_value}' (ingredient tag: {t.tag_value})"
                break
    return conflicts


def load_org_ingredient_market(
    db: Session,
    organization_id: int,
    ingredient_ids: Optional[Iterable[int]] = None,
    start: Optional[date] = None,
    end: Optional[date] = None,
    served_regions: Optional[Iterable[str]] = None,
    plan_days: Optional[Iterable[date]] = None,
    plan_seasons: Optional[Iterable[str]] = None,
    school_ids: Optional[Iterable[int]] = None,
) -> dict:
    """
    Load stock_kg, purchasable_kg, reorder_level_kg, forbidden_ids, seasonal_excluded,
    and best price_per_kg for an organization's ingredients.
    Normalizes all quantities and prices using each Ingredient's declared `unit` & `piece_weight_g`.
    Applies `ingredient_region_season` first when populated for a region/ingredient,
    falling back to `IngredientAvailability` only when no matching row exists in `ingredient_region_season`.
    """
    today = date.today()
    win_start = start or today
    win_end = end or today
    ids = None if ingredient_ids is None else set(ingredient_ids)
    if ids is not None and not ids:
        return {
            "stock": {},
            "purchasable": {},
            "price": {},
            "reorder_level": {},
            "unit_warnings": [],
            "forbidden_ids": set(),
            "seasonal_excluded": {},
            "availability_fallback_ids": set(),
            "delivery_days": {},
            "min_order_qty": {},
            "dietary_conflicts": {},
        }

    ing_q = db.query(Ingredient)
    if ids is not None:
        ing_q = ing_q.filter(Ingredient.ingredient_id.in_(ids))
    ing_rows = ing_q.all()
    ing_meta = {
        i.ingredient_id: (
            i.unit or "kg",
            i.name,
            float(i.piece_weight_g) if getattr(i, "piece_weight_g", None) is not None else None,
        )
        for i in ing_rows
    }
    forbidden_ids = {
        i.ingredient_id
        for i in ing_rows
        if getattr(i, "is_allowed", True) is False
        or str(getattr(i, "status", "") or "").strip().lower() == "forbidden"
    }
    dietary_conflicts = _load_dietary_conflicts(db, school_ids, ids)
    unit_warnings: List[str] = []
    seen_warn: set[str] = set()

    def _to_kg(iid: int, qty: float) -> float:
        unit, name, pw = ing_meta.get(iid, ("kg", None, None))
        kg, warn = units_mod.quantity_to_kg(qty, unit, name, piece_weight_g=pw)
        if warn and warn not in seen_warn:
            seen_warn.add(warn)
            unit_warnings.append(warn)
        return kg

    def _price_kg(iid: int, p: float) -> float:
        unit, name, pw = ing_meta.get(iid, ("kg", None, None))
        pk, warn = units_mod.price_to_per_kg(p, unit, name, piece_weight_g=pw)
        if warn and warn not in seen_warn:
            seen_warn.add(warn)
            unit_warnings.append(warn)
        return pk

    # 0. Ingredient seasonal rules from ingredient_region_season (primary source)
    norm_served = {regions_mod.norm(r) for r in (served_regions or []) if r and not regions_mod.is_neutral(r)}
    p_days = list(plan_days or [])
    plan_months = {d.month for d in p_days} if p_days else {win_start.month, win_end.month}
    norm_seasons = {str(s).strip().lower() for s in (plan_seasons or []) if str(s or "").strip()}
    irs_matched_iids: set[int] = set()
    seasonal_excluded: Dict[int, str] = {}
    try:
        irs_q = db.query(IngredientRegionSeason, StateProfile).join(
            StateProfile, StateProfile.state_id == IngredientRegionSeason.state_id
        )
        if ids is not None:
            irs_q = irs_q.filter(IngredientRegionSeason.ingredient_id.in_(ids))
        by_ing_irs: Dict[int, list] = defaultdict(list)
        for irs, st in irs_q.all():
            s_names = {
                regions_mod.norm(x)
                for x in (st.state_name, st.state_code)
                if x
            }
            if norm_served and not (norm_served & s_names):
                continue
            by_ing_irs[irs.ingredient_id].append((irs, st.state_name))
        for iid, entries in by_ing_irs.items():
            irs_matched_iids.add(iid)
            ok = False
            labels = []
            for irs, s_name in entries:
                lvl = str(irs.availability_level or "").strip().lower()
                sn = str(irs.season_name or "all_year").strip().lower()
                labels.append(f"{s_name}: {sn}")
                if lvl == "unavailable":
                    continue
                season_ok = (sn in ("all_year", "all")) or (not norm_seasons) or (sn in norm_seasons)
                month_ok = any(_month_in_range(m, irs.available_from_month, irs.available_to_month) for m in plan_months)
                if season_ok and month_ok:
                    ok = True
                    break
            if not ok:
                ing_name = ing_meta.get(iid, ("kg", f"ingredient {iid}", None))[1]
                seasonal_excluded[iid] = (
                    f"season: {ing_name} is out of season per ingredient_region_season ({', '.join(sorted(set(labels)))})"
                )
    except Exception:
        pass

    # 1. Usable stock & reorder_level from Inventory (non-expired, allowed & in-season only)
    stock: Dict[int, float] = defaultdict(float)
    reorder_level: Dict[int, float] = {}
    inv_q = db.query(Inventory).filter(Inventory.organization_id == organization_id)
    if ids is not None:
        inv_q = inv_q.filter(Inventory.ingredient_id.in_(ids))
    for inv in inv_q.all():
        if inv.ingredient_id in forbidden_ids or inv.ingredient_id in seasonal_excluded:
            continue
        usable = max(0.0, float(inv.current_quantity or 0) - float(inv.reserved_quantity or 0))
        if inv.expiry_date and inv.expiry_date < win_end:
            if usable > 0:
                unit, name, _ = ing_meta.get(inv.ingredient_id, ("kg", f"ingredient {inv.ingredient_id}", None))
                w_exp = f"Skipped {usable:.2f} {unit} of {name} in stock (expires {inv.expiry_date} before plan end {win_end})."
                if w_exp not in seen_warn:
                    seen_warn.add(w_exp)
                    unit_warnings.append(w_exp)
            continue
        stock[inv.ingredient_id] += _to_kg(inv.ingredient_id, usable)
        if inv.reorder_level is not None:
            rl_kg = _to_kg(inv.ingredient_id, float(inv.reorder_level))
            reorder_level[inv.ingredient_id] = reorder_level.get(inv.ingredient_id, 0.0) + rl_kg

    # 2. Purchasable quantity from IngredientAvailability (fallback for season/availability when ingredient_region_season is empty)
    avail_cols = _table_columns(db, IngredientAvailability.__tablename__)
    purchasable: Dict[int, float] = defaultdict(float)
    seen_avail_ids: set[int] = set()
    availability_fallback_ids: set[int] = set()

    avail_q = db.query(IngredientAvailability).filter(
        IngredientAvailability.organization_id == organization_id
    )
    if ids is not None:
        avail_q = avail_q.filter(IngredientAvailability.ingredient_id.in_(ids))
    for a in avail_q.all():
        seen_avail_ids.add(a.ingredient_id)
        if a.ingredient_id in forbidden_ids or a.ingredient_id in seasonal_excluded:
            continue
        if "is_available" in avail_cols and getattr(a, "is_available", None) is False:
            continue
        status = str(getattr(a, "availability_status", "") or "").strip().lower()
        if status in _UNAVAILABLE_STATUSES:
            continue
        a_reg = getattr(a, "region", None)
        if norm_served and a_reg and not regions_mod.is_neutral(a_reg):
            if not norm_served.issubset({regions_mod.norm(a_reg)}):
                continue
        if a.ingredient_id not in irs_matched_iids:
            availability_fallback_ids.add(a.ingredient_id)
            if (a.available_from and a.available_from > win_end) or (
                a.available_until and a.available_until < win_start
            ):
                continue
        purchasable[a.ingredient_id] += _to_kg(a.ingredient_id, max(0.0, float(a.available_quantity or 0)))

    # SupplierIngredient fallback (active suppliers only) + lead times
    active_suppliers = {
        s.supplier_id: s
        for s in db.query(Supplier).all()
        if str(getattr(s, "status", "") or "active").strip().lower() not in ("inactive", "disabled", "suspended")
    }
    si_q = db.query(SupplierIngredient)
    if ids is not None:
        si_q = si_q.filter(SupplierIngredient.ingredient_id.in_(ids))
    all_si_rows = si_q.all()
    supplier_rows = [
        si for si in all_si_rows
        if (not active_suppliers or si.supplier_id in active_suppliers)
    ]
    delivery_days: Dict[int, int] = {}
    min_order_qty: Dict[int, float] = {}
    for si in supplier_rows:
        if si.ingredient_id in forbidden_ids or si.ingredient_id in seasonal_excluded or si.ingredient_id in dietary_conflicts:
            continue
        sup_obj = active_suppliers.get(si.supplier_id)
        dt = si.delivery_time if si.delivery_time is not None else (sup_obj.delivery_time if sup_obj else None)
        if dt is not None and int(dt) >= 0:
            cur_dt = delivery_days.get(si.ingredient_id)
            if cur_dt is None or int(dt) < cur_dt:
                delivery_days[si.ingredient_id] = int(dt)
        if si.minimum_order_quantity is not None and float(si.minimum_order_quantity) > 0:
            moq_kg = _to_kg(si.ingredient_id, float(si.minimum_order_quantity))
            cur_moq = min_order_qty.get(si.ingredient_id)
            if cur_moq is None or moq_kg < cur_moq:
                min_order_qty[si.ingredient_id] = moq_kg
        if si.ingredient_id not in seen_avail_ids and si.available_quantity:
            purchasable[si.ingredient_id] += _to_kg(si.ingredient_id, max(0.0, float(si.available_quantity)))

    # 3. Best available latest effective price per kg (active suppliers only)
    price: Dict[int, float] = {}
    latest: Dict[int, date] = {}

    price_cols = _table_columns(db, IngredientPrice.__tablename__)
    if "supplier_ingredient_id" in price_cols:
        ip_q = (
            db.query(
                SupplierIngredient.ingredient_id,
                SupplierIngredient.supplier_id,
                IngredientPrice.price_per_unit,
                IngredientPrice.effective_date,
                IngredientPrice.expiry_date,
            )
            .join(
                SupplierIngredient,
                SupplierIngredient.supplier_ingredient_id == IngredientPrice.supplier_ingredient_id,
            )
            .filter(IngredientPrice.effective_date <= win_end)
        )
        if ids is not None:
            ip_q = ip_q.filter(SupplierIngredient.ingredient_id.in_(ids))
        for iid, sup_id, ppu, eff, exp in ip_q.all():
            if active_suppliers and sup_id not in active_suppliers:
                continue
            if exp and exp < win_start:
                continue
            val = _price_kg(iid, float(ppu))
            if iid not in latest or eff > latest[iid] or (eff == latest[iid] and val < price[iid]):
                latest[iid] = eff
                price[iid] = val

    # Legacy direct columns on ingredient_price (if present in older DBs / tests)
    if "ingredient_id" in price_cols and "organization_id" in price_cols:
        try:
            from sqlalchemy import text
            rows = db.execute(
                text(
                    "SELECT ingredient_id, price_per_unit, effective_date "
                    "FROM ingredient_price WHERE organization_id = :oid AND effective_date <= :end"
                ),
                {"oid": organization_id, "end": win_end},
            ).fetchall()
            for iid, ppu, eff in rows:
                if ids is not None and iid not in ids:
                    continue
                val = _price_kg(iid, float(ppu))
                eff_d = eff if isinstance(eff, date) else date.fromisoformat(str(eff)[:10])
                if iid not in latest or eff_d > latest[iid] or (eff_d == latest[iid] and val < price[iid]):
                    latest[iid] = eff_d
                    price[iid] = val
        except Exception:
            pass

    # Fallback to lowest SupplierIngredient.rate if no IngredientPrice row existed for that ingredient
    for si in supplier_rows:
        if si.rate is not None:
            val = _price_kg(si.ingredient_id, float(si.rate))
            if val > 0 and (si.ingredient_id not in latest) and (si.ingredient_id not in price or val < price[si.ingredient_id]):
                price[si.ingredient_id] = val

    return {
        "stock": dict(stock),
        "purchasable": dict(purchasable),
        "price": price,
        "reorder_level": reorder_level,
        "unit_warnings": unit_warnings,
        "forbidden_ids": forbidden_ids,
        "seasonal_excluded": seasonal_excluded,
        "availability_fallback_ids": availability_fallback_ids,
        "delivery_days": delivery_days,
        "min_order_qty": min_order_qty,
        "dietary_conflicts": dietary_conflicts,
    }


def nutrition_distance(orig: Dict[str, float], cand: Dict[str, float]) -> Tuple[float, float]:
    """
    Return (normalized_distance, similarity_pct_0_to_100) comparing per-100g
    calories, protein, iron, and calcium.
    """
    if not orig or not cand:
        return 999.0, 0.0
    sq_sum = 0.0
    for n in NUTRIENTS:
        o_val = float(orig.get(n) or 0.0)
        c_val = float(cand.get(n) or 0.0)
        denom = max(o_val, _NUTRIENT_SCALES[n])
        diff = (c_val - o_val) / denom
        sq_sum += diff * diff
    dist = math.sqrt(sq_sum / len(NUTRIENTS))
    sim = max(0.0, min(100.0, round(100.0 * math.exp(-dist), 1)))
    return round(dist, 4), sim


def find_substitutes(
    db: Session,
    organization_id: int,
    ingredient_id: int,
    limit: int = 5,
    include_out_of_stock: bool = False,
    served_regions: Optional[Iterable[str]] = None,
    plan_days: Optional[Iterable[date]] = None,
    plan_seasons: Optional[Iterable[str]] = None,
    school_ids: Optional[Iterable[int]] = None,
    meal_id: Optional[int] = None,
) -> dict:
    """
    Rank in-stock or purchasable substitutes for `ingredient_id`:
    approved `ingredient_substitution` pairs first, then by similar
    calories, protein, iron, and calcium per 100g, then by cost per unit.
    """
    all_ingredients = db.query(Ingredient).all()
    by_id = {ing.ingredient_id: ing for ing in all_ingredients}
    target = by_id.get(ingredient_id)
    if target is None:
        return {"found": False, "ingredient": None, "substitutes": []}

    nut_rows = db.query(IngredientNutrition).all()
    nutrition = {
        r.ingredient_id: {n: float(getattr(r, n) or 0.0) for n in NUTRIENTS}
        for r in nut_rows
    }

    market = load_org_ingredient_market(
        db,
        organization_id,
        list(by_id.keys()),
        served_regions=served_regions,
        plan_days=plan_days,
        plan_seasons=plan_seasons,
        school_ids=school_ids,
    )
    stock = market["stock"]
    purchasable = market["purchasable"]
    prices = market["price"]
    forbidden_ids = market.get("forbidden_ids", set())
    seasonal_excluded = market.get("seasonal_excluded", {})
    dietary_conflicts = market.get("dietary_conflicts", {})

    # Load approved IngredientSubstitution pairs first
    approved_pairs: Dict[int, dict] = {}
    try:
        sub_q = db.query(IngredientSubstitution).filter(
            IngredientSubstitution.original_ingredient_id == ingredient_id,
            func.lower(IngredientSubstitution.approval_status) == "approved",
        )
        norm_seasons = {str(s).strip().lower() for s in (plan_seasons or []) if str(s or "").strip()}
        for row in sub_q.all():
            if row.meal_id is not None and meal_id is not None and row.meal_id != meal_id:
                continue
            rsn = str(row.season_name or "").strip().lower()
            if rsn and rsn not in ("all_year", "all") and norm_seasons and rsn not in norm_seasons:
                continue
            orig_g = float(row.original_quantity_g or 0)
            sub_g = float(row.substitute_quantity_g or 0)
            ratio = round(sub_g / orig_g, 3) if orig_g > 0 and sub_g > 0 else 1.0
            approved_pairs[row.substitute_ingredient_id] = {
                "ratio": ratio,
                "reason": row.reason,
                "substitution_id": row.substitution_id,
            }
    except Exception:
        pass

    orig_nut = nutrition.get(ingredient_id, {})
    orig_cal = float(orig_nut.get("calories") or 0.0)

    candidates = []
    for ing in all_ingredients:
        cid = ing.ingredient_id
        if cid == ingredient_id:
            continue
        if cid in forbidden_ids or cid in seasonal_excluded or cid in dietary_conflicts:
            continue
        if str(ing.status or "").strip().lower() in ("inactive", "disabled", "forbidden"):
            continue
        stk = float(stock.get(cid, 0.0))
        pur = float(purchasable.get(cid, 0.0))
        in_stock = stk > 0
        is_purchasable = pur > 0
        if not include_out_of_stock and not (in_stock or is_purchasable):
            continue

        cand_nut = nutrition.get(cid, {})
        has_orig_and_cand_nut = bool(orig_nut and cand_nut)
        dist, sim_pct = nutrition_distance(orig_nut, cand_nut) if has_orig_and_cand_nut else (999.0, 0.0)
        unit_price = prices.get(cid)
        cand_cal = float(cand_nut.get("calories") or 0.0)
        appr = approved_pairs.get(cid)
        cal_ratio = appr["ratio"] if appr else (round(orig_cal / cand_cal, 3) if orig_cal > 0 and cand_cal > 0 else 1.0)

        reasons = []
        if appr:
            reasons.append(f"Approved pair ({appr['reason']})")
        if in_stock:
            reasons.append(f"In stock ({stk:.1f} {ing.unit or 'kg'})")
        elif is_purchasable:
            reasons.append(f"Available to order ({pur:.1f} {ing.unit or 'kg'})")
        if has_orig_and_cand_nut:
            reasons.append(f"{sim_pct:.0f}% nutrition match")
        if unit_price is not None:
            reasons.append(f"Rs {unit_price:.2f}/{ing.unit or 'kg'}")

        candidates.append({
            "ingredient_id": cid,
            "name": ing.name,
            "category": ing.category,
            "unit": ing.unit or "kg",
            "approved_substitution": bool(appr),
            "in_stock": in_stock,
            "purchasable": is_purchasable,
            "stock_kg": round(stk, 3),
            "purchasable_kg": round(pur, 3),
            "price_per_unit": round(unit_price, 2) if unit_price is not None else None,
            "nutrition_per_100g": cand_nut or None,
            "nutrition_distance": dist,
            "nutrition_similarity_pct": sim_pct,
            "recommended_quantity_ratio": cal_ratio,
            "reason": " · ".join(reasons),
        })

    # Rank: approved ingredient_substitution pairs first, then nutrition similarity, then lowest cost
    candidates.sort(
        key=lambda c: (
            not c["approved_substitution"],
            c["nutrition_distance"],
            c["price_per_unit"] is None,
            c["price_per_unit"] if c["price_per_unit"] is not None else float("inf"),
            not c["in_stock"],
            c["name"].lower(),
        )
    )

    return {
        "found": True,
        "ingredient": {
            "ingredient_id": target.ingredient_id,
            "name": target.name,
            "category": target.category,
            "unit": target.unit or "kg",
            "in_stock": stock.get(ingredient_id, 0.0) > 0,
            "purchasable": purchasable.get(ingredient_id, 0.0) > 0,
            "stock_kg": round(float(stock.get(ingredient_id, 0.0)), 3),
            "purchasable_kg": round(float(purchasable.get(ingredient_id, 0.0)), 3),
            "price_per_unit": round(prices[ingredient_id], 2) if ingredient_id in prices else None,
            "nutrition_per_100g": orig_nut or None,
        },
        "substitutes": candidates[:max(1, limit)],
    }
