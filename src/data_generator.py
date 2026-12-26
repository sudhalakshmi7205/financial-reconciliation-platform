"""Synthetic financial transaction data generator (Merchant, Gateway, Bank)."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
import yaml

from src.logger import get_logger

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_CONFIG_PATH = PROJECT_ROOT / "config" / "config.yaml"
RAW_DATA_DIR = PROJECT_ROOT / "data" / "raw"
SUMMARY_REPORT_PATH = PROJECT_ROOT / "outputs" / "reports" / "data_generation_summary.md"

MERCHANTS: list[tuple[str, str, str]] = [
    ("MERCH_001", "Apex Electronics", "E-Commerce"),
    ("MERCH_002", "Nimbus Cloud SaaS", "SaaS"),
    ("MERCH_003", "Skyline Travels", "Travel"),
    ("MERCH_004", "FreshMart Grocers", "Retail"),
    ("MERCH_005", "BistroExpress", "Food & Beverage"),
    ("MERCH_006", "MedCare Diagnostics", "Healthcare"),
    ("MERCH_007", "SkillForge Academy", "EdTech"),
    ("MERCH_008", "PixelQuest Games", "Gaming"),
    ("MERCH_009", "UrbanStyle Apparel", "E-Commerce"),
    ("MERCH_010", "PulseStream Media", "SaaS"),
    ("MERCH_011", "Voyager Hotels", "Travel"),
    ("MERCH_012", "HomeCraft Furnishings", "Retail"),
    ("MERCH_013", "Roast & Co. Coffee", "Food & Beverage"),
    ("MERCH_014", "VitaPlus Pharmacy", "Healthcare"),
    ("MERCH_015", "CodeCamp Pro", "EdTech"),
    ("MERCH_016", "ArenaVR", "Gaming"),
    ("MERCH_017", "SwiftGadgets", "E-Commerce"),
    ("MERCH_018", "DataVault Analytics", "SaaS"),
    ("MERCH_019", "MetroRail Bookings", "Travel"),
    ("MERCH_020", "LuxeBeauty Store", "Retail"),
    ("MERCH_021", "GourmetBox Delivery", "Food & Beverage"),
    ("MERCH_022", "TeleHealth Connect", "Healthcare"),
    ("MERCH_023", "LangBridge Tutors", "EdTech"),
    ("MERCH_024", "EsportsHub", "Gaming"),
    ("MERCH_025", "PrimeBooks Online", "E-Commerce"),
]

PAYMENT_METHODS = ["UPI", "Credit Card", "Debit Card", "NetBanking"]
PAYMENT_METHOD_WEIGHTS = [0.35, 0.32, 0.20, 0.13]

GATEWAYS = ["Razorpay", "Stripe", "PayU"]
GATEWAY_WEIGHTS = [0.40, 0.35, 0.25]

BANKS = [
    ("JPMorgan Chase", "JPM"),
    ("Citibank", "CITI"),
    ("Bank of America", "BOA"),
    ("Wells Fargo", "WFC"),
    ("HSBC", "HSBC"),
]


@dataclass
class GenerationStats:
    """Tracks exact row counts and injected anomaly counts across ledgers."""

    merchant_rows: int
    gateway_rows: int
    bank_rows: int
    missing_in_gateway_count: int
    amount_mismatch_count: int
    duplicate_entries_count: int
    missing_in_bank_count: int
    sla_breach_count: int
    minor_variance_count: int


def load_config(config_path: Path = DEFAULT_CONFIG_PATH) -> dict[str, Any]:
    """Load pipeline configuration from YAML."""
    with config_path.open("r", encoding="utf-8") as fh:
        return yaml.safe_load(fh)


def generate_merchant_ledger(
    num_transactions: int,
    rng: np.random.Generator,
    end_date: pd.Timestamp = pd.Timestamp("2026-12-25 23:59:59"),
) -> pd.DataFrame:
    """Generate the base merchant order ledger over a 6-month window."""
    start_date = end_date - pd.Timedelta(days=180)
    total_seconds = int((end_date - start_date).total_seconds())

    random_offsets = rng.integers(0, total_seconds, size=num_transactions)
    txn_timestamps = pd.to_datetime(start_date) + pd.to_timedelta(random_offsets, unit="s")

    merchant_indices = rng.integers(0, len(MERCHANTS), size=num_transactions)
    merchant_ids = [MERCHANTS[i][0] for i in merchant_indices]
    merchant_names = [MERCHANTS[i][1] for i in merchant_indices]
    merchant_categories = [MERCHANTS[i][2] for i in merchant_indices]

    payment_methods = rng.choice(
        PAYMENT_METHODS, size=num_transactions, p=PAYMENT_METHOD_WEIGHTS
    )
    gateways = rng.choice(GATEWAYS, size=num_transactions, p=GATEWAY_WEIGHTS)

    # Log-normal distribution gives realistic retail/SaaS ticket sizes ($12 to ~$3,500)
    raw_amounts = np.exp(rng.normal(loc=4.5, scale=0.85, size=num_transactions))
    gross_amounts = np.round(np.clip(raw_amounts, 10.0, 5000.0), 2)

    df = pd.DataFrame(
        {
            "txn_id": [f"TXN_{i:06d}" for i in range(1, num_transactions + 1)],
            "merchant_id": merchant_ids,
            "merchant_name": merchant_names,
            "merchant_category": merchant_categories,
            "txn_timestamp": txn_timestamps,
            "payment_method": payment_methods,
            "gateway_name": gateways,
            "gross_amount": gross_amounts,
            "currency": "USD",
            "order_status": "COMPLETED",
        }
    )
    return df.sort_values("txn_timestamp").reset_index(drop=True)


def generate_payment_gateway(
    merchant_df: pd.DataFrame,
    gateway_fee_pct: float,
    anomaly_rates: dict[str, float],
    rng: np.random.Generator,
) -> tuple[pd.DataFrame, dict[str, int]]:
    """Derive payment gateway ledger and inject missing, mismatch, and duplicate anomalies."""
    n_total = len(merchant_df)

    # 1. Missing in gateway (~1.5%)
    n_missing = int(round(n_total * anomaly_rates["missing_in_gateway"]))
    drop_indices = set(rng.choice(n_total, size=n_missing, replace=False))
    keep_mask = [i not in drop_indices for i in range(n_total)]
    gw_base = merchant_df.loc[keep_mask].copy().reset_index(drop=True)

    n_kept = len(gw_base)
    latency_seconds = rng.integers(1, 121, size=n_kept)
    gw_base["gateway_timestamp"] = gw_base["txn_timestamp"] + pd.to_timedelta(
        latency_seconds, unit="s"
    )
    gw_base["processed_amount"] = gw_base["gross_amount"].astype(float)

    # 2. Amount mismatch (~1.8%, $2 to $150)
    n_mismatch = int(round(n_kept * anomaly_rates["amount_mismatch"]))
    mismatch_idx = rng.choice(n_kept, size=n_mismatch, replace=False)
    deltas = rng.uniform(2.0, 150.0, size=n_mismatch)
    signs = rng.choice([-1.0, 1.0], size=n_mismatch)
    adjusted = np.round(gw_base.loc[mismatch_idx, "processed_amount"].to_numpy() + signs * deltas, 2)
    # Ensure processed_amount stays strictly positive
    gw_base.loc[mismatch_idx, "processed_amount"] = np.maximum(adjusted, 1.0)

    gw_base["gateway_fee"] = np.round(gw_base["processed_amount"] * gateway_fee_pct, 2)
    gw_base["net_payable_amount"] = np.round(
        gw_base["processed_amount"] - gw_base["gateway_fee"], 2
    )
    gw_base["gateway_status"] = "CAPTURED"

    # 3. Duplicate entries (~1.2% exact or near-duplicate txn_id entries)
    n_dups = int(round(n_kept * anomaly_rates["duplicate_entries"]))
    dup_idx = rng.choice(n_kept, size=n_dups, replace=False)
    dups = gw_base.iloc[dup_idx].copy()
    # Half exact timestamp, half near-duplicate (+5s to +300s)
    near_mask = rng.random(size=n_dups) < 0.5
    dup_shift = np.where(near_mask, rng.integers(5, 301, size=n_dups), 0)
    dups["gateway_timestamp"] = dups["gateway_timestamp"] + pd.to_timedelta(dup_shift, unit="s")

    gw_full = pd.concat([gw_base, dups], ignore_index=True)
    gw_full = gw_full.sort_values("gateway_timestamp").reset_index(drop=True)
    gw_full["gateway_txn_id"] = [f"GW_{i:06d}" for i in range(1, len(gw_full) + 1)]

    gw_df = gw_full[
        [
            "gateway_txn_id",
            "txn_id",
            "gateway_timestamp",
            "processed_amount",
            "gateway_fee",
            "net_payable_amount",
            "gateway_status",
        ]
    ]

    counts = {
        "missing_in_gateway_count": n_missing,
        "amount_mismatch_count": n_mismatch,
        "duplicate_entries_count": n_dups,
    }
    return gw_df, counts


def generate_bank_settlement(
    gateway_df: pd.DataFrame,
    sla_days_threshold: int,
    anomaly_rates: dict[str, float],
    rng: np.random.Generator,
) -> tuple[pd.DataFrame, dict[str, int]]:
    """Derive bank settlement ledger from unique gateway transactions and inject anomalies."""
    # Deduplicate by txn_id so gateway duplicates remain gateway-side anomalies
    unique_gw = gateway_df.drop_duplicates(subset=["txn_id"], keep="first").reset_index(drop=True)
    n_gw_unique = len(unique_gw)

    # 1. Missing in bank (~2.5% unreceived payouts)
    n_missing_bank = int(round(n_gw_unique * anomaly_rates["missing_in_bank"]))
    drop_idx = set(rng.choice(n_gw_unique, size=n_missing_bank, replace=False))
    keep_mask = [i not in drop_idx for i in range(n_gw_unique)]
    bank_base = unique_gw.loc[keep_mask].copy().reset_index(drop=True)

    n_settled = len(bank_base)

    # Normal settlement delay: T+1 to T+sla_days_threshold (T+1 or T+2)
    settlement_days = rng.integers(1, sla_days_threshold + 1, size=n_settled)

    # 2. SLA breach (~4% delayed to T+3 through T+10)
    n_sla_breach = int(round(n_settled * anomaly_rates["sla_breach"]))
    breach_idx = rng.choice(n_settled, size=n_sla_breach, replace=False)
    settlement_days[breach_idx] = rng.integers(sla_days_threshold + 1, 11, size=n_sla_breach)

    bank_base["settlement_date"] = (
        pd.to_datetime(bank_base["gateway_timestamp"]).dt.normalize()
        + pd.to_timedelta(settlement_days, unit="D")
    ).dt.strftime("%Y-%m-%d")

    # 3. Minor rounding/fee variances on a small subset (~0.8%, within $0.01-$0.30)
    bank_base["settled_amount"] = bank_base["net_payable_amount"].astype(float)
    n_minor_var = int(round(n_settled * 0.008))
    var_idx = rng.choice(n_settled, size=n_minor_var, replace=False)
    var_deltas = rng.uniform(0.01, 0.30, size=n_minor_var) * rng.choice(
        [-1.0, 1.0], size=n_minor_var
    )
    bank_base.loc[var_idx, "settled_amount"] = np.round(
        np.maximum(bank_base.loc[var_idx, "settled_amount"].to_numpy() + var_deltas, 0.50), 2
    )

    bank_indices = rng.integers(0, len(BANKS), size=n_settled)
    bank_names = [BANKS[i][0] for i in bank_indices]
    bank_codes = [BANKS[i][1] for i in bank_indices]

    bank_base["bank_name"] = bank_names
    bank_base["settlement_batch_id"] = [
        f"BATCH_{dt.replace('-', '')}_{code}"
        for dt, code in zip(bank_base["settlement_date"], bank_codes)
    ]

    bank_base = bank_base.sort_values(["settlement_date", "txn_id"]).reset_index(drop=True)
    bank_base["settlement_id"] = [f"STL_{i:06d}" for i in range(1, len(bank_base) + 1)]

    bank_df = bank_base[
        [
            "settlement_id",
            "txn_id",
            "settlement_date",
            "settled_amount",
            "bank_name",
            "settlement_batch_id",
        ]
    ]

    counts = {
        "missing_in_bank_count": n_missing_bank,
        "sla_breach_count": n_sla_breach,
        "minor_variance_count": n_minor_var,
    }
    return bank_df, counts


def write_summary_report(stats: GenerationStats, report_path: Path = SUMMARY_REPORT_PATH) -> None:
    """Write a markdown summary of generated datasets and injected anomalies."""
    report_path.parent.mkdir(parents=True, exist_ok=True)
    content = f"""# Data Generation Summary

