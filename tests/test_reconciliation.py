"""Unit and integration tests for the reconciliation pipeline."""

from pathlib import Path
import sqlite3

import pandas as pd
import yaml

from src.logger import get_logger

PROJECT_ROOT = Path(__file__).resolve().parent.parent
MASTER_PATH = PROJECT_ROOT / "data" / "processed" / "reconciled_master.csv"
DB_PATH = PROJECT_ROOT / "data" / "warehouse" / "recon_dw.db"
CONFIG_PATH = PROJECT_ROOT / "config" / "config.yaml"


def test_config_loads_expected_keys() -> None:
    """Verify config/config.yaml contains required pipeline parameters."""
    with CONFIG_PATH.open("r", encoding="utf-8") as fh:
        cfg = yaml.safe_load(fh)

    assert cfg["num_transactions"] == 50000
    assert cfg["random_seed"] == 42
    assert cfg["amount_tolerance"] == 0.50
    assert cfg["sla_days_threshold"] == 2
    assert cfg["gateway_fee_pct"] == 0.02
    assert cfg["anomaly_rates"] == {
        "missing_in_gateway": 0.015,
        "missing_in_bank": 0.025,
        "amount_mismatch": 0.018,
        "duplicate_entries": 0.012,
        "sla_breach": 0.04,
    }


def test_logger_writes_to_file_and_console(tmp_path: Path) -> None:
    """Verify logger writes formatted messages to the specified log file."""
    log_file = tmp_path / "test_pipeline.log"
    logger = get_logger(name="test_logger_instance", log_file=log_file)
    logger.info("Pipeline initialization check")
    logger.error("Simulated error check")

    for handler in logger.handlers:
        handler.flush()

    content = log_file.read_text(encoding="utf-8")
    assert "INFO" in content
    assert "Pipeline initialization check" in content
    assert "ERROR" in content
    assert "Simulated error check" in content


def test_reconciled_master_no_null_keys_or_status() -> None:
    """Verify reconciled_master.csv contains zero null txn_id or recon_status values."""
    df = pd.read_csv(MASTER_PATH)
    assert len(df) > 0
    assert df["txn_id"].isna().sum() == 0
    assert df["recon_status"].isna().sum() == 0


def test_matched_transactions_within_tolerance() -> None:
    """Verify all Matched transactions strictly satisfy abs(bank_variance) <= amount_tolerance."""
    with CONFIG_PATH.open("r", encoding="utf-8") as fh:
        tolerance = float(yaml.safe_load(fh)["amount_tolerance"])

    df = pd.read_csv(MASTER_PATH)
    matched = df.loc[df["recon_status"] == "Matched"]
    assert len(matched) > 0
    assert (matched["bank_variance"].abs() <= tolerance).all()


def test_missing_in_bank_has_positive_exposure() -> None:
    """Verify every Missing in Bank (Unsettled) transaction has amount_at_risk > 0."""
    df = pd.read_csv(MASTER_PATH)
    unsettled = df.loc[df["recon_status"] == "Missing in Bank (Unsettled)"]
    assert len(unsettled) > 0
    assert (unsettled["amount_at_risk"] > 0).all()


def test_settled_transactions_non_negative_lag() -> None:
    """Verify settlement_lag_days >= 0 for all settled transactions."""
    df = pd.read_csv(MASTER_PATH)
    settled = df.loc[df["settlement_lag_days"].notna()]
    assert len(settled) > 0
    assert (settled["settlement_lag_days"] >= 0).all()


def test_sqlite_warehouse_and_powerbi_views() -> None:
    """Verify fact_reconciliation row count matches CSV and all 5 Power BI views return rows."""
    master_df = pd.read_csv(MASTER_PATH)
    views = [
        "vw_exec_recon_kpis",
        "vw_merchant_scorecard",
        "vw_gateway_sla",
        "vw_aging_exposure",
        "vw_daily_trends",
    ]
    with sqlite3.connect(DB_PATH) as conn:
        fact_count = conn.execute("SELECT COUNT(*) FROM fact_reconciliation").fetchone()[0]
        assert fact_count == len(master_df)

        for view_name in views:
            rows = conn.execute(f"SELECT COUNT(*) FROM {view_name}").fetchone()[0]
            assert rows > 0, f"View {view_name} returned 0 rows"
