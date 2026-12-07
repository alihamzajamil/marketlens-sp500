"""Project paths and data-source configuration.

Configuration is read from ``config/sources.toml``. Paths are passed around as a
``Paths`` object rather than read from globals, so tests can point the whole
pipeline at a temporary directory.
"""

from __future__ import annotations

import tomllib
from dataclasses import dataclass
from pathlib import Path
from typing import Any

PROJECT_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_CONFIG = PROJECT_ROOT / "config" / "sources.toml"

FREQUENCIES = frozenset({"D", "M", "Q"})


@dataclass(frozen=True)
class Paths:
    root: Path

    @property
    def raw(self) -> Path:
        return self.root / "data" / "raw"

    @property
    def interim(self) -> Path:
        return self.root / "data" / "interim"

    @property
    def processed(self) -> Path:
        return self.root / "data" / "processed"

    @property
    def reports(self) -> Path:
        return self.root / "reports"

    @classmethod
    def default(cls) -> Paths:
        return cls(PROJECT_ROOT)


@dataclass(frozen=True)
class FredSeries:
    series_id: str
    column: str
    frequency: str
    # None means the series must never be used as a predictive feature.
    lag_months: int | None


@dataclass(frozen=True)
class HttpSettings:
    timeout_seconds: float
    retries: int


@dataclass(frozen=True)
class Settings:
    active_snapshot: str
    http: HttpSettings
    yahoo_start: str
    yahoo_tickers: dict[str, str]
    cboe_vix_url: str
    shiller_page_url: str
    shiller_link_pattern: str
    shiller_file_url: str
    fred_base_url: str
    fred_series: tuple[FredSeries, ...]

    def fred_by_column(self) -> dict[str, FredSeries]:
        return {spec.column: spec for spec in self.fred_series}


def load_settings(path: Path = DEFAULT_CONFIG) -> Settings:
    with path.open("rb") as handle:
        raw = tomllib.load(handle)

    try:
        return Settings(
            active_snapshot=raw["snapshot"]["active"],
            http=HttpSettings(**raw["http"]),
            yahoo_start=raw["yahoo"]["start"],
            yahoo_tickers=dict(raw["yahoo"]["tickers"]),
            cboe_vix_url=raw["cboe"]["vix_url"],
            shiller_page_url=raw["shiller"]["page_url"],
            shiller_link_pattern=raw["shiller"]["link_pattern"],
            shiller_file_url=raw["shiller"].get("file_url", ""),
            fred_base_url=raw["fred"]["base_url"],
            fred_series=_parse_fred_series(raw["fred"]["series"]),
        )
    except KeyError as exc:
        raise ValueError(f"{path} is missing required key {exc}") from exc


def _parse_fred_series(table: dict[str, Any]) -> tuple[FredSeries, ...]:
    series = []
    for series_id, spec in table.items():
        frequency = spec["frequency"]
        if frequency not in FREQUENCIES:
            raise ValueError(f"FRED series {series_id}: unknown frequency {frequency!r}")
        series.append(
            FredSeries(
                series_id=series_id,
                column=spec["column"],
                frequency=frequency,
                lag_months=spec.get("lag_months"),
            )
        )

    columns = [s.column for s in series]
    if len(columns) != len(set(columns)):
        raise ValueError("FRED series must map to unique column names")
    return tuple(series)
