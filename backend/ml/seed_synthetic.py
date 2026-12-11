"""
Large, realistic SYNTHETIC dataset for the whole backend (not just one school).

What it fills
-------------
ML inputs   : school, enrollment (2 academic years), calendar (holidays / working Saturdays),
              implementation, attendance (per class per day), wastage (per day), meal_plan(+items)
Portals     : organization + school assignments, suppliers, kitchens (+capacity), ingredients (+nutrition),
              meals (+recipes), ingredient prices / availability, inventory (+ledger), procurement orders,
              school budgets (+transactions), supply deliveries, feedback, school performance scores.

Why it is better than ml/seed_demo_data.py
------------------------------------------
* many schools with different sizes, habits (cook to the plan vs. cook to yesterday) and uptake
* attendance drivers the model can learn: weekday, season (monsoon / harvest / exams / festivals),
  heavy rain, local events and outbreaks shared by nearby schools, "first day after a break",
  "day before a holiday", and a menu effect (liked / disliked dishes)
* wastage follows from how the cook plans, so waste really depends on prep_ratio and attendance

Usage (run from the backend folder)
-----------------------------------
    python -m ml.seed_synthetic --dry-run                         # simulate only, print statistics
    python -m ml.seed_synthetic --dry-run --export-csv out_csv    # ...and save the ML tables as CSV
    python -m ml.seed_synthetic --schools 40 --orgs 3             # write a new synthetic world to the DB
    python -m ml.seed_synthetic --school-ids 27 31                # add history to EXISTING schools
    python -m ml.seed_synthetic --purge                           # remove everything this script created
    python -m ml.train                                            # then (re)train and see the scores

Tagging (so that --purge is safe)
---------------------------------
schools: udise_code starts with 'SYN'          organizations: registration_number starts with 'SYN-'
suppliers: e-mail ends with @synthetic.example  attendance.verification_status / wastage.reason = 'SYNTH_V1'
Shared master data (ingredients, meals) is re-used by name if it already exists and is NOT deleted by --purge.

Schema safety
-------------
The Writer skips columns your database does not have, and fills any NOT NULL column (without a default)
that this script does not set, printing a one-time "note:" line for each so you can see what was filled.

Honest limits
-------------
Models trained on this data learn this generator, not your real schools. Use it to exercise the
pipeline, the dashboards and the optimizer; switch to real records as they arrive (see
ml/import_real_data.py). Holiday dates and nutrition values below are approximate - VERIFY them.
Needs SQLAlchemy >= 2.0.10.
"""

from __future__ import annotations

import argparse
import csv
import math
import os
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from typing import Dict, List, Optional, Tuple

import numpy as np

MARK = "SYNTH_V1"
MAIL = "synthetic.example"

# =============================================================================
# 1. Reference data (edit freely)
# =============================================================================

# (block, lat, lon, rural, cluster) - cluster = schools that share weather / local events
BLOCKS = [
    ("Pune City (PMC)", 18.520, 73.856, False, 0), ("Haveli", 18.500, 73.950, False, 0),
    ("Mulshi", 18.520, 73.500, True, 1), ("Maval", 18.750, 73.550, True, 1),
    ("Velhe", 18.280, 73.620, True, 1), ("Bhor", 18.150, 73.850, True, 2),
    ("Purandar", 18.300, 74.000, True, 2), ("Khed", 18.850, 73.850, True, 3),
    ("Ambegaon", 19.050, 73.750, True, 3), ("Junnar", 19.210, 73.880, True, 3),
    ("Shirur", 18.830, 74.380, True, 4), ("Daund", 18.470, 74.580, True, 4),
    ("Baramati", 18.150, 74.580, True, 5), ("Indapur", 18.120, 75.020, True, 5),
]
VILLAGES = ["Wagholi", "Lohegaon", "Uruli Kanchan", "Pirangut", "Paud", "Talegaon", "Vadgaon", "Narayangaon",
            "Otur", "Rajgurunagar", "Chakan", "Alandi", "Shikrapur", "Ranjangaon", "Supa", "Morgaon", "Yawat",
            "Kedgaon", "Patas", "Bhigwan", "Nira", "Saswad", "Jejuri", "Nasrapur", "Kamshet", "Dehu", "Kurkumbh",
            "Loni Kalbhor", "Manchar", "Ghodegaon", "Tamhini", "Sangvi", "Hinjewadi", "Katraj", "Wanowrie",
            "Yerawada", "Kothrud", "Hadapsar", "Dhankawadi", "Bibwewadi"]
FIRST = ["Sunita", "Rajesh", "Meena", "Anil", "Savita", "Prakash", "Vaishali", "Sanjay", "Anita", "Ganesh",
         "Rekha", "Dattatray", "Shobha", "Vijay", "Kavita", "Mahesh"]
LAST = ["Patil", "Jadhav", "Shinde", "Pawar", "More", "Kale", "Gaikwad", "Bhosale", "Deshmukh", "Kulkarni",
        "Chavan", "Sawant", "Joshi", "Wagh", "Thorat", "Kamble"]
ORG_NAMES = [("Sahyadri Annapurna Trust", "Trust"), ("Mulshi Mid-Day Meal Society", "NGO"),
             ("Bhima Community Kitchens", "Self-help group federation"), ("Indrayani Meals Foundation", "NGO")]
SUPPLIERS = [  # name, group (A = grains/pulses/oil, B = fresh), delivery days, reliability, price factor
    ("Shivneri Grain Traders", "A", 2, 91, 1.00), ("Sahyadri Agro Supplies", "A", 3, 84, 0.97),
    ("Bhima Edible Oils & Pulses", "A", 2, 88, 1.03), ("Krishna Pulses Mart", "A", 4, 79, 0.95),
    ("Mulshi Fresh Produce", "B", 1, 90, 1.00), ("Pune APMC Wholesale Co.", "B", 1, 86, 0.96),
    ("Indrayani Eggs & Fruits", "B", 1, 93, 1.04),
]

# Approximate dates - VERIFY against the notified Maharashtra school holiday list for the year.
FIXED_HOLIDAYS = {(1, 26): "Republic Day", (2, 19): "Shivaji Jayanti", (4, 14): "Ambedkar Jayanti",
                  (5, 1): "Maharashtra Day", (8, 15): "Independence Day", (10, 2): "Gandhi Jayanti",
                  (12, 25): "Christmas"}
MOVABLE_HOLIDAYS = {
    date(2025, 3, 14): "Holi", date(2025, 3, 30): "Gudi Padwa", date(2025, 3, 31): "Eid-ul-Fitr",
    date(2025, 4, 6): "Ram Navami", date(2025, 4, 10): "Mahavir Jayanti", date(2025, 4, 18): "Good Friday",
    date(2025, 5, 12): "Buddha Purnima", date(2025, 6, 7): "Bakri Eid", date(2025, 7, 6): "Muharram",
    date(2025, 8, 27): "Ganesh Chaturthi", date(2025, 9, 5): "Eid-e-Milad", date(2025, 11, 5): "Guru Nanak Jayanti",
    date(2026, 3, 3): "Holi", date(2026, 3, 19): "Gudi Padwa", date(2026, 3, 21): "Eid-ul-Fitr",
    date(2026, 3, 26): "Ram Navami", date(2026, 3, 31): "Mahavir Jayanti", date(2026, 4, 3): "Good Friday",
    date(2026, 5, 27): "Bakri Eid", date(2026, 6, 26): "Muharram", date(2026, 9, 14): "Ganesh Chaturthi",
    date(2026, 10, 20): "Dussehra", date(2026, 11, 24): "Guru Nanak Jayanti",
}
DIWALI = {2025: date(2025, 10, 21), 2026: date(2026, 11, 8)}   # break = Lakshmi Pujan -2 .. +7 days
GANESH_FESTIVAL = [date(2025, 8, 27), date(2026, 9, 14)]       # 10-day attendance dip

