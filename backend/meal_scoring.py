"""
Meal verification scoring (pure Python - no database, no AI calls).

Inputs
  expected  what the SYSTEM planned for that school/day, built from the recipe:
              {"meal_name", "components": [{"name", "grams"}],           # grams per student, raw
               "nutrition": {"calories","protein","iron","calcium"}}     # per student
  observed  what the photo analysis reported (see meal_vision.MealPhotoResult):
              photo_type, image_quality, items[{name, estimated_grams, calories, protein_g,
              iron_mg, calcium_mg}], portion, expected_check[{component,status,note}],
              unexpected_items[{name,kind}]

The score is computed HERE from those facts, not typed by the AI, so it is explainable:

  menu match   40  planned components visible on the plate (weighted by their quantity)
  nutrition    35  estimated plate nutrition vs the planned recipe's nutrition
  portion      15  is the serving big enough for a child's meal
  adherence    10  deductions for items that are not in the plan (substitutes / extras)

Components that cannot be judged (hidden, unclear photo) are left out and the other
parts are re-weighted; the confidence level says how much of the plate could be judged.
"""
from __future__ import annotations

import re
from typing import Dict, List, Optional

NUTRIENTS = ("calories", "protein", "iron", "calcium")
UNITS = {"calories": "kcal", "protein": "g", "iron": "mg", "calcium": "mg"}
NUTRIENT_WEIGHTS = {"calories": 0.40, "protein": 0.30, "iron": 0.15, "calcium": 0.15}
WEIGHTS = {"menu_match": 40.0, "nutrition": 35.0, "portion": 15.0, "adherence": 10.0}

MIN_CHECK_GRAMS = 8.0          # planned ingredients below this (salt, oil, spices) are not judged by eye
FULL_CREDIT_RATIO = 0.90       # >= 90 % of the planned nutrient counts as fully met
STATUS_VALUE = {"present": 1.0, "partial": 0.5, "missing": 0.0}
PORTION_VALUE = {"large": 1.0, "adequate": 1.0, "small": 0.5, "very_small": 0.2}
SUBSTITUTE_PENALTY, EXTRA_PENALTY = 5.0, 2.0     # adherence starts at 100 and loses this much per unplanned item

GOOD, MODERATE = 80.0, 60.0
MAIN_COMPONENT = 0.25          # a component supplying >= 25 % of planned calories/protein is a "main" item
CAP_WHEN_MAIN_MISSING = GOOD - 0.1
DISCLAIMER = ("Nutrition values are visual estimates from a photo (typically within about +/-25%), "
              "not laboratory measurements.")


def _norm(s: Optional[str]) -> str:
    return re.sub(r"[^a-z0-9]+", " ", str(s or "").lower()).strip()


def _num(x) -> float:
    try:
        v = float(x)
        return v if v == v and v >= 0 else 0.0
    except (TypeError, ValueError):
        return 0.0


# ---------------------------------------------------------------------------
# expected side
# ---------------------------------------------------------------------------
def build_expected(meal_name: str, ingredients: List[dict], nutrition_per_100g: Dict[int, dict],
                   meal_id: Optional[int] = None) -> dict:
    """ingredients: [{"ingredient_id","name","kg_per_student"}]; nutrition per 100 g of ingredient."""
    components, total = [], {n: 0.0 for n in NUTRIENTS}
    for ing in ingredients:
        grams = _num(ing.get("kg_per_student")) * 1000.0
        if grams <= 0:
            continue
        per100 = nutrition_per_100g.get(ing.get("ingredient_id"), {})
        own = {n: grams / 100.0 * _num(per100.get(n)) for n in NUTRIENTS}
        components.append({"ingredient_id": ing.get("ingredient_id"), "name": ing["name"],
                           "grams": round(grams, 1), "_nut": own})
        for n in NUTRIENTS:
            total[n] += own[n]
    # importance = share of the planned calories and protein this ingredient supplies
    # (grams alone under-rates small but protein-rich items such as dal or eggs)
    gram_total = sum(c["grams"] for c in components) or 1.0
    for c in components:
        shares = [c["_nut"][n] / total[n] for n in ("calories", "protein") if total[n] > 0]
        c["importance"] = round(sum(shares) / len(shares), 3) if shares else round(c["grams"] / gram_total, 3)
        del c["_nut"]
    components.sort(key=lambda c: -c["importance"])
    return {"meal_id": meal_id, "meal_name": meal_name, "components": components,
            "nutrition": {n: round(v, 1) for n, v in total.items()},
            "total_grams": round(sum(c["grams"] for c in components), 1)}


