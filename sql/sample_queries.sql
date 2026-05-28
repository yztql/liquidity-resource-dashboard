-- Sample analytical queries for the Liquidity & Resource Management Dashboard

-- 1. Daily liquidity usage and utilization by desk
SELECT
    p.as_of_date,
    p.desk,
    SUM(p.market_value * p.liquidity_weight)              AS total_liquidity_usage,
    SUM(l.liquidity_limit)                                AS total_limit,
    SUM(p.market_value * p.liquidity_weight)
        / NULLIF(SUM(l.liquidity_limit), 0)               AS utilization_rate
FROM positions p
LEFT JOIN liquidity_limits l
    ON p.desk = l.desk AND p.portfolio_id = l.portfolio_id
GROUP BY p.as_of_date, p.desk
ORDER BY p.as_of_date DESC, utilization_rate DESC;


-- 2. Top 10 portfolios by liquidity usage (latest date)
SELECT
    p.desk,
    p.portfolio_id,
    SUM(p.market_value * p.liquidity_weight)              AS liquidity_usage,
    SUM(p.notional * p.funding_rate)                      AS annual_funding_cost,
    CASE
        WHEN SUM(p.market_value * p.liquidity_weight)
             / NULLIF(MAX(l.liquidity_limit), 0) >= 0.90  THEN 'High Risk'
        WHEN SUM(p.market_value * p.liquidity_weight)
             / NULLIF(MAX(l.liquidity_limit), 0) >= 0.75  THEN 'Medium Risk'
        ELSE 'Low Risk'
    END                                                   AS risk_flag
FROM positions p
LEFT JOIN liquidity_limits l
    ON p.desk = l.desk AND p.portfolio_id = l.portfolio_id
WHERE p.as_of_date = (SELECT MAX(as_of_date) FROM positions)
GROUP BY p.desk, p.portfolio_id
ORDER BY liquidity_usage DESC
LIMIT 10;


-- 3. Overborrow exposure by desk
SELECT
    desk,
    SUM(GREATEST(notional - market_value * (1 - haircut), 0)) AS total_overborrow,
    COUNT(*) FILTER (WHERE notional > market_value * (1 - haircut)) AS overborrow_count
FROM positions
GROUP BY desk
ORDER BY total_overborrow DESC;


-- 4. Funding cost breakdown by product and currency
SELECT
    product_type,
    currency,
    SUM(notional * funding_rate / 365)   AS daily_funding_cost,
    SUM(notional * funding_rate)         AS annual_funding_cost,
    AVG(funding_rate)                    AS avg_funding_rate,
    COUNT(*)                             AS position_count
FROM positions
GROUP BY product_type, currency
ORDER BY annual_funding_cost DESC;


-- 5. Collateral efficiency score by desk
SELECT
    desk,
    SUM(market_value * (1 - haircut))                     AS total_collateral_value,
    SUM(notional * funding_rate)                          AS total_funding_cost,
    SUM(market_value * (1 - haircut))
        / NULLIF(SUM(notional * funding_rate), 0)         AS collateral_efficiency_score
FROM positions
GROUP BY desk
ORDER BY collateral_efficiency_score DESC;


-- 6. Portfolios exceeding risk threshold (High Risk)
SELECT
    p.desk,
    p.portfolio_id,
    SUM(p.market_value * p.liquidity_weight)              AS liquidity_usage,
    MAX(l.liquidity_limit)                                AS liquidity_limit,
    SUM(p.market_value * p.liquidity_weight)
        / NULLIF(MAX(l.liquidity_limit), 0)               AS utilization_rate
FROM positions p
JOIN liquidity_limits l
    ON p.desk = l.desk AND p.portfolio_id = l.portfolio_id
GROUP BY p.desk, p.portfolio_id
HAVING SUM(p.market_value * p.liquidity_weight)
     / NULLIF(MAX(l.liquidity_limit), 0) >= 0.90
ORDER BY utilization_rate DESC;