# name, category, price Rs/kg, monthly volatility, perishable?, kcal, protein g, fat g, carb g, iron mg, calcium mg
# nutrition is per 100 g and APPROXIMATE (rounded IFCT / USDA style values) - verify before real use
ING = [
    ("Rice", "Grain", 38, .010, 0, 345, 6.8, .5, 78, .7, 10), ("Wheat flour", "Grain", 36, .010, 0, 340, 12, 1.7, 71, 4.9, 48),
    ("Semolina", "Grain", 45, .010, 0, 348, 10.4, .8, 73, 1.6, 20), ("Poha", "Grain", 55, .012, 0, 346, 6.6, 1.2, 77, 15, 20),
    ("Toor dal", "Pulse", 150, .030, 0, 335, 22, 1.7, 57, 2.7, 73), ("Moong dal", "Pulse", 120, .025, 0, 334, 24, 1.2, 57, 3.7, 75),
    ("Chana dal", "Pulse", 90, .025, 0, 360, 21, 5.3, 59, 5.3, 56), ("Masoor dal", "Pulse", 85, .025, 0, 343, 25, .7, 59, 7.6, 69),
    ("Soya chunks", "Pulse", 130, .015, 0, 345, 52, .5, 33, 20, 350), ("Groundnut oil", "Oil", 175, .020, 0, 900, 0, 100, 0, 0, 0),
    ("Peanuts", "Nuts", 130, .020, 0, 570, 25, 40, 16, 2, 90), ("Jaggery", "Sweetener", 60, .015, 0, 383, .4, .1, 95, 2.6, 80),
    ("Spice mix", "Spice", 400, .015, 0, 300, 10, 8, 50, 10, 300),
    ("Potato", "Vegetable", 25, .060, 1, 70, 1.6, .1, 16, .6, 10), ("Onion", "Vegetable", 30, .090, 1, 50, 1.2, .1, 11, .6, 20),
    ("Tomato", "Vegetable", 40, .150, 1, 21, .9, .2, 3.6, .6, 10), ("Spinach", "Vegetable", 35, .070, 1, 26, 2, .7, 2.9, 1.1, 73),
    ("Fenugreek leaves", "Vegetable", 40, .070, 1, 49, 4.4, .9, 6, 1.9, 395), ("Brinjal", "Vegetable", 40, .080, 1, 24, 1.4, .3, 4, .4, 18),
    ("Cabbage", "Vegetable", 28, .080, 1, 27, 1.8, .1, 4.6, .8, 39), ("Cauliflower", "Vegetable", 45, .090, 1, 30, 2.6, .4, 4, 1.2, 33),
    ("Bottle gourd", "Vegetable", 32, .060, 1, 12, .2, .1, 2.5, .5, 20), ("Carrot", "Vegetable", 40, .070, 1, 48, .9, .2, 10.6, 1, 80),
    ("Green peas", "Vegetable", 90, .090, 1, 93, 7.2, .1, 15.9, 1.5, 20), ("Egg", "Protein", 130, .040, 1, 143, 12.6, 9.5, .7, 1.7, 56),
    ("Banana", "Fruit", 50, .050, 1, 116, 1.2, .3, 27, .4, 10),
]
SEASON_ONLY = {"Green peas": {11, 12, 1, 2}, "Cauliflower": {10, 11, 12, 1, 2, 3}, "Spinach": {10, 11, 12, 1, 2, 3},
               "Fenugreek leaves": {10, 11, 12, 1, 2, 3}}
FRESH_GROUP = {"Vegetable", "Protein", "Fruit"}

# name, region ("All" = usable everywhere), taste 1-5, uptake delta, attendance bump, kg per student
MEALS = [
    ("Vegetable Khichdi", "All", 3.7, 0.00, 0.000, {"Rice": .11, "Moong dal": .035, "Potato": .02, "Carrot": .02, "Green peas": .02, "Groundnut oil": .007, "Spice mix": .003}),
    ("Masale Bhat with Usal", "Maharashtra", 4.1, 0.01, 0.004, {"Rice": .12, "Chana dal": .04, "Onion": .02, "Tomato": .015, "Groundnut oil": .008, "Spice mix": .004}),
    ("Dal Rice", "All", 3.8, 0.00, 0.000, {"Rice": .12, "Toor dal": .035, "Onion": .01, "Tomato": .015, "Groundnut oil": .006, "Spice mix": .003}),
    ("Egg Pulao", "All", 4.5, 0.03, 0.010, {"Rice": .11, "Egg": .05, "Onion": .02, "Green peas": .02, "Groundnut oil": .008, "Spice mix": .004}),
    ("Soya Pulao", "All", 3.1, -0.04, -0.004, {"Rice": .11, "Soya chunks": .02, "Carrot": .02, "Cauliflower": .03, "Groundnut oil": .007, "Spice mix": .003}),
    ("Poha Usal", "Maharashtra", 4.0, 0.01, 0.003, {"Poha": .08, "Chana dal": .03, "Onion": .02, "Peanuts": .01, "Potato": .02, "Groundnut oil": .007, "Spice mix": .003}),
    ("Sooji Upma with Banana", "All", 3.9, 0.01, 0.002, {"Semolina": .09, "Banana": .08, "Onion": .01, "Peanuts": .01, "Groundnut oil": .007}),
    ("Methi Dal Rice", "All", 2.8, -0.06, -0.008, {"Rice": .12, "Toor dal": .035, "Fenugreek leaves": .04, "Onion": .01, "Groundnut oil": .006}),
    ("Chapati with Potato Bhaji", "All", 4.0, 0.01, 0.003, {"Wheat flour": .12, "Potato": .07, "Onion": .02, "Groundnut oil": .01, "Spice mix": .003}),
    ("Gul Bhat (Sweet Rice)", "Maharashtra", 4.6, 0.04, 0.012, {"Rice": .11, "Jaggery": .03, "Peanuts": .01, "Groundnut oil": .006}),
    ("Peas Pulao", "All", 4.0, 0.01, 0.002, {"Rice": .11, "Green peas": .04, "Carrot": .02, "Groundnut oil": .007, "Spice mix": .003}),
    ("Bottle Gourd Dal Rice", "All", 2.6, -0.08, -0.010, {"Rice": .12, "Masoor dal": .035, "Bottle gourd": .06, "Groundnut oil": .006}),
    ("Chapati with Cabbage Bhaji", "All", 3.2, -0.03, -0.004, {"Wheat flour": .12, "Cabbage": .06, "Potato": .02, "Groundnut oil": .01, "Spice mix": .003}),
    ("Palak Khichdi", "All", 3.0, -0.05, -0.006, {"Rice": .11, "Moong dal": .035, "Spinach": .05, "Groundnut oil": .007, "Spice mix": .003}),
    ("Vangi Bhat", "Maharashtra", 4.0, 0.01, 0.003, {"Rice": .12, "Brinjal": .06, "Peanuts": .01, "Groundnut oil": .008, "Spice mix": .004}),
]
DOW_EFFECT = np.array([-0.030, -0.002, 0.004, 0.000, -0.020, -0.045, 0.0])   # Mon..Sun
GRADE_ADJ = {"1": -0.010, "2": 0.005, "3": 0.010, "4": 0.010, "5": 0.005, "6": 0.000, "7": -0.010, "8": -0.025}


def academic_year_start(d: date) -> int:
    return d.year if d.month >= 6 else d.year - 1


def monday(d: date) -> date:
    return d - timedelta(days=d.weekday())


def month_end(d: date) -> date:
    nxt = date(d.year + (d.month == 12), d.month % 12 + 1, 1)
    return nxt - timedelta(days=1)


# =============================================================================
# 2. The world (shared between schools) - holidays, weather, local events, menus, prices
# =============================================================================

def build_holidays(start: date, end: date) -> Dict[date, str]:
    h: Dict[date, str] = {}
    d = start
    while d <= end:
        if (d.month, d.day) in FIXED_HOLIDAYS:
            h[d] = FIXED_HOLIDAYS[(d.month, d.day)]
        if d in MOVABLE_HOLIDAYS:
            h[d] = MOVABLE_HOLIDAYS[d]
        if (d.month == 5 and d.day >= 2) or (d.month == 6 and d.day <= 14):
            h[d] = "Summer vacation"
        d += timedelta(days=1)
    for dd in DIWALI.values():
        for k in range(-2, 8):
            if start <= dd + timedelta(days=k) <= end:
                h[dd + timedelta(days=k)] = "Diwali vacation"
    return h


@dataclass
class World:
    start: date
    end: date                      # last simulated day
    cal_end: date                  # calendar rows go this far (future holidays)
    n: int
    holidays: Dict[date, str]
    rain: np.ndarray               # [cluster, day] heavy rain
    shock: np.ndarray              # [cluster, day] local events / fairs / bandh (negative)
    outbreak: np.ndarray           # [cluster, day] illness waves (negative)
    closed: np.ndarray             # [cluster, day] unplanned closure (red alert, bandh)
    menus: List[List[List[int]]]   # [org][week-variant][weekday] -> meal index
    price: np.ndarray              # [ingredient, week] Rs/kg (base, before org/supplier factors)

    def idx(self, d: date) -> int:
        return (d - self.start).days


