"""PM POSHAN food-group rules: which ingredient categories count toward which group.

Pure Python, no database access. Matching is case-insensitive, so 'PULSE' and 'pulse' both count.
Fruit, condiment and sweetener are not in any group and are left out of the totals.
"""
from typing import Dict

# ingredient.category (lower-cased) -> planner group key
CATEGORY_TO_GROUP = {
    "grain": "food_grains",
    "pulse": "pulses",
    "vegetable": "vegetables",
    "oil": "oil_fat",
}

# meal_nutrition_target column -> planner group key
STAGE_COLUMN_TO_GROUP = {
    "food_grains_g": "food_grains",
    "pulses_g": "pulses",
    "vegetables_g": "vegetables",
    "oil_fat_g": "oil_fat",
}

GROUP_LABEL = {
    "food_grains": "food grains",
    "pulses": "pulses",
    "vegetables": "vegetables",
    "oil_fat": "oil and fat",
}


def group_of(category) -> "str | None":
    return CATEGORY_TO_GROUP.get(str(category or "").strip().lower())


def ingredient_groups(categories: Dict[int, object]) -> Dict[int, str]:
    """{ingredient_id: category} -> {ingredient_id: group} for ingredients that belong to a group."""
    out = {}
    for iid, cat in categories.items():
        g = group_of(cat)
        if g:
            out[iid] = g
    return out


def group_targets_by_stage(norm_rows) -> Dict[str, Dict[str, float]]:
    """norm_meta['rows'] from bands.load_stage_targets_with_source -> {stage: {group: grams per child per day}}.
    Only groups with a value above zero are kept. CSV-only rows carry no group columns, so they give nothing."""
    out: Dict[str, Dict[str, float]] = {}
    for r in norm_rows or []:
        stage = r.get("stage")
        if not stage:
            continue
        grams = {}
        for col, grp in STAGE_COLUMN_TO_GROUP.items():
            v = float(r.get(col) or 0.0)
            if v > 0:
                grams[grp] = v
        if grams:
            out[stage] = grams
    return out