def checkable_components(expected: dict) -> List[dict]:
    return [c for c in expected.get("components", []) if c["grams"] >= MIN_CHECK_GRAMS]


# ---------------------------------------------------------------------------
# observed side
# ---------------------------------------------------------------------------
def observed_nutrition(observed: dict) -> Dict[str, float]:
    tot = {n: 0.0 for n in NUTRIENTS}
    for it in observed.get("items") or []:
        tot["calories"] += _num(it.get("calories"))
        tot["protein"] += _num(it.get("protein_g"))
        tot["iron"] += _num(it.get("iron_mg"))
        tot["calcium"] += _num(it.get("calcium_mg"))
    return {n: round(v, 1) for n, v in tot.items()}


def _component_status(observed: dict) -> Dict[str, dict]:
    return {_norm(c.get("component")): c for c in observed.get("expected_check") or []}


# ---------------------------------------------------------------------------
# scoring
# ---------------------------------------------------------------------------
def _menu_match(expected: dict, observed: dict):
    status = _component_status(observed)
    rows, got, weight_known, unclear = [], 0.0, 0.0, 0
    comps = checkable_components(expected)
    for c in comps:
        entry = status.get(_norm(c["name"]), {})
        st = entry.get("status") if entry.get("status") in (*STATUS_VALUE, "unclear") else "unclear"
        rows.append({"component": c["name"], "planned_grams": c["grams"], "importance": c["importance"],
                     "status": st, "note": entry.get("note") or ""})
        if st in STATUS_VALUE:
            got += c["importance"] * STATUS_VALUE[st]
            weight_known += c["importance"]
        else:
            unclear += 1
    minor = [c["name"] for c in expected.get("components", []) if c["grams"] < MIN_CHECK_GRAMS]
    value = (got / weight_known) if weight_known > 0 else None
    return value, rows, unclear, len(comps), minor


def _nutrition_value(expected: dict, est: Dict[str, float]):
    rows, num, den = [], 0.0, 0.0
    for n in NUTRIENTS:
        exp = _num(expected["nutrition"].get(n))
        if exp <= 0:
            continue
        ratio = est[n] / exp
        v = min(1.0, ratio / FULL_CREDIT_RATIO)
        rows.append({"nutrient": n, "unit": UNITS[n], "planned": round(exp, 1),
                     "estimated": round(est[n], 1), "pct_of_planned": round(100.0 * ratio)})
        num += NUTRIENT_WEIGHTS[n] * v
        den += NUTRIENT_WEIGHTS[n]
    return (num / den if den > 0 else None), rows


def _confidence(observed: dict, n_checkable: int, n_unclear: int) -> str:
    quality = observed.get("image_quality")
    level = 2                                           # 2 high, 1 medium, 0 low
    if quality == "poor":
        level = 0
    elif quality == "fair":
        level = min(level, 1)
    if observed.get("photo_type") == "bulk_container":
        level = min(level, 1)
    if n_checkable == 0 or n_unclear == n_checkable:
        level = 0
    elif n_unclear / n_checkable > 0.4:
        level = min(level, 1)
    return ("low", "medium", "high")[level]


def status_for(total: Optional[float]) -> str:
    if total is None:
        return "Unverifiable"
    return "Good" if total >= GOOD else "Moderate" if total >= MODERATE else "Flagged"


