"""Shared rules for government nutrition norm CSV files.

Used by import_norms.py (command line) and by the Documents & Guidelines upload page.
Nothing in this file touches the database.
"""
import csv
import io
from datetime import date

STAGES = {"bal_vatika": "bal_vatika", "bal_vatika_primary": "bal_vatika",
          "primary": "primary", "upper_primary": "upper_primary"}
BRACKETS = ("4-6", "7-9", "10-12", "13-15")
GENDERS = ("boys", "girls")
ACTIVE = "official_reference"


def num(r, key, required=True):
    raw = (r.get(key) or "").strip()
    if not raw:
        if required:
            raise ValueError(f"{key} is blank")
        return None
    return float(raw)


def day(r, key):
    raw = (r.get(key) or "").strip()
    return date.fromisoformat(raw) if raw else None


def text(r, key, required=False):
    raw = (r.get(key) or "").strip()
    if required and not raw:
        raise ValueError(f"{key} is blank")
    return raw or None


def stage_row(r):
    stage = (r.get("school_stage") or "").strip().lower()
    if stage not in STAGES:
        raise ValueError(f"school_stage must be one of: {', '.join(sorted(STAGES))}")
    return {
        "school_stage": STAGES[stage],
        "scheme_name": text(r, "scheme_name") or "PM POSHAN",
        "calories_kcal": num(r, "calories_kcal"),
        "protein_g": num(r, "protein_g"),
        "food_grains_g": num(r, "food_grains_g", False) or 0,
        "pulses_g": num(r, "pulses_g", False) or 0,
        "vegetables_g": num(r, "vegetables_g", False) or 0,
        "oil_fat_g": num(r, "oil_fat_g", False) or 0,
        "iron_mg": num(r, "iron_mg", False),
        "calcium_mg": num(r, "calcium_mg", False),
        "effective_from": day(r, "effective_from"),
        "effective_to": day(r, "effective_to"),
        "verified_at": day(r, "verified_at"),
        "source_name": text(r, "source_name"),
        "source_url": text(r, "source_url", required=True),
    }


def micro_row(r):
    bracket = (r.get("age_bracket") or "").strip()
    gender = (r.get("gender") or "").strip().lower()
    if bracket not in BRACKETS:
        raise ValueError(f"age_bracket must be one of: {', '.join(BRACKETS)}")
    if gender not in GENDERS:
        raise ValueError("gender must be boys or girls")
    share = num(r, "meal_share")
    if not 0 < share <= 1:
        raise ValueError("meal_share must be between 0 and 1, e.g. 0.3")
    return {
        "scheme_name": text(r, "scheme_name") or "ICMR-NIN RDA",
        "age_bracket": bracket,
        "gender": gender,
        "iron_rda_mg": num(r, "iron_rda_mg"),
        "calcium_rda_mg": num(r, "calcium_rda_mg"),
        "meal_share": share,
        "iron_meal_mg": num(r, "iron_meal_mg"),
        "calcium_meal_mg": num(r, "calcium_meal_mg"),
        "source_name": text(r, "source_name"),
        "source_url": text(r, "source_url", required=True),
    }


def parse_norm_csv(lines, builder, label):
    """Read rows from an open CSV (any iterable of text lines). Returns (rows, errors)."""
    rows, errors, seen = [], [], set()
    for n, r in enumerate(csv.DictReader(lines), start=2):
        try:
            row = builder(r)
        except (ValueError, KeyError) as e:
            errors.append(f"{label} line {n}: {e}")
            continue
        key = tuple(sorted((k, v) for k, v in row.items() if k in ("school_stage", "age_bracket", "gender", "scheme_name")))
        if key in seen:
            errors.append(f"{label} line {n}: this stage (or age group and gender) appears twice in the file")
            continue
        seen.add(key)
        rows.append(row)
    return rows, errors


def detect_kind(fieldnames):
    names = set(fieldnames or [])
    if "school_stage" in names:
        return "stage"
    if "age_bracket" in names:
        return "micro"
    return None


def parse_norm_bytes(contents, label):
    """Check an uploaded norm CSV. Returns (kind, rows, errors). Nothing is saved here."""
    try:
        body = contents.decode("utf-8-sig")
    except UnicodeDecodeError:
        return None, [], [f"{label}: not a UTF-8 text file. Save it as CSV UTF-8."]
    kind = detect_kind(csv.DictReader(io.StringIO(body)).fieldnames)
    if kind is None:
        return None, [], [f"{label}: needs a school_stage column (stage norms) or an age_bracket column (micronutrient norms)."]
    builder = stage_row if kind == "stage" else micro_row
    rows, errors = parse_norm_csv(io.StringIO(body), builder, label)
    if not rows and not errors:
        errors.append(f"{label}: no data rows found under the header.")
    return kind, rows, errors