def build_world(start: date, end: date, n_clusters: int, n_orgs: int, rng: np.random.Generator) -> World:
    cal_end = end + timedelta(days=90)
    n = (cal_end - start).days + 1
    days = [start + timedelta(days=i) for i in range(n)]
    months = np.array([d.month for d in days])
    p_heavy = np.select([np.isin(months, [7]), np.isin(months, [8]), np.isin(months, [6, 9]), months == 10],
                        [0.30, 0.25, 0.14, 0.05], default=0.012)
    state = rng.random(n) < p_heavy
    rain = np.zeros((n_clusters, n), bool)
    shock = np.zeros((n_clusters, n))
    outbreak = np.zeros((n_clusters, n))
    closed = np.zeros((n_clusters, n), bool)
    winter_like = np.isin(months, [8, 9, 10, 12, 1, 2])
    for c in range(n_clusters):
        rain[c] = (state & (rng.random(n) < 0.75)) | (rng.random(n) < p_heavy / 3)
        s = 0.0
        for i in range(n):
            s = 0.3 * s + rng.normal(0, 0.008)
            shock[c, i] = s - (rng.uniform(0.08, 0.20) if rng.random() < 0.008 else 0.0)
        for _ in range(int(round(n / 365 * 3))):
            for _try in range(30):
                i = int(rng.integers(0, n))
                if winter_like[i]:
                    break
            L = int(rng.integers(7, 19))
            outbreak[c, i:i + L] -= rng.uniform(0.03, 0.07)
        closed[c] = (rng.random(n) < 0.003) | (rain[c] & np.isin(months, [7, 8]) & (rng.random(n) < 0.08))

    menus = []
    for _ in range(n_orgs):
        menus.append([[int(x) for x in rng.choice(len(MEALS), 6, replace=False)] for _ in range(3)])

    n_weeks = n // 7 + 2
    price = np.zeros((len(ING), n_weeks))
    for k, ing in enumerate(ING):
        base, vol = ing[2], ing[3]
        peak = int(rng.integers(1, 13))
        walk, w = np.zeros(n_weeks), 0.0
        for wk in range(n_weeks):
            w = 0.92 * w + rng.normal(0, vol)
            walk[wk] = w
        for wk in range(n_weeks):
            m = (start + timedelta(weeks=wk)).month
            seasonal = 1 + (0.10 if ing[4] else 0.03) * math.cos(2 * math.pi * (m - peak) / 12)
            price[k, wk] = base * (1 + 0.06 * wk / 52) * seasonal * math.exp(walk[wk])
    return World(start, end, cal_end, n, build_holidays(start, cal_end), rain, shock, outbreak, closed, menus, price)


