"""Centralized logging configuration for the reconciliation pipeline."""

from __future__ import annotations

import logging
import sys
from pathlib import Path

DEFAULT_LOG_PATH = Path(__file__).resolve().parent.parent / "outputs" / "reports" / "pipeline.log"
LOG_FORMAT = "%(asctime)s | %(levelname)-8s | %(name)s | %(message)s"
DATE_FORMAT = "%Y-%m-%d %H:%M:%S"


def get_logger(
    name: str = "reconciliation_pipeline",
    log_file: str | Path = DEFAULT_LOG_PATH,
    level: int = logging.INFO,
) -> logging.Logger:
    """Return a configured logger that writes to both console and a log file.

    Args:
        name: Logger name.
        log_file: Destination path for the file handler.
        level: Logging threshold level.

    Returns:
        Configured ``logging.Logger`` instance.
    """
    logger = logging.getLogger(name)
    logger.setLevel(level)
    logger.propagate = False

    if logger.handlers:
        return logger

    formatter = logging.Formatter(fmt=LOG_FORMAT, datefmt=DATE_FORMAT)

    console_handler = logging.StreamHandler(sys.stdout)
    console_handler.setLevel(level)
    console_handler.setFormatter(formatter)

    log_path = Path(log_file)
    log_path.parent.mkdir(parents=True, exist_ok=True)
    file_handler = logging.FileHandler(log_path, encoding="utf-8")
    file_handler.setLevel(level)
    file_handler.setFormatter(formatter)

    logger.addHandler(console_handler)
    logger.addHandler(file_handler)

    return logger
