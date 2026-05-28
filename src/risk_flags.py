"""
Risk flag assignment and breach detection.
"""

import pandas as pd


def assign_risk_flag(utilization_rate: pd.Series) -> pd.Series:
    """Returns 'High Risk', 'Medium Risk', or 'Low Risk' per row."""
    import numpy as np
    conditions = [
        utilization_rate >= 0.90,
        utilization_rate >= 0.75,
    ]
    choices = ["High Risk", "Medium Risk"]
    return pd.Series(
        np.select(conditions, choices, default="Low Risk"),
        index=utilization_rate.index,
        name="risk_flag",
    )


def assign_risk_flag_scalar(utilization_rate: float) -> str:
    if utilization_rate >= 0.90:
        return "High Risk"
    if utilization_rate >= 0.75:
        return "Medium Risk"
    return "Low Risk"


RISK_COLORS = {
    "High Risk":   "#d9534f",
    "Medium Risk": "#f0ad4e",
    "Low Risk":    "#5cb85c",
}


def flag_breaching_portfolios(portfolio_df: pd.DataFrame) -> pd.DataFrame:
    """Returns rows where utilization_rate >= risk_threshold (or 0.90 as fallback)."""
    threshold = portfolio_df.get("risk_threshold", 0.90)
    mask = portfolio_df["utilization_rate"] >= threshold
    return portfolio_df[mask].copy()


def stress_risk_flag(
    df: pd.DataFrame,
    haircut_shock: float = 0.0,
    rate_shock_bps: float = 0.0,
    mv_shock_pct: float = 0.0,
    limit_reduction_pct: float = 0.0,
) -> pd.DataFrame:
    """
    Applies stress shocks to a position-level DataFrame and returns
    updated liquidity_usage, funding_cost, overborrow, and risk_flag.
    """
    from src.metrics import compute_all_metrics, aggregate_by_portfolio

    shocked = df.copy()
    shocked["market_value"]  = shocked["market_value"]  * (1 - mv_shock_pct)
    shocked["haircut"]       = (shocked["haircut"] + haircut_shock).clip(upper=1.0)
    shocked["funding_rate"]  = shocked["funding_rate"] + (rate_shock_bps / 10_000)

    shocked = compute_all_metrics(shocked)

    # Reconstruct a synthetic limits frame with reduced limits
    synthetic_limits = (
        shocked.groupby(["desk", "portfolio_id"])["liquidity_usage"]
        .sum()
        .reset_index()
        .rename(columns={"liquidity_usage": "base_usage"})
    )
    synthetic_limits["liquidity_limit"] = (
        synthetic_limits["base_usage"] / 0.75
    ) * (1 - limit_reduction_pct)
    synthetic_limits["funding_limit"]   = synthetic_limits["liquidity_limit"] * 0.3
    synthetic_limits["risk_threshold"]  = 0.90

    return shocked, synthetic_limits
