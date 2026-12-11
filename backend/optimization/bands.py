"""
Age-band and gender aware nutrition targets (pure Python, no database access).

WHY BANDS
  One blended target (the old behaviour) under-feeds the older children and over-feeds the
  younger ones.  Here every school's enrolment is split into bands and every band gets its
  own target; the optimizer then picks ONE dish per day (the kitchen cooks one menu) but
  serves each band its own portion (see solver.portion_multiplier).

HOW A BAND IS DECIDED
  class grade --> stage      bal_vatika (pre-primary) | primary (1-5) | upper_primary (6-8+)
                              -> calories & protein from the PM POSHAN norms (CSV, falls back to defaults)
  class grade --> typical age (grade) --> ICMR age bracket --> iron & calcium
  boys / girls               -> iron differs for girls from ~10 y (menstruation), so boys and
                                girls only end up in separate bands when their targets differ.

TARGET STATUS
  calories / protein  = BINDING   (official scheme norms; a miss makes the plan "not feasible")
  iron / calcium      = ADVISORY  (reported and optimised for, never makes a plan infeasible)
  Anything the caller passes in `targets` is treated as binding.

!! VERIFY the RDA numbers below against the ICMR-NIN table your department follows.  They are
!! the ICMR 2010 allowances; ICMR-NIN 2020 revised several of them.  Edit RDA_* and nothing
!! else needs to change.
"""
from __future__ import annotations

import csv
import re
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path
from typing import Dict, Iterable, List, Optional, Set, Tuple

STAGES = ("bal_vatika", "primary", "upper_primary")
STAGE_LABEL = {"bal_vatika": "Pre-primary (Bal Vatika)", "primary": "Primary (Classes 1-5)",
               "upper_primary": "Upper primary (Classes 6-8)"}

# PM POSHAN norms per child per school day (used if the CSV is missing). VERIFY against the notification in force.
DEFAULT_STAGE_TARGETS = {
    "bal_vatika":    {"calories": 450.0, "protein": 12.0},
    "primary":       {"calories": 450.0, "protein": 12.0},
    "upper_primary": {"calories": 700.0, "protein": 20.0},
}

# Whole-day RDA (ICMR 2010 -- VERIFY).  iron mg/day, calcium mg/day.
RDA_IRON = {"4-6": {"boys": 13.0, "girls": 13.0}, "7-9": {"boys": 16.0, "girls": 16.0},
            "10-12": {"boys": 21.0, "girls": 27.0}, "13-15": {"boys": 32.0, "girls": 27.0}}
RDA_CALCIUM = {"4-6": 600.0, "7-9": 600.0, "10-12": 800.0, "13-15": 800.0}
MICRO_MEAL_SHARE = 0.30        # a school meal is meant to supply roughly this share of the day's need
ADVISORY = frozenset({"iron", "calcium"})
MAX_PLAUSIBLE_GRADE = 12

CSV_PATH = Path(__file__).resolve().parent.parent / "csv" / "pm_poshan_nutrition_targets.csv"


# ----------------------------------------------------------------------------- grade / age helpers
_PRE_WORDS = ("nursery", "lkg", "ukg", "kg", "kindergarten", "pre", "bal", "anganwadi", "balvatika")


def parse_grade(class_grade, age_group=None) -> Optional[int]:
    """'Class 6' / '6th' / 'VI' / '6' -> 6;  'LKG', 'Nursery', 'Bal Vatika' -> 0;  unreadable -> from age_group."""
    text = str(class_grade or "").strip().lower()
    if text:
        if any(w in text for w in _PRE_WORDS):
            return 0
        m = re.search(r"\d+", text)
        if m:
            return int(m.group())
        roman = {"i": 1, "ii": 2, "iii": 3, "iv": 4, "v": 5, "vi": 6, "vii": 7, "viii": 8, "ix": 9, "x": 10}
        last = re.sub(r"[^a-z]", " ", text).split()
        if last and last[-1] in roman:
            return roman[last[-1]]
    m = re.search(r"\d+", str(age_group or ""))      # "6-10" -> first age 6 -> grade 1
    if m:
        return max(0, int(m.group()) - 5)
    return None


