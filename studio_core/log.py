"""Logs claros en /logs (un archivo por día) y en consola."""
from __future__ import annotations

import logging
from datetime import date
from pathlib import Path


def get_logger(name: str = "studio", logs_dir: str | Path | None = None) -> logging.Logger:
    logger = logging.getLogger(name)
    if logger.handlers:
        return logger
    logger.setLevel(logging.INFO)
    logger.propagate = False  # sin líneas repetidas cuando otra librería configura el logging raíz
    fmt = logging.Formatter("%(asctime)s [%(levelname)s] %(name)s: %(message)s", "%H:%M:%S")
    console = logging.StreamHandler()
    console.setFormatter(fmt)
    logger.addHandler(console)
    if logs_dir:
        Path(logs_dir).mkdir(parents=True, exist_ok=True)
        fh = logging.FileHandler(Path(logs_dir) / f"{date.today():%Y-%m-%d}.log", encoding="utf-8")
        fh.setFormatter(fmt)
        logger.addHandler(fh)
    return logger
