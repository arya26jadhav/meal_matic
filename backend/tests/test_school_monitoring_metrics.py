import json
import os
import sys
from collections import defaultdict
from datetime import date, timedelta
from types import SimpleNamespace

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from government_monitoring import SchoolMealMetrics


TODAY = date(2026, 12, 9)


def metrics_with_data(verifications):
    metrics = SchoolMealMetrics.__new__(SchoolMealMetrics)
    metrics.today = TODAY
    metrics.days = 7
    metrics.start = TODAY - timedelta(days=6)
    metrics.school_ids = [1]
    metrics.items = defaultdict(list)
    metrics.items[1] = [
        SimpleNamespace(date=TODAY - timedelta(days=2)),
        SimpleNamespace(date=TODAY - timedelta(days=1)),
        SimpleNamespace(date=TODAY),
    ]
    metrics.verifications = defaultdict(list)
    metrics.verifications[1] = verifications
    metrics.current_deliveries = defaultdict(list)
    metrics.stage_counts = defaultdict(lambda: defaultdict(int))
    metrics.stage_counts[1]["primary"] = 100
    metrics.unmapped_enrollment = set()
    metrics.target_rows = [
        SimpleNamespace(
            school_stage="primary",
            effective_from=date(2026, 1, 1),
            effective_to=None,
            calories_kcal=450,
            protein_g=12,
        )
    ]
    return metrics


def verification(day, calories=450, protein=12, score=90, status="Good"):
    record = SimpleNamespace(
        date=day,
        photo="meal.jpg",
        received_status="yes",
        served_status="yes",
        ai_score=score,
        ai_status=status,
        ai_result=json.dumps({
            "nutrition_estimate": {"calories": calories, "protein": protein},
        }),
    )
    return record, day


def test_full_recent_data_produces_nutrition_quality_and_overall():
    verifications = [
        verification(TODAY - timedelta(days=2)),
        verification(TODAY - timedelta(days=1)),
    ]
    result = metrics_with_data(verifications).summary(1, attendance=90)

    assert result["nutrition"] == 100
    assert result["quality"] == 100
    assert result["qualityStatus"] == "Compliant"
    assert result["overall"] == 97
    assert result["lastUpdated"] == (TODAY - timedelta(days=1)).isoformat()


def test_partial_data_counts_missing_expected_day_against_quality():
    result = metrics_with_data(
        [verification(TODAY - timedelta(days=2), calories=225, protein=6)],
    ).summary(1, attendance=90)

    assert result["nutrition"] == 50
    assert result["quality"] == 50
    assert result["qualityStatus"] == "Needs Attention"
    assert result["overall"] == 63


def test_nutrition_uses_served_photo_even_when_quality_is_not_passing():
    result = metrics_with_data([
        verification(TODAY - timedelta(days=2), calories=225, protein=6),
        verification(
            TODAY - timedelta(days=1),
            calories=450,
            protein=12,
            score=60,
            status="Moderate",
        ),
    ]).summary(1, attendance=90)

    assert result["nutrition"] == 75
    assert result["quality"] == 50


def test_no_photo_data_never_falls_back_to_a_score_or_compliance():
    result = metrics_with_data([]).summary(1, attendance=90)

    assert result["nutrition"] is None
    assert result["nutritionStatus"] == "Not enough data"
    assert result["quality"] == 0
    assert result["qualityStatus"] == "No verification data"
    assert result["overall"] is None
    assert result["pendingDays"] == 1


def test_today_is_pending_only_until_a_photo_is_submitted():
    metrics = metrics_with_data([])
    metrics.items[1] = [SimpleNamespace(date=TODAY)]
    metrics.verifications[1] = [verification(TODAY)]

    result = metrics.summary(1, attendance=90)

    assert result["qualityStatus"] == "Not enough data"
    assert result["pendingDays"] == 0
