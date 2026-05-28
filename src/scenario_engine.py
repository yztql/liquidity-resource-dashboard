"""
What-if scenario engine: validates uploaded CSV, compares base vs scenario,
and generates recommendation text.
"""

import io
from dataclasses import dataclass, field
from typing import Optional

import numpy as np
import pandas as pd

REQUIRED_COLUMNS = {
    "desk", "product_type", "market_value", "notional",
    "haircut", "funding_rate", "liquidity_weight", "maturity_days",
}

NUMERIC_COLUMNS = ["market_value", "notional", "haircut", "funding_rate",
                   "liquidity_weight", "maturity_days"]


@dataclass
class ScenarioResult:
    base_liquidity_usage: float
    scen_liquidity_usage: float
    base_funding_cost: float
    scen_funding_cost: float
    base_overborrow: float
    scen_overborrow: float
    base_utilization: float
    scen_utilization: float
    base_risk_flag: str
    scen_risk_flag: str
    delta_liquidity: float = field(init=False)
    delta_funding: float = field(init=False)
    delta_overborrow: float = field(init=False)
    delta_utilization: float = field(init=False)
    recommendation: str = ""

    def __post_init__(self):
        self.delta_liquidity   = self.scen_liquidity_usage - self.base_liquidity_usage
        self.delta_funding     = self.scen_funding_cost    - self.base_funding_cost
        self.delta_overborrow  = self.scen_overborrow      - self.base_overborrow
        self.delta_utilization = self.scen_utilization     - self.base_utilization


def validate_scenario_csv(content: bytes) -> tuple[bool, str, Optional[pd.DataFrame]]:
    """
    Returns (is_valid, error_message, dataframe).
    content: raw bytes from dcc.Upload (already base64-decoded by caller).
    """
    try:
        df = pd.read_csv(io.StringIO(content.decode("utf-8")))
    except Exception as e:
        return False, f"Could not parse CSV: {e}", None

    missing = REQUIRED_COLUMNS - set(df.columns)
    if missing:
        return False, f"Missing required columns: {sorted(missing)}", None

    for col in NUMERIC_COLUMNS:
        try:
            df[col] = pd.to_numeric(df[col], errors="raise")
        except (ValueError, TypeError):
            return False, f"Column '{col}' must be numeric.", None

    if (df["haircut"] < 0).any() or (df["haircut"] > 1).any():
        return False, "haircut must be between 0 and 1.", None
    if (df["funding_rate"] < 0).any():
        return False, "funding_rate must be non-negative.", None
    if (df["liquidity_weight"] < 0).any() or (df["liquidity_weight"] > 1).any():
        return False, "liquidity_weight must be between 0 and 1.", None

    return True, "", df


def _apply_metrics(df: pd.DataFrame) -> dict:
    liq_usage  = (df["market_value"] * df["liquidity_weight"]).sum()
    cav        = df["market_value"] * (1 - df["haircut"])
    overborrow = (df["notional"] - cav).clip(lower=0).sum()
    funding    = (df["notional"] * df["funding_rate"]).sum()
    return {
        "liquidity_usage": liq_usage,
        "funding_cost":    funding,
        "overborrow":      overborrow,
    }


def _risk_flag(utilization: float) -> str:
    if utilization >= 0.90:
        return "High Risk"
    if utilization >= 0.75:
        return "Medium Risk"
    return "Low Risk"


def _build_recommendation(result: ScenarioResult) -> str:
    lines = []
    util_pct_base = result.base_utilization * 100
    util_pct_scen = result.scen_utilization * 100

    if result.scen_risk_flag != result.base_risk_flag:
        lines.append(
            f"This scenario moves the portfolio from {result.base_risk_flag} to "
            f"{result.scen_risk_flag} (utilization: {util_pct_base:.1f}% → {util_pct_scen:.1f}%)."
        )
    else:
        lines.append(
            f"Utilization moves from {util_pct_base:.1f}% to {util_pct_scen:.1f}% "
            f"(risk level unchanged: {result.base_risk_flag})."
        )

    if result.delta_liquidity > 0:
        lines.append(
            f"Liquidity usage increases by ${result.delta_liquidity:,.0f}."
        )
    else:
        lines.append(
            f"Liquidity usage decreases by ${abs(result.delta_liquidity):,.0f}."
        )

    if result.scen_risk_flag == "High Risk":
        lines.append(
            "Recommendation: Consider reducing notional exposure, substituting "
            "lower-haircut collateral, or splitting the position across desks to "
            "bring utilization below 90%."
        )
    elif result.scen_risk_flag == "Medium Risk":
        lines.append(
            "Recommendation: Monitor closely. The portfolio is approaching the high-risk "
            "threshold. Reducing funding rate exposure or increasing liquidity limits may "
            "provide headroom."
        )
    else:
        lines.append(
            "Recommendation: Portfolio remains within acceptable risk parameters. "
            "No immediate action required."
        )

    return " ".join(lines)


def compare_scenario(
    base_df: pd.DataFrame,
    scenario_df: pd.DataFrame,
    liquidity_limit: float = 1e9,
) -> ScenarioResult:
    base_m = _apply_metrics(base_df)
    scen_m = _apply_metrics(scenario_df)

    base_util = base_m["liquidity_usage"] / liquidity_limit
    scen_util = scen_m["liquidity_usage"] / liquidity_limit

    result = ScenarioResult(
        base_liquidity_usage = base_m["liquidity_usage"],
        scen_liquidity_usage = scen_m["liquidity_usage"],
        base_funding_cost    = base_m["funding_cost"],
        scen_funding_cost    = scen_m["funding_cost"],
        base_overborrow      = base_m["overborrow"],
        scen_overborrow      = scen_m["overborrow"],
        base_utilization     = base_util,
        scen_utilization     = scen_util,
        base_risk_flag       = _risk_flag(base_util),
        scen_risk_flag       = _risk_flag(scen_util),
    )
    result.recommendation = _build_recommendation(result)
    return result


def apply_stress(
    df: pd.DataFrame,
    haircut_shock: float = 0.0,
    rate_shock_bps: float = 0.0,
    mv_shock_pct: float = 0.0,
) -> pd.DataFrame:
    out = df.copy()
    out["market_value"]  = out["market_value"]  * (1 - mv_shock_pct)
    out["haircut"]       = (out["haircut"] + haircut_shock).clip(upper=1.0)
    out["funding_rate"]  = out["funding_rate"] + rate_shock_bps / 10_000
    return out
