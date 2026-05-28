"""
Core financial metric calculations for liquidity and resource management.
All functions accept pandas Series or scalars and return the same type.
"""

import pandas as pd
import numpy as np


# ── Position-level metrics ────────────────────────────────────────────────────

def liquidity_usage(market_value: pd.Series, liquidity_weight: pd.Series) -> pd.Series:
    return market_value * liquidity_weight


def collateral_adjusted_value(market_value: pd.Series, haircut: pd.Series) -> pd.Series:
    return market_value * (1 - haircut)


def daily_funding_cost(notional: pd.Series, funding_rate: pd.Series) -> pd.Series:
    return notional * funding_rate / 365


def annual_funding_cost(notional: pd.Series, funding_rate: pd.Series) -> pd.Series:
    return notional * funding_rate


def overborrow_amount(notional: pd.Series, collateral_adj_value: pd.Series) -> pd.Series:
    return (notional - collateral_adj_value).clip(lower=0)


def collateral_efficiency_score(
    collateral_adj_value: pd.Series, ann_funding_cost: pd.Series
) -> pd.Series:
    """Higher is better: more collateral value generated per dollar of funding cost."""
    return collateral_adj_value / ann_funding_cost.replace(0, np.nan)


# ── Portfolio / desk aggregates ───────────────────────────────────────────────

def utilization_rate(total_liquidity_usage: float, liquidity_limit: float) -> float:
    if liquidity_limit == 0:
        return np.nan
    return total_liquidity_usage / liquidity_limit


def compute_all_metrics(df: pd.DataFrame) -> pd.DataFrame:
    """
    Adds calculated columns to a positions DataFrame in place (returns copy).
    Expected input columns: market_value, notional, haircut, funding_rate,
                            liquidity_weight
    """
    out = df.copy()
    out["liquidity_usage"]           = liquidity_usage(out["market_value"], out["liquidity_weight"])
    out["collateral_adjusted_value"] = collateral_adjusted_value(out["market_value"], out["haircut"])
    out["daily_funding_cost"]        = daily_funding_cost(out["notional"], out["funding_rate"])
    out["annual_funding_cost"]       = annual_funding_cost(out["notional"], out["funding_rate"])
    out["overborrow_amount"]         = overborrow_amount(out["notional"], out["collateral_adjusted_value"])
    out["collateral_efficiency"]     = collateral_efficiency_score(
        out["collateral_adjusted_value"], out["annual_funding_cost"]
    )
    return out


def aggregate_by_portfolio(df: pd.DataFrame, limits: pd.DataFrame) -> pd.DataFrame:
    """
    Aggregates position-level metrics to portfolio level and joins limits
    to compute utilization_rate and risk_flag.
    """
    agg = (
        df.groupby(["desk", "portfolio_id"])
        .agg(
            total_market_value      = ("market_value",            "sum"),
            total_notional          = ("notional",                "sum"),
            total_liquidity_usage   = ("liquidity_usage",         "sum"),
            total_funding_cost      = ("annual_funding_cost",     "sum"),
            total_overborrow        = ("overborrow_amount",       "sum"),
            avg_haircut             = ("haircut",                 "mean"),
            avg_funding_rate        = ("funding_rate",            "mean"),
            position_count          = ("position_id",             "count"),
        )
        .reset_index()
    )

    merged = agg.merge(
        limits[["desk", "portfolio_id", "liquidity_limit", "funding_limit", "risk_threshold"]],
        on=["desk", "portfolio_id"],
        how="left",
    )
    merged["liquidity_limit"] = merged["liquidity_limit"].fillna(1e9)
    merged["utilization_rate"] = merged["total_liquidity_usage"] / merged["liquidity_limit"]
    return merged