def score_meal(expected: Optional[dict], observed: dict, served_status: Optional[str] = None,
               received_status: Optional[str] = None) -> dict:
    """Compare the plan with the photo. Never raises on odd AI output; reports what it could not judge."""
    est = observed_nutrition(observed)
    flags: List[dict] = []

    def flag(sev: str, msg: str):
        flags.append({"severity": sev, "message": msg})

    base = {"nutrition_estimate": est, "disclaimer": DISCLAIMER}
    ptype = observed.get("photo_type")
    if ptype in ("not_food", "unclear") or not (observed.get("items") or []):
        flag("high", "The photo does not clearly show a meal. Retake it with the food in view and good light.")
        return {**base, "total": None, "status": "Unverifiable", "confidence": "low",
                "breakdown": {}, "components": [], "nutrition_comparison": [], "flags": flags}

    if not expected or not expected.get("components"):
        why = ("No planned meal with a recipe was found for this school on this date, so the photo cannot be checked against the plan."
               if not expected else "The planned meal has no recipe ingredients, so it cannot be checked.")
        flag("medium", why)
        return {**base, "total": None, "status": "No plan to compare", "confidence": "low",
                "breakdown": {}, "components": [], "nutrition_comparison": [], "flags": flags}

    mm, comp_rows, n_unclear, n_check, minor = _menu_match(expected, observed)
    nv, nut_rows = _nutrition_value(expected, est)
    portion = observed.get("portion")
    pv = None if ptype == "bulk_container" else PORTION_VALUE.get(portion)

    unexpected = observed.get("unexpected_items") or []
    subs = [u for u in unexpected if u.get("kind") == "substitute"]
    extras = [u for u in unexpected if u.get("kind") != "substitute"]
    av = max(0.0, 100.0 - SUBSTITUTE_PENALTY * len(subs) - EXTRA_PENALTY * len(extras)) / 100.0

    parts = {"menu_match": mm, "nutrition": nv, "portion": pv, "adherence": av}
    used = {k: v for k, v in parts.items() if v is not None}
    wsum = sum(WEIGHTS[k] for k in used)
    total = round(100.0 * sum(WEIGHTS[k] * v for k, v in used.items()) / wsum, 1) if wsum else None
    breakdown = {k: {"weight": WEIGHTS[k], "score": None if v is None else round(100.0 * v, 1)}
                 for k, v in parts.items()}

    confidence = _confidence(observed, n_check, n_unclear)

    # A plate that is missing a main item must not pass as "Good", however well the rest matches.
    main_missing = [r["component"] for r in comp_rows
                    if r["status"] == "missing" and r["importance"] >= MAIN_COMPONENT]
    capped = bool(main_missing and total is not None and total > CAP_WHEN_MAIN_MISSING)
    if capped:
        total = CAP_WHEN_MAIN_MISSING

    # ---- flags (what a reviewer should look at) ----
    missing = [r["component"] for r in comp_rows if r["status"] == "missing"]
    partial = [r["component"] for r in comp_rows if r["status"] == "partial"]
    if missing:
        flag("high", "Planned but not visible: " + ", ".join(missing) + ".")
    if partial:
        flag("medium", "Only partly visible: " + ", ".join(partial) + ".")
    for r in nut_rows:
        if r["nutrient"] in ("calories", "protein") and r["pct_of_planned"] < 70:
            flag("high" if r["pct_of_planned"] < 50 else "medium",
                 f"Estimated {r['nutrient']} is {r['pct_of_planned']}% of the plan "
                 f"({r['estimated']:g} vs {r['planned']:g} {r['unit']}).")
    if portion in ("small", "very_small") and pv is not None:
        flag("medium", "The serving looks small for a child's meal.")
    for u in subs:
        flag("medium", f"Not in the plan (substitute): {u.get('name')}.")
    for u in extras:
        flag("low", f"Extra item not in the plan: {u.get('name')}.")
    if served_status == "YES" and mm is not None and mm < 0.4:
        flag("high", "Marked as served, but the photo does not match the planned menu.")
    if received_status == "NO" and ptype != "not_food":
        flag("low", "Marked as not received, yet a meal photo was uploaded.")
    if confidence == "low":
        flag("medium", "Low-confidence reading (unclear or partial photo); consider retaking it.")

    if capped:
        flag("high", "Score capped below 'Good' because a main item is missing: " + ", ".join(main_missing) + ".")
    return {**base, "total": total, "status": status_for(total), "confidence": confidence,
            "score_capped": capped, "breakdown": breakdown, "components": comp_rows, "minor_ingredients_not_judged": minor,
            "nutrition_comparison": nut_rows, "flags": flags}
