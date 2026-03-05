"""
Centralized logging configuration.
"""

import logging
import sys

_LEVEL_MAP = {
    "CRITICAL": logging.CRITICAL,
    "ERROR": logging.ERROR,
    "WARNING": logging.WARNING,
    "INFO": logging.INFO,
    "DEBUG": logging.DEBUG,
}


def setup_logger(name: str, level: str = "INFO") -> logging.Logger:
    """
    Get or create a named logger with console output.

    Reuses existing loggers by name, only updating the level.
    """
    logger = logging.getLogger(name)

    if logger.handlers:
        logger.setLevel(_LEVEL_MAP.get(level.upper(), logging.INFO))
        return logger

    logger.setLevel(_LEVEL_MAP.get(level.upper(), logging.INFO))

    handler = logging.StreamHandler(sys.stdout)
    formatter = logging.Formatter(
        "%(asctime)s | %(name)s | %(levelname)s | %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )
    handler.setFormatter(formatter)
    logger.addHandler(handler)

    return logger