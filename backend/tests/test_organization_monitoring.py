import os
import sys
from datetime import date, timedelta
from types import SimpleNamespace

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from government_monitoring import _load_orgs, _org_status, _org_summary


def organization_data(performance_rows, *, has_enrollment=True):
    school = SimpleNamespace(school_id=1, school_name="Test School", unit_id=None)
    return SimpleNamespace(
        schools={1: school},
        students={1: 249},
        student_school_ids={1} if has_enrollment else set(),
        deliveries={},
        perf_rows={1: performance_rows},
        sat={},
    )


def organization(status="ACTIVE"):
    return SimpleNamespace(
        organization_id=10,
        organization_name="Test Organization",
        organization_type="NGO",
        status=status,
        organization_contact=None,
        contact_person_contact=None,
        organization_email=None,
        contact_person_email=None,
        contact_person_name=None,
        address="Nagpur, Nagpur, Maharashtra, India",
    )


def assignments():
    return [SimpleNamespace(school_id=1, operation_start_date=date.today())]


def test_org_summary_uses_latest_completed_scores_and_distinct_metrics():
    completed = SimpleNamespace(
        period_end=date.today() - timedelta(days=1),
        nutrition_score=70,
        quality_score=80,
        overall_score=85,
    )
    future = SimpleNamespace(
        period_end=date.today() + timedelta(days=1),
        nutrition_score=75,
        quality_score=80,
        overall_score=82.5,
    )

    result = _org_summary(
        {}, organization_data([completed, future]), organization(), assignments()
    )

    assert result["nutritionCompliance"] == 70
    assert result["compliance"] == 80
    assert result["performance"] == 85
    assert result["students"] == 249
    assert result["address"] == "Nagpur, Maharashtra, India"


def test_org_summary_leaves_unrecorded_metrics_unavailable():
    future = SimpleNamespace(
        period_end=date.today() + timedelta(days=1),
        nutrition_score=75,
        quality_score=80,
        overall_score=82.5,
    )

    result = _org_summary(
        {}, organization_data([future], has_enrollment=False), organization(), assignments()
    )

    assert result["nutritionCompliance"] is None
    assert result["compliance"] is None
    assert result["performance"] is None
    assert result["onTimeDelivery"] is None
    assert result["satisfaction"] is None
    assert result["students"] is None


def test_org_status_preserves_other_statuses_for_counting():
    assert _org_status(organization("ACTIVE")) == "Active"
    assert _org_status(organization("Pending Verification")) == "Pending Verification"
    assert _org_status(organization("Suspended")) == "Suspended"
    assert _org_status(organization("demo_seed")) == "Pending Verification"


def test_org_summary_marks_demo_records():
    demo = organization("demo_seed")
    result = _org_summary({}, organization_data([]), demo, assignments())

    assert result["isDemo"] is True
    assert result["compliance"] is None


def test_org_loader_includes_demo_orgs_and_demo_school_assignments(monkeypatch):
    import government_monitoring as monitoring

    demo_org = organization("demo_seed")
    demo_org.organization_id = 21
    demo_school = SimpleNamespace(school_id=101)
    assignment = SimpleNamespace(school_id=101)
    scope_schools = []

    class Query:
        def __init__(self):
            self.filters = []

        def filter(self, *criteria):
            self.filters.extend(str(item) for item in criteria)
            return self

        def order_by(self, *_):
            return self

        def all(self):
            return [demo_org]

    class Database:
        def __init__(self):
            self.org_query = Query()

        def query(self, model):
            assert model is monitoring.Organization
            return self.org_query

    db = Database()

    def scoped_schools(_db, _scope_ids, *, include_demo=False):
        scope_schools.append(include_demo)
        return [demo_school]

    monkeypatch.setattr(monitoring, "_scoped_schools", scoped_schools)
    monkeypatch.setattr(monitoring, "Data", lambda *_args, **_kwargs: SimpleNamespace(schools={}))
    monkeypatch.setattr(monitoring, "_org_assignments", lambda *_args: {21: [assignment]})

    _data, by_org, orgs = _load_orgs(db, {}, {1})

    assert scope_schools == [True]
    assert orgs == [demo_org]
    assert by_org[21] == [assignment]
    assert all("organization.status" not in clause.lower() for clause in db.org_query.filters)