def stage_of(grade: int) -> str:
    return "bal_vatika" if grade <= 0 else ("primary" if grade <= 5 else "upper_primary")


def rda_bracket(grade: int) -> str:
    """Coarse on purpose (keeps the number of bands small): pre-primary 4-6 y, classes 1-5 ~7-9 y,
    classes 6-8 ~10-12 y.  Classes 9+ (outside PM POSHAN) use the 13-15 y bracket."""
    return "4-6" if grade <= 0 else "7-9" if grade <= 5 else "10-12" if grade <= 8 else "13-15"


# ----------------------------------------------------------------------------- targets
def load_stage_targets(path: Path = CSV_PATH, db=None) -> Dict[str, Dict[str, float]]:
    """calories/protein per stage from DB (meal_nutrition_target), then PM POSHAN csv, then defaults."""
    out = {k: dict(v) for k, v in DEFAULT_STAGE_TARGETS.items()}
    if db is not None:
        targets, _ = load_stage_targets_with_source(db, path)
        return targets
    try:
        with open(path, newline="", encoding="utf-8") as f:
            for row in csv.DictReader(f):
                stage = (row.get("school_stage") or "").strip().lower()
                stage = {"bal_vatika_primary": "bal_vatika"}.get(stage, stage)
                if stage in out:
                    for col, key in (("calories_kcal", "calories"), ("protein_g", "protein")):
                        try:
                            out[stage][key] = float(row[col])
                        except (KeyError, TypeError, ValueError):
                            pass
    except OSError:
        pass
    return out


def load_stage_targets_with_source(db=None, path: Path = CSV_PATH, strict: bool = False) -> Tuple[Dict[str, Dict[str, float]], dict]:
    """Load stage nutrition targets + micronutrient norms + provenance metadata (DB -> CSV -> defaults)."""
    out = {k: dict(v) for k, v in DEFAULT_STAGE_TARGETS.items()}
    meta = {
        "source": "default_norms",
        "source_label": "PM POSHAN default reference",
        "rows": [],
        "micro_norms": {},
        "micro_source": "default_icmr_rda",
    }

    if db is not None:
        from models import MealNutritionTarget, NutritionMicronutrientNorm
        db_rows = (
            db.query(MealNutritionTarget)
            .filter(MealNutritionTarget.status != "superseded")
            .all()
        )
        micro_rows = (
            db.query(NutritionMicronutrientNorm)
            .filter(NutritionMicronutrientNorm.status != "superseded")
            .all()
        )
        if micro_rows:
            for mr in micro_rows:
                meta["micro_norms"][f"{mr.age_bracket}:{mr.gender.lower()}"] = {
                    "iron": float(mr.iron_meal_mg),
                    "calcium": float(mr.calcium_meal_mg),
                    "iron_rda_mg": float(mr.iron_rda_mg),
                    "calcium_rda_mg": float(mr.calcium_rda_mg),
                    "meal_share": float(mr.meal_share),
                    "source_name": mr.source_name or mr.scheme_name,
                    "source_url": mr.source_url,
                }
            meta["micro_source"] = "database"

        if db_rows:
            db_stages: set[str] = set()
            for row in db_rows:
                stage = (row.school_stage or "").strip().lower()
                stage = {"bal_vatika_primary": "bal_vatika"}.get(stage, stage)
                db_stages.add(stage)
                if stage in out:
                    if row.calories_kcal is not None:
                        out[stage]["calories"] = float(row.calories_kcal)
                    if row.protein_g is not None:
                        out[stage]["protein"] = float(row.protein_g)
                    if getattr(row, "iron_mg", None) is not None:
                        out[stage]["iron"] = float(row.iron_mg)
                    if getattr(row, "calcium_mg", None) is not None:
                        out[stage]["calcium"] = float(row.calcium_mg)
                meta["rows"].append({
                    "stage": stage,
                    "stage_label": STAGE_LABEL.get(stage, stage),
                    "scheme_name": row.scheme_name,
                    "calories_kcal": float(row.calories_kcal),
                    "protein_g": float(row.protein_g),
                    "food_grains_g": float(row.food_grains_g or 0),
                    "pulses_g": float(row.pulses_g or 0),
                    "vegetables_g": float(row.vegetables_g or 0),
                    "oil_fat_g": float(row.oil_fat_g or 0),
                    "iron_mg": float(row.iron_mg) if getattr(row, "iron_mg", None) is not None else None,
                    "calcium_mg": float(row.calcium_mg) if getattr(row, "calcium_mg", None) is not None else None,
                    "source_name": getattr(row, "source_name", None) or row.scheme_name,
                    "source_url": row.source_url,
                    "status": row.status,
                })
            meta["db_stages"] = sorted(db_stages)
            meta["source"] = "database"
            meta["source_label"] = f"{db_rows[0].scheme_name} (database norms)"
            return out, meta
        if strict:
            raise ValueError("Government nutrition norms are missing in the database (meal_nutrition_target table is empty).")

    try:
        with open(path, newline="", encoding="utf-8") as f:
            csv_rows = list(csv.DictReader(f))
            for row in csv_rows:
                stage = (row.get("school_stage") or "").strip().lower()
                stage = {"bal_vatika_primary": "bal_vatika"}.get(stage, stage)
                if stage in out:
                    for col, key in (("calories_kcal", "calories"), ("protein_g", "protein")):
                        try:
                            out[stage][key] = float(row[col])
                        except (KeyError, TypeError, ValueError):
                            pass
                    meta["rows"].append({
                        "stage": stage,
                        "stage_label": STAGE_LABEL.get(stage, stage),
                        "scheme_name": row.get("scheme_name") or "PM POSHAN",
                        "calories_kcal": out[stage]["calories"],
                        "protein_g": out[stage]["protein"],
                        "source_url": row.get("source_url") or "",
                        "status": row.get("status") or "official_reference",
                    })
            if csv_rows:
                meta["source"] = "csv"
                meta["source_label"] = "PM POSHAN norms (CSV reference)"
    except OSError:
        pass
    return out, meta


