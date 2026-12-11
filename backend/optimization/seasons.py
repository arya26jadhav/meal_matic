"""
Season handling for the meal optimizer (pure Python, no database access).

Indian school-year buckets, decided PER SERVICE DAY (a 14-day plan that crosses
1 Oct moves from monsoon to winter menus half-way through):

    summer   Mar, Apr, May
    monsoon  Jun, Jul, Aug, Sep
    winter   Oct, Nov, Dec, Jan, Feb

A recipe tagged "all" / "any" / empty is usable in every season.  A recipe may
also carry several seasons, e.g. "summer,monsoon" or "winter/monsoon".
"""
from __future__ import annotations

import re
from datetime import date
from typing import Dict, Iterable, Set

SEASONS = ("summer", "monsoon", "winter")
ALL_SEASON_WORDS = {"", "all", "any", "all seasons", "all season", "all year", "year round", "none"}

_MONTH_SEASON = {3: "summer", 4: "summer", 5: "summer",
                 6: "monsoon", 7: "monsoon", 8: "monsoon", 9: "monsoon",
                 10: "winter", 11: "winter", 12: "winter", 1: "winter", 2: "winter"}


def season_of(d: date) -> str:
    return _MONTH_SEASON[d.month]


def seasons_by_day(days: Iterable[date]) -> Dict[date, str]:
    return {d: season_of(d) for d in days}


def recipe_seasons(tag) -> Set[str]:
    """'Summer, monsoon' -> {'summer','monsoon'};  'all'/None -> set() meaning 'every season'."""
    text = re.sub(r"[^a-z]+", " ", str(tag or "").lower()).strip()
    if text in ALL_SEASON_WORDS:
        return set()
    found = {s for s in SEASONS if s in text.split()}
    if "rainy" in text.split() or "rain" in text.split():
        found.add("monsoon")
    return found          # unknown words -> empty -> treated as all seasons (never silently drops a recipe)


def recipe_in_season(tag, day_season: str) -> bool:
    s = recipe_seasons(tag)
    return not s or (day_season or "").lower() in s
