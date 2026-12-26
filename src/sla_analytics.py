"""Settlement SLA compliance, aging bucket, and merchant/gateway risk analytics."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
import yaml

from src.logger import get_logger

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_CONFIG_PATH = PROJECT_ROOT / "config" / "config.yaml"
MASTER_PATH = PROJECT_ROOT / "data" / "processed" / "reconciled_master.csv"
TABLES_DIR = PROJECT_ROOT / "outputs" / "tables"

AGING_ORDER = ["0-2 Days", "3-5 Days", "6-10 Days", "10+ Days / Unsettled"]


def load_config(config_path: Path = DEFAULT_CONFIG_PATH) -> dict[str, Any]:
    """Load pipeline configuration from YAML."""
    with config_path.open("r", encoding="utf-8") as fh:
        return yaml.safe_load(fh)


def enrich_sla_columns(df: pd.DataFrame, sla_days_threshold: int) -> pd.DataFrame:
    """Compute settlement_lag_days, sla_status, and aging_bucket on reconciled_master."""
    enriched = df.copy()
    txn_dates = pd.to_datetime(enriched["txn_timestamp"]).dt.normalize()
    settle_dates = pd.to_datetime(enriched["settlement_date"], errors="coerce").dt.normalize()

    enriched["txn_date"] = txn_dates.dt.strftime("%Y-%m-%d")
    enriched["settlement_lag_days"] = (settle_dates - txn_dates).dt.days

    lag = enriched["settlement_lag_days"]
    enriched["sla_status"] = np.select(
        [
            lag.isna(),
            lag <= sla_days_threshold,
            lag > sla_days_threshold,
        ],
        [
            "Unsettled (Pending)",
            f"On-Time (<={sla_days_threshold} Days)",
            f"Delayed (SLA Breach >{sla_days_threshold} Days)",
        ],
        default="Unsettled (Pending)",
    )

    enriched["aging_bucket"] = np.select(
        [
            lag.isna() | (lag > 10),
            (lag >= 6) & (lag <= 10),
            (lag >= 3) & (lag <= 5),
            (lag >= 0) & (lag <= 2),
        ],
        [
            "10+ Days / Unsettled",
            "6-10 Days",
            "3-5 Days",
            "0-2 Days",
        ],
        default="10+ Days / Unsettled",
    )
    return enriched


def build_merchant_scorecard(df: pd.DataFrame, sla_days_threshold: int) -> pd.DataFrame:
    """Aggregate reconciliation, SLA, and exposure metrics per merchant with risk tiers."""
    breach_label = f"Delayed (SLA Breach >{sla_days_threshold} Days)"
    work = df.assign(
        is_matched=(df["recon_status"] == "Matched").astype(int),
        is_exception=(df["recon_status"] != "Matched").astype(int),
        is_sla_breach=(df["sla_status"] == breach_label).astype(int),
    )

    grouped = (
        work.groupby(["merchant_id", "merchant_name", "merchant_category"], as_index=False)
        .agg(
            total_transactions=("txn_id", "count"),
            matched_transactions=("is_matched", "sum"),
            exception_count=("is_exception", "sum"),
            sla_breach_count=("is_sla_breach", "sum"),
            avg_settlement_lag_days=("settlement_lag_days", "mean"),
            total_volume_usd=("gross_amount", "sum"),
            total_amount_at_risk=("amount_at_risk", "sum"),
        )
    )

    grouped["reconciliation_rate_pct"] = np.round(
        grouped["matched_transactions"] / grouped["total_transactions"] * 100.0, 2
    )
    grouped["exception_rate_pct"] = np.round(
        grouped["exception_count"] / grouped["total_transactions"] * 100.0, 2
    )
    grouped["sla_breach_rate_pct"] = np.round(
        grouped["sla_breach_count"] / grouped["total_transactions"] * 100.0, 2
    )
    grouped["avg_settlement_lag_days"] = np.round(grouped["avg_settlement_lag_days"], 2)
    grouped["total_volume_usd"] = np.round(grouped["total_volume_usd"], 2)
    grouped["total_amount_at_risk"] = np.round(grouped["total_amount_at_risk"], 2)

    # Risk tiering based on exception rate and dollar exposure
    exc_p75 = grouped["exception_rate_pct"].quantile(0.75)
    risk_p75 = grouped["total_amount_at_risk"].quantile(0.75)
    exc_p40 = grouped["exception_rate_pct"].quantile(0.40)
    risk_p40 = grouped["total_amount_at_risk"].quantile(0.40)

    grouped["risk_tier"] = np.select(
        [
            (grouped["exception_rate_pct"] >= exc_p75)
            | (grouped["total_amount_at_risk"] >= risk_p75),
            (grouped["exception_rate_pct"] >= exc_p40)
            | (grouped["total_amount_at_risk"] >= risk_p40),
        ],
        ["High Risk", "Medium Risk"],
        default="Low Risk",
    )

    return grouped.sort_values("total_amount_at_risk", ascending=False).reset_index(drop=True)


def build_gateway_performance(df: pd.DataFrame, sla_days_threshold: int) -> pd.DataFrame:
    """Aggregate reconciliation and SLA metrics by gateway_name and payment_method."""
    breach_label = f"Delayed (SLA Breach >{sla_days_threshold} Days)"
    work = df.assign(
        is_matched=(df["recon_status"] == "Matched").astype(int),
        is_exception=(df["recon_status"] != "Matched").astype(int),
        is_discrepancy=(df["recon_status"] == "Amount Discrepancy").astype(int),
        is_sla_breach=(df["sla_status"] == breach_label).astype(int),
        is_unsettled=(df["sla_status"] == "Unsettled (Pending)").astype(int),
    )

    grouped = (
        work.groupby(["gateway_name", "payment_method"], as_index=False)
        .agg(
            total_transactions=("txn_id", "count"),
            matched_transactions=("is_matched", "sum"),
            exception_count=("is_exception", "sum"),
            discrepancy_count=("is_discrepancy", "sum"),
            sla_breach_count=("is_sla_breach", "sum"),
            unsettled_count=("is_unsettled", "sum"),
            avg_settlement_lag_days=("settlement_lag_days", "mean"),
            total_volume_usd=("gross_amount", "sum"),
            total_amount_at_risk=("amount_at_risk", "sum"),
        )
    )

    grouped["reconciliation_rate_pct"] = np.round(
        grouped["matched_transactions"] / grouped["total_transactions"] * 100.0, 2
    )
    grouped["sla_breach_rate_pct"] = np.round(
        grouped["sla_breach_count"] / grouped["total_transactions"] * 100.0, 2
    )
    grouped["avg_settlement_lag_days"] = np.round(grouped["avg_settlement_lag_days"], 2)
    grouped["total_volume_usd"] = np.round(grouped["total_volume_usd"], 2)
    grouped["total_amount_at_risk"] = np.round(grouped["total_amount_at_risk"], 2)

    return grouped.sort_values("total_amount_at_risk", ascending=False).reset_index(drop=True)


def build_aging_summary(df: pd.DataFrame) -> pd.DataFrame:
    """Summarize transaction counts, share, volume, and exposure by aging bucket."""
    total_txns = len(df)
    grouped = (
        df.groupby("aging_bucket", as_index=False)
        .agg(
            transaction_count=("txn_id", "count"),
            total_volume_usd=("gross_amount", "sum"),
            total_amount_at_risk=("amount_at_risk", "sum"),
        )
    )
    grouped["pct_of_total"] = np.round(grouped["transaction_count"] / total_txns * 100.0, 2)
    grouped["total_volume_usd"] = np.round(grouped["total_volume_usd"], 2)
    grouped["total_amount_at_risk"] = np.round(grouped["total_amount_at_risk"], 2)

    grouped["aging_bucket"] = pd.Categorical(
        grouped["aging_bucket"], categories=AGING_ORDER, ordered=True
    )
    return grouped.sort_values("aging_bucket").reset_index(drop=True)


def build_daily_trends(df: pd.DataFrame, sla_days_threshold: int) -> pd.DataFrame:
    """Compute daily reconciliation and SLA trend metrics."""
    breach_label = f"Delayed (SLA Breach >{sla_days_threshold} Days)"
    work = df.assign(
        is_matched=(df["recon_status"] == "Matched").astype(int),
        is_exception=(df["recon_status"] != "Matched").astype(int),
        is_sla_breach=(df["sla_status"] == breach_label).astype(int),
    )

    daily = (
        work.groupby("txn_date", as_index=False)
        .agg(
            total_transactions=("txn_id", "count"),
            matched_count=("is_matched", "sum"),
            exception_count=("is_exception", "sum"),
            sla_breach_count=("is_sla_breach", "sum"),
            total_volume_usd=("gross_amount", "sum"),
            total_amount_at_risk=("amount_at_risk", "sum"),
        )
    )
    daily["reconciliation_rate_pct"] = np.round(
        daily["matched_count"] / daily["total_transactions"] * 100.0, 2
    )
    daily["total_volume_usd"] = np.round(daily["total_volume_usd"], 2)
    daily["total_amount_at_risk"] = np.round(daily["total_amount_at_risk"], 2)
    return daily.sort_values("txn_date").reset_index(drop=True)


def run_sla_analytics(
    master_path: Path = MASTER_PATH,
    config_path: Path = DEFAULT_CONFIG_PATH,
    tables_dir: Path = TABLES_DIR,
) -> dict[str, pd.DataFrame]:
    """Run SLA compliance, aging, and risk profiling and export analytical tables."""
    logger = get_logger("sla_analytics")
    cfg = load_config(config_path)
    sla_days_threshold = int(cfg["sla_days_threshold"])

    logger.info("Loading reconciled master dataset from %s", master_path)
    master_df = pd.read_csv(master_path)

    enriched_df = enrich_sla_columns(master_df, sla_days_threshold=sla_days_threshold)
    enriched_df.to_csv(master_path, index=False)

    merchant_scorecard = build_merchant_scorecard(enriched_df, sla_days_threshold)
    gateway_perf = build_gateway_performance(enriched_df, sla_days_threshold)
    aging_summary = build_aging_summary(enriched_df)
    daily_trends = build_daily_trends(enriched_df, sla_days_threshold)

    tables_dir.mkdir(parents=True, exist_ok=True)
    merchant_path = tables_dir / "merchant_risk_scorecard.csv"
    gateway_path = tables_dir / "gateway_sla_performance.csv"
    aging_path = tables_dir / "aging_bucket_summary.csv"
    daily_path = tables_dir / "daily_recon_trends.csv"

    merchant_scorecard.to_csv(merchant_path, index=False)
    gateway_perf.to_csv(gateway_path, index=False)
    aging_summary.to_csv(aging_path, index=False)
    daily_trends.to_csv(daily_path, index=False)

    sla_counts = enriched_df["sla_status"].value_counts().to_dict()
    logger.info("Enriched %s with SLA & aging columns", master_path)
    logger.info("SLA breakdown: %s", sla_counts)
    logger.info(
        "Risk tiers: %s",
        merchant_scorecard["risk_tier"].value_counts().to_dict(),
    )
    logger.info(
        "Exported tables -> merchant: %d | gateway: %d | aging: %d | daily: %d",
        len(merchant_scorecard),
        len(gateway_perf),
        len(aging_summary),
        len(daily_trends),
    )

    return {
        "merchant_risk_scorecard": merchant_scorecard,
        "gateway_sla_performance": gateway_perf,
        "aging_bucket_summary": aging_summary,
        "daily_recon_trends": daily_trends,
    }


if __name__ == "__main__":
    run_sla_analytics()
