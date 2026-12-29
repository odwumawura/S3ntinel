"""Logging setup. Single shared logger so every module reports consistently."""
from __future__ import annotations

import logging
import os
import sys

_LOG_LEVEL = os.environ.get("LOG_LEVEL", "INFO").upper()

logger = logging.getLogger("memebot")
if not logger.handlers:
    _h = logging.StreamHandler(sys.stdout)
    _h.setFormatter(logging.Formatter(
        "%(asctime)s | %(levelname)-5s | %(name)s | %(message)s",
        datefmt="%H:%M:%S",
    ))
    logger.addHandler(_h)
    logger.setLevel(_LOG_LEVEL)
    logger.propagate = False


def set_level(level: str) -> None:
    logger.setLevel(level.upper())