def icmr_micronutrient_norms(micro_share: float = MICRO_MEAL_SHARE, db=None) -> List[dict]:
    """Per-meal iron/calcium targets from DB (nutrition_micronutrient_norm) or ICMR RDA."""
    if db is not None:
        try:
            from models import NutritionMicronutrientNorm
            db_rows = (
                db.query(NutritionMicronutrientNorm)
                .filter(NutritionMicronutrientNorm.status != "superseded")
                .all()
            )
            if db_rows:
                by_bracket: Dict[str, dict] = {}
                for r in db_rows:
                    b = by_bracket.setdefault(r.age_bracket, {
                        "age_bracket": r.age_bracket,
                        "iron_boys_mg": None,
                        "iron_girls_mg": None,
                        "calcium_mg": float(r.calcium_meal_mg),
                        "meal_share": float(r.meal_share),
                        "source_label": r.source_name or r.scheme_name,
                    })
                    if r.gender.lower() == "boys":
                        b["iron_boys_mg"] = float(r.iron_meal_mg)
                    elif r.gender.lower() == "girls":
                        b["iron_girls_mg"] = float(r.iron_meal_mg)
                return [by_bracket[k] for k in ("4-6", "7-9", "10-12", "13-15") if k in by_bracket]
        except Exception:
            pass
    rows = []
    for bracket in ("4-6", "7-9", "10-12", "13-15"):
        iron = RDA_IRON.get(bracket, {})
        ca = RDA_CALCIUM.get(bracket)
        rows.append({
            "age_bracket": bracket,
            "iron_boys_mg": round(iron.get("boys", 0.0) * micro_share, 2),
            "iron_girls_mg": round(iron.get("girls", 0.0) * micro_share, 2),
            "calcium_mg": round(ca * micro_share, 1) if ca else None,
            "meal_share": micro_share,
            "source_label": f"ICMR RDA ({int(micro_share * 100)}% meal share)",
        })
    return rows


