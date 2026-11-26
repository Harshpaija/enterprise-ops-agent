from typing import Any, Dict, List, Optional
import numpy as np
import pandas as pd


def compute_summary_stats(
    rows: List[Dict[str, Any]],
    metric_col: str,
    group_col: Optional[str] = None
) -> Dict[str, Any]:
    """
    Computes exact deterministic statistics (sum, mean, median, min, max, count,
    and group percentage shares) using pandas.
    """
    if not rows:
        return {
            "error": "No data rows provided for analysis",
            "metric_col": metric_col,
            "overall": {
                "sum": 0.0,
                "mean": 0.0,
                "median": 0.0,
                "min": 0.0,
                "max": 0.0,
                "count": 0
            },
            "groups": []
        }

    df = pd.DataFrame(rows)

    if metric_col not in df.columns:
        return {
            "error": f"Metric column '{metric_col}' not found in data",
            "available_columns": list(df.columns)
        }

    # Coerce to numeric
    df[metric_col] = pd.to_numeric(df[metric_col], errors="coerce").fillna(0.0)

    overall_sum = float(df[metric_col].sum())
    overall_stats = {
        "sum": round(overall_sum, 2),
        "mean": round(float(df[metric_col].mean()), 2),
        "median": round(float(df[metric_col].median()), 2),
        "min": round(float(df[metric_col].min()), 2),
        "max": round(float(df[metric_col].max()), 2),
        "count": int(df[metric_col].count())
    }

    group_results = []
    if group_col and group_col in df.columns:
        grouped = df.groupby(group_col)[metric_col].agg(["sum", "mean", "median", "min", "max", "count"]).reset_index()
        for _, r in grouped.iterrows():
            g_sum = float(r["sum"])
            share_pct = round((g_sum / overall_sum * 100), 2) if overall_sum > 0 else 0.0
            group_results.append({
                str(group_col): str(r[group_col]),
                "sum": round(g_sum, 2),
                "mean": round(float(r["mean"]), 2),
                "median": round(float(r["median"]), 2),
                "min": round(float(r["min"]), 2),
                "max": round(float(r["max"]), 2),
                "count": int(r["count"]),
                "percentage_share": share_pct
            })

    return {
        "metric_col": metric_col,
        "group_col": group_col,
        "overall": overall_stats,
        "groups": group_results
    }


def calculate_sla_penalties(
    shipment_rows: List[Dict[str, Any]],
    sla_rules: List[Dict[str, Any]]
) -> Dict[str, Any]:
    """
    Computes deterministic SLA breach penalties per vendor and operating quarter:
    1. Filters shipments exceeding grace period (delay_days > grace_period_days).
    2. Computes raw_penalty = sum(total_revenue * (penalty_pct / 100)) per vendor per quarter.
    3. Applies capped_penalty = min(raw_penalty, quarterly_cap).
    4. Aggregates totals across all vendors.
    """
    if not shipment_rows:
        return {
            "vendor_breakdown": [],
            "total_claimable_amount": 0.0,
            "total_raw_amount": 0.0,
            "total_eligible_orders": 0,
            "total_affected_revenue": 0.0,
            "message": "No shipment rows provided."
        }

    df = pd.DataFrame(shipment_rows)

    # Ensure required columns exist
    for col in ["delay_days", "total_revenue"]:
        if col in df.columns:
            df[col] = pd.to_numeric(df[col], errors="coerce").fillna(0.0)
        else:
            df[col] = 0.0

    if "quarter" not in df.columns:
        df["quarter"] = "All"

    # Normalize vendor rule index
    # sla_rules: list of dicts with keys: vendor_name, grace_period_days, penalty_pct, quarterly_cap
    rule_map = {}
    for rule in sla_rules:
        name_key = str(rule.get("vendor_name", "")).strip().lower()
        rule_map[name_key] = {
            "vendor_name": rule.get("vendor_name"),
            "grace_period_days": int(rule.get("grace_period_days", 0)),
            "penalty_pct": float(rule.get("penalty_pct", 0.0)),
            "quarterly_cap": float(rule.get("quarterly_cap", 0.0))
        }

    vendor_col = "vendor_name" if "vendor_name" in df.columns else "vendor_id"

    vendor_quarter_breakdown = []
    total_claimable = 0.0
    total_raw = 0.0
    total_orders_penalized = 0
    total_revenue_affected = 0.0

    # Group by vendor and quarter
    for (v_val, q_val), group_df in df.groupby([vendor_col, "quarter"]):
        v_name = str(v_val).strip()
        v_key = v_name.lower()

        # Find matching rule
        matched_rule = rule_map.get(v_key)
        if not matched_rule:
            # Fallback partial match
            for k, r in rule_map.items():
                if k in v_key or v_key in k:
                    matched_rule = r
                    break

        if not matched_rule:
            # Default fallback if rule not found
            grace_period = 0
            penalty_pct = 5.0
            cap = 10000.0
        else:
            grace_period = matched_rule["grace_period_days"]
            penalty_pct = matched_rule["penalty_pct"]
            cap = matched_rule["quarterly_cap"]

        # Filter orders where delay_days > grace_period
        eligible_orders = group_df[group_df["delay_days"] > grace_period]
        eligible_count = int(len(eligible_orders))
        affected_rev = float(eligible_orders["total_revenue"].sum())

        raw_penalty = round(affected_rev * (penalty_pct / 100.0), 2)
        capped_penalty = min(raw_penalty, cap)
        is_capped = raw_penalty > cap

        total_claimable += capped_penalty
        total_raw += raw_penalty
        total_orders_penalized += eligible_count
        total_revenue_affected += affected_rev

        vendor_quarter_breakdown.append({
            "vendor_name": matched_rule["vendor_name"] if matched_rule else v_name,
            "quarter": str(q_val),
            "grace_period_days": grace_period,
            "penalty_percentage": penalty_pct,
            "quarterly_cap": cap,
            "eligible_delayed_orders": eligible_count,
            "affected_revenue": round(affected_rev, 2),
            "raw_penalty": round(raw_penalty, 2),
            "capped_penalty": round(capped_penalty, 2),
            "is_capped": is_capped
        })

    return {
        "vendor_breakdown": vendor_quarter_breakdown,
        "total_claimable_amount": round(total_claimable, 2),
        "total_raw_amount": round(total_raw, 2),
        "total_eligible_orders": total_orders_penalized,
        "total_affected_revenue": round(total_revenue_affected, 2)
    }
