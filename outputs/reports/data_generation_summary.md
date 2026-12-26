# Data Generation Summary

Generated synthetic three-way financial transaction ledgers using `config/config.yaml`.

## Ledger Row Counts

| Ledger | File | Row Count |
| --- | --- | ---: |
| Merchant Ledger | `data/raw/merchant_ledger.csv` | 50,000 |
| Payment Gateway | `data/raw/payment_gateway.csv` | 49,841 |
| Bank Settlement | `data/raw/bank_settlement.csv` | 48,019 |

## Injected Anomaly Counts

| Anomaly Type | Target Ledger | Count | Rate (vs. Source) |
| --- | --- | ---: | ---: |
| `missing_in_gateway` | Payment Gateway | 750 | 1.50% |
| `amount_mismatch` ($2–$150) | Payment Gateway | 886 | 1.80% |
| `duplicate_entries` | Payment Gateway | 591 | 1.20% |
| `missing_in_bank` | Bank Settlement | 1,231 | 2.50% |
| `sla_breach` (T+3 to T+10) | Bank Settlement | 1,921 | 4.00% |
| Minor rounding/fee variances ($0.01–$0.30) | Bank Settlement | 384 | 0.80% |