def targets_for(stage: str, bracket: str, gender: str, stage_targets: Dict[str, Dict[str, float]],
                micro_share: float = MICRO_MEAL_SHARE, micro_norms: Optional[Dict[tuple, dict]] = None,
                strict_norms: bool = False, db_stages: Optional[Set[str]] = None) -> Dict[str, float]:
    if strict_norms and db_stages is not None and stage not in db_stages:
        raise ValueError(f"Missing government nutrition norm for stage '{stage}' in meal_nutrition_target.")
    t = dict(stage_targets.get(stage) or DEFAULT_STAGE_TARGETS["primary"])
    if micro_share and micro_share > 0:
        m = None
        if micro_norms:
            m = micro_norms.get(f"{bracket}:{gender}") or micro_norms.get((bracket, gender))
        if m is not None:
            scale = micro_share / (m["meal_share"] or MICRO_MEAL_SHARE)
            t["iron"] = round(m["iron"] * scale, 2)
            t["calcium"] = round(m["calcium"] * scale, 1)
        elif strict_norms and micro_norms is not None:
            if "iron" not in t or "calcium" not in t:
                raise ValueError(f"Missing micronutrient (iron/calcium) norm for age group '{bracket}' ({gender}).")
        else:
            iron = RDA_IRON.get(bracket, {}).get(gender)
            ca = RDA_CALCIUM.get(bracket)
            if iron:
                t["iron"] = round(iron * micro_share, 2)
            if ca:
                t["calcium"] = round(ca * micro_share, 1)
    return t


# ----------------------------------------------------------------------------- bands
@dataclass
class Band:
    key: str
    label: str
    targets: Dict[str, float]
    students: Dict[date, float] = field(default_factory=dict)      # headcount served per day
    advisory: Set[str] = field(default_factory=set)               # nutrients reported but never binding
    share: float = 0.0                                             # overall share of enrolment
    attend: float = 1.0                                            # this band's relative attendance (1.0 = school average)


def enrolment_shares(rows: Iterable[dict], stage_targets=None, micro_share: float = MICRO_MEAL_SHARE,
                     gender_aware: bool = True, age_aware: bool = True,
                     advisory_nutrients: Optional[Set[str]] = None,
                     micro_norms: Optional[Dict[tuple, dict]] = None,
                     strict_norms: bool = False,
                     db_stages: Optional[Set[str]] = None,
                     ) -> Tuple[List[Band], Dict[str, float]]:
    """
    rows: [{"grade": "6", "age_group": "11-14", "boys": 20, "girls": 18}, ...]  (one school)
    returns (bands with .share set to the fraction of this school's children, {band_key: share})
    """
    stage_targets = stage_targets or load_stage_targets()
    adv_set = ADVISORY if advisory_nutrients is None else set(advisory_nutrients)
    counts: Dict[Tuple[str, str, str], float] = defaultdict(float)
    present: Dict[Tuple[str, str, str], float] = defaultdict(float)
    known = [float(r["att"]) for r in rows if r.get("att")]
    fallback_att = sum(known) / len(known) if known else None       # classes with no history get the school mean
    for r in rows:
        g = parse_grade(r.get("grade"), r.get("age_group"))
        if g is None or g > MAX_PLAUSIBLE_GRADE:
            continue
        stage = stage_of(g) if age_aware else "primary"
        bracket = rda_bracket(g) if age_aware else "7-9"
        boys, girls = float(r.get("boys") or 0), float(r.get("girls") or 0)
        att = float(r["att"]) if r.get("att") else fallback_att
        if gender_aware:
            counts[(stage, bracket, "boys")] += boys
            counts[(stage, bracket, "girls")] += girls
            present[(stage, bracket, "boys")] += boys * (att or 1.0)
            present[(stage, bracket, "girls")] += girls * (att or 1.0)
        else:
            counts[(stage, bracket, "boys")] += boys + girls
            present[(stage, bracket, "boys")] += (boys + girls) * (att or 1.0)
    total = sum(counts.values())
    if total <= 0:
        return [], {}

    # merge boys/girls (and brackets) whose targets are identical -> fewer, clearer bands
    groups: Dict[Tuple, dict] = {}
    for (stage, bracket, gender), n in counts.items():
        if n <= 0:
            continue
        t = targets_for(
            stage, bracket, gender, stage_targets, micro_share,
            micro_norms=micro_norms, strict_norms=strict_norms, db_stages=db_stages,
        )
        sig = (stage, tuple(sorted(t.items())))
        g = groups.setdefault(sig, {"stage": stage, "targets": t, "n": 0.0, "p": 0.0, "genders": set(), "brackets": set()})
        g["n"] += n
        g["p"] += present[(stage, bracket, gender)]
        g["genders"].add(gender)
        g["brackets"].add(bracket)
    bands, shares = [], {}
    for g in groups.values():
        brackets = sorted(g["brackets"], key=lambda b: int(b.split("-")[0]))
        key = f"{g['stage']}:{brackets[0]}" + ("" if len(g["genders"]) > 1 else ":" + next(iter(g["genders"])))
        label = STAGE_LABEL[g["stage"]] + (", ages " + "/".join(brackets) if age_aware and len(brackets) < 5 else "")
        if gender_aware and len(g["genders"]) == 1 and any(
                o is not g and o["stage"] == g["stage"] for o in groups.values()):
            label += f" - {next(iter(g['genders']))}"
        elif gender_aware and len(g["genders"]) == 1:
            label += f" - {next(iter(g['genders']))} only"
        b = Band(key=key, label=label, targets=g["targets"], advisory={n for n in g["targets"] if n in adv_set},
                 share=g["n"] / total, attend=(g["p"] / g["n"]) if g["n"] else 1.0)
        bands.append(b)
        shares[key] = b.share
    bands.sort(key=lambda b: b.key)
    return bands, shares


