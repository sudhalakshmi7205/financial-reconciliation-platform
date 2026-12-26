"""One-command master runner for the Financial Transaction Reconciliation & Settlement Analytics Pipeline."""

from __future__ import annotations

import sys
import time

import pytest

from src.data_generator import run_data_generation
from src.logger import get_logger
from src.reconciler import run_reconciliation
from src.sla_analytics import run_sla_analytics
from src.sql_builder import run_sql_warehouse_build
from src.visuals import generate_all_charts


def main() -> int:
    """Execute all pipeline stages sequentially with timing and run pytest verification."""
    logger = get_logger("run_pipeline")
    pipeline_start = time.perf_counter()

    stages = [
        ("1. Data Generation", run_data_generation),
        ("2. Three-Way Reconciliation", run_reconciliation),
        ("3. SLA & Risk Analytics", run_sla_analytics),
        ("4. SQLite Warehouse & Views", run_sql_warehouse_build),
        ("5. Executive Visualizations", generate_all_charts),
    ]

    logger.info("Starting end-to-end Financial Reconciliation & Settlement Analytics Pipeline...")
    for stage_name, fn in stages:
        t0 = time.perf_counter()
        logger.info("Running stage: %s", stage_name)
        fn()
        elapsed = time.perf_counter() - t0
        logger.info("Completed %s in %.2fs", stage_name, elapsed)

    t0 = time.perf_counter()
    logger.info("Running stage: 6. Automated Pytest Suite")
    exit_code = pytest.main(["-v"])
    elapsed = time.perf_counter() - t0
    logger.info("Completed 6. Automated Pytest Suite in %.2fs (exit_code=%d)", elapsed, exit_code)

    total_elapsed = time.perf_counter() - pipeline_start
    logger.info("Full pipeline finished in %.2fs", total_elapsed)
    return int(exit_code)


if __name__ == "__main__":
    sys.exit(main())
