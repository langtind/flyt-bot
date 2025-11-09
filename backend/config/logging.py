"""Logging configuration using loguru

This module sets up application-wide logging with:
- Colored console output for better readability
- Multiple log levels (DEBUG, INFO, WARNING, ERROR, CRITICAL)
- Automatic log rotation
- Context-rich formatting
"""

import sys
from pathlib import Path
from loguru import logger


def setup_logging(level: str = "INFO", log_to_file: bool = True) -> None:
    """
    Configure loguru logger for the application.

    Args:
        level: Log level (DEBUG, INFO, WARNING, ERROR, CRITICAL)
        log_to_file: Whether to also log to file (in addition to console)
    """
    # Remove default handler
    logger.remove()

    # Add colorized console handler
    logger.add(
        sys.stderr,
        format="<green>{time:YYYY-MM-DD HH:mm:ss}</green> | <level>{level: <8}</level> | <cyan>{name}</cyan>:<cyan>{function}</cyan>:<cyan>{line}</cyan> - <level>{message}</level>",
        level=level,
        colorize=True,
        backtrace=True,
        diagnose=True,
    )

    # Optionally add file handler with rotation
    if log_to_file:
        log_dir = Path("../logs")
        log_dir.mkdir(exist_ok=True)

        logger.add(
            log_dir / "app.log",
            format="{time:YYYY-MM-DD HH:mm:ss} | {level: <8} | {name}:{function}:{line} - {message}",
            level=level,
            rotation="10 MB",  # Rotate when file reaches 10MB
            retention="7 days",  # Keep logs for 7 days
            compression="zip",  # Compress rotated logs
            backtrace=True,
            diagnose=True,
        )

    logger.info(f"Logging configured with level={level}, log_to_file={log_to_file}")


# Initialize logging on module import (can be overridden by calling setup_logging())
setup_logging(level="INFO", log_to_file=True)


# Export logger for use throughout the application
__all__ = ["logger", "setup_logging"]
