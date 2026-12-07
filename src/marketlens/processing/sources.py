"""Parse every file in a snapshot into one in-memory bundle."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import pandas as pd

from marketlens.config import Settings
from marketlens.processing.parsers import (
    ShillerWorkbook,
    parse_cboe_vix,
    parse_fred_csv,
    parse_shiller,
    parse_yahoo_csv,
)


@dataclass(frozen=True)
class ParsedSources:
    sp500_price: pd.DataFrame
    sp500_tr: pd.DataFrame
    vix: pd.DataFrame
    shiller: ShillerWorkbook
    fred: dict[str, pd.Series]  # keyed by configured column name

    def interim_tables(self) -> dict[str, pd.DataFrame]:
        """Every parsed series as a table, named for its file in data/interim/."""
        tables = {
            "sp500_price_daily": self.sp500_price,
            "sp500_tr_daily": self.sp500_tr,
            "vix_cboe_daily": self.vix,
            "shiller_monthly": self.shiller.data,
        }
        for column, series in self.fred.items():
            tables[f"fred_{column}"] = series.rename(column).to_frame()
        return tables


def parse_snapshot(snapshot_dir: Path, settings: Settings) -> ParsedSources:
    fred_dir = snapshot_dir / "fred"
    return ParsedSources(
        sp500_price=parse_yahoo_csv(snapshot_dir / "yahoo" / "sp500_price.csv"),
        sp500_tr=parse_yahoo_csv(snapshot_dir / "yahoo" / "sp500_tr.csv"),
        vix=parse_cboe_vix(snapshot_dir / "cboe" / "VIX_History.csv"),
        shiller=parse_shiller(snapshot_dir / "shiller" / "ie_data.xls"),
        fred={
            spec.column: parse_fred_csv(fred_dir / f"{spec.series_id}.csv", spec.frequency)
            for spec in settings.fred_series
        },
    )
