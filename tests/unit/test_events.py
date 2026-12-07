"""Forward returns, back-to-even dates and the shifted-event test, by hand."""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from marketlens.analytics.events import (
    back_to_even,
    daily_real_index,
    forward_returns,
    further_decline,
    shifted_event_test,
)


def test_forward_return_ends_on_first_date_on_or_after_anniversary() -> None:
    levels = pd.Series(
        [100.0, 105.0, 110.0, 120.0],
        index=pd.to_datetime(["2000-01-03", "2000-06-30", "2001-01-03", "2001-07-02"]),
    )
    result = forward_returns(levels, 1)
    # 2000-01-03 -> 2001-01-03: 366 calendar days (2000 is a leap year).
    assert result.iloc[0] == pytest.approx(1.10 ** (365.25 / 366) - 1)
    # 2000-06-30 -> anniversary 2001-06-30 is a Saturday; next date is 2001-07-02.
    assert result.iloc[1] == pytest.approx((120 / 105) ** (365.25 / 367) - 1)
    # Windows that run past the data are left out, not shortened.
    assert result.iloc[2:].isna().all()


def test_forward_returns_for_chosen_starts() -> None:
    levels = pd.Series([100.0, 110.0], index=pd.to_datetime(["2000-01-03", "2001-01-03"]))
    result = forward_returns(levels, 1, pd.DatetimeIndex(["2000-01-03"]))
    assert len(result) == 1
    with pytest.raises(KeyError):
        forward_returns(levels, 1, pd.DatetimeIndex(["2000-01-04"]))


def test_daily_real_index_uses_each_days_month() -> None:
    cpi = pd.Series([100.0, 110.0], index=pd.to_datetime(["2020-01-31", "2020-02-29"]))
    daily = pd.Series(
        [100.0, 220.0, 300.0], index=pd.to_datetime(["2020-01-15", "2020-02-03", "2020-03-02"])
    )
    real = daily_real_index(daily, cpi)
    assert real.tolist() == pytest.approx([1.0, 2.0])  # March has no CPI yet: dropped


def test_back_to_even_searches_after_the_trough() -> None:
    dates = pd.bdate_range("2020-01-01", periods=6)
    levels = pd.Series([100.0, 100.5, 80.0, 99.0, 101.0, 90.0], index=dates)
    buys = pd.Series([dates[0], dates[4]])
    troughs = pd.Series([dates[2], dates[5]])
    result = back_to_even(levels, buys, troughs)
    # Day 1 (100.5) is above the buy price but comes before the trough.
    assert result.iloc[0] == dates[4]
    assert pd.isna(result.iloc[1])


def test_shifted_event_test_detects_a_real_effect() -> None:
    dates = pd.bdate_range("2000-01-03", periods=1000)
    values = np.zeros(1000)
    events = dates[[100, 300, 500, 700, 900]]
    values[[100, 300, 500, 700, 900]] = 1.0
    result = shifted_event_test(pd.Series(values, index=dates), events, n_shifts=999)
    assert result.events == 5
    assert result.event_mean == 1.0
    assert result.difference == pytest.approx(1.0 - 5 / 1000)
    # Only shifts by a multiple of 200 days land on the events again.
    assert result.p_value < 0.05


def test_shifted_event_test_finds_nothing_in_a_flat_series() -> None:
    dates = pd.bdate_range("2000-01-03", periods=100)
    result = shifted_event_test(pd.Series(0.05, index=dates), dates[[10, 11, 12]], n_shifts=99)
    assert result.difference == pytest.approx(0.0, abs=1e-12)
    assert result.p_value == 1.0


def test_shifted_event_test_ignores_events_without_a_forward_window() -> None:
    dates = pd.bdate_range("2000-01-03", periods=10)
    forward = pd.Series([0.1] * 8 + [np.nan] * 2, index=dates)
    assert shifted_event_test(forward, dates[[2, 9]], n_shifts=9).events == 1
    with pytest.raises(ValueError):
        shifted_event_test(forward, dates[[9]], n_shifts=9)


def test_further_decline_by_hand() -> None:
    depths = pd.Series([-0.06, -0.12, -0.25, -0.40])
    table = further_decline(depths, [0.05, 0.10, 0.20, 0.30])
    assert table.loc["5%", "episodes"] == 4
    assert table.loc["5%", "reached 10%"] == pytest.approx(0.75)
    assert table.loc["10%", "reached 20%"] == pytest.approx(2 / 3)
    assert table.loc["20%", "reached 30%"] == pytest.approx(0.5)
    assert table.loc["30%", "episodes"] == 1
