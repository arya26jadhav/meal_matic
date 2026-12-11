"""
Unit conversion helpers for ingredients, recipes, stock, and supplier pricing.

The optimizer's internal base unit is **kg** (where 1 litre ~= 1 kg / 1000 ml for
liquid nutrition basis per 100 g/ml).

Count-based units (`pieces`, `dozen`) should read `Ingredient.piece_weight_g`
from the database. `PIECE_WEIGHT_SEED_G` is kept strictly as documented seed
reference data; whenever `piece_weight_g` is missing at runtime, conversion emits
an explicit warning instead of using a silent lookup.
"""
from __future__ import annotations

from typing import Optional, Tuple

FALLBACK_PIECE_GRAMS = 100.0

# Documented reference seed values (grams per piece) used only for seeding DB rows.
PIECE_WEIGHT_SEED_G = {
    "egg": 50.0,
    "banana": 100.0,
    "apple": 150.0,
    "orange": 130.0,
    "lemon": 50.0,
    "potato": 100.0,
    "tomato": 80.0,
    "onion": 80.0,
    "roti": 40.0,
    "chapati": 40.0,
    "bread": 30.0,
}


def suggested_seed_piece_weight_g(ingredient_name: Optional[str]) -> Optional[float]:
    """Return a documented seed piece weight in grams for initial DB seeding, or None."""
    low = str(ingredient_name or "").strip().lower()
    for word, g in PIECE_WEIGHT_SEED_G.items():
        if word in low:
            return g
    return None


def normalize_unit(unit: Optional[str]) -> str:
    u = str(unit or "kg").strip().lower()
    if u in ("kg", "kgs", "kilogram", "kilograms"):
        return "kg"
    if u in ("g", "gm", "gms", "gram", "grams"):
        return "g"
    if u in ("l", "lt", "ltr", "ltrs", "litre", "liter", "litres", "liters"):
        return "l"
    if u in ("ml", "millilitre", "milliliter", "millilitres", "milliliters"):
        return "ml"
    if u in ("piece", "pieces", "pc", "pcs", "nos", "no", "unit", "units", "each"):
        return "pieces"
    if u in ("dozen", "doz"):
        return "dozen"
    return u or "kg"


def _piece_kg_with_warning(
    ingredient_name: Optional[str],
    piece_weight_g: Optional[float],
    unit_label: str = "piece",
) -> Tuple[float, Optional[str]]:
    if piece_weight_g is not None and float(piece_weight_g) > 0:
        return float(piece_weight_g) / 1000.0, None
    warn = (
        f"Missing piece_weight_g for {ingredient_name or 'ingredient'}; using fallback estimate "
        f"({int(FALLBACK_PIECE_GRAMS)} g/{unit_label}). Set piece_weight_g on this ingredient."
    )
    return FALLBACK_PIECE_GRAMS / 1000.0, warn


def to_kg_factor(
    unit: Optional[str],
    ingredient_name: Optional[str] = None,
    piece_weight_g: Optional[float] = None,
) -> Tuple[float, Optional[str]]:
    """
    Return (multiplier_to_kg, optional_warning).
    Multiply a quantity in `unit` by `multiplier_to_kg` to get kg.
    Divide a price-per-`unit` by `multiplier_to_kg` to get price-per-kg.
    """
    norm = normalize_unit(unit)
    if norm in ("kg", "l"):
        return 1.0, None
    if norm in ("g", "ml"):
        return 0.001, None
    if norm == "pieces":
        return _piece_kg_with_warning(ingredient_name, piece_weight_g, unit_label="piece")
    if norm == "dozen":
        kg, warn = _piece_kg_with_warning(ingredient_name, piece_weight_g, unit_label="dozen")
        return 12.0 * kg, warn
    return 1.0, f"Unknown unit '{unit}' for {ingredient_name or 'ingredient'}; treated as kg."


def quantity_to_kg(
    quantity: float,
    unit: Optional[str],
    ingredient_name: Optional[str] = None,
    piece_weight_g: Optional[float] = None,
) -> Tuple[float, Optional[str]]:
    factor, warn = to_kg_factor(unit, ingredient_name, piece_weight_g=piece_weight_g)
    return float(quantity) * factor, warn


def price_to_per_kg(
    price_per_unit: float,
    unit: Optional[str],
    ingredient_name: Optional[str] = None,
    piece_weight_g: Optional[float] = None,
) -> Tuple[float, Optional[str]]:
    factor, warn = to_kg_factor(unit, ingredient_name, piece_weight_g=piece_weight_g)
    if factor <= 0:
        return float(price_per_unit), warn
    return float(price_per_unit) / factor, warn