Generated synthetic three-way financial transaction ledgers using `config/config.yaml`.

## Ledger Row Counts

| Ledger | File | Row Count |
| --- | --- | ---: |
| Merchant Ledger | `data/raw/merchant_ledger.csv` | {stats.merchant_rows:,} |
| Payment Gateway | `data/raw/payment_gateway.csv` | {stats.gateway_rows:,} |
| Bank Settlement | `data/raw/bank_settlement.csv` | {stats.bank_rows:,} |

## Injected Anomaly Counts

| Anomaly Type | Target Ledger | Count | Rate (vs. Source) |
| --- | --- | ---: | ---: |
| `missing_in_gateway` | Payment Gateway | {stats.missing_in_gateway_count:,} | {stats.missing_in_gateway_count / stats.merchant_rows:.2%} |
| `amount_mismatch` ($2–$150) | Payment Gateway | {stats.amount_mismatch_count:,} | {stats.amount_mismatch_count / (stats.merchant_rows - stats.missing_in_gateway_count):.2%} |
| `duplicate_entries` | Payment Gateway | {stats.duplicate_entries_count:,} | {stats.duplicate_entries_count / (stats.merchant_rows - stats.missing_in_gateway_count):.2%} |
| `missing_in_bank` | Bank Settlement | {stats.missing_in_bank_count:,} | {stats.missing_in_bank_count / (stats.merchant_rows - stats.missing_in_gateway_count):.2%} |
| `sla_breach` (T+3 to T+10) | Bank Settlement | {stats.sla_breach_count:,} | {stats.sla_breach_count / stats.bank_rows:.2%} |
| Minor rounding/fee variances ($0.01–$0.30) | Bank Settlement | {stats.minor_variance_count:,} | {stats.minor_variance_count / stats.bank_rows:.2%} |
"""
    report_path.write_text(content, encoding="utf-8")


def run_data_generation(
    config_path: Path = DEFAULT_CONFIG_PATH,
    raw_dir: Path = RAW_DATA_DIR,
    summary_path: Path = SUMMARY_REPORT_PATH,
) -> GenerationStats:
    """Execute full synthetic ledger generation and save CSVs and summary report."""
    logger = get_logger("data_generator")
    logger.info("Loading configuration from %s", config_path)
    cfg = load_config(config_path)

    num_transactions = int(cfg["num_transactions"])
    seed = int(cfg["random_seed"])
    gateway_fee_pct = float(cfg["gateway_fee_pct"])
    sla_days_threshold = int(cfg["sla_days_threshold"])
    anomaly_rates = cfg["anomaly_rates"]

    rng = np.random.default_rng(seed)
    raw_dir.mkdir(parents=True, exist_ok=True)

    logger.info("Generating %d merchant transactions (seed=%d)...", num_transactions, seed)
    merchant_df = generate_merchant_ledger(num_transactions=num_transactions, rng=rng)

    logger.info("Generating payment gateway ledger with anomalies...")
    gateway_df, gw_counts = generate_payment_gateway(
        merchant_df=merchant_df,
        gateway_fee_pct=gateway_fee_pct,
        anomaly_rates=anomaly_rates,
        rng=rng,
    )

    logger.info("Generating bank settlement ledger with SLA and variance anomalies...")
    bank_df, bank_counts = generate_bank_settlement(
        gateway_df=gateway_df,
        sla_days_threshold=sla_days_threshold,
        anomaly_rates=anomaly_rates,
        rng=rng,
    )

    merchant_path = raw_dir / "merchant_ledger.csv"
    gateway_path = raw_dir / "payment_gateway.csv"
    bank_path = raw_dir / "bank_settlement.csv"

    merchant_df.to_csv(merchant_path, index=False)
    gateway_df.to_csv(gateway_path, index=False)
    bank_df.to_csv(bank_path, index=False)

    stats = GenerationStats(
        merchant_rows=len(merchant_df),
        gateway_rows=len(gateway_df),
        bank_rows=len(bank_df),
        missing_in_gateway_count=gw_counts["missing_in_gateway_count"],
        amount_mismatch_count=gw_counts["amount_mismatch_count"],
        duplicate_entries_count=gw_counts["duplicate_entries_count"],
        missing_in_bank_count=bank_counts["missing_in_bank_count"],
        sla_breach_count=bank_counts["sla_breach_count"],
        minor_variance_count=bank_counts["minor_variance_count"],
    )

    write_summary_report(stats, report_path=summary_path)

    logger.info(
        "Saved ledgers -> merchant: %d rows | gateway: %d rows | bank: %d rows",
        stats.merchant_rows,
        stats.gateway_rows,
        stats.bank_rows,
    )
    logger.info("Data generation summary written to %s", summary_path)
    return stats


if __name__ == "__main__":
    run_data_generation()
