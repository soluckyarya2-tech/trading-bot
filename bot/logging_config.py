"""
Centralized logging configuration for the trading bot.

Logs go to:
  - logs/trading_bot.log  (rotating file, all levels DEBUG+)
  - console                (INFO+ only, human-friendly)

Keeping API request/response logging in one place makes it easy to
audit every call the bot makes to Binance without cluttering stdout.
"""

import logging
import os
from logging.handlers import RotatingFileHandler

LOG_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "logs")
LOG_FILE = os.path.join(LOG_DIR, "trading_bot.log")

_LOGGER_NAME = "trading_bot"


def setup_logger(log_file: str = LOG_FILE, level: int = logging.DEBUG) -> logging.Logger:
    """Configure and return the shared trading_bot logger.

    Safe to call multiple times (e.g. once per CLI invocation) — it will
    not attach duplicate handlers.
    """
    os.makedirs(os.path.dirname(log_file), exist_ok=True)

    logger = logging.getLogger(_LOGGER_NAME)
    logger.setLevel(level)

    if logger.handlers:
        # Already configured (e.g. in tests or repeated CLI calls in one process)
        return logger

    fmt = logging.Formatter(
        fmt="%(asctime)s | %(levelname)-8s | %(name)s | %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )

    # Rotating file handler: keeps last 5 files of 1MB each, never grows unbounded
    file_handler = RotatingFileHandler(log_file, maxBytes=1_000_000, backupCount=5)
    file_handler.setLevel(logging.DEBUG)
    file_handler.setFormatter(fmt)

    console_handler = logging.StreamHandler()
    console_handler.setLevel(logging.INFO)
    console_handler.setFormatter(logging.Formatter("%(levelname)s: %(message)s"))

    logger.addHandler(file_handler)
    logger.addHandler(console_handler)
    logger.propagate = False

    return logger


def get_logger() -> logging.Logger:
    """Fetch the already-configured logger (call setup_logger first)."""
    return logging.getLogger(_LOGGER_NAME)
