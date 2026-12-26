# Financial Transaction Reconciliation & Settlement Analytics Platform

A production-grade **Python + SQL + Power BI + Streamlit** platform performing deterministic **three-way financial reconciliation** across **Merchant Order Ledgers**, **Payment Gateways** (`Razorpay`, `Stripe`, `PayU`), and **Bank Settlements**, paired with **T+2 SLA compliance**, **aging exposure analytics**, and **merchant risk profiling**.

---

## Business Problem & Quantified Executive Summary

High-volume payment operations lose revenue and working capital to unrecorded gateway drops, unsettled bank payouts, fee/amount discrepancies, duplicate webhook entries, and delayed settlements. Across **50,000 synthetic transactions** (\$6,499,604.36 gross volume) over a 6-month window:

| Executive KPI | Value |
| --- | ---: |
| **Total Transactions** | **50,000** |
| **Reconciliation Rate** | **93.19%** (`46,593` Matched / `3,407` Exceptions) |
| **Total Gross Volume** | **\$6,499,604.36** |
| **Total Settled Amount** | **\$6,121,194.44** |
| **Total Financial Exposure (\$ at Risk)** | **\$389,972.58** |
| **SLA Compliance (`<=2 Days`)** | **92.17%** (`46,083` On-Time, `1,936` Delayed, `1,981` Unsettled) |

### Key Findings
- **Unsettled Bank Payouts Dominate Exposure**: `Missing in Bank (Unsettled)` accounts for **1,231** transactions and **\$157,182.59** (**40.31%** of total exposure), followed by `Missing in Gateway` (**750** txns, **\$99,449.50**, **25.50%**).
- **Top Offending Gateway & Payment Rail**: **Razorpay — UPI** drives the highest dollar exposure (**\$50,601.57** across `459` exceptions, `4.15%` SLA breach rate), while **Stripe — Debit Card** records the lowest SLA compliance (**91.49%**).
- **Highest-Risk Merchant**: **MetroRail Bookings (`MERCH_019`)** leads exposure with **\$18,898.50** at risk (`7.59%` exception rate, `4.13%` SLA breach rate).

---

## End-to-End Architecture

```mermaid
flowchart LR
    A["config/config.yaml"] --> B["src/data_generator.py<br/>3 Raw Ledgers (50k txns)"]
    B --> C["src/reconciler.py<br/>Pre-Merge Dedup + 3-Way Outer Join"]
    C --> D["src/sla_analytics.py<br/>T+2 SLA, Aging Buckets & Risk Tiers"]
    D --> E["src/sql_builder.py<br/>SQLite Star Schema + 5 Power BI Views"]
    D --> F["src/visuals.py<br/>6 Publication Charts (300 DPI)"]
    E --> G["Power BI Desktop<br/>dax_measures.dax + Blueprint"]
    D --> H["app/dashboard.py<br/>Interactive Streamlit App"]
```

---

## Executive Visuals

![Reconciliation Status Breakdown](outputs/charts/01_recon_status_breakdown.png)

![Daily Reconciliation Rate Trend](outputs/charts/02_daily_recon_rate_trend.png)

![Gateway SLA Comparison](outputs/charts/03_gateway_sla_comparison.png)

![Aging Bucket Exposure](outputs/charts/04_aging_bucket_exposure.png)

![Top 15 Merchant Risk Heatmap](outputs/charts/05_merchant_risk_heatmap.png)

![Payment Method Discrepancies](outputs/charts/06_payment_method_discrepancies.png)

---

## Actionable Finance Ops Recommendations
1. **Automated `T+2` Unsettled Payout Alerting**: Trigger automated webhook/bank-file escalation tickets at `T+3` for any transaction in `Missing in Bank (Unsettled)` exceeding `\$500`, targeting the **\$157,182.59** unsettled payout pool first.
2. **Gateway Fee & Settlement Variance Audits**: Enforce automated contract-rate assertions (`gateway_fee_pct = 2.0%`, `amount_tolerance = \$0.50`) on **Razorpay UPI** and **Stripe Credit Card** batches to recover **\$57,764.16** in `Amount Discrepancy` leakage.
3. **Idempotency Keys for Duplicate Prevention**: Require deterministic `txn_id` idempotency enforcement at the gateway ingestion layer to eliminate the **571** duplicate charge anomalies (**\$75,576.33** exposure).

## Live Demo
https://fin-recon-analytics.streamlit.app/

---

## Quickstart

### 1. Install Dependencies
```bash
pip install -r requirements.txt
```

### 2. Run the Full End-to-End Pipeline + Tests
```bash
python run_pipeline.py
```
Runs `data_generator` → `reconciler` → `sla_analytics` → `sql_builder` → `visuals` → `pytest -v` sequentially with stage timing.

### 3. Run Tests Independently
```bash
pytest -v
```

### 4. Launch the Interactive Streamlit Dashboard
```bash
streamlit run app/dashboard.py
```

### 5. Connect Power BI
- Connect Power BI Desktop to `data/warehouse/recon_dw.db` (via SQLite ODBC) or load `data/processed/reconciled_master.csv` and `outputs/tables/merchant_risk_scorecard.csv`.
- Apply the star-schema relationships and 4-page wireframe in `powerbi/powerbi_blueprint.md` and import the 28 measures from `powerbi/dax_measures.dax`.
