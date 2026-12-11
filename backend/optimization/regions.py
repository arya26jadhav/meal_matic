"""
Region handling for the meal optimizer (pure Python, no database access).

A recipe can be tagged with a region (Meal.region, e.g. "Maharashtra"). A school's
region comes from, in order of priority:

  1. an explicit override in the optimize request
  2. School.region (set on the school profile)
  3. a region name found inside School.location ("Hadapsar, Pune, Maharashtra"),
     matched against the regions that appear in the organization's recipe book
  4. unknown  -> the region rule is NOT applied to that school, and we say so

One menu is cooked for all schools in a run, so a regional recipe is only eligible when
every school with a known region is in that region. Recipes with no region (or "all")
are usable everywhere.
"""
from __future__ import annotations

import re
from typing import Dict, Iterable, List, Optional, Set, Tuple

NEUTRAL = {"", "all", "any", "all regions", "all india", "pan india", "general", "common", "none"}


def norm(value: Optional[str]) -> str:
    """'  Tamil  Nadu ' -> 'tamil nadu' (case, punctuation and spacing don't matter)."""
    return re.sub(r"[^a-z0-9]+", " ", str(value or "").lower()).strip()


def is_neutral(region: Optional[str]) -> bool:
    return norm(region) in NEUTRAL


def match_region(text: Optional[str], known: Iterable[str]) -> Optional[str]:
    """Longest known region that appears as a whole word/phrase inside `text`."""
    hay = f" {norm(text)} "
    best: Optional[str] = None
    for region in known:
        key = norm(region)
        if key and key not in NEUTRAL and f" {key} " in hay:
            if best is None or len(key) > len(norm(best)):
                best = region
    return best


def resolve_school_regions(schools: List[dict], known_regions: Iterable[str],
                           override: Optional[str] = None) -> Tuple[Dict[int, Optional[str]], Dict[int, str]]:
    """
    schools: [{"school_id", "region", "location"}]
    returns ({school_id: region or None}, {school_id: how it was found})
    """
    known = [r for r in known_regions if not is_neutral(r)]
    out: Dict[int, Optional[str]] = {}
    how: Dict[int, str] = {}
    for s in schools:
        sid = s["school_id"]
        if override and not is_neutral(override):
            out[sid], how[sid] = override.strip(), "request"
        elif s.get("region") and not is_neutral(s["region"]):
            out[sid], how[sid] = str(s["region"]).strip(), "school profile"
        else:
            hit = match_region(s.get("location"), known)
            out[sid] = hit
            how[sid] = "matched from school location" if hit else "unknown"
    return out, how


def served_regions(per_school: Dict[int, Optional[str]]) -> Set[str]:
    return {norm(r) for r in per_school.values() if r and not is_neutral(r)}


def recipe_region_check(meal_region: Optional[str], served: Set[str]) -> Tuple[bool, str]:
    """(ok, reason-if-not). Region-neutral recipes and unknown school regions always pass."""
    if is_neutral(meal_region) or not served:
        return True, ""
    key = norm(meal_region)
    if served == {key}:
        return True, ""
    others = sorted(served - {key})
    if key not in served:
        return False, f"is a {meal_region} recipe; schools served are in {', '.join(sorted(served))}"
    return False, f"is a {meal_region} recipe but the plan also serves schools in {', '.join(others)}"
