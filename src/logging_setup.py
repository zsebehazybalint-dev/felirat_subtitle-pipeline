"""Naplozas beallitasa: konzol + logs/<stem>_pipeline.log fajl (UTF-8)."""

from __future__ import annotations

import logging
import sys
from pathlib import Path


def setup_logging(logs_dir: Path, base_name: str) -> logging.Logger:
    """Letrehoz egy loggert, amely a konzolra es fajlba is ir.

    A fajl neve: <logs_dir>/<base_name>_pipeline.log
    """
    logs_dir.mkdir(parents=True, exist_ok=True)
    log_file = logs_dir / f"{base_name}_pipeline.log"

    logger = logging.getLogger("subtitle_pipeline")
    logger.setLevel(logging.DEBUG)
    logger.handlers.clear()  # ismetelt hivasnal ne duplazodjon

    fmt = logging.Formatter(
        "%(asctime)s [%(levelname)s] %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )

    # Konzol (INFO es folotte)
    ch = logging.StreamHandler(stream=sys.stdout)
    ch.setLevel(logging.INFO)
    ch.setFormatter(fmt)
    logger.addHandler(ch)

    # Fajl (minden, DEBUG szinttol) - mindig UTF-8
    fh = logging.FileHandler(log_file, mode="w", encoding="utf-8")
    fh.setLevel(logging.DEBUG)
    fh.setFormatter(fmt)
    logger.addHandler(fh)

    logger.debug("Naplofajl: %s", log_file)
    return logger
