"""
Loads and caches synthetic CSV data. Optionally reads from SQLite if DB_PATH is set.
"""

import os
from pathlib import Path
from functools import lru_cache

import pandas as pd

from src.metrics import compute_all_metrics, aggregate_by_portfolio

DATA_DIR = Path(os.getenv("DATA_DIR", "data"))
DB_PATH  = os.getenv("DB_PATH", "")   # set to sqlite:///liquidity.db to use DB


@lru_cache(maxsize=1)
def load_positions() -> pd.DataFrame:
    df = pd.read_csv(DATA_DIR / "sample_positions.csv", parse_dates=["as_of_date"])
    df["as_of_date"] = pd.to_datetime(df["as_of_date"])
    return compute_all_metrics(df)


@lru_cache(maxsize=1)
def load_limits() -> pd.DataFrame:
    return pd.read_csv(DATA_DIR / "sample_liquidity_limits.csv")


@lru_cache(maxsize=1)
def load_funding_rates() -> pd.DataFrame:
    return pd.read_csv(DATA_DIR / "sample_funding_rates.csv")


@lru_cache(maxsize=1)
def load_counterparties() -> pd.DataFrame:
    return pd.read_csv(DATA_DIR / "sample_counterparties.csv")


@lru_cache(maxsize=1)
def load_portfolio_summary() -> pd.DataFrame:
    positions = load_positions()
    limits = load_limits()
    summary = aggregate_by_portfolio(positions, limits)

    import numpy as np
    from src.risk_flags import assign_risk_flag_scalar
    summary["risk_flag"] = summary["utilization_rate"].apply(assign_risk_flag_scalar)
    return summary


def refresh_cache() -> None:
    """Call after uploading new scenario data to force a reload."""
    load_positions.cache_clear()
    load_limits.cache_clear()
    load_funding_rates.cache_clear()
    load_counterparties.cache_clear()
    load_portfolio_summary.cache_clear()


def filter_positions(
    df: pd.DataFrame,
    start_date=None,
    end_date=None,
    desks=None,
    products=None,
    counterparties=None,
    currencies=None,
    risk_levels=None,
    portfolio_summary: pd.DataFrame = None,
) -> pd.DataFrame:
    mask = pd.Series([True] * len(df), index=df.index)

    if start_date:
        mask &= df["as_of_date"] >= pd.to_datetime(start_date)
    if end_date:
        mask &= df["as_of_date"] <= pd.to_datetime(end_date)
    if desks:
        mask &= df["desk"].isin(desks)
    if products:
        mask &= df["product_type"].isin(products)
    if counterparties:
        mask &= df["counterparty"].isin(counterparties)
    if currencies:
        mask &= df["currency"].isin(currencies)

    filtered = df[mask].copy()

    if risk_levels and portfolio_summary is not None:
        risky_ports = portfolio_summary[portfolio_summary["risk_flag"].isin(risk_levels)]["portfolio_id"]
        filtered = filtered[filtered["portfolio_id"].isin(risky_ports)]

    return filtered
