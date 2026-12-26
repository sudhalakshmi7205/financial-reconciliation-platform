-- 02_reconciliation_queries.sql
-- Production analytical queries using CTEs and Window Functions

-- [Q1] Overall Reconciliation Rate %, Exception Breakdown, and Financial Exposure ($)
WITH status_summary AS (
    SELECT
        recon_status,
        COUNT(*) AS txn_count,
        ROUND(SUM(gross_amount), 2) AS gross_volume_usd,
        ROUND(SUM(amount_at_risk), 2) AS exposure_usd
    FROM fact_reconciliation
    GROUP BY recon_status
)
SELECT
    recon_status,
    txn_count,
    ROUND(txn_count * 100.0 / SUM(txn_count) OVER (), 2) AS pct_of_txns,
    gross_volume_usd,
    exposure_usd,
    ROUND(
        CASE
            WHEN SUM(exposure_usd) OVER () > 0
            THEN exposure_usd * 100.0 / SUM(exposure_usd) OVER ()
            ELSE 0.0
        END,
        2
    ) AS pct_of_exposure
FROM status_summary
ORDER BY txn_count DESC;

-- [Q2] Top 10 Highest-Risk Merchants ranked by amount_at_risk (DENSE_RANK)
WITH merchant_agg AS (
    SELECT
        m.merchant_id,
        m.merchant_name,
        m.merchant_category,
        m.risk_tier,
        COUNT(*) AS total_txns,
        SUM(CASE WHEN f.recon_status != 'Matched' THEN 1 ELSE 0 END) AS exception_count,
        ROUND(SUM(f.gross_amount), 2) AS total_volume_usd,
        ROUND(SUM(f.amount_at_risk), 2) AS total_amount_at_risk
    FROM fact_reconciliation f
    JOIN dim_merchant m ON f.merchant_id = m.merchant_id
    GROUP BY m.merchant_id, m.merchant_name, m.merchant_category, m.risk_tier
)
SELECT
    DENSE_RANK() OVER (ORDER BY total_amount_at_risk DESC) AS risk_rank,
    merchant_id,
    merchant_name,
    merchant_category,
    risk_tier,
    total_txns,
    exception_count,
    ROUND(exception_count * 100.0 / total_txns, 2) AS exception_rate_pct,
    total_volume_usd,
    total_amount_at_risk
FROM merchant_agg
ORDER BY risk_rank, merchant_id
LIMIT 10;

-- [Q3] Gateway & Payment Method SLA Compliance % and Avg Settlement Lag
SELECT
    gateway_name,
    payment_method,
    COUNT(*) AS total_txns,
    ROUND(
        SUM(CASE WHEN sla_status = 'On-Time (<=2 Days)' THEN 1 ELSE 0 END) * 100.0 / COUNT(*),
        2
    ) AS sla_compliance_pct,
    ROUND(
        SUM(CASE WHEN sla_status LIKE 'Delayed%' THEN 1 ELSE 0 END) * 100.0 / COUNT(*),
        2
    ) AS sla_breach_pct,
    ROUND(AVG(settlement_lag_days), 2) AS avg_settlement_lag_days,
    ROUND(SUM(amount_at_risk), 2) AS total_exposure_usd
FROM fact_reconciliation
GROUP BY gateway_name, payment_method
ORDER BY sla_compliance_pct ASC, total_exposure_usd DESC;

-- [Q4] Rolling 7-day Moving Average of Reconciliation Rate % and Daily Exposure ($)
WITH daily_stats AS (
    SELECT
        d.full_date,
        COUNT(*) AS total_txns,
        ROUND(
            SUM(CASE WHEN f.recon_status = 'Matched' THEN 1 ELSE 0 END) * 100.0 / COUNT(*),
            2
        ) AS daily_recon_rate_pct,
        ROUND(SUM(f.amount_at_risk), 2) AS daily_exposure_usd
    FROM fact_reconciliation f
    JOIN dim_date d ON f.date_key = d.date_key
    GROUP BY d.full_date
)
SELECT
    full_date,
    total_txns,
    daily_recon_rate_pct,
    ROUND(
        AVG(daily_recon_rate_pct) OVER (
            ORDER BY full_date
            ROWS BETWEEN 6 PRECEDING AND CURRENT ROW
        ),
        2
    ) AS rolling_7d_recon_rate_pct,
    daily_exposure_usd,
    ROUND(
        AVG(daily_exposure_usd) OVER (
            ORDER BY full_date
            ROWS BETWEEN 6 PRECEDING AND CURRENT ROW
        ),
        2
    ) AS rolling_7d_exposure_usd
