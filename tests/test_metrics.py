"""
Unit tests for src/metrics.py
"""

import numpy as np
import pandas as pd
import pytest

from src.metrics import (
    annual_funding_cost,
    collateral_adjusted_value,
    collateral_efficiency_score,
    daily_funding_cost,
    liquidity_usage,
    overborrow_amount,
    utilization_rate,
    compute_all_metrics,
)


@pytest.fixture
def sample_row():
    return pd.DataFrame([{
        "position_id":     "POS-00001",
        "market_value":    10_000_000.0,
        "notional":        9_800_000.0,
        "haircut":         0.05,
        "funding_rate":    0.055,
        "liquidity_weight":0.95,
        "as_of_date":      "2024-01-15",
        "desk":            "Repo Desk",
        "portfolio_id":    "PORT-100",
        "product_type":    "Repo",
        "security_id":     "SEC-12345",
        "counterparty":    "JPMorgan",
        "currency":        "USD",
        "maturity_days":   7,
        "collateral_type": "Government",
        "region":          "NA",
    }])


def test_liquidity_usage(sample_row):
    result = liquidity_usage(sample_row["market_value"], sample_row["liquidity_weight"])
    assert result.iloc[0] == pytest.approx(10_000_000 * 0.95)


def test_collateral_adjusted_value(sample_row):
    result = collateral_adjusted_value(sample_row["market_value"], sample_row["haircut"])
    assert result.iloc[0] == pytest.approx(10_000_000 * 0.95)


def test_daily_funding_cost(sample_row):
    result = daily_funding_cost(sample_row["notional"], sample_row["funding_rate"])
    expected = 9_800_000 * 0.055 / 365
    assert result.iloc[0] == pytest.approx(expected, rel=1e-6)


def test_annual_funding_cost(sample_row):
    result = annual_funding_cost(sample_row["notional"], sample_row["funding_rate"])
    assert result.iloc[0] == pytest.approx(9_800_000 * 0.055)


def test_overborrow_no_excess(sample_row):
    # notional=9.8M, CAV=9.5M  → overborrow = 9.8M - 9.5M = 0.3M
    cav    = collateral_adjusted_value(sample_row["market_value"], sample_row["haircut"])
    result = overborrow_amount(sample_row["notional"], cav)
    assert result.iloc[0] == pytest.approx(9_800_000 - 9_500_000)


def test_overborrow_no_negative():
    df = pd.DataFrame({"notional": [5e6], "collateral_adj_value": [8e6]})
    result = overborrow_amount(df["notional"], df["collateral_adj_value"])
    assert result.iloc[0] == 0.0


def test_utilization_rate():
    assert utilization_rate(750_000_000, 1_000_000_000) == pytest.approx(0.75)


def test_utilization_rate_zero_limit():
    assert np.isnan(utilization_rate(1e6, 0))


def test_collateral_efficiency_score(sample_row):
    cav      = collateral_adjusted_value(sample_row["market_value"], sample_row["haircut"])
    ann_cost = annual_funding_cost(sample_row["notional"], sample_row["funding_rate"])
    result   = collateral_efficiency_score(cav, ann_cost)
    assert result.iloc[0] == pytest.approx(9_500_000 / (9_800_000 * 0.055))


def test_compute_all_metrics_columns(sample_row):
    out = compute_all_metrics(sample_row)
    for col in ["liquidity_usage", "collateral_adjusted_value",
                "daily_funding_cost", "annual_funding_cost",
                "overborrow_amount", "collateral_efficiency"]:
        assert col in out.columns, f"Missing column: {col}"


def test_compute_all_metrics_values(sample_row):
    out = compute_all_metrics(sample_row)
    assert out["liquidity_usage"].iloc[0]  == pytest.approx(9_500_000)
    assert out["overborrow_amount"].iloc[0] >= 0
