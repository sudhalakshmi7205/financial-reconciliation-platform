"""Deterministic 3-way transaction reconciliation engine (Merchant vs. Gateway vs. Bank)."""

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
PROCESSED_DATA_DIR = PROJECT_ROOT / "data" / "processed"
TABLES_DIR = PROJECT_ROOT / "outputs" / "tables"


@dataclass
class ReconciliationSummary:
    """High-level reconciliation KPIs."""

    total_transactions: int
    matched_count: int
    reconciliation_rate_pct: float
    total_volume_usd: float
    total_exposure_usd: float
    status_counts: dict[str, int]


def load_config(config_path: Path = DEFAULT_CONFIG_PATH) -> dict[str, Any]:
    """Load pipeline configuration from YAML."""
    with config_path.open("r", encoding="utf-8") as fh:
        return yaml.safe_load(fh)


def detect_and_deduplicate(
    df: pd.DataFrame, source_name: str
) -> tuple[pd.DataFrame, pd.DataFrame, set[str]]:
    """Detect duplicate txn_id rows, return (deduped_df, duplicate_rows_df, duplicate_txn_ids)."""
    dup_mask = df.duplicated(subset=["txn_id"], keep=False)
    dup_rows = df.loc[dup_mask].copy()
    if not dup_rows.empty:
        dup_counts = dup_rows.groupby("txn_id")["txn_id"].transform("count")
        dup_rows.insert(0, "source_system", source_name)
        dup_rows.insert(1, "duplicate_count", dup_counts)

    dup_txn_ids = set(dup_rows["txn_id"].unique())
    deduped = df.drop_duplicates(subset=["txn_id"], keep="first").reset_index(drop=True)
    return deduped, dup_rows, dup_txn_ids


def reconcile_ledgers(
    merchant_df: pd.DataFrame,
    gateway_df: pd.DataFrame,
    bank_df: pd.DataFrame,
    amount_tolerance: float,
) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    """Execute 3-way outer join reconciliation and compute financial exposure."""
    m_dedup, m_dups, m_dup_ids = detect_and_deduplicate(merchant_df, "merchant_ledger")
    g_dedup, g_dups, g_dup_ids = detect_and_deduplicate(gateway_df, "payment_gateway")
    b_dedup, b_dups, b_dup_ids = detect_and_deduplicate(bank_df, "bank_settlement")

    duplicate_exceptions = pd.concat([m_dups, g_dups, b_dups], ignore_index=True)
    all_dup_ids = m_dup_ids | g_dup_ids | b_dup_ids

    m_dedup["in_merchant"] = True
    g_dedup["in_gateway"] = True
    b_dedup["in_bank"] = True

    merged = m_dedup.merge(g_dedup, on="txn_id", how="outer").merge(
        b_dedup, on="txn_id", how="outer"
    )

    merged["in_merchant"] = merged["in_merchant"].fillna(False).astype(bool)
    merged["in_gateway"] = merged["in_gateway"].fillna(False).astype(bool)
    merged["in_bank"] = merged["in_bank"].fillna(False).astype(bool)
    merged["has_duplicate_flag"] = merged["txn_id"].isin(all_dup_ids)

    merged["expected_net_amount"] = np.round(
        merged["gross_amount"] - merged["gateway_fee"], 2
    )
    merged["gateway_variance"] = np.round(
        merged["processed_amount"] - merged["gross_amount"], 2
    )
    merged["bank_variance"] = np.round(
        merged["settled_amount"] - merged["expected_net_amount"], 2
    )

    # Deterministic classification
    cond_missing_gw = merged["in_merchant"] & ~merged["in_gateway"]
    cond_missing_bank = merged["in_gateway"] & ~merged["in_bank"]
    cond_duplicate = merged["has_duplicate_flag"]
    cond_discrepancy = (
        merged["in_merchant"]
        & merged["in_gateway"]
        & merged["in_bank"]
        & (merged["bank_variance"].abs() > amount_tolerance)
    )
    cond_matched = (
        merged["in_merchant"]
        & merged["in_gateway"]
        & merged["in_bank"]
        & ~merged["has_duplicate_flag"]
        & (merged["bank_variance"].abs() <= amount_tolerance)
    )

    conditions = [
        cond_missing_gw,
        cond_missing_bank,
        cond_duplicate,
        cond_discrepancy,
        cond_matched,
    ]
    choices = [
        "Missing in Gateway",
        "Missing in Bank (Unsettled)",
        "Duplicate Entry",
        "Amount Discrepancy",
        "Matched",
    ]
    merged["recon_status"] = np.select(conditions, choices, default="Unclassified")

    # Financial exposure ($ at risk)
    exposure = np.zeros(len(merged), dtype=float)
    exposure = np.where(
        merged["recon_status"] == "Missing in Gateway",
        merged["gross_amount"].fillna(0.0),
        exposure,
    )
    exposure = np.where(
        merged["recon_status"] == "Missing in Bank (Unsettled)",
        merged["expected_net_amount"].fillna(merged["gross_amount"]).fillna(0.0),
        exposure,
    )
    exposure = np.where(
        merged["recon_status"] == "Amount Discrepancy",
        merged["bank_variance"].abs().fillna(0.0),
        exposure,
    )
    exposure = np.where(
        merged["recon_status"] == "Duplicate Entry",
        merged["processed_amount"].fillna(merged["gross_amount"]).fillna(0.0),
        exposure,
    )
    merged["amount_at_risk"] = np.round(exposure, 2)

    exceptions_df = merged.loc[merged["recon_status"] != "Matched"].copy().reset_index(drop=True)
    return merged, exceptions_df, duplicate_exceptions


