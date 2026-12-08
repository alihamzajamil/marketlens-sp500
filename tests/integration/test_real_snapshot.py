"""Checks against the real downloaded data.

Skipped when no snapshot exists locally (e.g. a fresh clone). The expected
values are well-documented historical facts, independent of our sources, so
these tests catch parsing or alignment errors that synthetic data cannot.
"""

from __future__ import annotations

import pandas as pd
import pytest

from marketlens.analytics.calendar_effects import families
from marketlens.analytics.drawdowns import underwater_episodes
from marketlens.analytics.macro_effects import recession_table
from marketlens.backtest import strategies
from marketlens.backtest import studies as st
from marketlens.config import Paths
from marketlens.data import ProcessedData
from marketlens.ingest.snapshot import list_complete_snapshots
from marketlens.models.features import build_features
from marketlens.models.labels import build_labels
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


@pytest.mark.parametrize(
    ("peak", "trough", "depth"),
    [
        # Widely published peak and trough closes of the best-known declines.
        ("1987-08-25", "1987-12-04", 223.92 / 336.77 - 1),
        ("2000-03-24", "2002-10-09", 776.76 / 1527.46 - 1),
        ("2007-10-09", "2009-03-09", 676.53 / 1565.15 - 1),
        ("2020-02-19", "2020-03-23", 2237.40 / 3386.15 - 1),
        ("2022-01-03", "2022-10-12", 3577.03 / 4796.56 - 1),
    ],
)
def test_episode_detection_finds_documented_declines(processed, peak, trough, depth):
    episodes = underwater_episodes(processed["market_daily"]["close"]).set_index("peak")
    found = episodes.loc[pd.Timestamp(peak)]
    assert found["trough"] == pd.Timestamp(trough)
    assert found["depth"] == pytest.approx(depth, abs=1e-4)


def test_1929_crash_and_its_25_year_recovery(processed):
    deepest = underwater_episodes(processed["market_daily"]["close"]).nsmallest(1, "depth").iloc[0]
    assert deepest["trough"] == pd.Timestamp("1932-06-01")
    assert deepest["depth"] == pytest.approx(-0.862, abs=1e-3)
    # The price index first closed above its 1929 high in September 1954.
    assert deepest["recovery"].strftime("%Y-%m") == "1954-09"


@pytest.fixture(scope="module")
def calendar_families(processed):
    data = ProcessedData(
        daily=processed["market_daily"],
        monthly=processed["market_monthly"],
        macro=processed["macro_monthly"],
        macro_available=processed["macro_monthly_available"],
        build={},
    )
    return families(data)


def test_calendar_samples_start_and_end_where_documented(calendar_families):
    month = calendar_families["month"].returns
    assert len(month) == 1186
    assert month.index[0] == pd.Timestamp("1928-01-31")

    # Day-of-week work starts after Saturday trading ended, and has no weekends.
    days = pd.DatetimeIndex(calendar_families["weekday"].returns.index)
    assert days[0] == pd.Timestamp("1953-01-02")
    assert days.day_of_week.max() == 4

    # Only complete quarters and complete calendar years.
    assert calendar_families["quarter"].returns.index[-1].month % 3 == 0
    cycle = calendar_families["cycle"]
    years = pd.DatetimeIndex(cycle.returns.index).year
    assert (years[0], years[-1], len(years)) == (1928, 2025, 98)
    assert cycle.buckets[0] == "election"  # Hoover, November 1928


def test_recessions_since_1928_match_nber(processed):
    data = ProcessedData(
        daily=processed["market_daily"],
        monthly=processed["market_monthly"],
        macro=processed["macro_monthly"],
        macro_available=processed["macro_monthly_available"],
        build={},
    )
    table = recession_table(data)
    # NBER peaks Aug 1929 ... Feb 2020; USREC flags start the month after each peak.
    assert len(table) == 15
    assert f"{table['start'].iloc[0]:%Y-%m}" == "1929-09"
    assert [f"{d:%Y-%m}" for d in table["start"].iloc[-2:]] == ["2008-01", "2020-03"]
    assert f"{table['end'].iloc[-2]:%Y-%m}" == "2009-06"


def test_model_features_and_labels_on_known_dates(processed):
    features = build_features(
        processed["market_daily"], processed["market_monthly"], processed["macro_monthly_available"]
    )
    labels = build_labels(
        processed["market_daily"], processed["market_monthly"], processed["macro_monthly"]
    )
    # The 10-year yield, and so the term spread, starts in April 1953.
    assert f"{features.index[0]:%Y-%m}" == "1953-04"
    assert not features.isna().any().any()
    # A 10% fall followed August 1987 (the October crash), October 2007 and
    # December 2019 (March 2020), and did not follow June 1995 or June 2017.
    drawdown = labels["drawdown"]
    for month in ["1987-08-31", "2007-10-31", "2019-12-31"]:
        assert drawdown[month] == 1.0
    for month in ["1995-06-30", "2017-06-30"]:
        assert drawdown[month] == 0.0
    assert labels.loc["2007-10-31", "worst_12m"] == pytest.approx(-0.44, abs=0.01)


def test_backtester_on_the_real_index(processed):
    data = ProcessedData(
        daily=processed["market_daily"],
        monthly=processed["market_monthly"],
        macro=processed["macro_monthly"],
        macro_available=processed["macro_monthly_available"],
        build={},
    )
    mkt = st.market(data)
    targets = st.buy_and_hold_targets(mkt, st.START)
    wealth = st.backtest(mkt, targets, st.START, cost_bps=0.0).wealth
    # Invested from the second close: from there wealth tracks the index exactly.
    index = mkt.tr_index.loc[wealth.index]
    ratio = wealth.iloc[1:] / index.iloc[1:]
    assert ratio.max() / ratio.min() - 1 < 1e-9

    # The 200-day rule was in the market at the October 2007 peak and out by
    # the March 2009 low.
    rule = st.backtest(mkt, strategies.moving_average_daily(mkt.close, 200), st.START, 5.0)
    assert rule.weight["2007-10-09"] == 1.0
    assert rule.weight["2009-03-09"] == 0.0
