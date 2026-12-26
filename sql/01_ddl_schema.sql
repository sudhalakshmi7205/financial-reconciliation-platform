-- 01_ddl_schema.sql
-- Star-schema DDL for Financial Transaction Reconciliation & Settlement Analytics Platform

PRAGMA journal_mode = WAL;
PRAGMA foreign_keys = ON;

DROP VIEW IF EXISTS vw_daily_trends;
DROP VIEW IF EXISTS vw_aging_exposure;
DROP VIEW IF EXISTS vw_gateway_sla;
DROP VIEW IF EXISTS vw_merchant_scorecard;
DROP VIEW IF EXISTS vw_exec_recon_kpis;

DROP TABLE IF EXISTS fact_reconciliation;
DROP TABLE IF EXISTS dim_merchant;
DROP TABLE IF EXISTS dim_date;

CREATE TABLE dim_merchant (
    merchant_id       TEXT PRIMARY KEY,
    merchant_name     TEXT NOT NULL,
    merchant_category TEXT NOT NULL,
    risk_tier         TEXT NOT NULL
);

CREATE TABLE dim_date (
    date_key    INTEGER PRIMARY KEY,
    full_date   TEXT NOT NULL UNIQUE,
    year        INTEGER NOT NULL,
    month       INTEGER NOT NULL,
    month_name  TEXT NOT NULL,
    day_of_week TEXT NOT NULL
);

CREATE TABLE fact_reconciliation (
    txn_id              TEXT PRIMARY KEY,
    date_key            INTEGER NOT NULL,
    merchant_id         TEXT NOT NULL,
    gateway_name        TEXT NOT NULL,
    payment_method      TEXT NOT NULL,
    gross_amount        REAL NOT NULL,
    gateway_fee         REAL,
    expected_net_amount REAL,
    settled_amount      REAL,
    bank_variance       REAL,
    amount_at_risk      REAL NOT NULL,
    recon_status        TEXT NOT NULL,
    settlement_lag_days REAL,
    sla_status          TEXT NOT NULL,
    aging_bucket        TEXT NOT NULL,
    FOREIGN KEY (date_key) REFERENCES dim_date(date_key),
    FOREIGN KEY (merchant_id) REFERENCES dim_merchant(merchant_id)
);

CREATE INDEX idx_fact_recon_merchant_id ON fact_reconciliation(merchant_id);
CREATE INDEX idx_fact_recon_gateway ON fact_reconciliation(gateway_name);
CREATE INDEX idx_fact_recon_status ON fact_reconciliation(recon_status);
CREATE INDEX idx_fact_recon_date_key ON fact_reconciliation(date_key);
CREATE INDEX idx_dim_date_full_date ON dim_date(full_date);
