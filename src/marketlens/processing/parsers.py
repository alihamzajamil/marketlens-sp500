"""Parsers that turn raw source files into tidy pandas objects.

Parsers standardise types and dates and nothing else. They never fill, drop or
smooth values: a blank in the source comes out as NaN, so the quality report
sees exactly what the source provided.

Date conventions (see docs/ARCHITECTURE.md):
- daily data is indexed by the exchange-local trading date, tz-naive;
- monthly and quarterly data is indexed by the last calendar day of the period.
"""

from __future__ import annotations

import logging
from pathlib import Path
from typing import NamedTuple

import numpy as np
import pandas as pd

log = logging.getLogger(__name__)

INDEX_NAME = "date"


class SourceFormatError(ValueError):
    """The file no longer looks the way the parser expects."""


# --------------------------------------------------------------------- Yahoo


def parse_yahoo_csv(path: Path) -> pd.DataFrame:
    frame = pd.read_csv(path)
    expected = ["Date", "Open", "High", "Low", "Close", "Adj Close", "Volume"]
    if list(frame.columns) != expected:
        raise SourceFormatError(f"{path.name}: unexpected columns {list(frame.columns)}")

    # Timestamps look like "1928-01-03 00:00:00-05:00". The leading date is already
    # the New York trading date, so we take it as-is instead of converting via UTC.
    dates = pd.to_datetime(frame["Date"].str.slice(0, 10), format="%Y-%m-%d")

    prices = frame[["Open", "High", "Low", "Close", "Adj Close"]]
    # Yahoo stores index levels as float32, so 17.76 arrives as 17.760000228881836.
    # The indices are published to two decimals; rounding restores the true value.
    prices = prices.round(2)

    out = pd.DataFrame(
        {
            "open": prices["Open"].to_numpy(),
            "high": prices["High"].to_numpy(),
            "low": prices["Low"].to_numpy(),
            "close": prices["Close"].to_numpy(),
            "adj_close": prices["Adj Close"].to_numpy(),
            "volume": frame["Volume"].to_numpy(),
        },
        index=pd.DatetimeIndex(dates, name=INDEX_NAME),
    )
    return _require_clean_index(out, path.name)


# ---------------------------------------------------------------------- FRED

_PERIOD_END = {"M": pd.offsets.MonthEnd(0), "Q": pd.offsets.QuarterEnd(0)}


def parse_fred_csv(path: Path, frequency: str) -> pd.Series:
    """Parse a fredgraph.csv download into a float Series.

    FRED marks missing observations with "." in older files and an empty field
    in newer ones; both become NaN. Anything else non-numeric is an error.
    """
    frame = pd.read_csv(path, na_values=["."], keep_default_na=True)
    if frame.shape[1] != 2:
        raise SourceFormatError(f"{path.name}: expected 2 columns, found {frame.shape[1]}")
    date_column, series_id = frame.columns

    dates = pd.DatetimeIndex(pd.to_datetime(frame[date_column], format="%Y-%m-%d"))
    values = pd.to_numeric(frame[series_id], errors="raise").astype(float)

    if frequency in _PERIOD_END:
        # FRED labels a period by its first day. Check that assumption still holds
        # before shifting to period-end, because getting it wrong silently
        # misaligns every macro series by a month.
        if not (dates.day == 1).all():
            raise SourceFormatError(f"{path.name}: {frequency} dates are not period starts")
        if frequency == "Q" and not dates.month.isin([1, 4, 7, 10]).all():
            raise SourceFormatError(f"{path.name}: quarterly dates are not quarter starts")
        dates = dates + _PERIOD_END[frequency]
    elif frequency != "D":
        raise ValueError(f"Unknown frequency {frequency!r}")

    series = pd.Series(values.to_numpy(), index=dates.rename(INDEX_NAME), name=series_id)
    return _require_clean_index(series, path.name)


# ---------------------------------------------------------------------- CBOE


def parse_cboe_vix(path: Path) -> pd.DataFrame:
    frame = pd.read_csv(path)
    expected = ["DATE", "OPEN", "HIGH", "LOW", "CLOSE"]
    if list(frame.columns) != expected:
        raise SourceFormatError(f"{path.name}: unexpected columns {list(frame.columns)}")

    dates = pd.to_datetime(frame["DATE"], format="%m/%d/%Y")
    out = frame[["OPEN", "HIGH", "LOW", "CLOSE"]].astype(float)
    out.columns = ["open", "high", "low", "close"]
    out.index = pd.DatetimeIndex(dates, name=INDEX_NAME)
    return _require_clean_index(out, path.name)