def run_reconciliation(
    config_path: Path = DEFAULT_CONFIG_PATH,
    raw_dir: Path = RAW_DATA_DIR,
    processed_dir: Path = PROCESSED_DATA_DIR,
    tables_dir: Path = TABLES_DIR,
) -> ReconciliationSummary:
    """Load raw ledgers, execute 3-way reconciliation, and save outputs."""
    logger = get_logger("reconciler")
    cfg = load_config(config_path)
    amount_tolerance = float(cfg["amount_tolerance"])

    logger.info("Reading raw ledgers from %s", raw_dir)
    merchant_df = pd.read_csv(raw_dir / "merchant_ledger.csv")
    gateway_df = pd.read_csv(raw_dir / "payment_gateway.csv")
    bank_df = pd.read_csv(raw_dir / "bank_settlement.csv")

    logger.info(
        "Loaded rows -> merchant: %d | gateway: %d | bank: %d",
        len(merchant_df),
        len(gateway_df),
        len(bank_df),
    )

    master_df, exceptions_df, duplicate_df = reconcile_ledgers(
        merchant_df=merchant_df,
        gateway_df=gateway_df,
        bank_df=bank_df,
        amount_tolerance=amount_tolerance,
    )

    processed_dir.mkdir(parents=True, exist_ok=True)
    tables_dir.mkdir(parents=True, exist_ok=True)

    master_path = processed_dir / "reconciled_master.csv"
    exceptions_path = tables_dir / "reconciliation_exceptions.csv"
    duplicates_path = tables_dir / "duplicate_exceptions.csv"

    master_df.to_csv(master_path, index=False)
    exceptions_df.to_csv(exceptions_path, index=False)
    duplicate_df.to_csv(duplicates_path, index=False)

    total_txns = len(master_df)
    status_counts = master_df["recon_status"].value_counts().to_dict()
    matched_count = int(status_counts.get("Matched", 0))
    recon_rate_pct = (matched_count / total_txns * 100.0) if total_txns else 0.0
    total_volume_usd = float(master_df["gross_amount"].fillna(0.0).sum())
    total_exposure_usd = float(master_df["amount_at_risk"].fillna(0.0).sum())

    logger.info("Saved reconciled master -> %s (%d rows)", master_path, len(master_df))
    logger.info("Saved reconciliation exceptions -> %s (%d rows)", exceptions_path, len(exceptions_df))
    logger.info("Saved duplicate exceptions -> %s (%d rows)", duplicates_path, len(duplicate_df))
    logger.info(
        "Reconciliation Rate: %.2f%% (%d / %d) | Total Volume: $%s | Total Exposure ($ at Risk): $%s",
        recon_rate_pct,
        matched_count,
        total_txns,
        f"{total_volume_usd:,.2f}",
        f"{total_exposure_usd:,.2f}",
    )
    for status, count in sorted(status_counts.items()):
        logger.info("  Status %-28s : %6d", status, count)

    return ReconciliationSummary(
        total_transactions=total_txns,
        matched_count=matched_count,
        reconciliation_rate_pct=recon_rate_pct,
        total_volume_usd=total_volume_usd,
        total_exposure_usd=total_exposure_usd,
        status_counts={str(k): int(v) for k, v in status_counts.items()},
    )


if __name__ == "__main__":
    run_reconciliation()
