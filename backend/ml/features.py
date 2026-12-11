"""
Feature engineering shared by training and prediction.

The same functions build the features for a historical row (training) and for a
future day (prediction), so the model never sees different inputs at inference
than it saw during training.

Everything here is plain Python (dates, floats, lists) on purpose: the data is
small, and this stays independent of pandas version differences.
"""

from __future__ import annotations

import math
import re
from datetime import date, timedelta
from statistics import mean, pstdev
from typing import Dict, Iterable, List, Optional, Set, Tuple

NAN = float("nan")

WEEKDAYS = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]


# ---------------------------------------------------------------------------
# Class / grade names
# ---------------------------------------------------------------------------

_ROMAN = {
    "i": "1", "ii": "2", "iii": "3", "iv": "4", "v": "5", "vi": "6",
    "vii": "7", "viii": "8", "ix": "9", "x": "10", "xi": "11", "xii": "12",
}
_GRADE_WORDS = re.compile(r"\b(class|grade|std|standard)\b\.?", re.I)


def normalize_grade(value) -> str:
    """'Class 1', '1st', 'Std. I' and '1' all become '1'; 'LKG' -> 'lkg'."""
    s = str(value or "").strip().lower()
    s = _GRADE_WORDS.sub(" ", s)
    s = re.sub(r"(?<=\d)(st|nd|rd|th)\b", "", s)
    s = re.sub(r"[^a-z0-9]+", "", s)
    return _ROMAN.get(s, s)


def academic_year_start(d: date) -> int:
    """Indian academic year runs roughly June-May: 2026-06-15 -> 2026, 2027-02-01 -> 2026."""
    return d.year if d.month >= 6 else d.year - 1


def parse_year_start(academic_year: Optional[str]) -> Optional[int]:
    m = re.search(r"(\d{4})", str(academic_year or ""))
    return int(m.group(1)) if m else None


# ---------------------------------------------------------------------------
# Which days is the school open?
# ---------------------------------------------------------------------------

class SchoolCalendar:
    """
    Decides whether a school is open on a given day.

    Order of precedence:
      1. an explicit row in the school's calendar (WORKING / HOLIDAY)
      2. a day that already has attendance recorded was a working day
      3. Sundays are closed; Saturdays are closed unless the school has
         attendance on at least two different Saturdays
    """

    def __init__(self, explicit: Optional[Dict[date, str]] = None,
                 attended_dates: Optional[Iterable[date]] = None):
        self.explicit: Dict[date, str] = {d: str(t).upper() for d, t in (explicit or {}).items()}
        self.attended: Set[date] = set(attended_dates or [])
        saturdays = {d for d in self.attended if d.weekday() == 5}
        saturdays |= {d for d, t in self.explicit.items() if d.weekday() == 5 and t == "WORKING"}
        self.saturdays_working = len(saturdays) >= 2

    def is_working(self, d: date) -> Tuple[bool, Optional[str]]:
        kind = self.explicit.get(d)
        if kind == "HOLIDAY":
            return False, "Holiday"
        if kind == "WORKING" or d in self.attended:
            return True, None
        if d.weekday() == 6:
            return False, "Sunday"
        if d.weekday() == 5 and not self.saturdays_working:
            return False, "Saturday"
        return True, None


def calendar_features(d: date, cal: SchoolCalendar) -> Dict[str, float]:
    """Day-of-week, month and how close the day is to breaks."""
    run = 0
    x = d - timedelta(days=1)
    while run < 10 and not cal.is_working(x)[0]:
        run += 1
        x -= timedelta(days=1)

    gap = 11  # 11 == "no holiday in the next 10 days"
    for k in range(1, 11):
        if cal.explicit.get(d + timedelta(days=k)) == "HOLIDAY":
            gap = k
            break

    return {
        "dow": float(d.weekday()),
        "month": float(d.month),
        "prev_off_run_len": float(run),   # length of the closed stretch right before this day
        "next_holiday_gap": float(gap),   # days until the next listed holiday
    }


# ---------------------------------------------------------------------------
# Attendance features
# ---------------------------------------------------------------------------

ATT_FEATURES = [
    "dow", "month", "prev_off_run_len", "next_holiday_gap",
    "lag1", "lag2", "roll5", "roll20", "std5", "trend", "same_dow", "days_since_last",
]


def _last(values: List[float], n: int) -> List[float]:
    return values[-n:] if len(values) >= 1 else []


def att_features(prev: List[Tuple[date, float]], d: date, cal: SchoolCalendar) -> Dict[str, float]:
    """
    Features for the attendance *rate* (present / enrolled) of a school on day `d`,
    given that school's earlier observations `prev` = [(date, rate), ...] in date order.
    """
    rates = [r for _, r in prev]
    f = calendar_features(d, cal)

    f["lag1"] = rates[-1] if len(rates) >= 1 else NAN
    f["lag2"] = rates[-2] if len(rates) >= 2 else NAN
    f["roll5"] = mean(_last(rates, 5)) if len(rates) >= 2 else NAN
    f["roll20"] = mean(_last(rates, 20)) if len(rates) >= 3 else NAN
    f["std5"] = pstdev(_last(rates, 5)) if len(rates) >= 3 else NAN
    f["trend"] = (f["roll5"] - f["roll20"]) if not (math.isnan(f["roll5"]) or math.isnan(f["roll20"])) else NAN

    same = NAN
    for pd_, r in reversed(prev):
        if (d - pd_).days > 35:
            break
        if pd_.weekday() == d.weekday():
            same = r
            break
    f["same_dow"] = same
    f["days_since_last"] = float((d - prev[-1][0]).days) if prev else NAN
    return f


def baseline_rate(f: Dict[str, float], fallback: float) -> float:
    """The simple rule every learned model has to beat: the average of the last 5 days."""
    for key in ("roll5", "roll20", "lag1"):
        v = f.get(key, NAN)
        if v is not None and not math.isnan(v):
            return v
    return fallback


# ---------------------------------------------------------------------------
# Wastage features
# ---------------------------------------------------------------------------

WASTE_FEATURES = [
    "prep_ratio", "att_rate", "dow", "month", "prev_off_run_len",
    "lag1", "roll5", "roll20",
]
# Preparing more food per present student can only increase waste, never reduce it.
# The waste model is constrained to respect that (+1 = non-decreasing).
WASTE_MONOTONIC = [1 if name == "prep_ratio" else 0 for name in WASTE_FEATURES]


def waste_features(prev_waste: List[float], d: date, cal: SchoolCalendar,
                   prep_ratio: float, att_rate: float) -> Dict[str, float]:
    """
    Features for the waste rate ((prepared - served) / prepared) on day `d`.

    prep_ratio = meals prepared / students present   (1.10 == cooked 10 % extra)
    att_rate   = students present / students enrolled
    """
    f = calendar_features(d, cal)
    f["prep_ratio"] = prep_ratio if prep_ratio is not None else NAN
    f["att_rate"] = att_rate if att_rate is not None else NAN
    f["lag1"] = prev_waste[-1] if len(prev_waste) >= 1 else NAN
    f["roll5"] = mean(_last(prev_waste, 5)) if len(prev_waste) >= 2 else NAN
    f["roll20"] = mean(_last(prev_waste, 20)) if len(prev_waste) >= 3 else NAN
    return f


def baseline_waste(f: Dict[str, float], fallback: float) -> float:
    for key in ("roll5", "roll20", "lag1"):
        v = f.get(key, NAN)
        if v is not None and not math.isnan(v):
            return v
    return fallback
