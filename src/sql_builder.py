"""SQLite star-schema warehouse builder, analytical query runner, and view verifier."""

from __future__ import annotations

import re
import sqlite3
from pathlib import Path

import pandas as pd

from src.logger import get_logger

PROJECT_ROOT = Path(__file__).resolve().parent.parent
MASTER_PATH = PROJECT_ROOT / "data" / "processed" / "reconciled_master.csv"
SCORECARD_PATH = PROJECT_ROOT / "outputs" / "tables" / "merchant_risk_scorecard.csv"
DB_PATH = PROJECT_ROOT / "data" / "warehouse" / "recon_dw.db"
DDL_PATH = PROJECT_ROOT / "sql" / "01_ddl_schema.sql"
QUERIES_PATH = PROJECT_ROOT / "sql" / "02_reconciliation_queries.sql"
VIEWS_PATH = PROJECT_ROOT / "sql" / "03_powerbi_views.sql"
VERIFICATION_PATH = PROJECT_ROOT / "outputs" / "reports" / "sql_verification.txt"


def parse_named_queries(sql_text: str) -> list[tuple[str, str]]:
    """Split a SQL file into (title, statement) pairs using `-- [Q#] ...` headers."""
    pattern = re.compile(r"^--\s*(\[Q\d+\].*)$", flags=re.MULTILINE)
    matches = list(pattern.finditer(sql_text))
    queries: list[tuple[str, str]] = []
    for idx, match in enumerate(matches):
        title = match.group(1).strip()
        start = match.end()
        end = matches[idx + 1].start() if idx + 1 < len(matches) else len(sql_text)
        stmt = sql_text[start:end].strip().rstrip(";")
        if stmt:
            queries.append((title, stmt))
    return queries


def build_dimension_and_fact_frames(
    master_df: pd.DataFrame, scorecard_df: pd.DataFrame
) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    """Prepare normalized dim_merchant, dim_date, and fact_reconciliation DataFrames."""
    dim_merchant = scorecard_df[
        ["merchant_id", "merchant_name", "merchant_category", "risk_tier"]
    ].drop_duplicates(subset=["merchant_id"])

    dates = pd.to_datetime(master_df["txn_date"]).drop_duplicates().sort_values()
    dim_date = pd.DataFrame(
        {
            "date_key": dates.dt.strftime("%Y%m%d").astype(int),
            "full_date": dates.dt.strftime("%Y-%m-%d"),
            "year": dates.dt.year.astype(int),
            "month": dates.dt.month.astype(int),
            "month_name": dates.dt.strftime("%B"),
            "day_of_week": dates.dt.strftime("%A"),
        }
    ).reset_index(drop=True)

    fact = master_df.copy()
    fact["date_key"] = pd.to_datetime(fact["txn_date"]).dt.strftime("%Y%m%d").astype(int)
    fact_reconciliation = fact[
        [
            "txn_id",
            "date_key",
            "merchant_id",
            "gateway_name",
            "payment_method",
            "gross_amount",
            "gateway_fee",
            "expected_net_amount",
            "settled_amount",
            "bank_variance",
            "amount_at_risk",
            "recon_status",
            "settlement_lag_days",
            "sla_status",
            "aging_bucket",
        ]
    ]
    return dim_merchant, dim_date, fact_reconciliation


def run_sql_warehouse_build(
    master_path: Path = MASTER_PATH,
    scorecard_path: Path = SCORECARD_PATH,
    db_path: Path = DB_PATH,
    ddl_path: Path = DDL_PATH,
    queries_path: Path = QUERIES_PATH,
    views_path: Path = VIEWS_PATH,
    verification_path: Path = VERIFICATION_PATH,
) -> None:
    """Build SQLite warehouse, create Power BI views, and verify all analytical queries."""
    logger = get_logger("sql_builder")
    db_path.parent.mkdir(parents=True, exist_ok=True)
    verification_path.parent.mkdir(parents=True, exist_ok=True)

    logger.info("Reading processed datasets for warehouse load...")
    master_df = pd.read_csv(master_path)
    scorecard_df = pd.read_csv(scorecard_path)

    dim_merchant, dim_date, fact_recon = build_dimension_and_fact_frames(
        master_df, scorecard_df
    )

    ddl_sql = ddl_path.read_text(encoding="utf-8")
    views_sql = views_path.read_text(encoding="utf-8")
    queries_sql = queries_path.read_text(encoding="utf-8")
    named_queries = parse_named_queries(queries_sql)

    logger.info("Initializing SQLite warehouse at %s", db_path)
    with sqlite3.connect(db_path) as conn:
        conn.executescript(ddl_sql)

        dim_merchant.to_sql("dim_merchant", conn, if_exists="append", index=False)
        dim_date.to_sql("dim_date", conn, if_exists="append", index=False)
        fact_recon.to_sql(
            "fact_reconciliation", conn, if_exists="append", index=False, chunksize=5000
        )

        logger.info(
            "Loaded warehouse tables -> dim_merchant: %d | dim_date: %d | fact_reconciliation: %d",
            len(dim_merchant),
            len(dim_date),
            len(fact_recon),
        )

        conn.execute("ANALYZE;")
        conn.executescript(views_sql)
        logger.info("Executed ANALYZE and created Power BI semantic views.")

        report_sections: list[str] = [
            "SQL WAREHOUSE VERIFICATION REPORT",
            f"Database: {db_path}",
            f"Tables: dim_merchant={len(dim_merchant)}, dim_date={len(dim_date)}, fact_reconciliation={len(fact_recon)}",
            "=" * 80,
        ]

        for title, stmt in named_queries:
            result_df = pd.read_sql_query(stmt, conn)
            logger.info("Executed %s -> %d rows", title, len(result_df))
            report_sections.append(f"\n{title} ({len(result_df)} rows)")
            report_sections.append("-" * 80)
            report_sections.append(result_df.to_string(index=False))

        view_names = [
            "vw_exec_recon_kpis",
            "vw_merchant_scorecard",
            "vw_gateway_sla",
            "vw_aging_exposure",
            "vw_daily_trends",
        ]
        report_sections.append("\n" + "=" * 80)
        report_sections.append("POWER BI SEMANTIC VIEWS VERIFICATION (TOP 5 ROWS)")
        report_sections.append("=" * 80)
        for view in view_names:
            view_df = pd.read_sql_query(f"SELECT * FROM {view} LIMIT 5", conn)
            logger.info("Verified view %s -> %d sample rows", view, len(view_df))
            report_sections.append(f"\n[VIEW] {view}")
            report_sections.append("-" * 80)
            report_sections.append(view_df.to_string(index=False))

    verification_path.write_text("\n".join(report_sections) + "\n", encoding="utf-8")
    logger.info("Saved SQL verification output to %s", verification_path)


if __name__ == "__main__":
    run_sql_warehouse_build()
