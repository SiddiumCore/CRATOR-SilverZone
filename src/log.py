"""CRATOR's console log (Rich formatting): ``from src.log import logger``.

``logger.info("Reading", count, "sheets")`` joins its parts with spaces, like print.
"""

from __future__ import annotations

import logging

from rich.logging import RichHandler

logging.basicConfig(level=logging.INFO, format="%(message)s", datefmt="[%X]", handlers=[RichHandler(rich_tracebacks=True)])


class _Log:
    def __init__(self, name: str) -> None:
        self._log = logging.getLogger(name)

    def _say(self, level: int, parts, sep: str) -> None:
        # stacklevel 3: report the caller's file and line, not this module's.
        self._log.log(level, sep.join(str(part) for part in parts), stacklevel=3)

    def debug(self, *parts: object, sep: str = " ") -> None:
        self._say(logging.DEBUG, parts, sep)

    def info(self, *parts: object, sep: str = " ") -> None:
        self._say(logging.INFO, parts, sep)

    def warning(self, *parts: object, sep: str = " ") -> None:
        self._say(logging.WARNING, parts, sep)

    def error(self, *parts: object, sep: str = " ") -> None:
        self._say(logging.ERROR, parts, sep)

    def critical(self, *parts: object, sep: str = " ") -> None:
        self._say(logging.CRITICAL, parts, sep)


logger = _Log("crator")