def price_of(world: World, k: int, d: date, factor: float = 1.0) -> float:
    wk = min(max((d - world.start).days // 7, 0), world.price.shape[1] - 1)
    return float(world.price[k, wk]) * factor


# =============================================================================
# 3. One school
# =============================================================================

@dataclass
class Profile:
    key: int
    name: str
    block: str
    lat: float
    lon: float
    cluster: int
    rural: bool
    org_idx: int
    enroll: Dict[int, Dict[str, Tuple[int, int]]]    # academic-year start -> grade -> (boys, girls)
    base: float                                      # long-run attendance level
    sat_working: bool
    style: str                                       # "adaptive" (cooks to recent attendance) | "fixed" (to the plan)
    plan_rate: float
    buffer: float                                    # habitual over-preparation
    uptake: float                                    # share of present children who eat
    rain_sens: float
    kg_per_meal: float
    school_id: Optional[int] = None
    impl_id: Optional[int] = None
    assignment_id: Optional[int] = None
    month_eff: List[float] = field(default_factory=lambda: [0.0] * 13)

    def grades(self, ay: int) -> Dict[str, Tuple[int, int]]:
        ys = sorted(self.enroll)
        use = ay if ay in self.enroll else max([y for y in ys if y <= ay] or [ys[0]])
        return self.enroll[use]

    def enrolled(self, ay: int) -> int:
        return sum(b + g for b, g in self.grades(ay).values())


def make_enrollment(rng: np.random.Generator, rural: bool, years: List[int]) -> Dict[int, Dict[str, Tuple[int, int]]]:
    top = 5 if (rural and rng.random() < 0.35) else 8
    mean = rng.uniform(10, 26) if rural else rng.uniform(28, 62)
    out: Dict[int, Dict[str, Tuple[int, int]]] = {}
    prev: Dict[str, int] = {}
    for y in years:
        cur: Dict[str, int] = {}
        for g in range(1, top + 1):
            if not prev:
                cur[str(g)] = max(4, int(rng.normal(mean, mean * 0.15)))
            elif g == 1:
                cur["1"] = max(4, int(rng.normal(mean, mean * 0.15)))
            else:
                cur[str(g)] = max(3, int(prev.get(str(g - 1), mean) * rng.uniform(0.93, 1.0)))
        out[y] = {}
        for g, n in cur.items():
            boys = int(rng.binomial(n, 0.5))
            out[y][g] = (boys, n - boys)
        prev = cur
    return out


def make_profile(key: int, rng: np.random.Generator, years: List[int], org_idx: int, block, name: str) -> Profile:
    bname, lat, lon, rural, cluster = block
    return Profile(
        key=key, name=name, block=bname, lat=lat + rng.normal(0, 0.03), lon=lon + rng.normal(0, 0.03),
        cluster=cluster, rural=rural, org_idx=org_idx, enroll=make_enrollment(rng, rural, years),
        base=float(np.clip(rng.normal(0.85 if rural else 0.90, 0.035), 0.72, 0.96)),
        sat_working=bool(rng.random() < 0.5),
        style="adaptive" if rng.random() < 0.6 else "fixed",
        plan_rate=float(rng.uniform(0.76, 0.88)), buffer=float(np.clip(rng.normal(0.08, 0.045), 0.01, 0.2)),
        uptake=float(np.clip(rng.normal(0.95, 0.02), 0.86, 0.99)),
        rain_sens=float(rng.uniform(0.5, 1.0) if rural else rng.uniform(0.15, 0.5)),
        kg_per_meal=float(rng.uniform(0.17, 0.26)),
        month_eff=[0.0] + [float(rng.normal(0, 0.008)) for _ in range(12)],
    )


def season_effect(d: date, rural: bool) -> float:
    m, dd = d.month, d.day
    e = 0.0
    if rural and ((m == 10 and dd >= 20) or (m == 11 and dd <= 20) or (m == 3 and dd >= 15) or (m == 4 and dd <= 15)):
        e -= 0.035                                    # harvest labour
    if m == 4:
        e -= 0.015                                    # heat
    if m in (12, 1):
        e += 0.008
    if (m == 10 and 6 <= dd <= 17) or (m == 3 and dd >= 16) or (m == 4 and dd <= 8):
        e += 0.025                                    # exam periods
    for g in GANESH_FESTIVAL:
        if 0 <= (d - g).days <= 9:
            e -= 0.03
    return e


def is_open(p: Profile, d: date, world: World) -> bool:
    if d.weekday() == 6 or d in world.holidays:
        return False
    if d.weekday() == 5 and (not p.sat_working or (d.day - 1) // 7 + 1 in (2, 4)):
        return False
    return True


def calendar_rows(p: Profile, world: World) -> List[Tuple[date, str]]:
    rows = []
    d = world.start
    while d <= world.cal_end:
        if d.weekday() != 6:
            sat = d.weekday() == 5
            if d in world.holidays and (not sat or p.sat_working):
                rows.append((d, "HOLIDAY"))
            elif sat and p.sat_working:
                rows.append((d, "HOLIDAY" if (d.day - 1) // 7 + 1 in (2, 4) else "WORKING"))
        d += timedelta(days=1)
    return rows


def simulate_school(p: Profile, world: World, rng: np.random.Generator, menu_org: int,
                    skip_dates: Optional[set] = None) -> dict:
    """Returns {'attendance': [(date, grade, present)], 'waste': [(date, prepared, served, kg)],
                'days': [{date, meal, planned, prepared, served, present, enrolled, rate}]}"""
    skip_dates = skip_dates or set()
    n = (world.end - world.start).days + 1
    days = [world.start + timedelta(days=i) for i in range(n)]
    open_ = [is_open(p, d, world) and not world.closed[p.cluster, i] and rng.random() > 0.004
             for i, d in enumerate(days)]
    att, waste, log = [], [], []
    ar, last_open, reopen = 0.0, None, 0.0
    recent: List[float] = []
    burst_left = 0
    for i, d in enumerate(days):
        if not open_[i]:
            continue
        ay = academic_year_start(d)
        grades = p.grades(ay)
        enrolled = sum(b + g for b, g in grades.values())

        gap = (d - last_open).days if last_open else 0
        if gap >= 20:
            reopen = -0.09
        elif gap >= 3:
            reopen = min(reopen, -0.05)
        after = reopen
        reopen *= 0.72
        last_open = d
        nxt = next((k for k in range(i + 1, min(i + 8, n)) if open_[k]), None)
        before = -0.025 if (nxt is not None and nxt - i >= 3) else 0.0

        week = i // 7
        meal_idx = world.menus[menu_org][week % 3][min(d.weekday(), 5)]
        meal = MEALS[meal_idx]
        ar = 0.5 * ar + rng.normal(0, 0.014)
        rain = 0.0
        if world.rain[p.cluster, i]:
            rain -= 0.04 + 0.10 * p.rain_sens
        elif i > 0 and world.rain[p.cluster, i - 1]:
            rain -= 0.02 * p.rain_sens
        rate = (p.base + p.month_eff[d.month] + DOW_EFFECT[d.weekday()] + season_effect(d, p.rural) + rain
                + world.shock[p.cluster, i] + world.outbreak[p.cluster, i] + after + before + ar + meal[4])
        rate = float(np.clip(rate, 0.40, 0.985))

        present_total = 0
        per_class = []
        for g, (b, gl) in grades.items():
            size = b + gl
            rg = float(np.clip(rate + GRADE_ADJ.get(g, 0.0) + rng.normal(0, 0.02), 0.2, 1.0))
            pr = int(rng.binomial(size, rg))
            per_class.append((g, pr))
            present_total += pr

        # the school forgets to submit now and then (sometimes for several days in a row)
        if burst_left > 0:
            burst_left -= 1
            missing = True
        elif rng.random() < 0.004:
            burst_left, missing = int(rng.integers(2, 5)), True
        else:
            missing = rng.random() < 0.012
        school_rate = present_total / enrolled if enrolled else 0.0

        if p.style == "adaptive":
            est = float(np.mean(recent[-5:])) if recent else 0.88
            planned = int(round(enrolled * est))
        else:
            planned = int(round(enrolled * p.plan_rate))
        prepared = max(int(round(planned * (1 + p.buffer + rng.normal(0, 0.025)))), int(enrolled * 0.4))
        uptake = float(np.clip(p.uptake + meal[3] + rng.normal(0, 0.02) - (rng.uniform(0.05, 0.15) if rng.random() < 0.03 else 0), 0.60, 0.995))
        served = min(prepared, int(round(present_total * uptake)))
        wasted = prepared - served
        kg = round(max(0.0, wasted * max(rng.normal(p.kg_per_meal, 0.03), 0.08)), 1)
        recent.append(school_rate)

        log.append({"date": d, "meal": meal_idx, "planned": planned, "prepared": prepared, "served": served,
                    "present": present_total, "enrolled": enrolled, "rate": school_rate, "missing": missing,
                    "cluster_rain": bool(world.rain[p.cluster, i])})
        if missing or d in skip_dates:
            continue
        att.extend((d, g, pr) for g, pr in per_class)
        if rng.random() > 0.03:                                   # wastage entry sometimes forgotten
            waste.append((d, prepared, served, kg))
    return {"attendance": att, "waste": waste, "days": log}


# =============================================================================
# 4. Quick statistics / CSV export (no database needed)
# =============================================================================

def summarize(profiles: List[Profile], sims: Dict[int, dict]) -> str:
    att_rows = sum(len(s["attendance"]) for s in sims.values())
    wr = [(pr, sv) for s in sims.values() for _, pr, sv, _ in s["waste"]]
    rates = [d["rate"] for s in sims.values() for d in s["days"] if not d["missing"]]
    waste_rate = [(pr - sv) / pr for pr, sv in wr]
    per_school = [len(s["waste"]) for s in sims.values()]
    return (f"schools: {len(profiles)}   attendance rows: {att_rows:,}   wastage rows: {len(wr):,} "
            f"(per school min/median/max {min(per_school)}/{int(np.median(per_school))}/{max(per_school)})\n"
            f"attendance rate mean {np.mean(rates):.3f} sd {np.std(rates):.3f}   "
            f"waste rate mean {np.mean(waste_rate):.3f} sd {np.std(waste_rate):.3f}")


def export_csv(folder: str, world: World, profiles: List[Profile], sims: Dict[int, dict]) -> None:
    os.makedirs(folder, exist_ok=True)
    with open(os.path.join(folder, "attendance.csv"), "w", newline="") as f:
        w = csv.writer(f); w.writerow(["school_key", "date", "class_grade", "present_count"])
        for p in profiles:
            w.writerows((p.key, d, g, c) for d, g, c in sims[p.key]["attendance"])
    with open(os.path.join(folder, "wastage.csv"), "w", newline="") as f:
        w = csv.writer(f); w.writerow(["school_key", "date", "prepared", "served", "leftover_kg"])
        for p in profiles:
            w.writerows((p.key, d, pr, sv, kg) for d, pr, sv, kg in sims[p.key]["waste"])
    with open(os.path.join(folder, "enrollment.csv"), "w", newline="") as f:
        w = csv.writer(f); w.writerow(["school_key", "academic_year", "class_grade", "boys", "girls"])
        for p in profiles:
            for y, gr in p.enroll.items():
                w.writerows((p.key, f"{y}-{str(y + 1)[-2:]}", g, b, gl) for g, (b, gl) in gr.items())
    with open(os.path.join(folder, "calendar.csv"), "w", newline="") as f:
        w = csv.writer(f); w.writerow(["school_key", "date", "day_type"])
        for p in profiles:
            w.writerows((p.key, d, t) for d, t in calendar_rows(p, world))


# =============================================================================
# 5. Database layer (imports are lazy so the simulation above runs without a database)
# =============================================================================

class _Named:
    """Stand-in 'model' for a table that models.py does not define."""
    def __init__(self, name):
        self.__table__ = type("T", (), {"name": name})()


MealImpl = _Named("meal_implementation")

class Writer:
    """Core inserts that skip columns your database does not have (older schemas) and fill
    NOT NULL columns (without a default) that this script does not set."""

    def __init__(self, db):
        from sqlalchemy import inspect as sa_inspect
        self.db = db
        self.insp = sa_inspect(db.connection())
        self._c: Dict[str, set] = {}
        self._has: Dict[str, bool] = {}
        self._req: Dict[str, list] = {}
        self._noted: set = set()

    def has(self, Model) -> bool:
        t = Model.__table__.name
        if t not in self._has:
            self._has[t] = self.insp.has_table(t)
        return self._has[t]

    def cols(self, Model) -> set:
        t = Model.__table__.name
        if t not in self._c:
            infos = self.insp.get_columns(t)
            self._c[t] = {c["name"] for c in infos}
            self._req[t] = [c for c in infos
                            if not c.get("nullable", True) and c.get("default") is None
                            and not c.get("autoincrement") and not c.get("identity")]
        return self._c[t]

    @staticmethod
    def _fill(c: dict):
        tn = str(c["type"]).upper()
        if "BOOL" in tn:
            return False
        if "CHAR" in tn or "TEXT" in tn:
            return "kg" if c["name"] == "unit" else "SYNTH"
        if any(x in tn for x in ("INT", "NUMERIC", "DECIMAL", "FLOAT", "DOUBLE", "REAL")):
            return 0
        if "TIMESTAMP" in tn or "DATETIME" in tn:
            return datetime.now()
        if "DATE" in tn:
            return date.today()
        return None

    def _clean(self, Model, row: dict) -> dict:
        ok = self.cols(Model)
        t = Model.__table__.name
        out = {k: v for k, v in row.items() if k in ok}
        for c in self._req.get(t, []):
            if c["name"] not in out:
                out[c["name"]] = self._fill(c)
                if (t, c["name"]) not in self._noted:
                    self._noted.add((t, c["name"]))
                    print(f"note: {t}.{c['name']} is NOT NULL and not set by the generator; "
                          f"filled with {out[c['name']]!r}")
        return out

    def many(self, Model, rows: List[dict], chunk: int = 4000) -> None:
        from sqlalchemy import insert
        if not rows or not self.has(Model):
            return
        rows = [self._clean(Model, r) for r in rows]
        for i in range(0, len(rows), chunk):
            self.db.execute(insert(self._table(Model)), rows[i:i + chunk])


    def     _table(self, Model):
        """The table as the database defines it, not as the model does."""
        from sqlalchemy import MetaData, Table
        if not hasattr(self, "_real"):
            self._real = {}
        name = Model.__table__.name
        if name not in self._real:
            self._real[name] = Table(name, MetaData(), autoload_with=self.db.connection())
        return self._real[name]
    
    def ids(self, Model, rows: List[dict], chunk: int = 4000) -> List[int]:
        from sqlalchemy import insert
        if not rows or not self.has(Model):
            return []
        rows = [self._clean(Model, r) for r in rows]
        table = self._table(Model)
        pk = list(table.primary_key.columns)[0]
        out: List[int] = []
        for i in range(0, len(rows), chunk):
            res = self.db.execute(insert(table).returning(pk), rows[i:i + chunk])
            out.extend(r[0] for r in res)
        return out


def _phone(rng) -> str:
    return "90000" + str(int(rng.integers(10000, 99999)))


def purge_all(db) -> Dict[str, int]:
    """Delete everything this script created (children first)."""
    from sqlalchemy import delete, select
    import models as M
    w = Writer(db)
    out: Dict[str, int] = {}

    def run(Model, cond, label=None):
        if not w.has(Model):
            return
        r = db.execute(delete(Model.__table__).where(cond))
        out[label or Model.__tablename__] = out.get(label or Model.__tablename__, 0) + (r.rowcount or 0)

    sid = select(M.School.school_id).where(M.School.udise_code.like("SYN%"))
    oid = select(M.Organization.organization_id).where(M.Organization.registration_number.like("SYN-%"))
    impl = select(M.Implementation.implementation_id).where(M.Implementation.school_id.in_(sid))
    plan = select(M.MealPlan.meal_plan_id).where(M.MealPlan.school_id.in_(sid))
    item = select(M.MealPlanItem.meal_plan_item_id).where(M.MealPlanItem.meal_plan_id.in_(plan))
    bud = select(M.SchoolBudget.budget_id).where(M.SchoolBudget.school_id.in_(sid))
    inv = select(M.Inventory.inventory_id).where(M.Inventory.organization_id.in_(oid))
    order = select(M.ProcurementOrder.order_id).where(M.ProcurementOrder.organization_id.in_(oid))
    kit = select(M.Kitchen.kitchen_id).where(M.Kitchen.organization_id.in_(oid))

    # rows we tagged on schools that existed before (added with --school-ids)
    run(M.Attendance, M.Attendance.verification_status == MARK, "attendance")
    run(M.Wastage, M.Wastage.reason == MARK, "wastage")
    run(M.Feedback, M.Feedback.meal_plan_item_id.in_(item))
    run(M.MealPlanItem, M.MealPlanItem.meal_plan_id.in_(plan))
    run(M.MealPlan, M.MealPlan.school_id.in_(sid))
    run(M.BudgetTransaction, M.BudgetTransaction.budget_id.in_(bud))
    run(M.SchoolBudget, M.SchoolBudget.school_id.in_(sid))
    run(M.SupplyDelivery, M.SupplyDelivery.implementation_id.in_(impl))
    run(M.InventoryTransaction, M.InventoryTransaction.inventory_id.in_(inv))
    run(M.Inventory, M.Inventory.organization_id.in_(oid))
    run(M.ProcurementItem, M.ProcurementItem.order_id.in_(order))
    run(M.ProcurementOrder, M.ProcurementOrder.organization_id.in_(oid))
    run(M.IngredientPrice, M.IngredientPrice.organization_id.in_(oid))
    run(M.IngredientAvailability, M.IngredientAvailability.organization_id.in_(oid))
    run(M.KitchenCapacity, M.KitchenCapacity.kitchen_id.in_(kit))
    run(M.Kitchen, M.Kitchen.organization_id.in_(oid))
    run(M.SchoolOrganizationFeedback, M.SchoolOrganizationFeedback.school_id.in_(sid))
    run(M.OrganizationSchoolPerformance, M.OrganizationSchoolPerformance.school_id.in_(sid))
    run(M.OrganizationSchoolAssignment, M.OrganizationSchoolAssignment.school_id.in_(sid))
    run(M.Calendar, M.Calendar.school_id.in_(sid))
    run(M.Enrollment, M.Enrollment.school_id.in_(sid))
    run(M.Implementation, M.Implementation.school_id.in_(sid))
    run(M.School, M.School.udise_code.like("SYN%"), "school")
    run(M.Organization, M.Organization.registration_number.like("SYN-%"), "organization")
    run(M.Supplier, M.Supplier.email.like(f"%@{MAIL}"), "supplier")
    db.commit()
    return out


def _admin_units(db, w: Writer, district: str) -> Dict[str, int]:
    """block name -> administrative_unit id, when the table is already seeded."""
    from sqlalchemy import select
    import models as M
    if not w.has(M.AdministrativeUnit):
        return {}
    rows = db.execute(select(M.AdministrativeUnit.unit_id, M.AdministrativeUnit.unit_name,
                             M.AdministrativeUnit.unit_type, M.AdministrativeUnit.parent_unit_id)).all()
    dist = [r for r in rows if str(r[2]).upper() == "DISTRICT" and district.lower() in str(r[1]).lower()]
    if not dist:
        return {}
    blocks = [r for r in rows if r[3] == dist[0][0]]
    return {str(b[1]).lower(): b[0] for b in blocks} | {"__district__": dist[0][0]}


def write_world(db, world: World, profiles: List[Profile], sims: Dict[int, dict], args, rng) -> Dict[str, int]:
    import models as M
    w = Writer(db)
    now = datetime.now()
    today = date.today()
    n_orgs = len(world.menus)
    counts: Dict[str, int] = {}

    def bump(k, v):
        counts[k] = counts.get(k, 0) + v

    # ---- master data: ingredients, nutrition, meals, recipes (re-used by name when they exist) -------------
    from sqlalchemy import select
    existing = {str(r[1]).lower(): r[0] for r in db.execute(select(M.Ingredient.ingredient_id, M.Ingredient.name)).all()}
    ing_id: Dict[str, int] = {}
    new_rows = [(k, i) for k, i in enumerate(ING) if i[0].lower() not in existing]
    ids = w.ids(M.Ingredient, [{"ingredient_name": i[0], "category": i[1], "unit": "kg", "status": "active",
                                "description": MARK} for _, i in new_rows])
    for (k, i), iid in zip(new_rows, ids):
        ing_id[i[0]] = iid
        w.many(M.IngredientNutrition, [{"ingredient_id": iid, "calories": i[5], "protein": i[6], "fat": i[7],
                                        "carbohydrates": i[8], "iron": i[9], "calcium": i[10]}])
    for name, iid in existing.items():
        for i in ING:
            if i[0].lower() == name:
                ing_id[i[0]] = iid
    bump("ingredient(new)", len(new_rows))
    ing_k = {i[0]: k for k, i in enumerate(ING)}

    have_meal = {str(r[1]).lower(): r[0] for r in db.execute(select(M.Meal.meal_id, M.Meal.meal_name)).all()}
    meal_id: Dict[int, int] = {}
    for mi, m in enumerate(MEALS):
        if m[0].lower() in have_meal:
            meal_id[mi] = have_meal[m[0].lower()]
            continue
        cost = sum(kg * price_of(world, ing_k[nm], world.start) for nm, kg in m[5].items())
        mid = w.ids(M.Meal, [{"meal_name": m[0], "meal_type": "lunch", "region": m[1],
                              "preparation_time": int(rng.integers(45, 91)), "estimated_cost": round(cost, 2)}])[0]
        meal_id[mi] = mid
        # recipe quantities are kilograms per student, so unit = "kg" (column is NOT NULL in the real schema)
        w.many(M.MealIngredient, [{"meal_id": mid, "ingredient_id": ing_id[nm],
                                   "quantity_per_student": kg, "unit": "kg"}
                                  for nm, kg in m[5].items()])
        bump("meal(new)", 1)

    # ---- organizations, suppliers, kitchens ---------------------------------------------------------------------
    org_ids = []
    for o in range(n_orgs):
        nm, typ = ORG_NAMES[o % len(ORG_NAMES)]
        org_ids += w.ids(M.Organization, [{
            "organization_name": nm, "organization_type": typ, "registration_number": f"SYN-ORG-{o + 1:03d}",
            "address": "Pune, Maharashtra", "organization_contact": _phone(rng),
            "organization_email": f"office{o + 1}@{MAIL}", "contact_person_name": f"{rng.choice(FIRST)} {rng.choice(LAST)}",
            "contact_person_contact": _phone(rng), "contact_person_email": f"contact{o + 1}@{MAIL}",
            "unit_id": None, "status": "active"}])
    bump("organization", len(org_ids))
    sup_rows = [{"supplier_name": s[0], "location": "Pune, Maharashtra", "contact": _phone(rng),
                 "email": f"sales{i + 1}@{MAIL}", "delivery_capacity": int(rng.integers(3000, 12000)),
                 "delivery_time": s[2], "reliability_score": s[3], "status": "active"} for i, s in enumerate(SUPPLIERS)]
    sup_ids = w.ids(M.Supplier, sup_rows)
    bump("supplier", len(sup_ids))

    # ---- districts / blocks ---------------------------------------------------------------------------------------
    units = _admin_units(db, w, args.district)

    # ---- schools ---------------------------------------------------------------------------------------------------
    srows = []
    for p in profiles:
        srows.append({
            "school_name": p.name, "udise_code": f"SYN{27000000 + p.key:08d}", "school_type": "Government" if p.rural else "Municipal",
            "location": f"{p.name.split(',')[-1].strip()}, {p.block}, Pune, Maharashtra", "region": "Maharashtra",
            "school_contact": _phone(rng), "school_email": f"school{p.key}@{MAIL}",
            "headmaster_name": f"{rng.choice(FIRST)} {rng.choice(LAST)}", "headmaster_contact": _phone(rng),
            "headmaster_email": f"hm{p.key}@{MAIL}", "unit_id": units.get(p.block.split(" (")[0].lower()),
            "latitude": round(p.lat, 7), "longitude": round(p.lon, 7), "status": "ACTIVE"})
    for p, sid in zip(profiles, w.ids(M.School, srows)):
        p.school_id = sid
    bump("school", len(profiles))
    impl_ids = w.ids(M.Implementation, [{"school_id": p.school_id} for p in profiles])
    for p, iid in zip(profiles, impl_ids):
        p.impl_id = iid

    # enrollment + calendar + assignments
    erows, crows, arows = [], [], []
    for p in profiles:
        for y, gr in p.enroll.items():
            for g, (b, gl) in gr.items():
                erows.append({"school_id": p.school_id, "academic_year": f"{y}-{str(y + 1)[-2:]}", "class_grade": g,
                              "age_group": f"{5 + int(g)}-{6 + int(g)}", "boys_count": b, "girls_count": gl})
        crows += [{"school_id": p.school_id, "date": d, "day_type": t} for d, t in calendar_rows(p, world)]
        arows.append({"organization_id": org_ids[p.org_idx], "school_id": p.school_id,
                      "operation_start_date": world.start, "operation_end_date": None, "service_status": "active"})
    w.many(M.Enrollment, erows); bump("enrollment", len(erows))
    w.many(M.Calendar, crows); bump("calendar", len(crows))
    for p, aid in zip(profiles, w.ids(M.OrganizationSchoolAssignment, arows)):
        p.assignment_id = aid
    bump("organization_school_assignment", len(arows))

    # ---- ML tables: attendance + wastage ---------------------------------------------------------------------------
    att_rows, waste_rows = [], []
    for p in profiles:
        s = sims[p.key]
        att_rows += [{"school_id": p.school_id, "date": d, "class_grade": g, "present_count": c,
                      "verification_status": MARK} for d, g, c in s["attendance"]]
        waste_rows += [{"implementation_id": p.impl_id, "date": d, "prepared_quantity": pr, "served_quantity": sv,
                        "leftover_quantity": kg, "reason": MARK} for d, pr, sv, kg in s["waste"]]
    w.many(M.Attendance, att_rows); bump("attendance", len(att_rows))
    w.many(M.Wastage, waste_rows); bump("wastage", len(waste_rows))

    # ---- price history, availability ---------------------------------------------------------------------------
    org_factor = [float(rng.uniform(0.97, 1.04)) for _ in range(n_orgs)]
    grp_sup = {"A": [i for i, s in enumerate(SUPPLIERS) if s[1] == "A"], "B": [i for i, s in enumerate(SUPPLIERS) if s[1] == "B"]}
    prow, avail = [], []
    for o in range(n_orgs):
        for k, ing in enumerate(ING):
            grp = "B" if ing[1] in FRESH_GROUP else "A"
            for si in grp_sup[grp]:
                d = world.start
                while d <= world.end:
                    prow.append({"organization_id": org_ids[o], "ingredient_id": ing_id[ing[0]], "supplier_id": sup_ids[si],
                                 "price_per_unit": round(price_of(world, k, d, org_factor[o] * SUPPLIERS[si][4] * float(rng.uniform(0.99, 1.01))), 2),
                                 "effective_date": d})
                    d += timedelta(days=14)
            si = grp_sup[grp][o % len(grp_sup[grp])]
            in_season = today.month in SEASON_ONLY.get(ing[0], set(range(1, 13)))
            avail.append({"organization_id": org_ids[o], "ingredient_id": ing_id[ing[0]], "supplier_id": sup_ids[si],
                          "is_available": in_season, "available_quantity": round(float(rng.uniform(2000, 8000)), 1) if in_season else 0,
                          "available_from": today - timedelta(days=30), "available_until": today + timedelta(days=60)})
    w.many(M.IngredientPrice, prow); bump("ingredient_price", len(prow))
    w.many(M.IngredientAvailability, avail); bump("ingredient_availability", len(avail))

    # ---- kitchens -------------------------------------------------------------------------------------------------------
    for o in range(n_orgs):
        mine = [p for p in profiles if p.org_idx == o]
        students = sum(p.enrolled(academic_year_start(today)) for p in mine)
        nk = 2
        kids = w.ids(M.Kitchen, [{"organization_id": org_ids[o], "kitchen_name": f"{ORG_NAMES[o % len(ORG_NAMES)][0]} Kitchen {c + 1}",
                                  "location": "Pune, Maharashtra", "status": "active"} for c in range(nk)])
        caps = []
        for kid in kids:
            cap = int(math.ceil(students * 1.25 / nk / 50.0) * 50)
            for when, scale in ((datetime.combine(world.start, datetime.min.time()), 0.9), (now - timedelta(days=60), 1.0)):
                caps.append({"kitchen_id": kid, "capacity_per_day": int(cap * scale), "storage_capacity": round(cap * 0.35 * scale, 1),
                             "preparation_time_hours": round(float(rng.uniform(3.5, 6)), 2),
                             "delivery_capacity_schools": int(math.ceil(len(mine) / nk) + 3), "recorded_at": when})
        w.many(M.KitchenCapacity, caps)
        bump("kitchen", len(kids)); bump("kitchen_capacity", len(caps))

    # ---- meal plans + items + feedback -----------------------------------------------------------------------------
    plan_rows, plan_keys = [], []
    by_month: Dict[Tuple[int, int, int], List[dict]] = defaultdict(list)
    for p in profiles:
        for dlog in sims[p.key]["days"]:
            d = dlog["date"]
            by_month[(p.key, d.year, d.month)].append(dlog)
    by_key = {p.key: p for p in profiles}
    for (key, y, m), logs in sorted(by_month.items()):
        p = by_key[key]
        plan_keys.append((p, y, m, logs))
        plan_rows.append({"school_id": p.school_id, "assignment_id": p.assignment_id, "start_date": date(y, m, 1),
                          "end_date": month_end(date(y, m, 1)), "total_budget": 0,
                          "expected_students": p.enrolled(academic_year_start(date(y, m, 1))), "status": "approved"})
    plan_ids = w.ids(M.MealPlan, plan_rows)
    item_rows, item_meta = [], []
    for pid, (p, y, m, logs) in zip(plan_ids, plan_keys):
        for dl in logs:
            meal = MEALS[dl["meal"]]
            kg = sum(meal[5].values()) * dl["planned"]
            cost_ps = sum(q * price_of(world, ing_k[nm], dl["date"], org_factor[p.org_idx]) for nm, q in meal[5].items())
            item_rows.append({"meal_plan_id": pid, "meal_id": meal_id[dl["meal"]], "date": dl["date"],
                              "expected_students": dl["planned"], "quantity_required": round(kg, 3),
                              "estimated_cost": round(cost_ps * dl["planned"], 2)})
            item_meta.append((p, dl, cost_ps))
    item_ids = w.ids(M.MealPlanItem, item_rows)
    bump("meal_plan", len(plan_ids)); bump("meal_plan_item", len(item_ids))
    fb = []
    for iid, (p, dl, _) in zip(item_ids, item_meta):
        if rng.random() < 0.10 and not dl["missing"]:
            meal = MEALS[dl["meal"]]
            t = float(np.clip(rng.normal(meal[2], 0.55), 1, 5))
            fb.append({"meal_plan_item_id": iid, "date": dl["date"], "taste_rating": round(t, 2),
                       "quality_rating": round(float(np.clip(rng.normal(3.9, 0.5), 1, 5)), 2),
                       "quantity_rating": round(float(np.clip(rng.normal(4.0 - (dl["prepared"] - dl["served"]) / max(dl["prepared"], 1), 0.5), 1, 5)), 2),
                       "issues": "Children did not like this dish" if t < 2.6 else None})
    w.many(M.Feedback, fb); bump("feedback", len(fb))

    # ---- budgets + transactions -------------------------------------------------------------------------------------
    brow, bmeta = [], []
    for (key, y, m), logs in sorted(by_month.items()):
        p = by_key[key]
        alloc = sum(dl["planned"] * sum(q * price_of(world, ing_k[nm], dl["date"], org_factor[p.org_idx]) for nm, q in MEALS[dl["meal"]][5].items())
                    for dl in logs) * float(rng.uniform(1.00, 1.15))
        brow.append({"organization_id": org_ids[p.org_idx], "school_id": p.school_id, "budget_period_start": date(y, m, 1),
                     "budget_period_end": month_end(date(y, m, 1)), "allocated_amount": round(alloc, 2),
                     "budget_type": "monthly", "status": "active" if date(y, m, 1) >= date(today.year, today.month, 1) else "closed",
                     "created_at": datetime(y, m, 1)})
        bmeta.append((p, logs))
    bids = w.ids(M.SchoolBudget, brow)
    trows = []
    for bid, (p, logs) in zip(bids, bmeta):
        weeks: Dict[date, float] = defaultdict(float)
        for dl in logs:
            if dl["date"] > today:
                continue
            c = sum(q * price_of(world, ing_k[nm], dl["date"], org_factor[p.org_idx]) for nm, q in MEALS[dl["meal"]][5].items())
            weeks[monday(dl["date"]) + timedelta(days=5)] += c * dl["prepared"]
        for dd, amt in sorted(weeks.items()):
            trows.append({"budget_id": bid, "date": min(dd, today), "transaction_type": "spend", "amount": round(amt, 2),
                          "description": "Weekly ingredient and cooking cost"})
        if rng.random() < 0.15 and weeks:
            trows.append({"budget_id": bid, "date": min(max(weeks), today), "transaction_type": "refund",
                          "amount": round(float(rng.uniform(200, 900)), 2), "description": "Returned unused perishables"})
    w.many(M.BudgetTransaction, trows)
    bump("school_budget", len(bids)); bump("budget_transaction", len(trows))

    # ---- procurement, inventory ledger --------------------------------------------------------------------------
    need: Dict[Tuple[int, date, str], float] = defaultdict(float)     # (org, week, ingredient) -> kg
    for p in profiles:
        for dl in sims[p.key]["days"]:
            for nm, q in MEALS[dl["meal"]][5].items():
                need[(p.org_idx, monday(dl["date"]), nm)] += q * dl["prepared"]
    orders, order_meta = [], []
    for o in range(n_orgs):
        weeks_o = sorted({wk for (oo, wk, _) in need if oo == o})
        for wk in weeks_o:
            for grp in ("A", "B"):
                sup = min(grp_sup[grp], key=lambda i: SUPPLIERS[i][4] * (1 + (100 - SUPPLIERS[i][3]) / 400) * float(rng.uniform(0.98, 1.02)))
                od = wk - timedelta(days=3 if grp == "A" else 1)
                exp = od + timedelta(days=SUPPLIERS[sup][2])
                orders.append({"organization_id": org_ids[o], "supplier_id": sup_ids[sup], "order_date": od,
                               "expected_delivery_date": exp,
                               "status": "received" if exp < today else ("dispatched" if od <= today else "pending")})
                order_meta.append((o, wk, grp, sup, od, exp))
    oids = w.ids(M.ProcurementOrder, orders)
    items = []
    inv_flow: Dict[Tuple[int, str], List[Tuple[date, str, float]]] = defaultdict(list)
    for oid, (o, wk, grp, sup, od, exp) in zip(oids, order_meta):
        for k, ing in enumerate(ING):
            if (ing[1] in FRESH_GROUP) != (grp == "B"):
                continue
            kg = need.get((o, wk, ing[0]), 0.0)
            if kg <= 0:
                continue
            qty = round(kg * 1.03, 2)
            up = round(price_of(world, k, od, org_factor[o] * SUPPLIERS[sup][4]), 2)
            items.append({"order_id": oid, "ingredient_id": ing_id[ing[0]], "quantity": qty, "unit_price": up, "total_cost": round(qty * up, 2)})
            if exp <= today:
                inv_flow[(o, ing[0])].append((exp, "restock", qty))
                use_day = min(wk + timedelta(days=5), today)
                inv_flow[(o, ing[0])].append((use_day, "consume", round(kg, 2)))
                if ing[4]:
                    inv_flow[(o, ing[0])].append((use_day, "wastage", round(kg * 0.015, 2)))
    w.many(M.ProcurementItem, items)
    bump("procurement_order", len(oids)); bump("procurement_item", len(items))

    inv_rows, inv_keys = [], []
    for (o, nm), flows in sorted(inv_flow.items()):
        bal = sum(q if t == "restock" else -q for _, t, q in flows)
        ing = ING[ing_k[nm]]
        inv_rows.append({"organization_id": org_ids[o], "ingredient_id": ing_id[nm], "current_quantity": round(max(bal, 0.0), 2),
                         "reserved_quantity": 0, "reorder_level": round(max(bal, 1.0) * 0.5 + 20, 1),
                         "expiry_date": today + timedelta(days=4 if ing[4] else 150),
                         "storage_location": "Cold room" if ing[4] else "Dry store", "updated_at": now})
        inv_keys.append((o, nm))
    iids = w.ids(M.Inventory, inv_rows)
    txs = [{"inventory_id": iid, "transaction_type": t, "quantity": q, "date": d}
           for iid, key in zip(iids, inv_keys) for d, t, q in sorted(inv_flow[key])]
    w.many(M.InventoryTransaction, txs)
    bump("inventory", len(iids)); bump("inventory_transaction", len(txs))

    # ---- weekly supply deliveries + monthly performance + org feedback ----------------------------------------------
    drows, dmeta = [], []
    for p in profiles:
        sup_rel = float(np.mean([SUPPLIERS[i][3] for i in grp_sup["A"]])) / 100.0
        wk = monday(world.start)
        while wk <= world.end:
            if any(wk <= dl["date"] < wk + timedelta(days=7) for dl in sims[p.key]["days"][-400:]):
                rainy = any(dl["cluster_rain"] and wk <= dl["date"] < wk + timedelta(days=7) for dl in sims[p.key]["days"][-400:])
                late = int(rng.random() > sup_rel * (0.9 if rainy else 1.0)) * int(rng.integers(1, 4))
                disp = wk + timedelta(days=int(rng.integers(0, 2)))
                rec = disp + timedelta(days=int(rng.integers(0, 2)) + late)
                short = int(rng.integers(1, 13)) if rng.random() < 0.15 else 0
                done = rec <= today
                drows.append({"implementation_id": p.impl_id, "planned_date": wk, "dispatch_date": disp if disp <= today else None,
                              "received_date": rec if done else None, "shortage_quantity": short if done else 0,
                              "delay_days": max((rec - wk).days - 1, 0), "delivery_status": "received" if done else "pending"})
                dmeta.append((p, wk, drows[-1]))
            wk += timedelta(days=7)
    w.many(M.SupplyDelivery, drows); bump("supply_delivery", len(drows))

    perf = []
    for p in profiles:
        sims_p = sims[p.key]["days"]
        mm: Dict[Tuple[int, int], List[dict]] = defaultdict(list)
        for dl in sims_p:
            mm[(dl["date"].year, dl["date"].month)].append(dl)
        for (y, m), logs in sorted(mm.items()):
            if date(y, m, 1) > today:
                continue
            wr = np.mean([(dl["prepared"] - dl["served"]) / dl["prepared"] for dl in logs])
            taste = np.mean([MEALS[dl["meal"]][2] for dl in logs]) / 5 * 100
            dels = [d for (q, wk2, d) in dmeta if q is p and wk2.year == y and wk2.month == m]
            delay = np.mean([d["delay_days"] for d in dels]) if dels else 0.0
            short = np.mean([d["shortage_quantity"] for d in dels]) if dels else 0.0
            punct = float(np.clip(100 - 8 * delay - short, 0, 100))
            wsc = float(np.clip(100 - 4 * wr * 100, 0, 100))
            nut = float(np.clip(rng.normal(84, 4), 60, 100))
            qual = float(np.clip(taste + rng.normal(0, 3), 0, 100))
            perf.append({"organization_id": org_ids[p.org_idx], "school_id": p.school_id, "period_start": date(y, m, 1),
                         "period_end": month_end(date(y, m, 1)), "nutrition_score": round(nut, 2), "quality_score": round(qual, 2),
                         "punctuality_score": round(punct, 2), "wastage_score": round(wsc, 2),
                         "overall_score": round(0.3 * nut + 0.25 * qual + 0.25 * punct + 0.2 * wsc, 2)})
    w.many(M.OrganizationSchoolPerformance, perf); bump("organization_school_performance", len(perf))

    sof = []
    for p in profiles:
        q = float(np.clip(rng.normal(3.9, 0.5), 2.2, 4.9))
        for _ in range(int(rng.integers(3, 8))):
            r = lambda: int(np.clip(round(rng.normal(q, 0.7)), 1, 5))
            sof.append({"school_id": p.school_id, "organization_id": org_ids[p.org_idx], "overall_rating": r(),
                        "service_support_rating": r(), "food_delivery_rating": r(), "timeliness_rating": r(),
                        "comments": None, "created_at": datetime.combine(world.start + timedelta(days=int(rng.integers(0, (world.end - world.start).days))), datetime.min.time())})
    w.many(M.SchoolOrganizationFeedback, sof); bump("school_organization_feedback", len(sof))
    db.commit()
    return counts


def write_existing(db, world: World, school_ids: List[int], rng: np.random.Generator, seed: int) -> Dict[str, int]:
    """Add simulated attendance + wastage history to schools that already exist (uses their real enrollment)."""
    import models as M
    from sqlalchemy import select
    w = Writer(db)
    out = {"attendance": 0, "wastage": 0}
    for sid in school_ids:
        if not db.execute(select(M.School.school_id).where(M.School.school_id == sid)).first():
            print(f"school {sid}: not found, skipped")
            continue
        enr: Dict[int, Dict[str, Tuple[int, int]]] = {}
        for y, g, b, gl in db.execute(select(M.Enrollment.academic_year, M.Enrollment.class_grade,
                                              M.Enrollment.boys_count, M.Enrollment.girls_count).where(M.Enrollment.school_id == sid)).all():
            try:
                ys = int(str(y)[:4])
            except ValueError:
                continue
            enr.setdefault(ys, {})[str(g).replace("Class ", "").strip()] = (int(b or 0), int(gl or 0))
        r2 = np.random.default_rng(seed + sid)
        if not enr:
            enr = make_enrollment(r2, True, sorted({academic_year_start(world.start), academic_year_start(world.end)}))
            for y, gr in enr.items():
                w.many(M.Enrollment, [{"school_id": sid, "academic_year": f"{y}-{str(y + 1)[-2:]}", "class_grade": g,
                                       "boys_count": b, "girls_count": gl} for g, (b, gl) in gr.items()])
        prof = make_profile(sid, r2, sorted(enr), 0, BLOCKS[2], f"existing {sid}")
        prof.enroll = enr
        impl = db.execute(select(M.Implementation.implementation_id).where(M.Implementation.school_id == sid)).first()
        impl_id = impl[0] if impl else w.ids(M.Implementation, [{"school_id": sid}])[0]
        have_a = {r[0] for r in db.execute(select(M.Attendance.date).where(M.Attendance.school_id == sid)).all()}
        have_w = {r[0] for r in db.execute(select(M.Wastage.date).where(M.Wastage.implementation_id == impl_id)).all()}
        sim = simulate_school(prof, world, r2, 0)
        w.many(M.Attendance, [{"school_id": sid, "date": d, "class_grade": g, "present_count": c, "verification_status": MARK}
                              for d, g, c in sim["attendance"] if d not in have_a])
        w.many(M.Wastage, [{"implementation_id": impl_id, "date": d, "prepared_quantity": pr, "served_quantity": sv,
                            "leftover_quantity": kg, "reason": MARK} for d, pr, sv, kg in sim["waste"] if d not in have_w])
        out["attendance"] += sum(1 for d, *_ in sim["attendance"] if d not in have_a)
        out["wastage"] += sum(1 for d, *_ in sim["waste"] if d not in have_w)
    db.commit()
    return out


# =============================================================================
# 6. Command line
# =============================================================================

def build_profiles(args, years: List[int], rng: np.random.Generator) -> List[Profile]:
    profiles: List[Profile] = []
    used = set()
    for i in range(args.schools):
        block = BLOCKS[i % len(BLOCKS)]
        village = VILLAGES[(i * 7 + int(rng.integers(0, 5))) % len(VILLAGES)]
        for _ in range(10):
            if village not in used:
                break
            village = VILLAGES[int(rng.integers(0, len(VILLAGES)))]
        used.add(village)
        nm = (f"PMC School No. {i + 1}, {village}" if not block[3] else f"ZP Primary School, {village}")
        profiles.append(make_profile(i + 1, rng, years, block[4] % args.orgs, block, nm))
    return profiles


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--schools", type=int, default=40)
    ap.add_argument("--orgs", type=int, default=3)
    ap.add_argument("--start", type=date.fromisoformat, default=date(2025, 6, 16))
    ap.add_argument("--end", type=date.fromisoformat, default=date.today() - timedelta(days=1))
    ap.add_argument("--seed", type=int, default=11)
    ap.add_argument("--district", default="Pune", help="match administrative_unit districts to fill school.unit_id")
    ap.add_argument("--school-ids", type=int, nargs="*", help="add history to these EXISTING schools instead")
    ap.add_argument("--dry-run", action="store_true", help="simulate and print statistics; do not touch the database")
    ap.add_argument("--export-csv", metavar="DIR", help="also save attendance/wastage/enrollment/calendar as CSV")
    ap.add_argument("--purge", action="store_true", help="delete everything this script created")
    ap.add_argument("--yes", action="store_true", help="do not ask for confirmation before writing")
    args = ap.parse_args()
    args.orgs = max(1, min(args.orgs, len(ORG_NAMES)))

    if args.purge:
        from database import SessionLocal, engine
        print(f"Database: {engine.url.render_as_string(hide_password=True)}")
        if not args.yes and input("Delete all synthetic rows? [y/N] ").lower() != "y":
            return
        db = SessionLocal()
        try:
            print(purge_all(db))
        finally:
            db.close()
        return

    rng = np.random.default_rng(args.seed)
    years = sorted({academic_year_start(args.start), academic_year_start(args.end)})
    n_clusters = max(b[4] for b in BLOCKS) + 1
    world = build_world(args.start, args.end, n_clusters, args.orgs, rng)

    if args.school_ids:
        if args.dry_run:
            print("--dry-run with --school-ids needs the database for enrollment; run without --dry-run.")
            return
        from database import SessionLocal, engine
        print(f"Database: {engine.url.render_as_string(hide_password=True)}")
        if not args.yes and input(f"Add simulated history to schools {args.school_ids}? [y/N] ").lower() != "y":
            return
        db = SessionLocal()
        try:
            print(write_existing(db, world, args.school_ids, rng, args.seed))
        finally:
            db.close()
        return

    profiles = build_profiles(args, years, rng)
    sims = {p.key: simulate_school(p, world, rng, p.org_idx) for p in profiles}
    print(summarize(profiles, sims))
    if args.export_csv:
        export_csv(args.export_csv, world, profiles, sims)
        print(f"CSV files written to {args.export_csv}/")
    if args.dry_run:
        return

    from database import SessionLocal, engine
    from sqlalchemy import select
    import models as M
    print(f"Database: {engine.url.render_as_string(hide_password=True)}")
    db = SessionLocal()
    try:
        if db.execute(select(M.School.school_id).where(M.School.udise_code.like("SYN%"))).first():
            print("Synthetic schools already exist. Run  python -m ml.seed_synthetic --purge  first.")
            return
        if not args.yes and input("Write this data to the database above? [y/N] ").lower() != "y":
            return
        counts = write_world(db, world, profiles, sims, args, rng)
    finally:
        db.close()
    width = max(len(k) for k in counts)
    for k, v in counts.items():
        print(f"  {k:<{width}}  {v:>8,}")
    print("\nNext:  python -m ml.train")


if __name__ == "__main__":
    main()