# ------------------------------------------------------------------- Shiller

# Shiller's sheet repeats header labels ("Price", "Earnings" appear twice), so
# columns are taken by position and the label at each position is verified.
_SHILLER_COLUMNS = {
    0: ("Date", "decimal_date"),
    1: ("P", "price"),
    2: ("D", "dividend"),
    3: ("E", "earnings"),
    4: ("CPI", "cpi"),
    6: ("Rate GS10", "long_rate"),
    12: ("CAPE", "cape"),
}


class ShillerWorkbook(NamedTuple):
    data: pd.DataFrame
    # Free-text notes below the table, e.g. "Nov/Dec CPI estimated".
    notes: list[str]


def decimal_date_to_month_end(values: pd.Series) -> pd.DatetimeIndex:
    """Convert Shiller's decimal dates (1871.01, ..., 1871.09, 1871.1, 1871.11).

    The month is the two-digit fraction, but Excel drops the trailing zero for
    October, so it arrives as 1871.1. Treating the fraction as a string ("1")
    would read that as January. Rounding to two places and multiplying the
    fraction by 100 gives 10 for October and works for every other month too.
    """
    rounded = values.astype(float).round(2)
    years = np.floor(rounded).astype(int)
    months = ((rounded - years) * 100).round().astype(int)
    if not months.between(1, 12).all():
        bad = values[~months.between(1, 12)].tolist()[:5]
        raise SourceFormatError(f"Unparseable Shiller dates: {bad}")
    starts = pd.to_datetime({"year": years, "month": months, "day": 1})
    return pd.DatetimeIndex(starts + pd.offsets.MonthEnd(0), name=INDEX_NAME)


def parse_shiller(path: Path) -> ShillerWorkbook:
    raw = pd.read_excel(path, sheet_name="Data", header=None, engine="calamine")

    first_column = raw.iloc[:, 0].astype(str).str.strip()
    header_rows = raw.index[first_column == "Date"]
    if len(header_rows) != 1:
        raise SourceFormatError(
            f"{path.name}: expected one 'Date' header row, found {len(header_rows)}"
        )
    header = raw.iloc[header_rows[0]]

    mismatched = {
        position: str(header.iloc[position]).strip()
        for position, (label, _) in _SHILLER_COLUMNS.items()
        if str(header.iloc[position]).strip() != label
    }
    if mismatched:
        raise SourceFormatError(f"{path.name}: Shiller column layout changed at {mismatched}")

    body = raw.iloc[header_rows[0] + 1 :, list(_SHILLER_COLUMNS)]
    body.columns = [name for _, name in _SHILLER_COLUMNS.values()]

    # Data rows have a numeric date; the rows below the table hold notes.
    is_data = pd.to_numeric(body["decimal_date"], errors="coerce").notna()
    notes_block = raw.iloc[header_rows[0] + 1 :][~is_data.to_numpy()]
    notes = [
        str(v).strip() for v in notes_block.to_numpy().ravel() if isinstance(v, str) and v.strip()
    ]

    body = body[is_data]
    data = body.drop(columns="decimal_date").apply(pd.to_numeric, errors="raise").astype(float)
    data.index = decimal_date_to_month_end(body["decimal_date"])

    expected = pd.date_range(data.index[0], data.index[-1], freq="ME")
    if not data.index.equals(expected):
        raise SourceFormatError(f"{path.name}: Shiller months are not contiguous")

    return ShillerWorkbook(data=data, notes=notes)


# ------------------------------------------------------------------- helpers


def _require_clean_index[T: (pd.Series, pd.DataFrame)](obj: T, label: str) -> T:
    if obj.index.has_duplicates:
        dupes = obj.index[obj.index.duplicated()].unique()[:5].tolist()
        raise SourceFormatError(f"{label}: duplicate dates {dupes}")
    if not obj.index.is_monotonic_increasing:
        # Harmless to sort, but it would mean the source changed its export, so
        # say so rather than fix it quietly.
        log.warning("%s: rows were out of date order and have been sorted", label)
        obj = obj.sort_index()
    return obj
