from __future__ import annotations

import numpy as np
import pandas as pd
import pytest
from hypothesis import given
from hypothesis import strategies as st

from marketlens.processing.construct import (
    CPI_BLS,
    CPI_SHILLER,
    TR_CONSTRUCTED,
    TR_OFFICIAL,
    construct_daily_total_return,
    drop_incomplete_final_month,
    interpolate_single_month_gaps,
    month_end_close,
    returns_to_index,
    splice_cpi,
    splice_total_return,
)


class TestReturnsToIndex:
    def test_compounds_from_the_base_date(self):
        returns = pd.Series([np.nan, 0.10, -0.50])
        assert returns_to_index(returns, base=100).tolist() == pytest.approx([100, 110, 55])

    def test_interior_gap_is_an_error(self):
        # cumprod would skip the NaN and carry on as if the return were 0%.
        returns = pd.Series(
            [np.nan, 0.1, np.nan, 0.1], index=pd.date_range("2020-01-01", periods=4)
        )
        with pytest.raises(ValueError, match="interior gaps"):
            returns_to_index(returns, base=1)

    def test_trailing_gap_is_allowed(self):
        index = returns_to_index(pd.Series([np.nan, 0.1, np.nan]), base=1)
        assert index.iloc[1] == pytest.approx(1.1)
        assert np.isnan(index.iloc[2])

    @given(st.lists(st.floats(min_value=-0.5, max_value=0.5), min_size=1, max_size=50))
    def test_round_trips_through_pct_change(self, values):
        returns = pd.Series([np.nan, *values])
        recovered = returns_to_index(returns, base=1.0).pct_change()
        np.testing.assert_allclose(recovered.iloc[1:], values, atol=1e-9)


def test_month_end_close_takes_last_trading_day():
    days = pd.to_datetime(["2020-01-30", "2020-01-31", "2020-02-27", "2020-02-28"])
    close = pd.Series([1.0, 2.0, 3.0, 4.0], index=days)
    result = month_end_close(close)
    assert list(result.index.strftime("%Y-%m-%d")) == ["2020-01-31", "2020-02-29"]
    assert result.tolist() == [2.0, 4.0]


class TestConstructedTotalReturn:
    def test_flat_price_with_one_point_dividend_per_month(self):
        # Price stays at 100, annual dividend 12 -> one index point per month,
        # paid in equal slices. Each month should compound to (1 + 0.01/n)^n - 1.
        days = pd.bdate_range("2020-01-31", "2020-03-31")
        close = pd.Series(100.0, index=days)
        dividends = pd.Series(12.0, index=pd.date_range("2020-01-31", "2020-03-31", freq="ME"))

        tr = construct_daily_total_return(close, dividends)
        assert np.isnan(tr.iloc[0])

        for month_end in ["2020-02-29", "2020-03-31"]:
            in_month = tr[(tr.index + pd.offsets.MonthEnd(0)) == pd.Timestamp(month_end)]
            n = len(in_month)
            assert (1 + in_month).prod() - 1 == pytest.approx((1 + 0.01 / n) ** n - 1, rel=1e-12)

    def test_missing_dividend_gives_missing_return(self):
        days = pd.bdate_range("2020-01-30", "2020-02-05")
        close = pd.Series(100.0, index=days)
        dividends = pd.Series([12.0], index=[pd.Timestamp("2020-01-31")])  # no February value
        tr = construct_daily_total_return(close, dividends)
        assert tr.loc["2020-01-31"] == pytest.approx(0.01 / 2)
        assert tr.loc["2020-02-03":].isna().all()


def test_splice_switches_at_first_official_return():
    days = pd.bdate_range("2020-01-01", periods=5)
    constructed = pd.Series([np.nan, 0.01, 0.01, 0.01, 0.01], index=days)
    official_level = pd.Series([100.0, 102.0, 104.04], index=days[2:])

    result = splice_total_return(constructed, official_level)
    assert result["tr_source"].tolist() == [TR_CONSTRUCTED] * 3 + [TR_OFFICIAL] * 2
    assert result["tr_return"].iloc[3] == pytest.approx(0.02)
    # On the official index's first day it has a level but no return yet.
    assert result["tr_return"].iloc[2] == pytest.approx(0.01)


class TestInterpolateSingleMonthGaps:
    def test_single_gap_is_geometric_midpoint(self):
        series = pd.Series([100.0, np.nan, 121.0], name="cpi")
        filled, mask = interpolate_single_month_gaps(series)
        assert filled.iloc[1] == pytest.approx(110.0)
        assert mask.tolist() == [False, True, False]
        # The two-month change is preserved exactly.
        assert filled.iloc[2] / filled.iloc[0] == pytest.approx(1.21)

    def test_longer_and_edge_gaps_are_left_alone(self):
        series = pd.Series([np.nan, 100.0, np.nan, np.nan, 130.0, np.nan], name="cpi")
        filled, mask = interpolate_single_month_gaps(series)
        assert filled.isna().tolist() == series.isna().tolist()
        assert not mask.any()


def test_splice_cpi_rescales_shiller_and_ignores_its_estimates():
    months = pd.date_range("1912-11-30", "1913-03-31", freq="ME")
    shiller = pd.Series([4.9, 4.95, 5.0, 5.0, 99.0], index=months)  # last value: an "estimate"
    bls = pd.Series([10.0, 10.1], index=months[2:4])

    result = splice_cpi(bls, shiller)
    assert result["cpi"].loc["1912-12-31"] == pytest.approx(9.9)  # 4.95 scaled by 10 / 5
    assert result["cpi_source"].loc["1912-12-31"] == CPI_SHILLER
    assert result["cpi_source"].loc["1913-01-31"] == CPI_BLS
    assert pd.Timestamp("1913-03-31") not in result.index


class TestDropIncompleteFinalMonth:
    @staticmethod
    def _monthly(last_month: str) -> pd.DataFrame:
        return pd.DataFrame(
            {"x": [1, 2]}, index=pd.date_range(end=last_month, periods=2, freq="ME")
        )

    def test_partial_month_is_dropped(self):
        result = drop_incomplete_final_month(
            self._monthly("2026-12-31"), pd.Timestamp("2026-12-04")
        )
        assert result.index[-1] == pd.Timestamp("2026-11-30")

    def test_month_ending_on_a_weekend_is_kept(self):
        # 31 May 2026 is a Sunday; Friday the 29th is the last business day.
        result = drop_incomplete_final_month(
            self._monthly("2026-05-31"), pd.Timestamp("2026-05-29")
        )
        assert result.index[-1] == pd.Timestamp("2026-05-31")
