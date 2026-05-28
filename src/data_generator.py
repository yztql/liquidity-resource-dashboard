"""
Generates 5,000+ rows of synthetic trading position data across 90 days.
Run directly: python src/data_generator.py
"""

import numpy as np
import pandas as pd
from pathlib import Path

RNG = np.random.default_rng(42)

DESKS = ["Repo Desk", "Rates Desk", "Credit Desk", "Equity Finance Desk", "Treasury Desk"]
PRODUCTS = ["Repo", "Reverse Repo", "Government Bond", "Corporate Bond", "Equity Financing"]
COLLATERAL = ["Government", "Corporate IG", "Corporate HY", "Equity", "Agency MBS"]
CURRENCIES = ["USD", "EUR", "GBP", "JPY", "CHF"]
REGIONS = ["NA", "EMEA", "APAC"]
COUNTERPARTIES = [
    "Goldman Sachs", "JPMorgan", "Barclays", "Deutsche Bank", "BNP Paribas",
    "Citigroup", "Morgan Stanley", "UBS", "HSBC", "Societe Generale",
    "Credit Suisse", "Nomura", "Mizuho", "RBC", "TD Securities",
]

DESK_PRODUCT_AFFINITY = {
    "Repo Desk":          ["Repo", "Reverse Repo"],
    "Rates Desk":         ["Government Bond", "Repo"],
    "Credit Desk":        ["Corporate Bond", "Repo", "Reverse Repo"],
    "Equity Finance Desk":["Equity Financing", "Repo"],
    "Treasury Desk":      ["Government Bond", "Corporate Bond", "Repo"],
}

PRODUCT_HAIRCUT = {
    "Repo":            (0.01, 0.03),
    "Reverse Repo":    (0.01, 0.03),
    "Government Bond": (0.005, 0.02),
    "Corporate Bond":  (0.04, 0.12),
    "Equity Financing":(0.10, 0.25),
}

PRODUCT_FUNDING_RATE = {
    "Repo":            (0.045, 0.065),
    "Reverse Repo":    (0.040, 0.060),
    "Government Bond": (0.030, 0.055),
    "Corporate Bond":  (0.055, 0.090),
    "Equity Financing":(0.060, 0.100),
}

PRODUCT_LIQ_WEIGHT = {
    "Repo":            (0.90, 1.00),
    "Reverse Repo":    (0.85, 0.98),
    "Government Bond": (0.92, 1.00),
    "Corporate Bond":  (0.60, 0.85),
    "Equity Financing":(0.50, 0.80),
}

N_POSITIONS = 5_500
N_DAYS = 90


def _pick_product(desk: str) -> str:
    pool = DESK_PRODUCT_AFFINITY[desk]
    weights = [0.6] + [0.4 / max(len(pool) - 1, 1)] * (len(pool) - 1)
    weights = (np.array(weights) / sum(weights)).tolist()
    return RNG.choice(pool, p=weights)


def generate_positions(n: int = N_POSITIONS) -> pd.DataFrame:
    dates = pd.date_range("2024-01-01", periods=N_DAYS, freq="B")

    rows = []
    for i in range(n):
        desk = RNG.choice(DESKS)
        product = _pick_product(desk)
        portfolio_id = f"PORT-{RNG.integers(100, 500):03d}"
        security_id = f"SEC-{RNG.integers(10000, 99999)}"
        market_value = float(RNG.uniform(1e6, 5e8))
        notional = market_value * float(RNG.uniform(0.90, 1.10))
        hc_lo, hc_hi = PRODUCT_HAIRCUT[product]
        haircut = float(RNG.uniform(hc_lo, hc_hi))
        fr_lo, fr_hi = PRODUCT_FUNDING_RATE[product]
        funding_rate = float(RNG.uniform(fr_lo, fr_hi))
        lw_lo, lw_hi = PRODUCT_LIQ_WEIGHT[product]
        liquidity_weight = float(RNG.uniform(lw_lo, lw_hi))
        maturity_days = int(RNG.choice([1, 7, 14, 30, 60, 90, 180, 365]))
        as_of_date = dates[RNG.integers(0, N_DAYS)]

        rows.append({
            "position_id":      f"POS-{i+1:05d}",
            "as_of_date":       as_of_date.date(),
            "desk":             desk,
            "portfolio_id":     portfolio_id,
            "product_type":     product,
            "security_id":      security_id,
            "counterparty":     RNG.choice(COUNTERPARTIES),
            "currency":         RNG.choice(CURRENCIES),
            "market_value":     round(market_value, 2),
            "notional":         round(notional, 2),
            "haircut":          round(haircut, 4),
            "maturity_days":    maturity_days,
            "liquidity_weight": round(liquidity_weight, 4),
            "funding_rate":     round(funding_rate, 6),
            "collateral_type":  RNG.choice(COLLATERAL),
            "region":           RNG.choice(REGIONS),
        })

    return pd.DataFrame(rows)


def generate_liquidity_limits() -> pd.DataFrame:
    rows = []
    for desk in DESKS:
        for port_num in range(100, 500, 25):
            rows.append({
                "desk":            desk,
                "portfolio_id":    f"PORT-{port_num:03d}",
                "liquidity_limit": float(RNG.uniform(5e8, 3e9)),
                "funding_limit":   float(RNG.uniform(1e8, 8e8)),
                "risk_threshold":  float(RNG.choice([0.75, 0.80, 0.85, 0.90])),
            })
    return pd.DataFrame(rows)


def generate_funding_rates() -> pd.DataFrame:
    rows = []
    for product in PRODUCTS:
        for coll in COLLATERAL:
            for ccy in CURRENCIES:
                base_rate = float(RNG.uniform(0.03, 0.07))
                spread = float(RNG.uniform(0.005, 0.025))
                rows.append({
                    "product_type":   product,
                    "collateral_type":coll,
                    "currency":       ccy,
                    "base_rate":      round(base_rate, 6),
                    "spread":         round(spread, 6),
                    "effective_rate": round(base_rate + spread, 6),
                })
    return pd.DataFrame(rows)


def generate_counterparties() -> pd.DataFrame:
    rows = []
    for cp in COUNTERPARTIES:
        rows.append({
            "counterparty":   cp,
            "country":        RNG.choice(["US", "UK", "DE", "FR", "JP", "CH", "CA"]),
            "credit_rating":  RNG.choice(["AAA", "AA+", "AA", "AA-", "A+", "A", "A-"]),
            "credit_limit":   float(RNG.uniform(5e8, 5e9)),
            "region":         RNG.choice(REGIONS),
        })
    return pd.DataFrame(rows)


def save_all(output_dir: str = "data") -> None:
    out = Path(output_dir)
    out.mkdir(exist_ok=True)

    positions = generate_positions()
    limits = generate_liquidity_limits()
    rates = generate_funding_rates()
    cps = generate_counterparties()

    positions.to_csv(out / "sample_positions.csv", index=False)
    limits.to_csv(out / "sample_liquidity_limits.csv", index=False)
    rates.to_csv(out / "sample_funding_rates.csv", index=False)
    cps.to_csv(out / "sample_counterparties.csv", index=False)

    print(f"Saved {len(positions):,} positions, {len(limits)} limits, "
          f"{len(rates)} funding rates, {len(cps)} counterparties -> {out}/")


if __name__ == "__main__":
    save_all()