def build_bands(school_rows: Dict[int, List[dict]], demand: Dict[int, Dict[date, float]],
                override_targets: Optional[Dict[str, float]] = None, stage_targets=None,
                micro_share: float = MICRO_MEAL_SHARE, gender_aware: bool = True, age_aware: bool = True,
                advisory_nutrients: Optional[Set[str]] = None,
                micro_norms: Optional[Dict[tuple, dict]] = None,
                strict_norms: bool = False,
                db_stages: Optional[Set[str]] = None,
                ) -> Tuple[List[Band], dict]:
    """
    Combine every school's enrolment mix with its predicted daily demand.
      school_rows : {school_id: enrolment rows}      (see enrolment_shares)
      demand      : {school_id: {date: meals to prepare}}
    Returns (bands with per-day headcounts, notes).  Schools with no usable class data are put in a
    'primary norms' fallback band and listed in notes['schools_without_class_data'].
    """
    stage_targets = stage_targets or load_stage_targets()
    merged: Dict[str, Band] = {}
    missing: List[int] = []
    for sid, per_day in demand.items():
        bands, shares = enrolment_shares(
            school_rows.get(sid, []), stage_targets, micro_share, gender_aware, age_aware,
            advisory_nutrients=advisory_nutrients, micro_norms=micro_norms,
            strict_norms=strict_norms, db_stages=db_stages,
        )
        if not bands:
            missing.append(sid)
            bands = [Band("primary:fallback", "Primary norms (no class data)",
                          targets_for("primary", "7-9", "boys", stage_targets, 0), advisory=set(), share=1.0)]
        # children who actually turn up: enrolment share x this school's own class-wise attendance
        denom = sum(b.share * b.attend for b in bands) or 1.0
        for b in bands:
            frac = b.share * b.attend / denom
            m = merged.setdefault(b.key, Band(b.key, b.label, dict(b.targets), {}, set(b.advisory)))
            for d, n in per_day.items():
                m.students[d] = m.students.get(d, 0.0) + n * frac
    out = sorted(merged.values(), key=lambda b: b.key)
    if override_targets:
        for b in out:
            for n, v in override_targets.items():
                if v and v > 0:
                    b.targets[n] = float(v)
                    b.advisory.discard(n)                 # an explicit request is binding
    total = sum(sum(b.students.values()) for b in out) or 1.0
    for b in out:
        b.share = sum(b.students.values()) / total
    return out, {"schools_without_class_data": missing}
