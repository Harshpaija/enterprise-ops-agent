import pytest
from app.tools.analytics import compute_summary_stats, calculate_sla_penalties


def test_compute_summary_stats_basic():
    rows = [
        {"region": "North", "total_revenue": 100.0},
        {"region": "North", "total_revenue": 200.0},
        {"region": "South", "total_revenue": 300.0},
        {"region": "South", "total_revenue": 400.0},
    ]
    res = compute_summary_stats(rows, metric_col="total_revenue", group_col="region")

    assert res["overall"]["sum"] == 1000.0
    assert res["overall"]["mean"] == 250.0
    assert res["overall"]["median"] == 250.0
    assert res["overall"]["min"] == 100.0
    assert res["overall"]["max"] == 400.0
    assert res["overall"]["count"] == 4

    groups = {g["region"]: g for g in res["groups"]}
    assert groups["North"]["sum"] == 300.0
    assert groups["North"]["percentage_share"] == 30.0
    assert groups["South"]["sum"] == 700.0
    assert groups["South"]["percentage_share"] == 70.0


def test_compute_summary_stats_empty():
    res = compute_summary_stats([], metric_col="total_revenue")
    assert res["overall"]["sum"] == 0.0
    assert res["overall"]["count"] == 0


def test_calculate_sla_penalties_within_grace_period():
    # Grace period = 1 day, delay = 1 -> delay not strictly > 1, so no penalty
    rows = [
        {
            "vendor_name": "Apex Logistics",
            "quarter": "Q1",
            "delay_days": 1,
            "total_revenue": 5000.0
        }
    ]
    rules = [
        {
            "vendor_name": "Apex Logistics",
            "grace_period_days": 1,
            "penalty_pct": 5.0,
            "quarterly_cap": 15000.0
        }
    ]
    res = calculate_sla_penalties(rows, rules)
    assert res["total_claimable_amount"] == 0.0
    assert res["total_eligible_orders"] == 0


def test_calculate_sla_penalties_exceeding_grace_period():
    # Grace period = 1 day, delay = 3 -> eligible
    rows = [
        {
            "vendor_name": "Apex Logistics",
            "quarter": "Q1",
            "delay_days": 3,
            "total_revenue": 10000.0
        }
    ]
    rules = [
        {
            "vendor_name": "Apex Logistics",
            "grace_period_days": 1,
            "penalty_pct": 5.0,
            "quarterly_cap": 15000.0
        }
    ]
    res = calculate_sla_penalties(rows, rules)
    # 5% of 10000 = 500
    assert res["total_claimable_amount"] == 500.0
    assert res["total_eligible_orders"] == 1
    assert res["total_affected_revenue"] == 10000.0


def test_calculate_sla_penalties_quarterly_cap_enforcement():
    # SwiftFreight: grace = 0 days, penalty = 7.5%, cap = $20,000
    # Revenue = $400,000 -> raw penalty = $30,000, capped at $20,000
    rows = [
        {
            "vendor_name": "SwiftFreight",
            "quarter": "Q2",
            "delay_days": 2,
            "total_revenue": 400000.0
        }
    ]
    rules = [
        {
            "vendor_name": "SwiftFreight",
            "grace_period_days": 0,
            "penalty_pct": 7.5,
            "quarterly_cap": 20000.0
        }
    ]
    res = calculate_sla_penalties(rows, rules)
    assert res["total_raw_amount"] == 30000.0
    assert res["total_claimable_amount"] == 20000.0
    assert res["vendor_breakdown"][0]["is_capped"] is True
