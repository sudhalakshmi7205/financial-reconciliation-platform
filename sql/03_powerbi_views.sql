-- 03_powerbi_views.sql
-- Semantic SQL Views for Power BI consumption

DROP VIEW IF EXISTS vw_exec_recon_kpis;
CREATE VIEW vw_exec_recon_kpis AS
SELECT
    COUNT(*) AS total_transactions,
    SUM(CASE WHEN recon_status = 'Matched' THEN 1 ELSE 0 END) AS matched_transactions,
    SUM(CASE WHEN recon_status != 'Matched' THEN 1 ELSE 0 END) AS exception_transactions,
    ROUND(SUM(CASE WHEN recon_status = 'Matched' THEN 1 ELSE 0 END) * 100.0 / COUNT(*), 2) AS reconciliation_rate_pct,
    ROUND(SUM(gross_amount), 2) AS total_gross_volume_usd,
    ROUND(SUM(settled_amount), 2) AS total_settled_amount_usd,
    ROUND(SUM(amount_at_risk), 2) AS total_amount_at_risk_usd,
    ROUND(SUM(CASE WHEN sla_status = 'On-Time (<=2 Days)' THEN 1 ELSE 0 END) * 100.0 / COUNT(*), 2) AS sla_compliance_pct
FROM fact_reconciliation;

DROP VIEW IF EXISTS vw_merchant_scorecard;
CREATE VIEW vw_merchant_scorecard AS
SELECT
    m.merchant_id,
    m.merchant_name,
    m.merchant_category,
    m.risk_tier,
    COUNT(*) AS total_transactions,
    SUM(CASE WHEN f.recon_status = 'Matched' THEN 1 ELSE 0 END) AS matched_transactions,
    SUM(CASE WHEN f.recon_status != 'Matched' THEN 1 ELSE 0 END) AS exception_count,
    ROUND(SUM(CASE WHEN f.recon_status = 'Matched' THEN 1 ELSE 0 END) * 100.0 / COUNT(*), 2) AS reconciliation_rate_pct,
    SUM(CASE WHEN f.sla_status LIKE 'Delayed%' THEN 1 ELSE 0 END) AS sla_breach_count,
    ROUND(AVG(f.settlement_lag_days), 2) AS avg_settlement_lag_days,
    ROUND(SUM(f.gross_amount), 2) AS total_volume_usd,
    ROUND(SUM(f.amount_at_risk), 2) AS total_amount_at_risk
FROM fact_reconciliation f
JOIN dim_merchant m ON f.merchant_id = m.merchant_id
GROUP BY m.merchant_id, m.merchant_name, m.merchant_category, m.risk_tier;

DROP VIEW IF EXISTS vw_gateway_sla;
CREATE VIEW vw_gateway_sla AS
SELECT
    gateway_name,
    payment_method,
    COUNT(*) AS total_transactions,
    ROUND(SUM(CASE WHEN recon_status = 'Matched' THEN 1 ELSE 0 END) * 100.0 / COUNT(*), 2) AS reconciliation_rate_pct,
    ROUND(SUM(CASE WHEN sla_status = 'On-Time (<=2 Days)' THEN 1 ELSE 0 END) * 100.0 / COUNT(*), 2) AS sla_compliance_pct,
    SUM(CASE WHEN sla_status LIKE 'Delayed%' THEN 1 ELSE 0 END) AS sla_breach_count,
    SUM(CASE WHEN sla_status = 'Unsettled (Pending)' THEN 1 ELSE 0 END) AS unsettled_count,
    ROUND(AVG(settlement_lag_days), 2) AS avg_settlement_lag_days,
    ROUND(SUM(gross_amount), 2) AS total_volume_usd,
    ROUND(SUM(amount_at_risk), 2) AS total_amount_at_risk
FROM fact_reconciliation
GROUP BY gateway_name, payment_method;

DROP VIEW IF EXISTS vw_aging_exposure;
CREATE VIEW vw_aging_exposure AS
SELECT
    aging_bucket,
    COUNT(*) AS transaction_count,
    ROUND(COUNT(*) * 100.0 / (SELECT COUNT(*) FROM fact_reconciliation), 2) AS pct_of_total,
    ROUND(SUM(gross_amount), 2) AS total_volume_usd,
    ROUND(SUM(amount_at_risk), 2) AS total_amount_at_risk
FROM fact_reconciliation
GROUP BY aging_bucket;

DROP VIEW IF EXISTS vw_daily_trends;
CREATE VIEW vw_daily_trends AS
SELECT
    d.full_date AS txn_date,
    d.year,
    d.month,
    d.month_name,
    COUNT(*) AS total_transactions,
    SUM(CASE WHEN f.recon_status = 'Matched' THEN 1 ELSE 0 END) AS matched_count,
    SUM(CASE WHEN f.recon_status != 'Matched' THEN 1 ELSE 0 END) AS exception_count,
    ROUND(SUM(CASE WHEN f.recon_status = 'Matched' THEN 1 ELSE 0 END) * 100.0 / COUNT(*), 2) AS reconciliation_rate_pct,
    SUM(CASE WHEN f.sla_status LIKE 'Delayed%' THEN 1 ELSE 0 END) AS sla_breach_count,
    ROUND(SUM(f.gross_amount), 2) AS total_volume_usd,
    ROUND(SUM(f.amount_at_risk), 2) AS total_amount_at_risk
FROM fact_reconciliation f
JOIN dim_date d ON f.date_key = d.date_key
GROUP BY d.full_date, d.year, d.month, d.month_name;
