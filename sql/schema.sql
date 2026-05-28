-- Liquidity & Resource Management Dashboard — Schema
-- Compatible with PostgreSQL and SQLite

CREATE TABLE IF NOT EXISTS positions (
    position_id       TEXT        PRIMARY KEY,
    as_of_date        DATE        NOT NULL,
    desk              TEXT        NOT NULL,
    portfolio_id      TEXT        NOT NULL,
    product_type      TEXT        NOT NULL,
    security_id       TEXT        NOT NULL,
    counterparty      TEXT,
    currency          TEXT,
    market_value      NUMERIC(20,4) NOT NULL,
    notional          NUMERIC(20,4) NOT NULL,
    haircut           NUMERIC(8,6)  NOT NULL CHECK (haircut BETWEEN 0 AND 1),
    maturity_days     INTEGER,
    liquidity_weight  NUMERIC(8,6)  NOT NULL CHECK (liquidity_weight BETWEEN 0 AND 1),
    funding_rate      NUMERIC(10,8) NOT NULL CHECK (funding_rate >= 0),
    collateral_type   TEXT,
    region            TEXT
);

CREATE INDEX IF NOT EXISTS idx_positions_date  ON positions(as_of_date);
CREATE INDEX IF NOT EXISTS idx_positions_desk  ON positions(desk);
CREATE INDEX IF NOT EXISTS idx_positions_port  ON positions(portfolio_id);

CREATE TABLE IF NOT EXISTS liquidity_limits (
    desk              TEXT        NOT NULL,
    portfolio_id      TEXT        NOT NULL,
    liquidity_limit   NUMERIC(20,4) NOT NULL,
    funding_limit     NUMERIC(20,4) NOT NULL,
    risk_threshold    NUMERIC(6,4)  NOT NULL DEFAULT 0.90,
    PRIMARY KEY (desk, portfolio_id)
);

CREATE TABLE IF NOT EXISTS funding_rates (
    product_type      TEXT NOT NULL,
    collateral_type   TEXT NOT NULL,
    currency          TEXT NOT NULL,
    base_rate         NUMERIC(10,8) NOT NULL,
    spread            NUMERIC(10,8) NOT NULL,
    effective_rate    NUMERIC(10,8) NOT NULL,
    PRIMARY KEY (product_type, collateral_type, currency)
);

CREATE TABLE IF NOT EXISTS counterparties (
    counterparty      TEXT PRIMARY KEY,
    country           TEXT,
    credit_rating     TEXT,
    credit_limit      NUMERIC(20,4),
    region            TEXT
);
