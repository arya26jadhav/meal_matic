"""Spend split used when a purchase order is received. python -m pytest tests/test_procurement_flow.py"""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from procurement_flow import split_spend, marker


def test_split_is_proportional_and_sums_exactly():
    out = split_spend(10000.0, {1: 60000, 2: 30000, 3: 10000})
    assert out == {1: 6000.0, 2: 3000.0, 3: 1000.0}
    odd = split_spend(100.0, {1: 1, 2: 1, 3: 1})
    assert abs(sum(odd.values()) - 100.0) < 1e-9


def test_zero_weights_split_equally_and_empty_cases():
    assert split_spend(90.0, {1: 0, 2: 0, 3: 0}) == {1: 30.0, 2: 30.0, 3: 30.0}
    assert split_spend(0, {1: 5}) == {} and split_spend(50, {}) == {}


def test_marker_is_stable_for_idempotence():
    assert marker(7) == "Procurement order #7"
