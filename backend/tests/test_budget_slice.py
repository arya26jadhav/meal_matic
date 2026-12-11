"""Budget slicing: (allocated - net spent) x plan service days / remaining service days.
Pure Python, no database:  python -m pytest tests/test_budget_slice.py"""
import os, sys
from datetime import date
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from optimization import budget_slice as B


def weekdays(d):            # Mon-Fri school
    return d.weekday() < 5


def line(amount=60000.0, kind="monthly", start=date(2026, 11, 1), end=date(2026, 11, 30), bid=1, sid=7):
    return B.BudgetLine(bid, sid, start, end, amount, kind)


MON = date(2026, 11, 2)                 # a Monday
FRI = date(2026, 11, 6)


def test_service_days_not_calendar_days():
    # Nov 2026 has 21 weekdays. A 5-day week gets 5/21 of the money, not 7/30.
    d = B.slice_for(line(), [], MON, date(2026, 11, 8), weekdays)
    assert d.plan_service_days == 5
    assert d.remaining_service_days == 21 - 0           # Nov 2 is the 1st weekday; Nov 1 is a Sunday
    assert abs(d.slice - 60000 * 5 / 21) < 0.01


def test_holiday_in_calendar_is_not_service_day():
    closed = {date(2026, 11, 4)}
    d = B.slice_for(line(), [], MON, date(2026, 11, 8), lambda x: weekdays(x) and x not in closed)
    assert d.plan_service_days == 4 and d.remaining_service_days == 20
    assert abs(d.slice - 60000 * 4 / 20) < 0.01


def test_spend_already_done_reduces_slice():
    tx = [(date(2026, 11, 1), "spend", 30000)]
    d = B.slice_for(line(), tx, MON, date(2026, 11, 8), weekdays)
    assert d.net_spent == 30000 and d.remaining == 30000
    assert abs(d.slice - 30000 * 5 / 21) < 0.01


def test_refund_adds_back_and_adjustment_ignored():
    tx = [(date(2026, 11, 1), "spend", 20000), (date(2026, 11, 1), "refund", 5000),
          (date(2026, 11, 1), "adjustment", 99999)]
    assert B.net_spent(tx, MON) == (15000.0, 0)


def test_transactions_on_or_after_plan_start_not_counted_and_flagged():
    tx = [(MON, "spend", 1000), (date(2026, 11, 20), "spend", 1000)]
    spent, later = B.net_spent(tx, MON)
    assert spent == 0 and later == 2
    d = B.slice_for(line(), tx, MON, date(2026, 11, 8), weekdays)
    assert d.ignored_future_transactions == 2 and B.warnings_for([d])


def test_carry_over_underspend_grows_next_slice_and_overspend_shrinks_it():
    base = B.slice_for(line(), [], MON, date(2026, 11, 8), weekdays)
    # week 1 cost only 1000 of its 14,285 slice -> week 2 starts on Nov 9 with more money per remaining day
    wk2 = date(2026, 11, 9)
    under = B.slice_for(line(), [(FRI, "spend", 1000)], wk2, date(2026, 11, 15), weekdays)
    over = B.slice_for(line(), [(FRI, "spend", 30000)], wk2, date(2026, 11, 15), weekdays)
    even = B.slice_for(line(), [(FRI, "spend", base.slice)], wk2, date(2026, 11, 15), weekdays)
    assert under.slice > even.slice > over.slice
    assert abs(even.slice - base.slice) < 0.01           # spending exactly the slice keeps the pace


def test_overspent_budget_gives_zero_and_warns():
    d = B.slice_for(line(), [(date(2026, 11, 1), "spend", 70000)], MON, date(2026, 11, 8), weekdays)
    assert d.slice == 0 and d.remaining < 0
    assert any("already spent" in w for w in B.warnings_for([d]))


def test_daily_budget_is_a_rate_per_service_day():
    d = B.slice_for(line(amount=2000, kind="daily"), [], MON, date(2026, 11, 8), weekdays)
    assert d.allocated == 2000 * 21
    assert abs(d.slice - 2000 * 5) < 0.01                # 5 service days x Rs 2000
    spent = B.slice_for(line(amount=2000, kind="daily"), [(date(2026, 11, 1), "spend", 10000)],
                        MON, date(2026, 11, 8), weekdays)
    assert spent.slice < d.slice


def test_last_week_gets_all_remaining_money():
    last = date(2026, 11, 23)
    d = B.slice_for(line(), [(date(2026, 11, 20), "spend", 45000)], last, date(2026, 11, 30), weekdays)
    assert d.plan_service_days == d.remaining_service_days == 6
    assert abs(d.slice - 15000) < 0.01


def test_plan_outside_period_or_all_closed_gives_nothing():
    assert B.slice_for(line(), [], date(2026, 12, 1), date(2026, 12, 7), weekdays) is None
    assert B.slice_for(line(), [], MON, date(2026, 11, 8), lambda d: False) is None


def test_plan_crossing_two_periods_adds_both_slices():
    nov = line(bid=1, start=date(2026, 11, 1), end=date(2026, 11, 30))
    dec = line(bid=2, start=date(2026, 12, 1), end=date(2026, 12, 31))
    per, det = B.slices_by_school([nov, dec], {}, date(2026, 11, 26), date(2026, 12, 4), lambda sid: weekdays)
    assert len(det) == 2 and abs(per[7] - sum(d.slice for d in det)) < 1e-9
    nov_d = [d for d in det if d.budget_id == 1][0]
    assert nov_d.plan_service_days == 3 and nov_d.remaining_service_days == 3   


def test_plan_longer_than_remaining_never_exceeds_remaining_money():
    d = B.slice_for(line(), [(date(2026, 11, 1), "spend", 10000)], MON, date(2026, 11, 30), weekdays)
    assert d.slice <= d.remaining + 1e-9
