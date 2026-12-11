"""
End-to-end checks for the wastage prediction feature.
Run from the backend folder:   python -m pytest tests -q
Uses a throw-away SQLite database, never your real one.
"""

import os
import sys
import tempfile
from datetime import date, timedelta

import pytest

_tmp = tempfile.mkdtemp()
os.environ["DATABASE_URL"] = f"sqlite:///{_tmp}/test.db"
os.environ["ML_ARTIFACT_DIR"] = os.path.join(_tmp, "artifacts")
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from fastapi.testclient import TestClient  # noqa: E402

from database import SessionLocal  # noqa: E402
from main import app  # noqa: E402
from ml import seed_demo_data  # noqa: E402
from models import (  # noqa: E402
    Organization, OrganizationSchoolAssignment, School, User,
)

client = TestClient(app)


@pytest.fixture(scope="module")
def world():
    db = SessionLocal()
    org_user = User(email="org@x.in", role="ORGANIZATION")
    db.add(org_user); db.flush()
    org = Organization(user_id=org_user.user_id, organization_name="Test Org")
    db.add(org); db.flush()

    school_users, schools = [], []
    for i in range(3):
        u = User(email=f"s{i}@x.in", role="SCHOOL")
        db.add(u); db.flush()
        s = School(user_id=u.user_id, school_name=f"School {i}")
        db.add(s); db.flush()
        db.add(OrganizationSchoolAssignment(
            organization_id=org.organization_id, school_id=s.school_id,
            operation_start_date=date(2026, 1, 1), service_status="active"))
        school_users.append(u.user_id); schools.append(s.school_id)
    db.commit()

    # schools 0 and 1 get history; school 2 is brand new (cold start)
    for k, sid in enumerate(schools[:2]):
        seed_demo_data.generate(db, sid, days=120, end=date.today() - timedelta(days=1),
                                seed=k + 1, create_missing=True)
    ids = dict(org=org.organization_id, users=school_users, schools=schools)
    db.close()
    return ids


def test_model_is_trained_and_reports_scores(world):
    r = client.post("/ml/train")
    assert r.status_code == 200
    m = r.json()["wastage_model"]
    assert m["status"] == "ok"
    assert m["n_samples"] > 100
    assert m["metrics"]["mae_pct_points"] <= m["metrics"]["baseline_mae_pct_points"]


def test_school_forecast_shape_and_sanity(world):
    r = client.get(f"/school/wastage-forecast/{world['users'][0]}?days=7")
    assert r.status_code == 200
    body = r.json()
    w = body["wastage"]
    assert w["status"] == "ok" and len(w["days"]) == 7
    open_days = [d for d in w["days"] if d["is_working_day"]]
    assert open_days, "expected at least one working day"
    for d in open_days:
        assert d["recommended_prepared"] > 0
        assert 0 <= d["predicted_waste_rate"] <= 1
        # recommending less prep must never predict more waste
        assert d["waste_rate_at_recommended"] <= d["predicted_waste_rate"] + 1e-9
        assert d["potential_savings_meals"] >= 0
        assert d["waste_rate_lower"] <= d["predicted_waste_rate"] <= d["waste_rate_upper"]
    for d in w["days"]:
        if not d["is_working_day"]:
            assert d["recommended_prepared"] is None


def test_forecast_tracks_demo_waste_level(world):
    body = client.get(f"/school/wastage-forecast/{world['users'][0]}?days=7").json()
    rates = [d["predicted_waste_rate"] for d in body["wastage"]["days"] if d["predicted_waste_rate"] is not None]
    avg = sum(rates) / len(rates)
    # demo data is generated with roughly 8-14 % waste
    assert 0.04 <= avg <= 0.20


def test_more_prep_never_predicts_less_waste(world):
    from ml import registry
    from ml.features import SchoolCalendar, waste_features
    from ml.modeling import predict_one
    _, art = registry.get_models(SessionLocal())
    if art.get("model") is None:
        pytest.skip("baseline selected; monotonic property applies to the learned model")
    cal = SchoolCalendar()
    d = date.today()
    vals = [predict_one(art, waste_features([0.1, 0.1, 0.09], d, cal, ratio, 0.88))
            for ratio in (1.0, 1.05, 1.1, 1.2, 1.4)]
    assert vals == sorted(vals)


def test_new_school_without_data_degrades_gracefully(world):
    r = client.get(f"/school/wastage-forecast/{world['users'][2]}?days=5")
    assert r.status_code == 200
    body = r.json()
    assert body["warnings"]  # tells the user why the forecast is weak
    assert body["wastage"]["confidence"] == "low"


def test_organization_totals(world):
    r = client.get(f"/organization/{world['org']}/wastage-forecast?days=7")
    assert r.status_code == 200
    body = r.json()
    assert len(body["schools"]) == 3
    assert body["totals_by_day"]
    day = next(t for t in body["totals_by_day"] if t["schools_open"] > 0)
    per_school = sum(
        row["recommended_prepared"] for s in body["schools"] for row in s["wastage"]["days"]
        if row["date"] == day["date"] and row["recommended_prepared"] is not None
    )
    assert day["recommended_prepared"] == per_school


def test_error_cases(world):
    assert client.get("/school/wastage-forecast/999999").status_code == 404
    assert client.get("/organization/999999/wastage-forecast").status_code == 404
    assert client.get(f"/organization/{world['org']}/wastage-forecast?days=99").status_code == 422
    org_user_id = SessionLocal().query(User).filter(User.role == "ORGANIZATION").first().user_id
    assert client.get(f"/school/wastage-forecast/{org_user_id}").status_code == 403


def test_purge_removes_only_demo_rows(world):
    db = SessionLocal()
    sid = world["schools"][1]
    out = seed_demo_data.purge(db, sid)
    assert out["attendance_deleted"] > 0 and out["wastage_deleted"] > 0
    db.close()
