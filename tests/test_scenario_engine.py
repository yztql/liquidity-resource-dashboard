"""
Unit tests for src/scenario_engine.py
"""

import io
import pandas as pd
import pytest

from src.scenario_engine import (
    apply_stress,
    compare_scenario,
    validate_scenario_csv,
    REQUIRED_COLUMNS,
)


VALID_ROW = {
    "desk": "Repo Desk",
    "product_type": "Repo",
    "market_value": 10_000_000,
    "notional": 9_800_000,
    "haircut": 0.05,
    "funding_rate": 0.055,
    "liquidity_weight": 0.95,
    "maturity_days": 7,
}


def _make_csv(rows: list[dict]) -> bytes:
    df = pd.DataFrame(rows)
    return df.to_csv(index=False).encode("utf-8")


def test_validate_valid_csv():
    csv_bytes = _make_csv([VALID_ROW])
    valid, msg, df = validate_scenario_csv(csv_bytes)
    assert valid is True
    assert msg == ""
    assert len(df) == 1


def test_validate_missing_column():
    bad = {k: v for k, v in VALID_ROW.items() if k != "notional"}
    valid, msg, df = validate_scenario_csv(_make_csv([bad]))
    assert valid is False
    assert "notional" in msg


def test_validate_non_numeric():
    bad = {**VALID_ROW, "market_value": "not_a_number"}
    valid, msg, df = validate_scenario_csv(_make_csv([bad]))
    assert valid is False


def test_validate_haircut_out_of_range():
    bad = {**VALID_ROW, "haircut": 1.5}
    valid, msg, df = validate_scenario_csv(_make_csv([bad]))
    assert valid is False
    assert "haircut" in msg.lower()


def test_validate_negative_funding_rate():
    bad = {**VALID_ROW, "funding_rate": -0.01}
    valid, msg, df = validate_scenario_csv(_make_csv([bad]))
    assert valid is False


def test_compare_scenario_higher_usage():
    base = pd.DataFrame([VALID_ROW])
    scenario = pd.DataFrame([{**VALID_ROW, "market_value": 20_000_000, "notional": 19_000_000}])
    result = compare_scenario(base, scenario, liquidity_limit=1e9)
    assert result.scen_liquidity_usage > result.base_liquidity_usage
    assert result.delta_liquidity > 0


def test_compare_scenario_risk_flag_high():
    # Fill limit nearly to High Risk
    big = {**VALID_ROW, "market_value": 920_000_000, "liquidity_weight": 1.0}
    base     = pd.DataFrame([VALID_ROW])
    scenario = pd.DataFrame([big])
    result   = compare_scenario(base, scenario, liquidity_limit=1_000_000_000)
    assert result.scen_risk_flag == "High Risk"


def test_compare_scenario_recommendation_not_empty():
    base     = pd.DataFrame([VALID_ROW])
    scenario = pd.DataFrame([VALID_ROW])
    result   = compare_scenario(base, scenario)
    assert len(result.recommendation) > 0


def test_apply_stress_market_value_shock():
    df      = pd.DataFrame([VALID_ROW])
    shocked = apply_stress(df, mv_shock_pct=0.10)
    expected_mv = VALID_ROW["market_value"] * 0.90
    assert shocked["market_value"].iloc[0] == pytest.approx(expected_mv)


def test_apply_stress_haircut_shock():
    df      = pd.DataFrame([VALID_ROW])
    shocked = apply_stress(df, haircut_shock=0.05)
    expected_hc = min(VALID_ROW["haircut"] + 0.05, 1.0)
    assert shocked["haircut"].iloc[0] == pytest.approx(expected_hc)


def test_apply_stress_rate_shock():
    df      = pd.DataFrame([VALID_ROW])
    shocked = apply_stress(df, rate_shock_bps=100)
    expected = VALID_ROW["funding_rate"] + 0.01
    assert shocked["funding_rate"].iloc[0] == pytest.approx(expected)


def test_apply_stress_haircut_capped_at_one():
    df      = pd.DataFrame([{**VALID_ROW, "haircut": 0.95}])
    shocked = apply_stress(df, haircut_shock=0.20)
    assert shocked["haircut"].iloc[0] <= 1.0
