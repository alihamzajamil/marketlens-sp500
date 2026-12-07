"""Load the processed tables produced by the M1 pipeline."""

from __future__ import annotations

import json
from dataclasses import dataclass
from typing import Any

import pandas as pd

from marketlens.config import Paths


@dataclass(frozen=True)
class ProcessedData:
    daily: pd.DataFrame
    monthly: pd.DataFrame
    macro: pd.DataFrame  # dated by the period each value describes
    macro_available: pd.DataFrame  # dated by when each value was published
    build: dict[str, Any]


def load_processed(paths: Paths | None = None) -> ProcessedData:
    paths = paths or Paths.default()
    build_file = paths.processed / "build.json"
    if not build_file.exists():
        raise FileNotFoundError(
            f"No processed data in {paths.processed}. Run `uv run python scripts/build_data.py`."
        )
    return ProcessedData(
        daily=pd.read_parquet(paths.processed / "market_daily.parquet"),
        monthly=pd.read_parquet(paths.processed / "market_monthly.parquet"),
        macro=pd.read_parquet(paths.processed / "macro_monthly.parquet"),
        macro_available=pd.read_parquet(paths.processed / "macro_monthly_available.parquet"),
        build=json.loads(build_file.read_text()),
    )
