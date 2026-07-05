import os
import sys
from pathlib import Path

from loguru import logger


_CONSOLE_FORMAT = (
    "<white>{time:HH:mm:ss}</white> | "
    "<level>{level:<8}</level> | "
    "<blue>{module}</blue>:<white>{line}</white> | "
    "<level>{message}</level>"
)

_FILE_FORMAT = "{time:YYYY-MM-DD HH:mm:ss} | {level:<8} | {module}:{line} | {message}"

_LOG_LEVEL = os.getenv("LOG_LEVEL", "INFO").upper()
_LOG_TO_FILE = os.getenv("LOG_TO_FILE", "false").lower() in {"1", "true", "yes", "on"}


def _configure_logger():
    logger.remove()
    logger.level("DEBUG", color="<magenta>")
    logger.level("INFO", color="<cyan>")
    logger.level("SUCCESS", color="<green>")
    logger.level("WARNING", color="<yellow>")
    logger.level("ERROR", color="<red>")
    logger.level("CRITICAL", color="<red><bold>")

    logger.add(
        sys.stdout,
        level=_LOG_LEVEL,
        format=_CONSOLE_FORMAT,
        colorize=True,
        backtrace=False,
        diagnose=False,
        enqueue=False,
    )

    if _LOG_TO_FILE:
        logs_dir = Path("logs")
        logs_dir.mkdir(parents=True, exist_ok=True)
        logger.add(
            logs_dir / "smoll_url.log",
            level=_LOG_LEVEL,
            format=_FILE_FORMAT,
            rotation="1 day",
            retention="7 days",
            colorize=False,
            backtrace=False,
            diagnose=False,
            enqueue=False,
        )

    return logger


log = _configure_logger()
