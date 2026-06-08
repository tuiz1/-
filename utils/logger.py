"""
Logging setup using loguru.
Provides structured, colorful logging with file rotation.
"""

import sys
from pathlib import Path
from loguru import logger

from config.settings import settings


def setup_logging() -> None:
    """Initialize loguru with console and file sinks."""

    # Remove default handler
    logger.remove()

    # Console sink — colorful, human-readable
    logger.add(
        sys.stderr,
        format=(
            "<green>{time:HH:mm:ss}</green> | "
            "<level>{level: <8}</level> | "
            "<cyan>{name}</cyan>:<cyan>{function}</cyan>:<cyan>{line}</cyan> | "
            "<level>{message}</level>"
        ),
        level=settings.log_level,
        colorize=True,
    )

    # File sink — structured, with rotation
    log_path = Path(settings.log_file)
    logger.add(
        log_path,
        format=(
            "{time:YYYY-MM-DD HH:mm:ss.SSS} | {level: <8} | "
            "{name}:{function}:{line} | {message}"
        ),
        level="DEBUG",
        rotation="10 MB",
        retention="7 days",
        compression="gz",
    )

    logger.info(f"Logging initialized | level={settings.log_level} | file={log_path}")


def get_logger(name: str):
    """Get a logger instance bound with the given name."""
    return logger.bind(name=name)
