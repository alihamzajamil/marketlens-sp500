"""Builders for small synthetic raw files in the exact formats of the real sources.

The integration tests run the whole pipeline on these, so they never need the
network. Values are chosen to be easy to reason about, not realistic.
"""

from __future__ import annotations

from pathlib import Path

import numpy as np
import openpyxl
import pandas as pd

from marketlens.config import Settings
from marketlens.ingest.snapshot import SnapshotWriter

SHILLER_HEADER = [
    "Date", "P", "D", "E", "CPI", "Fraction", "Rate GS10",
    "Price", "Dividend", "Price", "Earnings", "Earnings", "CAPE",
]  # fmt: skip


def write_shiller_workbook(
    path: Path,
    data: pd.DataFrame,
    header: list[str] = SHILLER_HEADER,
    notes: tuple[str, ...] = (),
) -> None:
    """Write a workbook laid out like Shiller's ie_data.xls (header on row 8)."""
    book = openpyxl.Workbook()
    sheet = book.active
    sheet.title = "Data"
    sheet.cell(row=2, column=1, value='Stock Market Data Used in "Irrational Exuberance"')
    for column, label in enumerate(header, start=1):
        sheet.cell(row=8, column=column, value=label)

    row = 9
    for month_end, values in data.iterrows():
        # 1927.1 for October, exactly as Excel stores it in the real file.
        sheet.cell(row=row, column=1, value=round(month_end.year + month_end.month / 100, 2))
        sheet.cell(row=row, column=2, value=values["price"])
        sheet.cell(row=row, column=3, value=_or_none(values["dividend"]))
        sheet.cell(row=row, column=4, value=_or_none(values["earnings"]))
        sheet.cell(row=row, column=5, value=values["cpi"])
        sheet.cell(row=row, column=6, value=month_end.year + (month_end.month - 0.5) / 12)
        sheet.cell(row=row, column=7, value=values["long_rate"])
        sheet.cell(row=row, column=13, value=_or_none(values["cape"]))
        row += 1
    for note in notes:
        sheet.cell(row=row, column=2, value=note)
        row += 1
    book.save(path)


def yahoo_csv(close: pd.Series) -> bytes:
    lines = ["Date,Open,High,Low,Close,Adj Close,Volume"]
    for day, price in close.items():
        lines.append(f"{day:%Y-%m-%d} 00:00:00-05:00,{price},{price},{price},{price},{price},0")
    return ("\n".join(lines) + "\n").encode()


def fred_csv(series_id: str, values: pd.Series) -> bytes:
    """``values`` is indexed the way FRED labels it (period start for M/Q)."""
    lines = [f"observation_date,{series_id}"]
    lines += [f"{day:%Y-%m-%d},{'' if pd.isna(v) else v}" for day, v in values.items()]
    return ("\n".join(lines) + "\n").encode()


def cboe_csv(close: pd.Series) -> bytes:
    lines = ["DATE,OPEN,HIGH,LOW,CLOSE"]
    lines += [f"{day:%m/%d/%Y},{v:.6f},{v:.6f},{v:.6f},{v:.6f}" for day, v in close.items()]
    return ("\n".join(lines) + "\n").encode()


def synthetic_world(official_drift: float = 0.0) -> dict[str, object]:
    """A five-month market (Dec 1927 - May 1928) plus matching macro series.

    The official total-return index starts in March 1928 and, unless
    ``official_drift`` is set, follows exactly the same dividend convention as
    our construction, so the tracking check should pass.
    """
    days = pd.bdate_range("1927-12-30", "1928-05-31")
    close = pd.Series(100 * 1.0005 ** np.arange(len(days)), index=days).round(2)

    months = pd.date_range("1927-06-30", "1928-06-30", freq="ME")
    shiller = pd.DataFrame(
        {
            "price": 100.0,
            "dividend": 12.0,  # one index point per month
            "earnings": 5.0,
            "cpi": 100 * 1.01 ** np.arange(len(months)),
            "long_rate": 4.0,
            "cape": np.nan,
        },
        index=months,
    )

    trading_days = close.groupby(days + pd.offsets.MonthEnd(0)).transform("size")
    tr_return = close.pct_change() + (1.0 / trading_days) / close.shift(1) + official_drift
    official_days = days[days >= "1928-03-01"]
    official_growth = (1 + tr_return.loc[official_days].iloc[1:]).cumprod()
    official = pd.concat([pd.Series([1000.0], index=official_days[:1]), 1000.0 * official_growth])

    vix_days = days[days >= "1928-02-01"]
    vix = pd.Series(20 + np.sin(np.arange(len(vix_days))), index=vix_days).round(2)

    return {"close": close, "shiller": shiller, "official": official, "vix": vix}


def build_synthetic_snapshot(raw_dir: Path, settings: Settings, official_drift: float = 0.0) -> str:
    world = synthetic_world(official_drift)
    shiller: pd.DataFrame = world["shiller"]  # type: ignore[assignment]

    month_starts = pd.date_range("1927-01-01", "1928-05-01", freq="MS")
    bls_months = pd.date_range("1928-01-01", "1928-05-01", freq="MS")
    bls_cpi = pd.Series(
        shiller["cpi"].reindex(bls_months + pd.offsets.MonthEnd(0)).to_numpy(), index=bls_months
    )
    bls_cpi.loc["1928-03-01"] = np.nan  # a known, isolated gap
    daily = pd.bdate_range("1928-01-02", "1928-05-31")
    daily_rate = pd.Series(3.0, index=daily)
    daily_rate.iloc[5] = np.nan  # a bond-market holiday

    fred = {
        "CPIAUCNS": bls_cpi,
        "CPIAUCSL": bls_cpi,
        "UNRATE": pd.Series(4.0, index=month_starts),
        "FEDFUNDS": pd.Series(2.0, index=bls_months),
        "TB3MS": pd.Series(3.0, index=month_starts),
        "GS10": pd.Series(4.0, index=month_starts),
        "INDPRO": pd.Series(50.0, index=month_starts),
        "USREC": pd.Series(0, index=month_starts),
        "GDPC1": pd.Series(
            1000 * 1.01 ** np.arange(6), index=pd.date_range("1927-01-01", periods=6, freq="QS")
        ),
        "DTB3": daily_rate,
        "DGS10": daily_rate + 1,
        "T10Y2Y": daily_rate - 2,
        "VIXCLS": world["vix"],
    }
    missing = {s.series_id for s in settings.fred_series} - set(fred)
    assert not missing, f"synthetic world lacks configured series {missing}"

    writer = SnapshotWriter(raw_dir)
    writer.add("yahoo", "sp500_price.csv", yahoo_csv(world["close"]), "synthetic")  # type: ignore[arg-type]
    writer.add("yahoo", "sp500_tr.csv", yahoo_csv(world["official"].round(2)), "synthetic")  # type: ignore[union-attr]
    writer.add("cboe", "VIX_History.csv", cboe_csv(world["vix"]), "synthetic")  # type: ignore[arg-type]
    for spec in settings.fred_series:
        writer.add(
            "fred",
            f"{spec.series_id}.csv",
            fred_csv(spec.series_id, fred[spec.series_id]),
            "synthetic",
        )

    workbook = raw_dir / "shiller.xlsx"
    write_shiller_workbook(workbook, shiller, notes=("Synthetic workbook for tests",))
    writer.add("shiller", "ie_data.xls", workbook.read_bytes(), "synthetic")
    workbook.unlink()
    writer.finalize()
    return writer.snapshot_id


def _or_none(value: float) -> float | None:
    return None if pd.isna(value) else float(value)
