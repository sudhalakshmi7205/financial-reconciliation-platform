# Power BI Blueprint — Financial Transaction Reconciliation & Settlement Analytics

## 1. Data Source & Connection Architecture
- **Primary Warehouse**: `data/warehouse/recon_dw.db` (SQLite) via SQLite ODBC Driver, or direct CSV import from `data/processed/reconciled_master.csv` + `outputs/tables/merchant_risk_scorecard.csv`.
- **Pre-Aggregated Views**: `sql/03_powerbi_views.sql` provides `vw_exec_recon_kpis`, `vw_merchant_scorecard`, `vw_gateway_sla`, `vw_aging_exposure`, and `vw_daily_trends` for lightweight Import/DirectQuery executive cards.

---

## 2. Star Schema Relationships

| From Table (Many) | From Column | To Table (One) | To Column | Cardinality | Cross-Filter Direction |
| --- | --- | --- | --- | --- | --- |
| `fact_reconciliation` | `date_key` | `dim_date` | `date_key` | Many-to-One (`*:1`) | Single (`dim_date` → `fact_reconciliation`) |
| `fact_reconciliation` | `merchant_id` | `dim_merchant` | `merchant_id` | Many-to-One (`*:1`) | Single (`dim_merchant` → `fact_reconciliation`) |

> **Date Table Setup**: Mark `dim_date` as a Date Table using `dim_date[full_date]` (Data Type: Date) so `DATEADD` and `DATESINPERIOD` time-intelligence measures in `dax_measures.dax` evaluate accurately.

---

## 3. FinTech Visual Theme Palette
- **Primary Navy**: `#0F2942` (Headers, primary bars, card titles)
- **Matched / On-Time Emerald**: `#10B981`
- **Exception / Breach Crimson**: `#EF4444`
- **Delayed / Warning Amber**: `#F59E0B`
- **Neutral Canvas**: `#F8FAFC` / `#FFFFFF`

---

## 4. Four-Page Power BI Report Wireframe

### Page 1: Executive Recon Overview
- **Top Slicers**: Date Range (`dim_date[full_date]`), Gateway (`gateway_name`), Payment Method (`payment_method`), Merchant Risk Tier (`dim_merchant[risk_tier]`).
- **KPI Strip (6 Cards)**: `Total Transactions`, `Total Gross Volume`, `Reconciliation Rate %`, `Total Amount at Risk`, `SLA Compliance %`, `MoM Exception Rate Change %`.
- **Center Left**: Horizontal Bar / Donut — Transaction Count & `Total Amount at Risk` by `recon_status`.
- **Center Right**: Dual-Axis Line & Column — `Rolling 7D Reconciliation Rate %` vs. Daily `Total Amount at Risk`.
- **Bottom**: Summary Table by `gateway_name` (`Total Transactions`, `Reconciliation Rate %`, `SLA Compliance %`, `Total Amount at Risk`).

### Page 2: Exception & Discrepancy Investigation
- **Top Slicers**: `recon_status` (excluding `Matched`), `gateway_name`, `payment_method`, `merchant_category`.
- **KPI Strip**: `Exception Transactions`, `Exception Rate %`, `Unsettled Funds ($)`, `Discrepancy Exposure ($)`, `Duplicate Charge Exposure ($)`.
- **Middle Left**: Stacked Bar — Exception Count by `payment_method` segmented by `recon_status`.
- **Middle Right**: Matrix — `gateway_name` × `recon_status` showing `Exception Transactions` and `Total Amount at Risk`.
- **Bottom**: Drill-through Detail Table (`txn_id`, `full_date`, `merchant_name`, `gateway_name`, `gross_amount`, `settled_amount`, `bank_variance`, `amount_at_risk`, `recon_status`) sorted by `amount_at_risk` DESC for finance escalation.

### Page 3: Settlement SLA & Aging Analysis
- **Top Slicers**: `aging_bucket`, `sla_status`, `gateway_name`.
- **KPI Strip**: `SLA Compliance %`, `Avg Settlement Lag (Days)`, `Delayed Transactions (>2 Days)`, `SLA Breach Rate %`, `Unsettled Pending Count`.
- **Middle Left**: Column Chart — `Total Amount at Risk` and `Total Transactions` across `aging_bucket` (`0-2 Days`, `3-5 Days`, `6-10 Days`, `10+ Days / Unsettled`).
- **Middle Right**: Clustered Bar/Column — `SLA Compliance %` vs. `Avg Settlement Lag (Days)` by `gateway_name` and `payment_method`.
- **Bottom**: Daily Trend Line — `SLA Breach Rate %` over `dim_date[full_date]`.

### Page 4: Merchant & Gateway Scorecard
- **Top Slicers**: `dim_merchant[risk_tier]`, `dim_merchant[merchant_category]`, `gateway_name`.
- **Left Panel**: Scatter Plot — X: `Exception Rate %`, Y: `Total Amount at Risk`, Size: `Total Gross Volume`, Legend: `risk_tier`.
- **Right Panel**: Conditional-Formatted Matrix — Top 15 Merchants across `Exception Rate %`, `SLA Breach Rate %`, `Avg Settlement Lag (Days)`, and `Total Amount at Risk`.
- **Bottom**: Gateway × Payment Method SLA & Exposure Leaderboard.
