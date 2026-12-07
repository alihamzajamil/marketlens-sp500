"""Checks against the real downloaded data.

Skipped when no snapshot exists locally (e.g. a fresh clone). The expected
values are well-documented historical facts, independent of our sources, so
these tests catch parsing or alignment errors that synthetic data cannot.
"""

from __future__ import annotations

import pandas as pd
import pytest

from marketlens.config import Paths
from marketlens.ingest.snapshot import list_complete_snapshots
from marketlens.pipeline import build

pytestmark = pytest.mark.snapshot


@pytest.fixture(scope="module")
def processed(tmp_path_factory, settings):
    real = Paths.default()
    if not list_complete_snapshots(real.raw):
        pytest.skip("no local raw snapshot; run scripts/build_data.py --download")

    # Build into a scratch directory so the test never overwrites real outputs.
    scratch = Paths(tmp_path_factory.mktemp("real_build"))
    scratch.raw.parent.mkdir(parents=True)
    scratch.raw.symlink_to(real.raw)
    return build(scratch, settings).processed


@pytest.mark.parametrize(
    ("day", "close"),
    [
        ("2007-10-09", 1565.15),  # pre-GFC peak
        ("2009-03-09", 676.53),  # GFC low
        ("2020-02-19", 3386.15),  # pre-COVID peak
        ("2020-03-23", 2237.40),  # COVID low
    ],
)
def test_known_closes(processed, day, close):
    assert processed["market_daily"].loc[day, "close"] == pytest.approx(close, abs=0.005)


def test_black_monday(processed):
    assert processed["market_daily"].loc["1987-10-19", "price_return"] == pytest.approx(
        -0.2047, abs=5e-4
    )


def test_series_start_where_the_inventory_says(processed):
    assert processed["market_daily"].index[0] == pd.Timestamp("1927-12-30")
    assert processed["market_monthly"].index[0] == pd.Timestamp("1871-01-31")
    assert processed["market_daily"]["vix_close"].first_valid_index() == pd.Timestamp("1990-01-02")


def test_shiller_october_rows_parse(processed):
    monthly = processed["market_monthly"]
    assert monthly.loc["1871-10-31", "price"] == pytest.approx(4.59)
    # Had October been misread as January, whole years would show 2 Januaries
    # and no October.
    months_per_calendar_month = monthly.loc["1871-01-31":"1926-12-31"].index.month.value_counts()
    assert len(months_per_calendar_month) == 12
    assert (months_per_calendar_month == months_per_calendar_month.iloc[0]).all()


def test_october_2025_cpi_is_flagged_not_silently_filled(processed):
    monthly, macro = processed["market_monthly"], processed["macro_monthly"]
    assert monthly.loc["2025-10-31", "cpi_interpolated"]
    assert pd.isna(macro.loc["2025-10-31", "cpi_nsa"])
    assert monthly["cpi_interpolated"].sum() == 1


def test_total_return_exceeds_price_return_over_the_long_run(processed):
    daily = processed["market_daily"]
    price_growth = daily["close"].iloc[-1] / daily["close"].iloc[0]
    tr_growth = daily["tr_index"].iloc[-1] / daily["tr_index"].iloc[0]
    # Dividends roughly multiply terminal wealth many times over a century;
    # a ratio near 1 would mean dividends were lost somewhere.
    assert tr_growth / price_growth > 10