FROM daily_stats
ORDER BY full_date DESC
LIMIT 15;

-- [Q5] Month-over-Month (MoM) change in Exception Rate % using LAG()
WITH monthly_stats AS (
    SELECT
        d.year,
        d.month,
        d.month_name,
        COUNT(*) AS total_txns,
        SUM(CASE WHEN f.recon_status != 'Matched' THEN 1 ELSE 0 END) AS exception_count,
        ROUND(
            SUM(CASE WHEN f.recon_status != 'Matched' THEN 1 ELSE 0 END) * 100.0 / COUNT(*),
            2
        ) AS exception_rate_pct,
        ROUND(SUM(f.amount_at_risk), 2) AS monthly_exposure_usd
    FROM fact_reconciliation f
    JOIN dim_date d ON f.date_key = d.date_key
    GROUP BY d.year, d.month, d.month_name
)
SELECT
    year,
    month,
    month_name,
    total_txns,
    exception_count,
    exception_rate_pct,
    LAG(exception_rate_pct) OVER (ORDER BY year, month) AS prev_month_exception_rate_pct,
    ROUND(
        exception_rate_pct - LAG(exception_rate_pct) OVER (ORDER BY year, month),
        2
    ) AS mom_change_pp,
    monthly_exposure_usd
FROM monthly_stats
ORDER BY year, month;

-- [Q6] Aging Bucket Financial Exposure Breakdown (Cumulative % of Exposure)
WITH aging_agg AS (
    SELECT
        aging_bucket,
        CASE aging_bucket
            WHEN '0-2 Days' THEN 1
            WHEN '3-5 Days' THEN 2
            WHEN '6-10 Days' THEN 3
            ELSE 4
        END AS bucket_order,
        COUNT(*) AS txn_count,
        ROUND(SUM(gross_amount), 2) AS gross_volume_usd,
        ROUND(SUM(amount_at_risk), 2) AS exposure_usd
    FROM fact_reconciliation
    GROUP BY aging_bucket
)
SELECT
    aging_bucket,
    txn_count,
    gross_volume_usd,
    exposure_usd,
    ROUND(exposure_usd * 100.0 / SUM(exposure_usd) OVER (), 2) AS pct_of_exposure,
    ROUND(
        SUM(exposure_usd) OVER (ORDER BY bucket_order) * 100.0 / SUM(exposure_usd) OVER (),
        2
    ) AS cumulative_exposure_pct
FROM aging_agg
ORDER BY bucket_order;

-- [Q7] Exception Root-Cause Matrix (Gateway x Recon Status)
WITH matrix AS (
    SELECT
        gateway_name,
        recon_status,
        COUNT(*) AS exception_count,
        ROUND(SUM(amount_at_risk), 2) AS exposure_usd
    FROM fact_reconciliation
    WHERE recon_status != 'Matched'
    GROUP BY gateway_name, recon_status
)
SELECT
    gateway_name,
    recon_status,
    exception_count,
    exposure_usd,
    RANK() OVER (PARTITION BY gateway_name ORDER BY exception_count DESC) AS rank_within_gateway
FROM matrix
ORDER BY gateway_name, rank_within_gateway;

-- [Q8] High-Value Unsettled Transactions (> $500) requiring immediate finance escalation
SELECT
    f.txn_id,
    d.full_date AS txn_date,
    m.merchant_name,
    f.gateway_name,
    f.payment_method,
    ROUND(f.gross_amount, 2) AS gross_amount,
    ROUND(f.amount_at_risk, 2) AS amount_at_risk,
    f.recon_status,
    f.sla_status
FROM fact_reconciliation f
JOIN dim_merchant m ON f.merchant_id = m.merchant_id
JOIN dim_date d ON f.date_key = d.date_key
WHERE f.sla_status = 'Unsettled (Pending)'
  AND f.gross_amount > 500.0
ORDER BY f.gross_amount DESC
LIMIT 20;
